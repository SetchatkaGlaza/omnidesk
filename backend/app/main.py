"""OmniDesk API (FastAPI)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import base64
import hashlib
import hmac
import json
import os
import statistics
import time
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import brain, channels, crm, db, engine, kb, llm, seed

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(os.getenv("WEB_DIR", ROOT / "web"))
WIDGET_JS = ROOT / "app" / "widget.js"
ACCESS_PASSWORD = os.getenv("ACCESS_PASSWORD", "").strip()
SECRET = os.getenv("SECRET_KEY", "omnidesk-demo-secret")
DEMO_MODE = os.getenv("DEMO_MODE", "1") == "1"
# если задан, адаптеры WhatsApp/Авито/Instagram/почты должны присылать его в заголовке X-Webhook-Secret
INBOUND_SECRET = os.getenv("INBOUND_SECRET", "").strip()
TG_SECRET = hashlib.sha256((SECRET + "tg").encode()).hexdigest()[:24]

@asynccontextmanager
async def lifespan(_app):
    db.connect()
    if db.one("SELECT COUNT(*) n FROM kb")["n"] == 0 and DEMO_MODE:
        seed.run()
    yield


app = FastAPI(title="OmniDesk", lifespan=lifespan, version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])




# ---------------------------------------------------------------- доступ
def make_token(operator: str) -> str:
    """Токен = base64(имя оператора) + HMAC-подпись. Только ASCII — безопасно для заголовков и query."""
    name = base64.urlsafe_b64encode(operator.encode()).decode().rstrip("=")
    sig = hmac.new(SECRET.encode(), name.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{name}.{sig}"


def read_token(raw: str) -> str | None:
    if "." not in raw:
        return None
    name, sig = raw.rsplit(".", 1)
    good = hmac.new(SECRET.encode(), name.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(good, sig):
        return None
    try:
        return base64.urlsafe_b64decode(name + "=" * (-len(name) % 4)).decode()
    except Exception:
        return None


def operator_from(request: Request) -> str:
    raw = request.headers.get("authorization", "").removeprefix("Bearer ").strip() or request.query_params.get("token", "")
    op = read_token(raw) if raw else None
    if op:
        return op
    if not ACCESS_PASSWORD:
        return "Оператор"
    raise HTTPException(401, "Нужно войти")


class LoginIn(BaseModel):
    operator: str = Field(min_length=2, max_length=40)
    password: str = ""


@app.post("/api/login")
def login(body: LoginIn):
    if ACCESS_PASSWORD and not hmac.compare_digest(body.password, ACCESS_PASSWORD):
        raise HTTPException(401, "Неверный пароль")
    return {"token": make_token(body.operator), "operator": body.operator}


# ---------------------------------------------------------------- справочники
@app.get("/api/health")
def health():
    return {"ok": True, "conversations": db.one("SELECT COUNT(*) n FROM conversations")["n"]}


@app.get("/api/bootstrap")
def bootstrap():
    target = db.get_setting("crm_target")
    return {
        "settings": db.all_settings(), "channels": channels.status(), "llm": llm.status(),
        "crm": {t: crm.target_status(t) for t in ("builtin", "amocrm", "bitrix24")}, "crm_target": target,
        "stages": [{"id": k, "title": v} for k, v in brain.STAGES], "intents": brain.INTENT_LABELS,
        "password_required": bool(ACCESS_PASSWORD), "demo": DEMO_MODE,
        "is_open": brain.is_open(db.get_setting("work_hours")),
    }


# ---------------------------------------------------------------- диалоги
@app.get("/api/conversations")
def conversations(status: str = "", channel: str = "", q: str = "", op: str = Depends(operator_from)):
    where, params = ["1=1"], []
    if status == "open":
        where.append("c.status IN ('ai','operator')")
    elif status == "attention":
        where.append("c.status='operator'")
    elif status:
        where.append("c.status=?")
        params.append(status)
    if channel:
        where.append("c.channel=?")
        params.append(channel)
    if q:
        where.append("(ct.name LIKE ? OR ct.phone LIKE ? OR EXISTS(SELECT 1 FROM messages mm WHERE "
                     "mm.conversation_id=c.id AND mm.text LIKE ?))")
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    rows = db.q(f"""SELECT c.id, c.channel, c.status, c.intent, c.sentiment, c.urgency, c.unread, c.assignee,
                    c.last_message_at, c.waiting_since, c.draft IS NOT NULL AS has_draft, c.created_at,
                    ct.id AS contact_id, ct.name AS contact_name, ct.phone, ct.vip,
                    (SELECT handle FROM identities i WHERE i.contact_id=ct.id AND i.channel=c.channel LIMIT 1) AS handle,
                    (SELECT text FROM messages m WHERE m.conversation_id=c.id AND m.direction<>'system'
                       ORDER BY m.id DESC LIMIT 1) AS last_text,
                    (SELECT author FROM messages m WHERE m.conversation_id=c.id AND m.direction<>'system'
                       ORDER BY m.id DESC LIMIT 1) AS last_author,
                    (SELECT COUNT(DISTINCT channel) FROM identities i WHERE i.contact_id=ct.id) AS channels_count
                    FROM conversations c JOIN contacts ct ON ct.id=c.contact_id
                    WHERE {' AND '.join(where)} ORDER BY c.last_message_at DESC LIMIT 300""", params)
    counts = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM conversations GROUP BY status")}
    return {"items": rows, "counts": counts}


@app.get("/api/conversations/{cid}")
def conversation(cid: int, op: str = Depends(operator_from)):
    conv = engine.conversation_view(cid)
    if not conv:
        raise HTTPException(404)
    contact = db.one("SELECT * FROM contacts WHERE id=?", (conv["contact_id"],))
    contact["tags"] = db.unj(contact["tags"], [])
    contact["identities"] = db.q("SELECT channel, external_id, handle FROM identities WHERE contact_id=?", (contact["id"],))
    contact["conversations"] = db.q("SELECT id, channel, status, intent, created_at, last_message_at FROM conversations "
                                    "WHERE contact_id=? ORDER BY id DESC", (contact["id"],))
    msgs = db.q("SELECT * FROM messages WHERE conversation_id IN (SELECT id FROM conversations WHERE contact_id=?) "
                "ORDER BY created_at, id", (contact["id"],))
    for m in msgs:
        m["meta"] = db.unj(m["meta"], {})
        m["channel"] = next((c["channel"] for c in contact["conversations"] if c["id"] == m["conversation_id"]), None)
    deal = db.one("SELECT * FROM deals WHERE contact_id=? ORDER BY (stage IN ('won','lost')), id DESC LIMIT 1",
                  (contact["id"],))
    if deal:
        deal["details"] = db.unj(deal["details"], {})
        deal["crm_ref"] = db.unj(deal["crm_ref"], {})
    last_in = next((m for m in reversed(msgs) if m["author"] == "client" and m["conversation_id"] == cid), None)
    return {"conversation": conv, "contact": contact, "messages": msgs, "deal": deal,
            "analysis": (last_in or {}).get("meta", {}).get("analysis")}


class SendIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/conversations/{cid}/send")
def send(cid: int, body: SendIn, op: str = Depends(operator_from)):
    try:
        return engine.operator_send(cid, body.text.replace("{оператор}", op.split()[0]), op)
    except KeyError:
        raise HTTPException(404)


@app.post("/api/conversations/{cid}/suggest")
def suggest(cid: int, op: str = Depends(operator_from)):
    res = engine.suggest(cid)
    if res.get("draft"):
        res["draft"] = res["draft"].replace("{оператор}", op.split()[0])
    return res


class StatusIn(BaseModel):
    status: str
    assignee: str | None = None


@app.post("/api/conversations/{cid}/status")
def set_status(cid: int, body: StatusIn, op: str = Depends(operator_from)):
    if body.status not in ("ai", "operator", "closed", "spam"):
        raise HTTPException(400)
    ts = db.iso()
    labels = {"ai": "Диалог возвращён AI-ассистенту", "operator": f"{op} взял(а) диалог",
              "closed": f"{op} закрыл(а) диалог", "spam": f"{op} отметил(а) как спам"}
    db.ex("UPDATE conversations SET status=?, assignee=CASE WHEN ?='operator' THEN ? ELSE assignee END, "
          "closed_at=CASE WHEN ? IN ('closed','spam') THEN ? ELSE NULL END, "
          "resolved_by=CASE WHEN ?='closed' THEN COALESCE(resolved_by,'operator') ELSE resolved_by END, "
          "waiting_since=CASE WHEN ?='operator' THEN waiting_since ELSE NULL END, unread=0 WHERE id=?",
          (body.status, body.status, body.assignee or op, body.status, ts, body.status, body.status, cid))
    engine.add_message(cid, "system", "system", labels[body.status])
    engine.BUS.publish("conversation", {"id": cid})
    return {"ok": True}


@app.post("/api/conversations/{cid}/read")
def mark_read(cid: int, op: str = Depends(operator_from)):
    db.ex("UPDATE conversations SET unread=0 WHERE id=?", (cid,))
    return {"ok": True}


class ContactIn(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    vip: bool | None = None
    note: str | None = None
    tags: list[str] | None = None


@app.patch("/api/contacts/{contact_id}")
def update_contact(contact_id: int, body: ContactIn, op: str = Depends(operator_from)):
    data = body.model_dump(exclude_none=True)
    if "tags" in data:
        data["tags"] = db.j(data["tags"])
    if "vip" in data:
        data["vip"] = int(data["vip"])
    if data:
        db.ex(f"UPDATE contacts SET {', '.join(k + '=?' for k in data)} WHERE id=?", (*data.values(), contact_id))
    return db.one("SELECT * FROM contacts WHERE id=?", (contact_id,))


# ---------------------------------------------------------------- сделки
@app.get("/api/deals")
def deals(op: str = Depends(operator_from)):
    rows = db.q("""SELECT d.*, ct.name AS contact_name, ct.phone, ct.vip,
                   (SELECT channel FROM conversations c WHERE c.id=d.conversation_id) AS channel
                   FROM deals d JOIN contacts ct ON ct.id=d.contact_id ORDER BY d.updated_at DESC""")
    for r in rows:
        r["details"] = db.unj(r["details"], {})
        r["crm_ref"] = db.unj(r["crm_ref"], {})
    return {"items": rows, "stages": [{"id": k, "title": v} for k, v in brain.STAGES]}


class DealIn(BaseModel):
    stage: str | None = None
    amount: int | None = None
    title: str | None = None


@app.patch("/api/deals/{deal_id}")
def update_deal(deal_id: int, body: DealIn, op: str = Depends(operator_from)):
    deal = db.one("SELECT * FROM deals WHERE id=?", (deal_id,))
    if not deal:
        raise HTTPException(404)
    if body.stage and body.stage not in brain.STAGE_NAMES:
        raise HTTPException(400, "Неизвестный этап")
    data = body.model_dump(exclude_none=True)
    data["updated_at"] = db.iso()
    db.ex(f"UPDATE deals SET {', '.join(k + '=?' for k in data)} WHERE id=?", (*data.values(), deal_id))
    deal = db.one("SELECT * FROM deals WHERE id=?", (deal_id,))
    contact = db.one("SELECT * FROM contacts WHERE id=?", (deal["contact_id"],))
    if body.stage and deal["conversation_id"]:
        engine.add_message(deal["conversation_id"], "system", "system",
                           f"{op}: сделка → {brain.STAGE_NAMES[deal['stage']]}")
    log = crm.push(deal, contact, db.unj(contact["tags"], []) or [], f"Изменено оператором {op}")
    engine.BUS.publish("deal", {"id": deal_id})
    return {"deal": deal, "crm": log}


# ---------------------------------------------------------------- аналитика
@app.get("/api/analytics")
def analytics(days: int = 14, op: str = Depends(operator_from)):
    days = max(1, min(days, 90))
    tz = db.get_setting("work_hours").get("tz_offset", 3)
    since = db.now() - timedelta(days=days)
    prev_since = since - timedelta(days=days)
    convs = db.q("SELECT * FROM conversations WHERE created_at>=?", (db.iso(prev_since),))
    cur = [c for c in convs if db.parse_iso(c["created_at"]) >= since]
    prev = [c for c in convs if db.parse_iso(c["created_at"]) < since]

    def kpis(rows):
        real = [c for c in rows if c["status"] != "spam"]
        closed = [c for c in real if c["status"] == "closed"]
        by_ai = [c for c in closed if c["resolved_by"] == "ai"]
        frt = [c["first_response_sec"] for c in real if c["first_response_sec"] is not None]
        ids = [c["id"] for c in real]
        deals_n = db.one(f"SELECT COUNT(*) n FROM deals WHERE conversation_id IN ({','.join('?' * len(ids)) or 'NULL'})",
                         ids)["n"] if ids else 0
        return {"conversations": len(real), "spam": len(rows) - len(real),
                "ai_resolved_pct": round(100 * len(by_ai) / len(closed)) if closed else 0,
                "handoffs": sum(1 for c in real if c["resolved_by"] == "operator" or c["status"] == "operator"),
                "first_response_sec": round(statistics.median(frt), 1) if frt else None,
                "deals": deals_n, "conversion_pct": round(100 * deals_n / len(real)) if real else 0}

    k_cur, k_prev = kpis(cur), kpis(prev)
    deals_all = db.q("SELECT * FROM deals")
    pipeline = sum(d["amount"] for d in deals_all if d["stage"] not in ("won", "lost"))
    won = [d for d in deals_all if d["stage"] == "won" and db.parse_iso(d["updated_at"]) >= since]
    k_cur["pipeline_rub"] = pipeline
    k_cur["won_rub"] = sum(d["amount"] for d in won)
    k_cur["won_count"] = len(won)
    # операторских часов сэкономлено: AI-ответы × 2,5 мин
    ai_msgs = db.one("SELECT COUNT(*) n FROM messages WHERE author='ai' AND created_at>=?", (db.iso(since),))["n"]
    k_cur["ai_messages"] = ai_msgs
    k_cur["hours_saved"] = round(ai_msgs * 2.5 / 60, 1)

    by_day: dict[str, Counter] = defaultdict(Counter)
    for c in cur:
        day = (db.parse_iso(c["created_at"]) + timedelta(hours=tz)).date().isoformat()
        by_day[day][c["channel"]] += 1
    day_list = []
    for i in range(days - 1, -1, -1):
        d = (db.now() + timedelta(hours=tz) - timedelta(days=i)).date().isoformat()
        day_list.append({"date": d, **by_day.get(d, {})})

    intents = Counter(c["intent"] or "unknown" for c in cur if c["status"] != "spam")
    ch_rows = []
    for ch in channels.CHANNELS:
        rows = [c for c in cur if c["channel"] == ch]
        real = [c for c in rows if c["status"] != "spam"]
        closed = [c for c in real if c["status"] == "closed"]
        ids = [c["id"] for c in real]
        dl = db.q(f"SELECT stage, amount FROM deals WHERE conversation_id IN ({','.join('?' * len(ids))})", ids) if ids else []
        ch_rows.append({"channel": ch, "conversations": len(real),
                        "ai_pct": round(100 * sum(1 for c in closed if c["resolved_by"] == "ai") / len(closed)) if closed else 0,
                        "deals": len(dl), "won_rub": sum(d["amount"] for d in dl if d["stage"] == "won")})
    heat = [[0] * 24 for _ in range(7)]
    for m in db.q("SELECT created_at FROM messages WHERE author='client' AND created_at>=?", (db.iso(since),)):
        t = db.parse_iso(m["created_at"]) + timedelta(hours=tz)
        heat[t.weekday()][t.hour] += 1
    funnel = [{"stage": k, "title": v, "count": sum(1 for d in deals_all if d["stage"] == k),
               "amount": sum(d["amount"] for d in deals_all if d["stage"] == k)} for k, v in brain.STAGES]
    ops = db.q("SELECT operator_name AS name, COUNT(*) AS replies FROM messages WHERE author='operator' AND created_at>=? "
               "GROUP BY operator_name ORDER BY replies DESC", (db.iso(since),))
    top_kb = db.q("SELECT id, title, hits FROM kb ORDER BY hits DESC LIMIT 6")
    off_hours = sum(sum(heat[d][h] for h in range(24) if h < 9 or h >= 20) for d in range(7))
    return {"kpi": k_cur, "prev": k_prev, "by_day": day_list, "intents": [
        {"intent": k, "label": brain.INTENT_LABELS.get(k, k), "count": v} for k, v in intents.most_common()],
        "channels": ch_rows, "heatmap": heat, "funnel": funnel, "operators": ops, "top_kb": top_kb,
        "off_hours_messages": off_hours}


# ---------------------------------------------------------------- база знаний
class KbIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=5, max_length=4000)
    tags: str = ""


@app.get("/api/kb")
def kb_list(op: str = Depends(operator_from)):
    return {"items": db.q("SELECT * FROM kb ORDER BY hits DESC, id")}


@app.post("/api/kb")
def kb_create(body: KbIn, op: str = Depends(operator_from)):
    aid = db.ex("INSERT INTO kb(title, body, tags, updated_at) VALUES(?,?,?,?)", (body.title, body.body, body.tags, db.iso()))
    return db.one("SELECT * FROM kb WHERE id=?", (aid,))


@app.put("/api/kb/{aid}")
def kb_update(aid: int, body: KbIn, op: str = Depends(operator_from)):
    db.ex("UPDATE kb SET title=?, body=?, tags=?, updated_at=? WHERE id=?", (body.title, body.body, body.tags, db.iso(), aid))
    return db.one("SELECT * FROM kb WHERE id=?", (aid,))


@app.delete("/api/kb/{aid}")
def kb_delete(aid: int, op: str = Depends(operator_from)):
    db.ex("DELETE FROM kb WHERE id=?", (aid,))
    return {"ok": True}


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


@app.post("/api/kb/test")
def kb_test(body: AskIn, op: str = Depends(operator_from)):
    analysis = brain.analyze(body.question)
    fake_conv = {"state": "{}", "status": "ai"}
    decision = brain.decide(body.question, analysis, fake_conv, {}, db.all_settings())
    return {"analysis": analysis, "reply": decision.reply, "action": decision.action, "reason": decision.reason,
            "sources": decision.sources or kb.search(body.question, 3)}


# ---------------------------------------------------------------- настройки и интеграции
@app.put("/api/settings/{key}")
async def put_setting(key: str, request: Request, op: str = Depends(operator_from)):
    if key not in db.DEFAULT_SETTINGS:
        raise HTTPException(404)
    value = await request.json()
    db.set_setting(key, value)
    return {"key": key, "value": db.get_setting(key)}


@app.get("/api/integrations/log")
def integration_log(op: str = Depends(operator_from)):
    rows = db.q("SELECT * FROM integration_log ORDER BY created_at DESC, id DESC LIMIT 100")
    for r in rows:
        r["payload"] = db.unj(r["payload"], {})
        r["response"] = db.unj(r["response"], None)
    return {"items": rows}


@app.post("/api/integrations/test")
def integration_test(op: str = Depends(operator_from)):
    deal = db.one("SELECT * FROM deals WHERE stage NOT IN ('won','lost') ORDER BY updated_at DESC LIMIT 1")
    if not deal:
        raise HTTPException(400, "Нет открытых сделок")
    contact = db.one("SELECT * FROM contacts WHERE id=?", (deal["contact_id"],))
    log = crm.push(deal, contact, db.unj(contact["tags"], []) or [], "Тестовая отправка из OmniDesk")
    return {"log": log or {"status": "встроенная воронка — внешняя CRM не выбрана"}}


# ---------------------------------------------------------------- симулятор клиентов
class SimIn(BaseModel):
    channel: str
    external_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    name: str | None = None
    handle: str | None = None


@app.post("/api/simulate")
def simulate(body: SimIn, op: str = Depends(operator_from)):
    if body.channel not in channels.CHANNELS:
        raise HTTPException(400, "Неизвестный канал")
    ext = body.external_id if body.external_id.startswith("sim-") else "sim-" + body.external_id
    return engine.process_incoming(body.channel, ext, body.text, handle=body.handle, name=body.name)


@app.get("/api/simulate/thread")
def sim_thread(channel: str, external_id: str, op: str = Depends(operator_from)):
    ext = external_id if external_id.startswith("sim-") else "sim-" + external_id
    ident = db.one("SELECT contact_id FROM identities WHERE channel=? AND external_id=?", (channel, ext))
    if not ident:
        return {"items": []}
    rows = db.q("SELECT m.id, m.author, m.operator_name, m.text, m.created_at FROM messages m "
                "JOIN conversations c ON c.id=m.conversation_id WHERE c.contact_id=? AND c.channel=? "
                "AND m.direction<>'system' ORDER BY m.id", (ident["contact_id"], channel))
    return {"items": rows}


# ---------------------------------------------------------------- вебхуки каналов
@app.post(f"/api/channels/telegram/{{secret}}")
async def tg_webhook(secret: str, request: Request):
    if not hmac.compare_digest(secret, TG_SECRET):
        raise HTTPException(403)
    upd = await request.json()
    msg = upd.get("message") or {}
    if msg.get("text"):
        frm = msg.get("from", {})
        name = " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x) or None
        await asyncio.to_thread(engine.process_incoming, "telegram", str(msg["chat"]["id"]), msg["text"],
                                handle=("@" + frm["username"]) if frm.get("username") else None, name=name)
    return {"ok": True}


@app.post("/api/channels/telegram-setup")
def tg_setup(request: Request, op: str = Depends(operator_from)):
    base = os.getenv("PUBLIC_URL", "").strip() or str(request.base_url)
    return channels.set_telegram_webhook(base, TG_SECRET)


@app.post("/api/channels/vk")
async def vk_callback(request: Request):
    data = await request.json()
    if channels.VK_SECRET and data.get("secret") != channels.VK_SECRET:
        raise HTTPException(403)
    if data.get("type") == "confirmation":
        return PlainTextResponse(channels.VK_CONFIRMATION or "ok")
    if data.get("type") == "message_new":
        m = data["object"]["message"]
        if m.get("text"):
            await asyncio.to_thread(engine.process_incoming, "vk", str(m["peer_id"]), m["text"],
                                    handle=f"vk.com/id{m['from_id']}")
    return PlainTextResponse("ok")


class GenericIn(BaseModel):
    sender: str
    text: str
    name: str | None = None


@app.post("/api/channels/{channel}")
def generic_webhook(channel: str, body: GenericIn, request: Request):
    """Единый формат для WhatsApp (Green-API/Wazzup), Авито, Instagram, e-mail после адаптера."""
    if channel not in ("whatsapp", "avito", "instagram", "email"):
        raise HTTPException(404)
    if INBOUND_SECRET:
        got = request.headers.get("x-webhook-secret") or request.query_params.get("secret") or ""
        if not hmac.compare_digest(got, INBOUND_SECRET):
            raise HTTPException(403, "Неверный секрет вебхука")
    return engine.process_incoming(channel, body.sender, body.text, handle=body.sender, name=body.name)


# ---------------------------------------------------------------- виджет сайта
class WidgetIn(BaseModel):
    visitor_id: str = Field(min_length=8, max_length=64)
    text: str = Field(min_length=1, max_length=2000)


@app.get("/widget.js")
def widget_js():
    return Response(WIDGET_JS.read_text(encoding="utf-8"), media_type="application/javascript",
                    headers={"Cache-Control": "public, max-age=300"})


_WIDGET_HITS: dict[str, list[float]] = defaultdict(list)
WIDGET_LIMIT = int(os.getenv("WIDGET_RATE_PER_MIN", "12"))


def _widget_throttle(key: str) -> None:
    """Публичный чат сайта: не больше WIDGET_LIMIT сообщений в минуту с одного посетителя и одного IP."""
    now = time.monotonic()
    hits = [t for t in _WIDGET_HITS[key] if now - t < 60]
    if len(hits) >= WIDGET_LIMIT:
        raise HTTPException(429, "Слишком много сообщений, подождите минуту")
    hits.append(now)
    _WIDGET_HITS[key] = hits


@app.post("/api/widget/message")
def widget_message(body: WidgetIn, request: Request):
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?")
    _widget_throttle("v:" + body.visitor_id)
    _widget_throttle("ip:" + ip)
    res = engine.process_incoming("web", "w-" + body.visitor_id, body.text, handle="Посетитель сайта")
    return {"ok": True, "conversation_id": res["conversation_id"]}


@app.get("/api/widget/history")
def widget_history(visitor_id: str, after: int = 0):
    ident = db.one("SELECT contact_id FROM identities WHERE channel='web' AND external_id=?", ("w-" + visitor_id,))
    if not ident:
        return {"items": [], "assistant": db.get_setting("company")["assistant_name"]}
    rows = db.q("SELECT m.id, m.author, m.operator_name, m.text FROM messages m JOIN conversations c "
                "ON c.id=m.conversation_id WHERE c.contact_id=? AND c.channel='web' AND m.direction<>'system' "
                "AND m.id>? ORDER BY m.id", (ident["contact_id"], after))
    return {"items": rows, "assistant": db.get_setting("company")["assistant_name"]}


# ---------------------------------------------------------------- живые обновления
@app.get("/api/stream")
async def stream(request: Request, op: str = Depends(operator_from)):
    q = engine.BUS.subscribe()

    async def gen():
        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            engine.BUS.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/demo/reset")
def demo_reset(op: str = Depends(operator_from)):
    if not DEMO_MODE:
        raise HTTPException(403, "Только в демо-режиме")
    db.reset()
    db.connect()
    kb.INDEX.version = None
    stats = seed.run()
    engine.BUS.publish("reset", stats)
    return stats


# ---------------------------------------------------------------- фронтенд
@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = WEB_DIR / path
    if path and f.is_file() and WEB_DIR in f.resolve().parents:
        return FileResponse(f)
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Нет папки web с интерфейсом (WEB_DIR)"}, status_code=404)
