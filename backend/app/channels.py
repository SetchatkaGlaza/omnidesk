"""Каналы связи. Входящие приходят вебхуками в main.py, исходящие отправляются здесь.

Подключены по-настоящему (нужен только токен в .env):
  • Telegram-бот — TELEGRAM_BOT_TOKEN (вебхук или long polling);
  • ВКонтакте (сообщения сообщества) — VK_GROUP_TOKEN + VK_CONFIRMATION;
  • виджет для сайта — /widget.js, работает сразу.
WhatsApp, Авито, Instagram, e-mail в демо идут через симулятор, а в боевой версии подключаются
через их API (Green-API / Wazzup, Avito Messenger API, Meta Graph API, IMAP/SMTP) по той же схеме.
"""
from __future__ import annotations

import os
import random

import httpx

TG_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
VK_TOKEN = os.getenv("VK_GROUP_TOKEN", "").strip()
VK_CONFIRMATION = os.getenv("VK_CONFIRMATION", "").strip()
VK_SECRET = os.getenv("VK_SECRET", "").strip()

ADAPTER = "Входящие: POST на /api/channels/{ch} с полями sender, text, name. Ответы уходят на OUTBOUND_WEBHOOK_URL. Связка через n8n, Make или свой адаптер."

CHANNELS = {
    "telegram": {"title": "Telegram", "color": "#229ED9", "api": "Bot API",
                 "how": "Создайте бота в @BotFather, вставьте токен в TELEGRAM_BOT_TOKEN и нажмите «Установить вебхук»."},
    "vk": {"title": "ВКонтакте", "color": "#0077FF", "api": "Callback API",
           "how": "Сообщество → Управление → Работа с API: ключ с правом «сообщения» и Callback-сервер на /api/channels/vk."},
    "whatsapp": {"title": "WhatsApp", "color": "#25D366", "api": "Green-API / Wazzup",
                 "how": ADAPTER.format(ch="whatsapp")},
    "avito": {"title": "Авито", "color": "#97CF26", "api": "Avito Messenger API",
              "how": ADAPTER.format(ch="avito")},
    "instagram": {"title": "Instagram", "color": "#E1306C", "api": "Meta Graph API",
                  "how": ADAPTER.format(ch="instagram")},
    "web": {"title": "Сайт", "color": "#F59E0B", "api": "Виджет OmniDesk",
            "how": "Одна строка перед </body>: код виджета ниже на этой странице."},
    "email": {"title": "E-mail", "color": "#EA4335", "api": "Почта через вебхук",
              "how": ADAPTER.format(ch="email")},
}
OUTBOUND = os.getenv("OUTBOUND_WEBHOOK_URL", "").strip()


def status() -> dict:
    live = {"telegram": bool(TG_TOKEN), "vk": bool(VK_TOKEN), "web": True}
    for ch in ("whatsapp", "avito", "instagram", "email"):
        live[ch] = bool(OUTBOUND)
    return {k: {**v, "live": live.get(k, False)} for k, v in CHANNELS.items()}


def send(channel: str, external_id: str, text: str) -> str:
    """Отправить ответ клиенту. Возвращает статус доставки для журнала."""
    try:
        if channel == "telegram" and TG_TOKEN and not external_id.startswith("sim-"):
            r = httpx.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage", timeout=10,
                           json={"chat_id": int(external_id), "text": text})
            return "доставлено" if r.status_code == 200 else f"ошибка Telegram {r.status_code}"
        if channel == "vk" and VK_TOKEN and not external_id.startswith("sim-"):
            r = httpx.post("https://api.vk.com/method/messages.send", timeout=10, data={
                "peer_id": external_id, "message": text, "random_id": random.randint(1, 2 ** 31),
                "access_token": VK_TOKEN, "v": "5.199"})
            return "доставлено" if "error" not in r.json() else "ошибка VK"
        if channel in ("whatsapp", "avito", "instagram", "email") and OUTBOUND and not external_id.startswith("sim-"):
            r = httpx.post(OUTBOUND, timeout=10, json={"channel": channel, "recipient": external_id, "text": text})
            return "передано адаптеру" if r.status_code < 300 else f"ошибка адаптера {r.status_code}"
    except Exception as e:
        return f"ошибка сети: {e.__class__.__name__}"
    if channel == "web":
        return "доставлено в виджет"
    return "доставлено (симулятор)"


def set_telegram_webhook(public_url: str, secret: str) -> dict:
    if not TG_TOKEN:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN не задан"}
    r = httpx.post(f"https://api.telegram.org/bot{TG_TOKEN}/setWebhook", timeout=10,
                   json={"url": f"{public_url.rstrip('/')}/api/channels/telegram/{secret}",
                         "allowed_updates": ["message"]})
    return r.json()
