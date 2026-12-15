"""Конвейер обработки сообщения: канал → клиент → анализ → решение → ответ → CRM.

Каждый шаг пишется в «трассировку» (trace) — её видно в интерфейсе: покупатель демо видит,
как именно AI принял решение, а владелец бизнеса — почему диалог ушёл менеджеру.
"""
from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime, timedelta

from . import brain, channels, crm, db, kb, llm


# ---------------------------------------------------------------- события (SSE)
class Bus:
    def __init__(self) -> None:
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._lock = threading.Lock()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        with self._lock:
            self._subs.append((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs = [(l, s) for l, s in self._subs if s is not q]

    def publish(self, event: str, data: dict) -> None:
        with self._lock:
            subs = list(self._subs)
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, {"event": event, "data": data})
            except RuntimeError:
                pass


BUS = Bus()


# ---------------------------------------------------------------- клиенты и диалоги
def find_or_create_contact(channel: str, external_id: str, handle: str | None, name: str | None,
                           phone: str | None = None, at: str | None = None) -> tuple[dict, str]:
    ident = db.one("SELECT * FROM identities WHERE channel=? AND external_id=?", (channel, external_id))
    if ident:
        return db.one("SELECT * FROM contacts WHERE id=?", (ident["contact_id"],)), "известный клиент"
    contact = None
    how = "новый клиент"
    if phone:
        contact = db.one("SELECT * FROM contacts WHERE phone=?", (phone,))
        if contact:
            how = "склеен по телефону с другим каналом"
    if contact is None:
        cid = db.ex("INSERT INTO contacts(name, phone, created_at) VALUES(?,?,?)", (name, phone, at or db.iso()))
        contact = db.one("SELECT * FROM contacts WHERE id=?", (cid,))
    db.ex("INSERT OR IGNORE INTO identities(contact_id, channel, external_id, handle) VALUES(?,?,?,?)",
          (contact["id"], channel, external_id, handle))
    return contact, how


def merge_by_phone(contact: dict, phone: str) -> tuple[dict, bool]:
    """Клиент назвал телефон, который уже есть у другого контакта — объединяем карточки."""
    other = db.one("SELECT * FROM contacts WHERE phone=? AND id<>?", (phone, contact["id"]))
    if not other:
        if not contact.get("phone"):
            db.ex("UPDATE contacts SET phone=? WHERE id=?", (phone, contact["id"]))
            contact = db.one("SELECT * FROM contacts WHERE id=?", (contact["id"],))
        return contact, False
    keep, drop = (other, contact) if other["id"] < contact["id"] else (contact, other)
    for table in ("identities", "conversations", "deals"):
        db.ex(f"UPDATE {table} SET contact_id=? WHERE contact_id=?", (keep["id"], drop["id"]))
    db.ex("UPDATE contacts SET name=COALESCE(name, ?), phone=? WHERE id=?", (drop.get("name"), phone, keep["id"]))
    db.ex("DELETE FROM contacts WHERE id=?", (drop["id"],))
    return db.one("SELECT * FROM contacts WHERE id=?", (keep["id"],)), True


def open_conversation(contact: dict, channel: str, at: str) -> tuple[dict, bool]:
    conv = db.one("SELECT * FROM conversations WHERE contact_id=? AND channel=? AND status NOT IN ('closed','spam') "
                  "ORDER BY id DESC LIMIT 1", (contact["id"], channel))
    if conv:
        return conv, False
    # если клиент перешёл из другого мессенджера посреди сценария — продолжаем с того же места
    prev = db.one("SELECT id, state, status, channel FROM conversations WHERE contact_id=? AND status IN ('ai','operator') "
                  "ORDER BY last_message_at DESC LIMIT 1", (contact["id"],))
    cid = db.ex("INSERT INTO conversations(contact_id, channel, status, state, created_at, last_message_at) "
                "VALUES(?,?,?,?,?,?)", (contact["id"], channel, prev["status"] if prev else "ai",
                                         (prev or {}).get("state") or "{}", at, at))
    if prev and prev["channel"] != channel:
        title = channels.CHANNELS.get(channel, {}).get("title", channel)
        db.ex("UPDATE conversations SET status='closed', closed_at=?, unread=0, draft=NULL, waiting_since=NULL "
              "WHERE id=?", (at, prev["id"]))
        add_message(prev["id"], "system", "system", f"Клиент продолжил диалог в канале {title}", at=at)
    return db.one("SELECT * FROM conversations WHERE id=?", (cid,)), True


def add_message(conv_id: int, direction: str, author: str, text: str, meta: dict | None = None,
                at: str | None = None, operator: str | None = None) -> dict:
    ts = at or db.iso()
    mid = db.ex("INSERT INTO messages(conversation_id, direction, author, operator_name, text, meta, created_at) "
                "VALUES(?,?,?,?,?,?,?)", (conv_id, direction, author, operator, text, db.j(meta or {}), ts))
    if direction != "system":
        db.ex("UPDATE conversations SET last_message_at=? WHERE id=?", (ts, conv_id))
    msg = db.one("SELECT * FROM messages WHERE id=?", (mid,))
    msg["meta"] = meta or {}
    return msg


def conversation_view(conv_id: int) -> dict:
    c = db.one("""SELECT c.*, ct.name AS contact_name, ct.phone AS contact_phone, ct.vip AS contact_vip,
                  (SELECT text FROM messages m WHERE m.conversation_id=c.id AND m.direction<>'system'
                   ORDER BY m.id DESC LIMIT 1) AS last_text,
                  (SELECT author FROM messages m WHERE m.conversation_id=c.id AND m.direction<>'system'
                   ORDER BY m.id DESC LIMIT 1) AS last_author
                  FROM conversations c JOIN contacts ct ON ct.id=c.contact_id WHERE c.id=?""", (conv_id,))
    if c:
        c["state"] = db.unj(c["state"], {})
    return c


def _ms(t0: float) -> int:
    return max(1, int((time.perf_counter() - t0) * 1000))


# ---------------------------------------------------------------- главный конвейер
def process_incoming(channel: str, external_id: str, text: str, *, handle: str | None = None,
                     name: str | None = None, at: datetime | None = None, deliver: bool = True) -> dict:
    """Обработать входящее сообщение. at — для засева демо задним числом."""
    t_all = time.perf_counter()
    ts = db.iso(at)
    settings = db.all_settings()
    trace: list[dict] = []

    # 1. Приём
    t0 = time.perf_counter()
    text = (text or "").strip()[:4000]
    trace.append({"step": "Приём", "icon": "inbox", "ms": _ms(t0),
                  "data": {"канал": channels.CHANNELS[channel]["title"], "символов": len(text)}})

    # 2. Клиент
    t0 = time.perf_counter()
    phone_in_text = brain.extract_phone(text)
    if channel == "whatsapp" and not phone_in_text:
        # в WhatsApp идентификатор клиента — это его номер
        phone_in_text = brain.extract_phone(external_id.replace("sim-", "")) or brain.extract_phone(handle or "")
    contact, how = find_or_create_contact(channel, external_id, handle, name, phone_in_text, ts)
    merged = False
    if phone_in_text:
        contact, merged = merge_by_phone(contact, phone_in_text)
        if merged:
            how = "склеен по телефону с другим каналом"
    conv, new_conv = open_conversation(contact, channel, ts)
    channels_known = [r["channel"] for r in db.q("SELECT DISTINCT channel FROM identities WHERE contact_id=?",
                                                    (contact["id"],))]
    trace.append({"step": "Клиент", "icon": "user", "ms": _ms(t0),
                  "data": {"кто": contact.get("name") or (("@" + handle) if handle and channel in ("telegram", "instagram") and not handle.startswith("@") else handle) or "без имени", "статус": how,
                           "каналы клиента": ", ".join(channels.CHANNELS[c]["title"] for c in channels_known)}})

    in_msg = add_message(conv["id"], "in", "client", text, at=ts)
    db.ex("UPDATE conversations SET unread=unread+1 WHERE id=?", (conv["id"],))
    if merged:
        add_message(conv["id"], "system", "system", "Карточки клиента объединены по номеру телефона", at=ts)

    # 3. Анализ
    t0 = time.perf_counter()
    analysis = brain.analyze(text)
    flow = (db.unj(conv.get("state")) or {}).get("flow") if isinstance(conv.get("state"), str) else (conv.get("state") or {}).get("flow")
    flow = {"offer_measure": "measure"}.get(flow, flow)
    if analysis["intent"] in ("unknown", "greeting") and flow in brain.INTENT_LABELS:
        analysis["intent_label"] = "Продолжение: " + brain.INTENT_LABELS[flow].lower()
    trace.append({"step": "Анализ", "icon": "brain", "ms": _ms(t0),
                  "data": {"намерение": analysis["intent_label"], "уверенность": ("по сценарию" if analysis["intent_label"].startswith("Продолжение") else f"{int(analysis['confidence'] * 100)}%"),
                           "тон": _senti_label(analysis["sentiment"]), "срочность": _urg_label(analysis["urgency"])}})
    # 4. Извлечение данных
    ent = analysis["entities"]
    trace.append({"step": "Извлечение", "icon": "scan", "ms": 1,
                  "data": {_ENT_LABELS.get(k, k): _ent_val(k, v) for k, v in ent.items()} or {"данные": "не найдены"}})
    if ent.get("name") and not contact.get("name"):
        db.ex("UPDATE contacts SET name=? WHERE id=?", (ent["name"], contact["id"]))
        contact["name"] = ent["name"]
    if ent.get("email") and not contact.get("email"):
        db.ex("UPDATE contacts SET email=? WHERE id=?", (ent["email"], contact["id"]))
        contact["email"] = ent["email"]

    # 5–6. База знаний + решение
    t0 = time.perf_counter()
    conv = db.one("SELECT * FROM conversations WHERE id=?", (conv["id"],))
    decision = brain.decide(text, analysis, conv, contact, settings, at=at)
    if decision.sources:
        kb.hit([s["id"] for s in decision.sources[:1]])
    trace.append({"step": "База знаний", "icon": "book", "ms": _ms(t0),
                  "data": {"найдено": " · ".join(f"{s['title']} ({int(s['score'] * 100)}%)" for s in decision.sources[:2])
                           or "не требовалась"}})
    mode = settings["channel_modes"].get(channel, "auto")
    action_label = {"reply": "Ответить", "collect": "Уточнить данные", "handoff": "Передать менеджеру",
                    "close": "Закрыть диалог", "ignore": "Пропустить"}[decision.action]
    trace.append({"step": "Решение", "icon": "route", "ms": _ms(t0),
                  "data": {"действие": action_label + (" и передать менеджеру" if decision.notify and decision.action != "handoff" else ""),
                           "почему": decision.reason or "—",
                           **({"менеджеру": decision.notify} if decision.notify else {}),
                           "режим канала": {"auto": "Автопилот", "copilot": "Копилот (подсказка)", "off": "Только оператор"}[mode]}})

    # статус диалога
    status = conv["status"]
    if conv["status"] == "operator" and not decision.close:
        # диалог уже у менеджера: AI только анализирует и готовит подсказку
        mode = "copilot"
    if decision.close == "spam":
        status = "spam"
    elif decision.handoff or mode == "off":
        status = "operator"
    elif decision.close == "ai":
        status = "closed"
    elif decision.notify or (mode == "copilot" and decision.reply):
        status = "operator"

    # 7. Ответ
    t0 = time.perf_counter()
    reply_msg = None
    reply = decision.reply
    polished = False
    if reply and settings.get("ai_engine") == "hybrid" and decision.action in ("reply", "collect"):
        history = db.q("SELECT author, text FROM messages WHERE conversation_id=? AND direction<>'system' "
                       "ORDER BY id DESC LIMIT 8", (conv["id"],))[::-1]
        better = llm.polish(reply, user_text=text, history=history, sources=decision.sources, settings=settings)
        if better:
            reply, polished = better, True
    meta = {"intent": analysis["intent"], "intent_label": analysis["intent_label"],
            "confidence": analysis["confidence"], "sources": [{"id": s["id"], "title": s["title"], "score": s["score"]}
                                                               for s in decision.sources[:2]],
            "engine": "LLM + правила" if polished else "правила"}
    delivery = None
    if reply and mode == "auto" and status != "spam":
        # имитация «печатает…» не нужна: ответ уходит сразу, время ответа — секунды
        reply_at = at + timedelta(seconds=4) if at else None
        reply_msg = add_message(conv["id"], "out", "ai", reply, meta=meta, at=db.iso(reply_at) if reply_at else None)
        delivery = channels.send(channel, external_id, reply) if deliver else "демо-данные"
        if conv["first_response_sec"] is None:
            db.ex("UPDATE conversations SET first_response_sec=? WHERE id=?", (4.0 if at else
                  round(time.perf_counter() - t_all, 2), conv["id"]))
        draft = None
    else:
        draft = reply if reply else None
    trace.append({"step": "Ответ", "icon": "send", "ms": _ms(t0),
                  "data": {"режим": {"auto": "отправлен клиенту", "copilot": "подсказка менеджеру", "off": "без ответа"}[mode]
                           if reply else "не требуется",
                           "движок": meta["engine"], "доставка": delivery or "—"}})

    # 8. CRM
    t0 = time.perf_counter()
    deal_info = None
    if decision.deal:
        if contact.get("id"):
            contact = db.one("SELECT * FROM contacts WHERE id=?", (contact["id"],))
        comment = f"Диалог #{conv['id']} ({channels.CHANNELS[channel]['title']}): {text[:300]}"
        deal, change, log = crm.upsert_deal(contact, conv, decision.deal, decision.tags, comment, at=ts)
        deal_info = {"id": deal["id"], "stage": deal["stage"], "change": change}
        if change != "same":
            add_message(conv["id"], "system", "system",
                        f"Сделка «{deal['title']}» → {brain.STAGE_NAMES[deal['stage']]}"
                        + (f", {brain.fmt_rub(deal['amount'])}" if deal["amount"] else ""), at=ts)
        trace.append({"step": "CRM", "icon": "crm", "ms": _ms(t0),
                      "data": {"сделка": f"#{deal['id']} {deal['title']}", "этап": brain.STAGE_NAMES[deal["stage"]],
                               "изменение": {"created": "создана", "updated": "обновлена", "same": "без изменений"}[change],
                               "внешняя CRM": (log or {}).get("status", "встроенная воронка")}})
        BUS.publish("deal", {"id": deal["id"]})
    else:
        trace.append({"step": "CRM", "icon": "crm", "ms": 1, "data": {"сделка": "не требуется"}})

    # сохранение состояния диалога
    tags = sorted(set(db.unj(contact.get("tags"), []) or []) | set(decision.tags))
    db.ex("UPDATE contacts SET tags=? WHERE id=?", (db.j(tags), contact["id"]))
    waiting = conv["waiting_since"]
    if status == "operator" and not waiting:
        waiting = ts
    closed_at = ts if status in ("closed", "spam") else None
    resolved = "ai" if status in ("closed",) and decision.close == "ai" else None
    db.ex("""UPDATE conversations SET status=?, intent=?, sentiment=?, urgency=?, state=?, draft=?, waiting_since=?,
             closed_at=COALESCE(?, closed_at), resolved_by=COALESCE(?, resolved_by) WHERE id=?""",
          (status, analysis["intent"] if analysis["intent"] not in ("greeting", "thanks", "unknown") or not conv["intent"]
           else conv["intent"], analysis["sentiment"], analysis["urgency"], db.j(decision.state), draft, waiting,
           closed_at, resolved, conv["id"]))
    if decision.handoff or decision.notify:
        add_message(conv["id"], "system", "system", "Передано менеджеру: " + (decision.handoff or decision.notify), at=ts)

    total = _ms(t_all)
    result = {"conversation_id": conv["id"], "contact_id": contact["id"], "message_id": in_msg["id"],
              "reply": reply_msg["text"] if reply_msg else None, "draft": draft, "status": status,
              "analysis": analysis, "decision": {"action": decision.action, "reason": decision.reason,
                                                 "handoff": decision.handoff, "notify": decision.notify},
              "deal": deal_info, "trace": trace, "total_ms": total, "new_conversation": new_conv}
    if reply_msg:
        db.ex("UPDATE messages SET meta=? WHERE id=?", (db.j({**meta, "trace": trace, "total_ms": total}), reply_msg["id"]))
    db.ex("UPDATE messages SET meta=? WHERE id=?", (db.j({"analysis": {k: analysis[k] for k in
                                                                        ("intent", "intent_label", "confidence",
                                                                         "sentiment", "urgency", "entities")},
                                                          "trace": trace, "total_ms": total}), in_msg["id"]))
    BUS.publish("conversation", {"id": conv["id"], "status": status, "new": new_conv})
    BUS.publish("trace", {"conversation_id": conv["id"], "trace": trace, "total_ms": total,
                          "reply": result["reply"], "draft": draft, "status": status})
    return result


def operator_send(conv_id: int, text: str, operator: str) -> dict:
    conv = db.one("SELECT * FROM conversations WHERE id=?", (conv_id,))
    if not conv:
        raise KeyError(conv_id)
    msg = add_message(conv_id, "out", "operator", text.strip(), operator=operator)
    ident = db.one("SELECT external_id FROM identities WHERE contact_id=? AND channel=? ORDER BY id DESC LIMIT 1",
                   (conv["contact_id"], conv["channel"]))
    delivery = channels.send(conv["channel"], ident["external_id"] if ident else "", text)
    first = conv["first_response_sec"]
    if first is None:
        first_in = db.one("SELECT created_at FROM messages WHERE conversation_id=? AND author='client' ORDER BY id LIMIT 1",
                          (conv_id,))
        if first_in:
            first = (db.now() - db.parse_iso(first_in["created_at"])).total_seconds()
    db.ex("UPDATE conversations SET status='operator', assignee=COALESCE(assignee, ?), draft=NULL, unread=0, "
          "waiting_since=NULL, first_response_sec=? WHERE id=?", (operator, first, conv_id))
    BUS.publish("conversation", {"id": conv_id})
    return {"message": msg, "delivery": delivery}


def suggest(conv_id: int) -> dict:
    """Подсказка для менеджера: что бы ответил AI на последнее сообщение клиента (без отправки)."""
    conv = db.one("SELECT * FROM conversations WHERE id=?", (conv_id,))
    last = db.one("SELECT text FROM messages WHERE conversation_id=? AND author='client' ORDER BY id DESC LIMIT 1",
                  (conv_id,))
    if not conv or not last:
        return {"draft": None}
    contact = db.one("SELECT * FROM contacts WHERE id=?", (conv["contact_id"],))
    settings = db.all_settings()
    analysis = brain.analyze(last["text"])
    probe = dict(conv)
    decision = brain.decide(last["text"], analysis, probe, contact, settings)
    draft = decision.reply
    if decision.handoff:
        # для менеджера формулируем ответ без фразы «передаю менеджеру»
        draft = _operator_draft(analysis, contact, decision)
    return {"draft": draft, "sources": [{"id": s["id"], "title": s["title"]} for s in decision.sources[:2]],
            "intent": analysis["intent_label"]}


def _operator_draft(analysis: dict, contact: dict, decision: brain.Decision) -> str:
    name = contact.get("name")
    hi = f"{name}, " if name else ""
    if analysis["intent"] == "complaint" or analysis["sentiment"] < -0.3:
        return (f"{hi}добрый день! Меня зовут {{оператор}}, я руководитель сервиса. Приношу извинения за ситуацию. "
                "Мы бесплатно устраним проблему: мастер может приехать в ближайшие два дня. Подскажите удобное время?")
    return f"{hi}добрый день! Меня зовут {{оператор}}, я менеджер. Сейчас помогу с вашим вопросом."


def _senti_label(s: float) -> str:
    return "негативный" if s <= -0.3 else "позитивный" if s >= 0.3 else "нейтральный"


def _urg_label(u: str) -> str:
    return {"high": "высокая", "normal": "обычная", "low": "низкая"}[u]


_ENT_LABELS = {"name": "имя", "phone": "телефон", "length_m": "длина", "shape": "форма", "level": "уровень",
               "budget": "бюджет", "order_number": "номер заказа", "address": "адрес", "date": "дата", "email": "e-mail"}


def _ent_val(k: str, v):
    if k == "length_m":
        return f"{brain.fmt_len(v)} м"
    if k == "level":
        return brain.LEVEL_NAMES.get(v, v)
    if k == "budget":
        return brain.fmt_rub(v)
    return v
