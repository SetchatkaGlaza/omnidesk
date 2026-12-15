"""Необязательный слой LLM (любой OpenAI-совместимый API: OpenAI, OpenRouter, polza.ai, aitunnel, YandexGPT-прокси).

Что делает LLM:
  • переписывает шаблонный ответ живым языком, сохраняя все цифры и факты;
  • отвечает на вопросы вне сценариев строго по найденным статьям базы знаний.
Что LLM НЕ делает: не решает, кому передать диалог, не меняет сделки и цены — это правила в brain.py.
Если ключа нет или API недоступен — система работает на правилах, демо не ломается.
"""
from __future__ import annotations

import os
import re

import httpx

API_KEY = os.getenv("LLM_API_KEY", "").strip()
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
TIMEOUT = float(os.getenv("LLM_TIMEOUT", "12"))


def enabled() -> bool:
    return bool(API_KEY)


def status() -> dict:
    return {"enabled": enabled(), "model": MODEL if enabled() else None,
            "base_url": BASE_URL if enabled() else None}


SYSTEM = (
    "Ты — {assistant}, вежливый помощник компании {company} (кухни на заказ, город {city}). "
    "Пиши по-русски, коротко (до 450 символов), {tone}. Не придумывай цены, сроки, адреса и обещания: "
    "используй только факты из черновика и базы знаний. Если в черновике есть цифры — сохрани их без изменений. "
    "Без markdown, без эмодзи, не здоровайся повторно, если диалог уже идёт."
)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d\s]*\d|\d", text.replace("\u00a0", " ")))


def polish(draft: str, *, user_text: str, history: list[dict], sources: list[dict], settings: dict) -> str | None:
    """Вернуть улучшенный ответ или None (тогда используется черновик правил)."""
    if not enabled() or not draft:
        return None
    company = settings["company"]
    tone = "дружелюбно, на «вы»" if company.get("tone") != "formal" else "официально-вежливо, на «вы»"
    kb_text = "\n\n".join(f"[{s['title']}]\n{s['body']}" for s in sources[:3]) or "—"
    msgs = [{"role": "system", "content": SYSTEM.format(assistant=company["assistant_name"], company=company["name"],
                                                        city=company["city"], tone=tone)}]
    for m in history[-6:]:
        msgs.append({"role": "user" if m["author"] == "client" else "assistant", "content": m["text"]})
    msgs.append({"role": "user", "content": (
        f"Сообщение клиента: {user_text}\n\nБаза знаний:\n{kb_text}\n\n"
        f"Черновик ответа (факты верны, перепиши живо и естественно):\n{draft}")})
    try:
        r = httpx.post(f"{BASE_URL}/chat/completions", timeout=TIMEOUT,
                       headers={"Authorization": f"Bearer {API_KEY}"},
                       json={"model": MODEL, "messages": msgs, "temperature": 0.4, "max_tokens": 400})
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    # страховка: LLM не имеет права терять или придумывать цифры
    if _numbers(draft) - _numbers(text) or len(text) < 10:
        return None
    return text
