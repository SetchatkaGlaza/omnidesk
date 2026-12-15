"""Мозг OmniDesk: понимание сообщения и решение, что делать.

Архитектура «гибрид»:
  1. Правила (этот файл) — интент, извлечение данных, сценарии, эскалация, действия в CRM.
     Детерминированно, бесплатно, тестируемо: бизнес-логика никогда не «галлюцинирует».
  2. LLM (llm.py, опционально) — переформулирует ответ живым языком и отвечает на вопросы
     вне сценариев строго по найденным статьям базы знаний.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import db, kb

# ---------------------------------------------------------------- интенты
INTENTS: dict[str, tuple[float, list[str]]] = {
    "price": (1.2, [r"цен[аыуе]", r"стоим", r"сколько\s+(будет\s+)?сто", r"почем", r"прайс", r"расч[её]т",
                    r"рассчит", r"посчита", r"бюджет", r"по\s+деньгам", r"сколько\s+выйдет", r"во\s+сколько\s+обойд",
                    r"сколько\s+стоит", r"(нужна|нужен|хочу|интересует|планируем|заказать)\s+(\w+\s+)?кухн"]),
    "measure": (1.3, [r"замер", r"приехать", r"приедет", r"выезд", r"записать", r"запишите", r"записаться"]),
    "order_status": (1.3, [r"статус", r"когда\s+(привез|достав|будет\s+готов|установ|приед|смонтир)",
                           r"(заказ|договор)\w*\s*(№|номер|n)?\s*\d{3,}", r"где\s+мой\s+заказ", r"доставк",
                           r"монтаж\w*\s+когда", r"№\s*\d{3,}"]),
    "complaint": (1.6, [r"жалоб", r"\bбрак", r"\bскол(?!ьк)", r"сколот", r"царап", r"слома", r"не\s+работа", r"недовол", r"ужас",
                        r"кошмар", r"обман", r"верните", r"возврат", r"безобраз", r"хамств", r"претенз", r"криво",
                        r"отвалил", r"разбух", r"опоздал", r"не\s+приехал", r"сорвал", r"отвратит", r"разочаров",
                        r"зазор", r"не\s+закрыва"]),
    "materials": (0.8, [r"фасад", r"столешниц", r"материал", r"цвет", r"каталог", r"мдф", r"эмал", r"шпон",
                        r"массив", r"пл[её]нк", r"пвх", r"фурнитур", r"blum", r"блюм", r"пластик", r"акрил",
                        r"кварц", r"доводчик", r"фото\s+(работ|кухонь)", r"примеры"]),
    "showroom": (1.0, [r"ваш\w*\s+адрес", r"какой\s+(у\s+вас\s+)?адрес", r"адрес\s+(салона|шоурума|магазина|офиса)", r"где\s+(вы\s+)?наход", r"салон", r"шоу-?рум", r"режим\s+работ", r"час\w*\s+работ",
                       r"как\s+(к\s+вам\s+)?(проехать|добраться)", r"до\s+скольки", r"открыт", r"приехать\s+посмотреть"]),
    "installment": (1.0, [r"рассрочк", r"кредит", r"частям", r"долями", r"предоплат", r"оплатить\s+картой",
                          r"способ\w*\s+оплат"]),
    "terms": (0.9, [r"срок", r"как\s+быстро", r"сколько\s+(дней|делает|изготав|по\s+времени)", r"изготовлени"]),
    "warranty": (1.0, [r"гарант"]),
    "vacancy": (1.2, [r"ваканси", r"резюме", r"ищу\s+работ", r"трудоустр", r"на\s+работу", r"сборщик\w*\s+нуж",
                      r"нужны\s+сотрудник", r"требуются"]),
    "spam": (1.5, [r"заработ\w*\s+от", r"крипт", r"инвестиц", r"продвижени\w+\s+(сайт|групп)", r"\bseo\b",
                   r"раскрутк", r"казино", r"ставк\w+\s+на", r"пассивн\w+\s+доход", r"подпишись", r"бесплатн\w+\s+аудит",
                   r"увеличим\s+продажи", r"базы\s+клиентов"]),
    "human": (1.4, [r"оператор", r"жив\w+\s+человек", r"менеджер\w*\s*(позов|соедин|свяж|нужен|пусть)", r"позовите",
                    r"соедините", r"с\s+человеком", r"связ\w*\s+(меня\s+)?с\s+менеджер", r"с\s+менеджером\s+по", r"не\s+бот", r"ты\s+бот", r"вы\s+бот", r"робот\??$"]),
    "greeting": (0.3, [r"^\W*(здравствуйте|здрасьте|здравствуй|привет|добрый\s+(день|вечер)|доброе\s+утро|хай|hello|hi)\b"]),
    "thanks": (0.35, [r"спасибо", r"благодар", r"\bспс\b"]),
}

AFFIRM = re.compile(r"^\W*(да|давайте|давай|ок|окей|ok|хорошо|конечно|запишите|можно|ага|угу|согласен|согласна|"
                    r"подходит|устраивает|отлично|супер)\b", re.I)
DENY = re.compile(r"^\W*(нет|не\s+надо|не\s+нужно|пока\s+не|не\s+сейчас|позже|подумаю)\b", re.I)

NEG_WORDS = ["ужас", "кошмар", "обман", "недовол", "брак", "скол ", "сколы", "царап", "слома", "не работает", "отвратит",
             "верните", "возврат", "безобраз", "хамств", "жалоб", "суд", "юрист", "роспотреб", "позор", "разочаров",
             "бесит", "издеват", "сколько можно", "достали", "опять", "до сих пор", "так и не", "никто не"]
POS_WORDS = ["спасибо", "отлично", "супер", "классн", "нрав", "благодар", "здорово", "красив", "довол", "рекоменд",
             "лучш", "приятн", "вежлив"]
URGENT_WORDS = ["срочно", "сегодня", "немедленно", "как можно скорее", "горит", "побыстрее", "сейчас же", "asap"]

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
          "ноября", "декабря"]
WEEKDAYS = {"понедельник": 0, "вторник": 1, "сред": 2, "четверг": 3, "пятниц": 4, "суббот": 5, "воскресен": 6}
WEEKDAY_ACC = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]

PRICE_PER_M = {"econom": 28000, "standard": 42000, "premium": 65000}
LEVEL_NAMES = {"econom": "Эконом (фасады ПВХ)", "standard": "Стандарт (МДФ эмаль)", "premium": "Премиум (шпон, массив)"}
MATERIAL_LEVEL = {"пвх": "econom", "пленк": "econom", "плёнк": "econom", "пластик": "standard", "эмал": "standard",
                  "акрил": "standard", "мдф": "standard", "шпон": "premium", "массив": "premium"}

STAGES = [
    ("new", "Новое обращение"), ("qualified", "Квалифицирован"), ("measure", "Замер назначен"),
    ("proposal", "Проект и КП"), ("contract", "Договор"), ("won", "Оплачен"), ("lost", "Отказ"),
]
STAGE_NAMES = dict(STAGES)

INTENT_LABELS = {
    "price": "Расчёт стоимости", "measure": "Запись на замер", "order_status": "Статус заказа",
    "complaint": "Жалоба", "materials": "Материалы и фасады", "showroom": "Адрес и режим",
    "installment": "Рассрочка и оплата", "terms": "Сроки", "warranty": "Гарантия", "vacancy": "Вакансия",
    "spam": "Спам", "human": "Просит оператора", "greeting": "Приветствие", "thanks": "Благодарность",
    "unknown": "Другое",
}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


# ---------------------------------------------------------------- извлечение данных
def extract_phone(text: str) -> str | None:
    m = re.search(r"(?<!\d)(?:\+?7|8)?[\s\-(]*(9\d{2})[\s\-)]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})(?!\d)", text)
    if not m:
        return None
    return "+7" + "".join(m.groups())


COMMON_NAMES = set("""
анна мария екатерина ольга наталья ирина светлана юлия татьяна елена дмитрий алексей сергей андрей максим илья
павел роман кирилл виктория ксения алена алёна дарья полина артем артём никита евгений олег вера галина
александр александра михаил иван владимир николай денис антон игорь вадим константин станислав григорий
марина людмила надежда любовь валентина оксана евгения софия анастасия кристина вероника алина диана яна
валерий виталий георгий юрий борис тимур руслан глеб лев матвей егор фёдор федор семен семён
""".split())
_NAME_STOP = {"хочу", "хотел", "хотела", "могу", "буду", "по", "из", "не", "уже", "тут", "вот", "звоню", "пишу",
              "интересуюсь", "заказывал", "заказывала", "тоже", "живу", "нашел", "нашла", "видел", "видела"}


def extract_name(text: str) -> str | None:
    t = text.strip()
    m = re.search(r"(?i:меня\s+зовут|зовут\s+меня|мо[её]\s+имя|^это|^я|^с\s+вами|^на\s+связи)\s*[,—-]?\s*"
                  r"([А-ЯЁ][а-яё]{2,15})", t)
    if m and m.group(1).lower() not in _NAME_STOP:
        return m.group(1)
    m = re.match(r"^([А-ЯЁ][а-яё]{2,15})\s*[,.!]", t) or re.search(r"[,.]\s*([А-ЯЁ][а-яё]{2,15})\s*$", t)
    if m and m.group(1).lower() in COMMON_NAMES:
        return m.group(1)
    return None


def extract_length(text: str) -> float | None:
    t = norm(text).replace(",", ".")
    nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:м\b|м\.|метр|пог)", t)]
    pair = re.search(r"(\d+(?:\.\d+)?)\s*(?:на|x|х|\*)\s*(\d+(?:\.\d+)?)\s*(?:м|метр)?", t) or \
        re.search(r"(\d+(?:\.\d+)?)\s*(?:м\.?\s*)?(?:и|\+)\s*(\d+(?:\.\d+)?)\s*(?:м\b|м\.|метр)", t)
    if pair:
        a, b = float(pair.group(1)), float(pair.group(2))
        if a > 20:   # указали в сантиметрах
            a, b = a / 100, b / 100
        if 0.5 < a < 15 and 0.5 < b < 15:
            return round(a + b, 2)
    nums = [n / 100 if n > 50 else n for n in nums]
    nums = [n for n in nums if 0.8 <= n <= 15]
    if not nums:
        return None
    return round(sum(nums[:3]), 2) if len(nums) > 1 and re.search(r"углов|п-образ|п образ", t) else nums[0]


def extract_shape(text: str) -> str | None:
    t = norm(text)
    if re.search(r"п-?\s?образ", t):
        return "П-образная"
    if "углов" in t or re.search(r"\d\s*на\s*\d", t):
        return "угловая"
    if "остров" in t:
        return "с островом"
    if "прям" in t or "линейн" in t:
        return "прямая"
    return None


def extract_level(text: str) -> str | None:
    t = norm(text)
    for key, level in MATERIAL_LEVEL.items():
        if key in t:
            return level
    if "эконом" in t or "подешевле" in t or "бюджетн" in t:
        return "econom"
    if "премиум" in t or "дорог" in t:
        return "premium"
    return None


def extract_budget(text: str) -> int | None:
    t = norm(text).replace(" ", "")
    m = re.search(r"(?:до|бюджет|впределах|около|примерно|неболее)[:]?(\d{2,7})(тыс|т\.р|к|000)?", t)
    if not m:
        return None
    val = int(m.group(1))
    if m.group(2) or val < 1000:
        val *= 1000
    return val if 10000 <= val <= 10_000_000 else None


def extract_order_number(text: str) -> str | None:
    m = re.search(r"(?:заказ\w*|договор\w*|№|номер)\s*(?:№|n|номер)?\s*[:#]?\s*(\d{3,6})", norm(text))
    return m.group(1) if m else None


def extract_address(text: str) -> str | None:
    m = re.search(r"(?<![А-ЯЁа-яё])((?:ул\.|ул\s|улица|пр\.|пр-т|проспект|пер\.|переулок|ш\.|шоссе|наб\.|набережная|"
                  r"бульвар|б-р)\s*[А-ЯЁа-яё][А-ЯЁа-яё\-\.]+(?:\s+[А-ЯЁа-яё][а-яё\-]+)?(?:\s*,?\s*(?:д\.?|дом)?\s*\d+[а-яА-Я]?"
                  r"(?:\s*,?\s*(?:кв\.?|квартира)\s*\d+)?)?)", text)
    if m:
        return m.group(1).strip(" ,.")
    m = re.search(r"\b([А-ЯЁ][а-яё]+(?:ая|ой|ий|ская|ского)?)\s*,?\s*(\d{1,3}[а-я]?)(?:\s*[-,]\s*(?:кв\.?\s*)?\d+)?\b", text)
    if m and m.group(1).lower() not in {"меня", "завтра", "суббота", "в", "на"} and not re.search(
            r"\d\s*(?:м|метр|тыс|руб)", text[m.end(): m.end() + 6]):
        if re.search(r"(?:адрес|живу|улиц|ул\b|по\s+адресу)", text.lower()):
            return f"{m.group(1)}, {m.group(2)}"
    return None


def local_now(offset: int = 3) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=offset)


def extract_date(text: str, today: datetime | None = None) -> str | None:
    t = norm(text)
    today = today or local_now()
    day = None
    if "послезавтра" in t:
        day = today + timedelta(days=2)
    elif "завтра" in t:
        day = today + timedelta(days=1)
    elif "сегодня" in t:
        day = today
    else:
        for stem_, wd in WEEKDAYS.items():
            if re.search(r"\b(в|во|на|к)?\s*" + stem_, t):
                delta = (wd - today.weekday()) % 7 or 7
                day = today + timedelta(days=delta)
                break
    if day is None:
        m = re.search(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")", t)
        if m:
            month = MONTHS.index(m.group(2)) + 1
            year = today.year + (1 if month < today.month else 0)
            try:
                day = today.replace(year=year, month=month, day=int(m.group(1)))
            except ValueError:
                day = None
        else:
            m = re.search(r"\b(\d{1,2})\.(\d{1,2})\b", t)
            if m and 1 <= int(m.group(2)) <= 12:
                try:
                    month = int(m.group(2))
                    day = today.replace(month=month, day=int(m.group(1)),
                                        year=today.year + (1 if month < today.month else 0))
                except ValueError:
                    day = None
    when = ""
    tm = re.search(r"\b(?:в|к|после|около|на|с)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(?:ч|час|утра|вечера|:00)?\b", t)
    if tm and 8 <= int(tm.group(1)) <= 21 and not re.search(r"\d\s*(?:м|метр)", t[tm.end():tm.end() + 4]):
        when = f"{int(tm.group(1))}:{tm.group(2) or '00'}"
        if "после" in t[max(0, tm.start() - 1):tm.start() + 6]:
            when = "после " + when
    elif "утр" in t:
        when = "утром"
    elif "вечер" in t or "после работы" in t:
        when = "вечером"
    elif "днем" in t or "в обед" in t:
        when = "днём"
    if day is None and not when:
        return None
    if day is None:
        return when
    label = f"{WEEKDAY_ACC[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}"
    return f"{label} {when}".strip() if when else label


def extract_entities(text: str) -> dict:
    ent = {
        "name": extract_name(text), "phone": extract_phone(text), "length_m": extract_length(text),
        "shape": extract_shape(text), "level": extract_level(text), "budget": extract_budget(text),
        "order_number": extract_order_number(text), "address": extract_address(text), "date": extract_date(text),
    }
    m = re.search(r"[\w.\-]+@[\w\-]+\.[a-z]{2,}", text, re.I)
    if m:
        ent["email"] = m.group(0)
    return {k: v for k, v in ent.items() if v}


# ---------------------------------------------------------------- анализ
def sentiment(text: str) -> float:
    t = norm(text)
    neg = sum(1 for w in NEG_WORDS if w in t) + t.count("!!") * 0.5 + (1 if re.search(r"[А-ЯЁ]{6,}", text) else 0)
    pos = sum(1 for w in POS_WORDS if w in t)
    score = (pos - neg) / max(1.5, pos + neg)
    return round(max(-1.0, min(1.0, score)), 2)


def urgency(text: str, intent: str, senti: float) -> str:
    t = norm(text)
    if intent == "complaint" or senti <= -0.5 or any(w in t for w in URGENT_WORDS):
        return "high"
    if intent in ("spam", "vacancy", "thanks"):
        return "low"
    return "normal"


def classify(text: str) -> tuple[str, float, dict]:
    t = norm(text)
    scores: dict[str, float] = {}
    for intent, (weight, patterns) in INTENTS.items():
        hits = sum(1 for p in patterns if re.search(p, t))
        if hits:
            scores[intent] = round(weight * (1 + 0.35 * (hits - 1)), 2)
    if not scores:
        return "unknown", 0.2, {}
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    meaningful = [r for r in ranked if r[0] not in ("greeting", "thanks")]
    best, score = (meaningful or ranked)[0]
    second = (meaningful[1][1] if len(meaningful) > 1 else 0.0)
    conf = min(0.97, 0.55 + 0.22 * score - 0.18 * (second / score if score else 0))
    if best in ("greeting", "thanks"):
        conf = 0.9
    return best, round(max(0.3, conf), 2), scores


def analyze(text: str) -> dict:
    intent, conf, scores = classify(text)
    ents = extract_entities(text)
    # размеры + вопрос «сколько» — это всегда расчёт, даже если упомянуты материалы
    if ents.get("length_m") and intent in ("materials", "unknown", "greeting") and \
            re.search(r"сколько|цен|стоим|почем|посчита|расч", text.lower()):
        intent, conf = "price", max(conf, 0.85)
        scores["price"] = max(scores.get("price", 0), 1.5)
    senti = sentiment(text)
    if intent == "unknown" and senti <= -0.5:
        intent, conf = "complaint", 0.6
    return {
        "intent": intent, "intent_label": INTENT_LABELS.get(intent, intent), "confidence": conf,
        "scores": scores, "sentiment": senti, "urgency": urgency(text, intent, senti),
        "entities": ents,
        "affirm": bool(AFFIRM.search(text)), "deny": bool(DENY.search(text)),
    }


# ---------------------------------------------------------------- решение
@dataclass
class Decision:
    reply: str | None = None
    action: str = "reply"                  # reply | collect | handoff | close | ignore
    reason: str = ""
    handoff: str | None = None             # причина передачи оператору
    close: str | None = None               # ai | spam
    state: dict = field(default_factory=dict)
    deal: dict | None = None               # {"stage", "amount", "title", "details"}
    tags: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    notify: str | None = None              # уведомить оператора, но ответить самим


def fmt_phone(p: str | None) -> str:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 11:
        return f"+7 {d[1:4]} {d[4:7]}-{d[7:9]}-{d[9:]}"
    return p or ""


def fmt_len(v) -> str:
    v = float(v)
    return (f"{v:.1f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))).replace(".", ",")


def fmt_rub(v: float) -> str:
    return f"{int(round(v / 1000.0) * 1000):,}".replace(",", "\u00a0") + "\u00a0₽"


def estimate(length: float, shape: str | None) -> dict:
    k = 1.0
    if shape == "угловая":
        k = 1.1
    elif shape == "П-образная":
        k = 1.2
    extra = 90000 if shape == "с островом" else 0
    return {lvl: round(length * p * k + extra, -3) for lvl, p in PRICE_PER_M.items()}


def is_open(settings_hours: dict, at: datetime | None = None) -> bool:
    at = at or local_now(settings_hours.get("tz_offset", 3))
    return at.weekday() in settings_hours.get("days", [0, 1, 2, 3, 4, 5]) and \
        settings_hours["start"] <= at.hour < settings_hours["end"]


def short_name(name: str | None) -> str | None:
    if not name or re.match(r"^(ооо|ип|ао|пао|зао)\b", name.strip().lower()) or not re.match(r"^[А-ЯЁA-Z]", name):
        return None
    return name.split()[0]


def _first(name: str | None) -> str:
    n = short_name(name)
    return f", {n}" if n else ""


def _kb_text(query: str, k: int = 2) -> tuple[str, list[dict]]:
    found = kb.search(query, k)
    return (found[0]["body"] if found else ""), found


def decide(text: str, analysis: dict, conv: dict, contact: dict, settings: dict, at: datetime | None = None) -> Decision:
    """Главная функция: что ответить и что сделать в системе."""
    state = dict(db.unj(conv.get("state"), {}) or {})
    ent = analysis["entities"]
    intent = analysis["intent"]
    name = contact.get("name") or ent.get("name")
    company = settings["company"]
    esc = settings["escalation"]
    hours = settings["work_hours"]
    open_now = is_open(hours, (at + timedelta(hours=hours.get("tz_offset", 3))) if at else None)
    t = norm(text)

    # запоминаем всё, что клиент сообщил, в «слоты» разговора
    for key in ("name", "phone", "address", "date", "length_m", "shape", "level", "budget", "order_number", "email"):
        if ent.get(key):
            state[key] = ent[key]

    d = Decision(state=state)

    def handoff(reason: str, reply: str | None = None) -> Decision:
        d.action, d.handoff, d.reason = "handoff", reason, reason
        tail = ("Менеджер уже видит ваше сообщение и ответит в течение нескольких минут."
                if open_now else
                f"Сейчас мы закрыты, менеджер ответит завтра с {hours['start']}:00. Ваше сообщение сохранено.")
        d.reply = (reply + " " + tail) if reply else tail
        state.pop("flow", None)
        return d

    # 1. Спам — молча закрываем
    if intent == "spam":
        d.action, d.close, d.reason, d.reply = "close", "spam", "Распознан спам / реклама", None
        d.tags.append("спам")
        return d

    # 2. Эскалации — до любых сценариев
    if intent == "complaint" or analysis["sentiment"] <= esc["negative_threshold"]:
        d.tags.append("рекламация" if intent == "complaint" else "негатив")
        order = state.get("order_number")
        ask = "" if order else " Подскажите, пожалуйста, номер договора и, если можно, пришлите фото."
        return handoff("Жалоба / негатив клиента",
                       f"Мне очень жаль, что так вышло{_first(name)}. Я передала обращение руководителю сервиса "
                       f"с высоким приоритетом.{ask}")
    hit_kw = next((k for k in esc["keywords"] if k in t), None)
    if hit_kw:
        d.tags.append("риск")
        return handoff(f"Стоп-слово «{hit_kw}»", f"Поняла вас{_first(name)}. Подключаю старшего менеджера.")
    if intent == "human":
        return handoff("Клиент попросил живого менеджера", "Конечно, соединяю с менеджером.")
    if contact.get("vip") and esc.get("vip_to_operator"):
        d.notify = "VIP-клиент — ответ продублирован менеджеру"

    flow = state.get("flow")
    if intent == "showroom" and ent.get("address") and not re.search(r"ваш|салон|шоурум|наход", t):
        intent = "measure" if flow in ("measure", "offer_measure") else "unknown"

    # 3. Продолжение начатого сценария (клиент отвечает на наш вопрос)
    if flow == "offer_measure":
        if analysis["affirm"] or intent == "measure" or ent.get("address") or ent.get("date"):
            state["flow"] = flow = "measure"
            intent = "measure"
        elif analysis["deny"]:
            state.pop("flow", None)
            d.reply = ("Хорошо, без проблем. Я сохранила расчёт — если решите, просто напишите «замер», "
                       "и я подберу время. Могу прислать примеры наших кухонь в похожем бюджете.")
            d.reason = "Клиент отложил замер"
            return d
    if flow == "measure" and intent in ("unknown", "greeting", "thanks", "measure", "price") or \
            (flow == "measure" and any(ent.get(k) for k in ("address", "date", "phone", "name"))):
        intent = "measure"
    if flow == "order_status" and (ent.get("order_number") or ent.get("phone")):
        intent = "order_status"
    if flow == "price" and ent.get("length_m") and intent in ("unknown", "greeting", "thanks", "materials", "price"):
        intent = "price"

    # 4. Сценарии
    if intent == "measure":
        return _flow_measure(d, state, name, company)

    if intent == "price":
        length, shape, level = state.get("length_m"), state.get("shape"), state.get("level")
        info, src = _kb_text("цены стоимость погонный метр кухни")
        d.sources = src
        if not length:
            state["flow"] = "price"
            d.action, d.reason = "collect", "Не хватает размеров для расчёта"
            d.reply = (f"С удовольствием посчитаю{_first(name)}! Ориентиры за погонный метр: эконом от "
                       f"{fmt_rub(PRICE_PER_M['econom'])}, стандарт от {fmt_rub(PRICE_PER_M['standard'])}, "
                       f"премиум от {fmt_rub(PRICE_PER_M['premium'])}. Подскажите длину кухни и форму "
                       f"(прямая, угловая, П-образная) — сразу назову вилку.")
            d.deal = {"stage": "new", "title": "Расчёт кухни", "amount": 0, "details": {}}
            return d
        est = estimate(float(length), shape)
        shape_txt = (shape or "прямая")
        lines = []
        for lvl in ("econom", "standard", "premium"):
            mark = " ← ваш вариант" if lvl == level else ""
            lines.append(f"• {LEVEL_NAMES[lvl]}: от {fmt_rub(est[lvl])}{mark}")
        amount = int(est[level or "standard"])
        d.reply = (f"Посчитала{_first(name)}: {shape_txt} кухня {fmt_len(length)} м —\n"
                   + "\n".join(lines) +
                   "\nВ цену входят корпуса, фасады, столешница, фурнитура Blum, доставка и монтаж. "
                   "Точную сумму зафиксируем после бесплатного замера — записать вас? Замерщик привезёт "
                   "образцы фасадов.")
        state["flow"] = "offer_measure"
        state["estimate"] = est
        d.reason = "Рассчитана вилка стоимости, предложен замер"
        d.deal = {"stage": "qualified", "title": f"Кухня {shape_txt} {fmt_len(length)} м",
                  "amount": amount, "details": {"length_m": length, "shape": shape_txt, "level": level or "standard"}}
        d.tags.append("расчёт")
        if amount >= esc.get("big_deal_amount", 10 ** 9):
            d.notify = f"Крупная сделка: {fmt_rub(amount)}"
        return d

    if intent == "order_status":
        number = state.get("order_number")
        order = None
        if number:
            order = db.one("SELECT * FROM orders WHERE number=?", (number,))
        elif state.get("phone") or contact.get("phone"):
            order = db.one("SELECT * FROM orders WHERE phone=? ORDER BY id DESC",
                           (state.get("phone") or contact.get("phone"),))
        if order:
            state.pop("flow", None)
            d.reason = f"Найден заказ №{order['number']}"
            d.reply = (f"Нашла ваш заказ №{order['number']} ({order['items']}). Статус: {order['status']}. "
                       f"{order['eta']}. Если нужно перенести дату монтажа — напишите удобный день.")
            d.tags.append("заказ")
            return d
        tries = int(state.get("order_tries", 0)) + 1
        state["order_tries"] = tries
        state["flow"] = "order_status"
        if tries >= 2:
            return handoff("Не удалось найти заказ автоматически", "Не нахожу заказ по этим данным.")
        d.action, d.reason = "collect", "Нужен номер договора или телефон"
        d.reply = "Сейчас проверю! Подскажите номер договора (4–5 цифр) или телефон, на который оформляли заказ."
        return d

    simple = {
        "materials": "фасады материалы столешницы фурнитура",
        "showroom": "адрес салона режим работы шоурум",
        "installment": "рассрочка оплата кредит",
        "terms": "сроки изготовления монтаж",
        "warranty": "гарантия",
        "vacancy": "вакансии работа",
    }
    if intent in simple:
        body, src = _kb_text(simple[intent] + " " + text)
        d.sources = src
        d.reason = f"Ответ из базы знаний: «{src[0]['title']}»" if src else "Ответ по шаблону"
        follow = {
            "materials": " Хотите, замерщик привезёт образцы фасадов и столешниц на бесплатный замер?",
            "showroom": " Подсказать, как удобнее добраться, или записать вас на консультацию дизайнера в салоне?",
            "installment": " Посчитать платёж для вашей кухни? Подскажите примерную длину.",
            "terms": " Записать вас на замер, чтобы зафиксировать срок в договоре?",
            "warranty": "",
            "vacancy": "",
        }[intent]
        d.reply = (body or "Уточню у менеджера и вернусь с ответом.") + follow
        if intent in ("materials", "terms"):
            state["flow"] = "offer_measure"
        if intent == "vacancy":
            d.close, d.action = "ai", "close"
            d.tags.append("вакансия")
        return d

    if intent == "greeting":
        d.reason = "Приветствие"
        d.reply = (f"Здравствуйте{_first(name)}! Я {company['assistant_name']}, помощник {company['name']}. "
                   "Могу посчитать стоимость кухни, записать на бесплатный замер или проверить статус заказа. "
                   "Что вас интересует?")
        return d

    if intent == "thanks":
        d.reason = "Клиент поблагодарил — диалог решён"
        d.reply = "Пожалуйста! Если появятся вопросы — пишите в любое время, я на связи."
        if not state.get("flow"):
            d.close, d.action = "ai", "close"
        return d

    # 5. Неизвестный вопрос — ищем в базе знаний
    found = kb.search(text, 2)
    if found and found[0]["score"] >= 0.22 and analysis["confidence"] >= 0.2:
        d.sources = found
        d.reason = f"Ответ из базы знаний (совпадение {int(found[0]['score'] * 100)}%)"
        d.reply = found[0]["body"]
        return d
    return handoff("AI не уверен в ответе", "Хороший вопрос — уточню у менеджера, чтобы ответить точно.")


def _flow_measure(d: Decision, state: dict, name: str | None, company: dict) -> Decision:
    state["flow"] = "measure"
    need = [k for k in ("address", "date", "phone") if not state.get(k)]
    if not name and not state.get("name"):
        need.append("name")
    d.deal = {"stage": "qualified", "title": "Замер кухни", "amount": 0, "details": {}}
    if need:
        asks = {
            "address": "адрес (улица и дом)",
            "date": "удобный день и время",
            "phone": "номер телефона для замерщика",
            "name": "как к вам обращаться",
        }
        part = ", ".join(asks[k] for k in need[:3])
        got = []
        if state.get("address"):
            got.append(f"адрес: {state['address']}")
        if state.get("date"):
            got.append(f"время: {state['date']}")
        got_txt = (" Записала " + "; ".join(got) + ".") if got else ""
        d.action, d.reason = "collect", "Сбор данных для замера: " + ", ".join({"address": "адрес", "date": "день и время", "phone": "телефон", "name": "имя"}.get(n, n) for n in need)
        if state.get("measure_intro"):
            d.reply = f"Спасибо{_first(name or state.get('name'))}!{got_txt} Осталось уточнить: {part}."
        else:
            d.reply = (f"Отлично{_first(name)}, замер бесплатный, по городу и до 30 км.{got_txt} "
                       f"Подскажите, пожалуйста, {part}.")
        state["measure_intro"] = True
        return d
    number = f"З-{1000 + random.randint(40, 980)}"
    state["measure_no"] = number
    state.pop("flow", None)
    d.reason = f"Замер назначен, заявка {number}"
    d.reply = (f"Готово{_first(name or state.get('name'))}! Записала вас на замер {state['date']}, адрес: "
               f"{state['address']}. Замерщик позвонит на {fmt_phone(state['phone'])} за час до приезда и привезёт образцы. "
               f"Номер заявки {number}.")
    d.deal = {"stage": "measure", "title": "Замер кухни", "amount": 0,
              "details": {"address": state["address"], "date": state["date"], "measure_no": number}}
    d.tags.append("замер")
    return d
