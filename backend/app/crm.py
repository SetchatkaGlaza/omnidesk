"""Сделки: встроенная воронка + выгрузка в amoCRM и Битрикс24.

Встроенная воронка работает всегда. Внешняя CRM включается переменными окружения:
  AMO_SUBDOMAIN + AMO_TOKEN          → POST /api/v4/leads/complex (сделка + контакт одним запросом)
  BITRIX_WEBHOOK (https://x.bitrix24.ru/rest/1/abc/) → crm.lead.add / crm.lead.update
Без ключей запрос всё равно собирается и пишется в журнал интеграций — видно, что именно уйдёт в CRM.
"""
from __future__ import annotations

import os

import httpx

from . import db
from .brain import STAGE_NAMES

AMO_SUBDOMAIN = os.getenv("AMO_SUBDOMAIN", "").strip()
AMO_TOKEN = os.getenv("AMO_TOKEN", "").strip()
BITRIX_WEBHOOK = os.getenv("BITRIX_WEBHOOK", "").strip().rstrip("/")

AMO_STATUS = {"new": "Неразобранное", "qualified": "Квалификация", "measure": "Замер", "proposal": "КП отправлено",
              "contract": "Договор", "won": "Успешно реализовано", "lost": "Закрыто и не реализовано"}
BX_STATUS = {"new": "NEW", "qualified": "IN_PROCESS", "measure": "PROCESSED", "proposal": "PROCESSED",
             "contract": "CONVERTED", "won": "CONVERTED", "lost": "JUNK"}
CHANNEL_SOURCE = {"telegram": "Telegram", "vk": "ВКонтакте", "whatsapp": "WhatsApp", "avito": "Авито",
                  "instagram": "Instagram", "web": "Сайт", "email": "E-mail"}


def target_status(target: str) -> dict:
    if target == "amocrm":
        return {"connected": bool(AMO_SUBDOMAIN and AMO_TOKEN), "account": AMO_SUBDOMAIN or None}
    if target == "bitrix24":
        return {"connected": bool(BITRIX_WEBHOOK), "account": BITRIX_WEBHOOK.split("/rest")[0] if BITRIX_WEBHOOK else None}
    return {"connected": True, "account": "встроенная воронка"}


def amo_payload(deal: dict, contact: dict, tags: list[str]) -> list[dict]:
    cf = []
    if contact.get("phone"):
        cf.append({"field_code": "PHONE", "values": [{"value": contact["phone"], "enum_code": "MOB"}]})
    if contact.get("email"):
        cf.append({"field_code": "EMAIL", "values": [{"value": contact["email"], "enum_code": "WORK"}]})
    return [{
        "name": deal["title"],
        "price": int(deal.get("amount") or 0),
        "_embedded": {
            "contacts": [{"first_name": contact.get("name") or "Клиент", "custom_fields_values": cf}],
            "tags": [{"name": t} for t in (tags + [CHANNEL_SOURCE.get(deal.get("source_channel"), "")]) if t],
        },
        "_status_hint": AMO_STATUS.get(deal["stage"]),
    }]


def bitrix_payload(deal: dict, contact: dict, comment: str) -> dict:
    fields = {
        "TITLE": deal["title"],
        "NAME": contact.get("name") or "Клиент",
        "OPPORTUNITY": int(deal.get("amount") or 0),
        "CURRENCY_ID": "RUB",
        "STATUS_ID": BX_STATUS.get(deal["stage"], "NEW"),
        "SOURCE_ID": "OTHER",
        "SOURCE_DESCRIPTION": "OmniDesk · " + CHANNEL_SOURCE.get(deal.get("source_channel"), ""),
        "COMMENTS": comment,
    }
    if contact.get("phone"):
        fields["PHONE"] = [{"VALUE": contact["phone"], "VALUE_TYPE": "MOBILE"}]
    if contact.get("email"):
        fields["EMAIL"] = [{"VALUE": contact["email"], "VALUE_TYPE": "WORK"}]
    return {"fields": fields, "params": {"REGISTER_SONET_EVENT": "Y"}}


_LOG_AT: list = [None]  # время события при засеве демо задним числом


def _log(target: str, action: str, payload, status: str, response=None) -> dict:
    lid = db.ex("INSERT INTO integration_log(target, action, payload, status, response, created_at) VALUES(?,?,?,?,?,?)",
                (target, action, db.j(payload), status, db.j(response) if response is not None else None, _LOG_AT[0] or db.iso()))
    return {"id": lid, "target": target, "action": action, "status": status}


def push(deal: dict, contact: dict, tags: list[str], comment: str = "") -> dict | None:
    """Отправить сделку во внешнюю CRM (или записать в журнал, что ушло бы)."""
    target = db.get_setting("crm_target")
    if target == "builtin":
        return None
    ref = db.unj(deal.get("crm_ref"), {}) or {}
    if target == "amocrm":
        payload = amo_payload(deal, contact, tags)
        if not (AMO_SUBDOMAIN and AMO_TOKEN):
            return _log("amocrm", "leads/complex", payload, "демо: ключ не задан, запрос не отправлен")
        try:
            body = [{k: v for k, v in p.items() if not k.startswith("_")} for p in payload]
            if ref.get("amo_id"):
                r = httpx.patch(f"https://{AMO_SUBDOMAIN}.amocrm.ru/api/v4/leads/{ref['amo_id']}",
                                headers={"Authorization": f"Bearer {AMO_TOKEN}"}, timeout=10,
                                json={"name": body[0]["name"], "price": body[0]["price"]})
            else:
                r = httpx.post(f"https://{AMO_SUBDOMAIN}.amocrm.ru/api/v4/leads/complex",
                               headers={"Authorization": f"Bearer {AMO_TOKEN}"}, timeout=10, json=body)
            r.raise_for_status()
            data = r.json()
            if not ref.get("amo_id") and isinstance(data, list) and data:
                ref["amo_id"] = data[0].get("id")
                db.ex("UPDATE deals SET crm_ref=? WHERE id=?", (db.j(ref), deal["id"]))
            return _log("amocrm", "leads/complex", payload, "ok", data)
        except Exception as e:  # сеть, 401, лимиты — сделка остаётся во встроенной воронке
            return _log("amocrm", "leads/complex", payload, f"ошибка: {e}")
    if target == "bitrix24":
        payload = bitrix_payload(deal, contact, comment)
        method = "crm.lead.update" if ref.get("bx_id") else "crm.lead.add"
        if ref.get("bx_id"):
            payload["id"] = ref["bx_id"]
        if not BITRIX_WEBHOOK:
            return _log("bitrix24", method, payload, "демо: вебхук не задан, запрос не отправлен")
        try:
            r = httpx.post(f"{BITRIX_WEBHOOK}/{method}.json", json=payload, timeout=10)
            r.raise_for_status()
            data = r.json()
            if method == "crm.lead.add" and data.get("result"):
                ref["bx_id"] = data["result"]
                db.ex("UPDATE deals SET crm_ref=? WHERE id=?", (db.j(ref), deal["id"]))
            return _log("bitrix24", method, payload, "ok", data)
        except Exception as e:
            return _log("bitrix24", method, payload, f"ошибка: {e}")
    return None


def upsert_deal(contact: dict, conv: dict, spec: dict, tags: list[str], comment: str = "",
                at: str | None = None) -> tuple[dict, str, dict | None]:
    """Создать или обновить открытую сделку клиента. Стадия только движется вперёд."""
    order = [s for s in STAGE_NAMES]
    deal = db.one("SELECT * FROM deals WHERE contact_id=? AND stage NOT IN ('won','lost') ORDER BY id DESC LIMIT 1",
                  (contact["id"],))
    ts = at or db.iso()
    if deal is None:
        did = db.ex("INSERT INTO deals(contact_id, conversation_id, title, stage, amount, source_channel, details, "
                    "created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (contact["id"], conv["id"], spec["title"], spec["stage"], int(spec.get("amount") or 0),
                     conv["channel"], db.j(spec.get("details") or {}), ts, ts))
        deal = db.one("SELECT * FROM deals WHERE id=?", (did,))
        change = "created"
    else:
        details = db.unj(deal["details"], {}) or {}
        details.update(spec.get("details") or {})
        stage = deal["stage"]
        if order.index(spec["stage"]) > order.index(stage):
            stage = spec["stage"]
        amount = int(spec.get("amount") or 0) or deal["amount"]
        title = spec["title"] if spec.get("amount") or deal["title"] in ("Расчёт кухни", "Замер кухни") else deal["title"]
        if title == "Замер кухни" and deal["title"] not in ("Расчёт кухни", "Замер кухни"):
            title = deal["title"]
        changed = (stage, amount, title, db.j(details)) != (deal["stage"], deal["amount"], deal["title"], deal["details"])
        db.ex("UPDATE deals SET stage=?, amount=?, title=?, details=?, updated_at=? WHERE id=?",
              (stage, amount, title, db.j(details), ts, deal["id"]))
        deal = db.one("SELECT * FROM deals WHERE id=?", (deal["id"],))
        change = "updated" if changed else "same"
    _LOG_AT[0] = at
    try:
        log = push(deal, contact, tags, comment) if change != "same" else None
    finally:
        _LOG_AT[0] = None
    return deal, change, log
