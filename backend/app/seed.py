"""Демо-данные: вымышленная компания «Кухни Дубрава».

Диалоги не рисуются руками — каждое сообщение проходит через настоящий конвейер engine.process_incoming
с датой в прошлом. Поэтому аналитика, воронка и трассировки в демо честные.
"""
from __future__ import annotations

import random
from datetime import timedelta

from . import db, engine

KB_ARTICLES = [
    ("Цены на кухни", "цена стоимость сколько стоит погонный метр прайс",
     "Стоимость считается за погонный метр: эконом (фасады ПВХ) от 28 000 ₽, стандарт (МДФ эмаль, пластик) "
     "от 42 000 ₽, премиум (шпон, массив) от 65 000 ₽. В цену входят корпуса, фасады, столешница, фурнитура Blum, "
     "доставка и монтаж. Точную сумму фиксируем в договоре после бесплатного замера."),
    ("Бесплатный замер", "замер замерщик выезд",
     "Замер бесплатный по Вологде и до 30 км от города. Замерщик приезжает в удобное время с 9 до 20, привозит "
     "образцы фасадов и столешниц, за 40–60 минут снимает размеры и обсуждает планировку."),
    ("Сроки изготовления и монтажа", "срок сроки изготовление сколько дней монтаж",
     "Изготовление занимает 25–35 рабочих дней после согласования проекта, срок фиксируется в договоре. "
     "Доставка и монтаж — 1 день, сборщики убирают за собой мусор."),
    ("Фасады и материалы", "фасады материалы мдф эмаль шпон массив пленка пвх пластик акрил цвет матовые",
     "Фасады: ПВХ-плёнка (эконом), МДФ в эмали — более 2 000 цветов RAL, матовые и глянцевые, пластик и акрил, "
     "натуральный шпон и массив дуба. Ручки, профиль Gola или открывание нажатием."),
    ("Столешницы и фурнитура", "столешница фурнитура blum hettich кварц доводчики",
     "Столешницы: ЛДСП 38 мм, компакт-плита, кварцевый и акриловый камень. Фурнитура Blum и Hettich: "
     "доводчики на всех ящиках и дверцах, подъёмники Aventos, выдвижные системы Tandembox."),
    ("Адрес салона и режим работы", "адрес салон шоурум режим работы где находитесь часы работы",
     "Салон-шоурум: Вологда, ул. Ленинградская, 71, 2 этаж (вход со стороны парковки). Пн–Сб 10:00–20:00, "
     "Вс 11:00–18:00. В салоне 9 кухонь в натуральную величину и дизайнер, который сделает 3D-проект при вас."),
    ("Рассрочка и оплата", "рассрочка кредит оплата частями предоплата картой сбп",
     "Рассрочка 0% на 6 месяцев или до 24 месяцев через банки-партнёры, решение за 15 минут по паспорту. "
     "Без рассрочки: предоплата 50% при заключении договора, остаток — после доставки. Оплата картой, по СБП или "
     "по счёту."),
    ("Гарантия", "гарантия гарантийный срок",
     "Гарантия 5 лет на корпуса, фасады и монтаж, на фурнитуру Blum — гарантия производителя. Если что-то "
     "случилось, мастер приезжает бесплатно в течение 3 рабочих дней."),
    ("Доставка и монтаж", "доставка монтаж сборка подъём",
     "Доставка, подъём и монтаж по Вологде бесплатно. По области — 30 ₽ за км от города. Подключаем технику, "
     "мойку и вырезаем отверстия под варочную панель."),
    ("Дизайн-проект", "дизайн проект 3d визуализация",
     "3D-проект делаем бесплатно при заказе: 2–3 варианта планировки, подбор цветов и техники. "
     "Правки до полного согласования."),
    ("Встроенная техника", "техника bosch духовка посудомойка варочная панель холодильник",
     "Подбираем и продаём встраиваемую технику Bosch, Electrolux и Weissgauff со скидкой до 15% при заказе кухни, "
     "сами встраиваем и подключаем."),
    ("Акция декабря", "акция скидка декабрь новогодняя",
     "До 31 декабря — скидка 15% на фасады в эмали и посудомоечная машина в подарок при заказе кухни от 250 000 ₽."),
    ("Вакансии", "вакансии работа резюме сборщик дизайнер",
     "Ищем сборщиков мебели с опытом от 2 лет и дизайнера-консультанта в салон. Резюме присылайте на "
     "hr@dubrava-kuhni.ru, в теме письма укажите вакансию — ответим в течение двух рабочих дней."),
    ("Рекламации и возврат", "брак рекламация возврат претензия гарантийный случай",
     "Гарантийные случаи разбирает руководитель сервиса: связывается в течение 30 минут в рабочее время, мастер "
     "выезжает бесплатно, замену фасада делаем за 10–14 дней."),
]

ORDERS = [
    ("4812", "+79115550101", "Ольга", "В производстве", "Кухня угловая 3,6 м, эмаль шалфей",
     "Готовность к доставке — 23 декабря, менеджер позвонит накануне", 214000),
    ("4815", "+79115550102", "Денис", "Готов, ждёт доставки", "Кухня прямая 2,8 м, ПВХ дуб",
     "Доставка и монтаж назначены на 17 декабря с 10 до 13", 96000),
    ("4790", "+79115550103", "Марина", "Смонтирован", "Кухня П-образная 4,2 м, шпон ореха",
     "Монтаж завершён 9 декабря, гарантия 5 лет", 388000),
    ("4821", "+79115550104", "Сергей", "Согласование проекта", "Кухня с островом 3 м",
     "Дизайнер ждёт ваших правок по 3D-проекту, после согласования запустим производство", 305000),
    ("4808", "+79115550105", "Татьяна", "Доставлен, монтаж назначен", "Кухня угловая 3,1 м, пластик белый",
     "Монтаж завтра с 9:00, бригада позвонит за час", 158000),
]

NAMES = ["Анна", "Мария", "Екатерина", "Ольга", "Наталья", "Ирина", "Светлана", "Юлия", "Татьяна", "Елена",
         "Дмитрий", "Алексей", "Сергей", "Андрей", "Максим", "Илья", "Павел", "Роман", "Кирилл", "Виктория",
         "Ксения", "Алёна", "Дарья", "Полина", "Артём", "Никита", "Евгений", "Олег", "Вера", "Галина"]
STREETS = ["ул. Пушкинская", "ул. Ленина", "пр. Победы", "ул. Мира", "ул. Карла Маркса", "Окружное шоссе",
           "ул. Гагарина", "ул. Конева", "ул. Чернышевского", "ул. Ярославская"]
CH_WEIGHTS = [("telegram", 28), ("whatsapp", 24), ("vk", 16), ("avito", 12), ("instagram", 10), ("web", 7), ("email", 3)]


def _phone(rng: random.Random) -> str:
    return f"+7 9{rng.randint(10, 99)} {rng.randint(100, 999)}-{rng.randint(10, 99)}-{rng.randint(10, 99)}"


def _scenario(kind: str, rng: random.Random) -> list[str]:
    name = rng.choice(NAMES)
    st = f"{rng.choice(STREETS)}, {rng.randint(2, 120)}"
    L = rng.choice(["2,4", "2,8", "3", "3,2", "3,6", "4"])
    if kind == "price_full":
        return [rng.choice([f"Здравствуйте! Сколько будет стоить угловая кухня {L} на 1,8 м, фасады эмаль?",
                            f"Добрый день, нужна прямая кухня {L} м из МДФ, сколько примерно выйдет?",
                            f"Подскажите цену П-образной кухни, стены {L} и 2 метра, хочу шпон"]),
                rng.choice(["Да, давайте", "Да, запишите", "Хорошо, давайте замер"]),
                f"{st}, кв {rng.randint(1, 140)}",
                rng.choice(["в субботу после 12", "завтра в 18:00", "в среду утром", "в пятницу в 17"]),
                f"Меня зовут {name}, телефон {_phone(rng)}"]
    if kind == "price_short":
        return [rng.choice(["Добрый день, сколько стоят ваши кухни?", "Здравствуйте, какие цены на кухни?",
                            "Почем кухни у вас?"]),
                rng.choice([f"прямая {L} метра, что-нибудь подешевле", f"угловая, {L} на 2, пленка ПВХ",
                            f"{L} м прямая, эмаль"]),
                rng.choice(["Пока подумаю", "Нет, пока просто прицениваюсь", "Да, давайте"])]
    if kind == "measure":
        return [f"Хочу записаться на замер. Меня зовут {name}, телефон {_phone(rng)}",
                rng.choice([f"Завтра в 18:00, {st}", f"{st}, в субботу в 11", f"в четверг после 17, {st}"])]
    if kind == "order":
        o = rng.choice(ORDERS)
        return [rng.choice([f"Добрый день, когда привезут мою кухню? Договор {o[0]}",
                            f"Подскажите статус заказа №{o[0]}", f"Где мой заказ? номер {o[0]}"]),
                rng.choice(["Спасибо!", "Понятно, спасибо", "Отлично, спасибо, жду"])]
    if kind == "complaint":
        return [rng.choice(["Вчера смонтировали кухню, на фасаде скол и дверца не закрывается. Очень недовольна!",
                            "Сборщики опоздали на 3 часа и никто не предупредил, это безобразие",
                            "Столешница разбухла у мойки через месяц, это брак!!"])]
    if kind == "materials":
        return [rng.choice(["Какие у вас есть фасады? Хочу матовые", "Делаете фасады в эмали? Какие цвета?",
                            "Какая фурнитура стоит, есть доводчики?"]),
                rng.choice(["Спасибо", "Нет, пока не надо, спасибо", "Да, давайте"])]
    if kind == "installment":
        return [rng.choice(["Есть рассрочка без переплаты?", "Можно оплатить частями?", "Какие способы оплаты?"]),
                "Спасибо, понятно"]
    if kind == "showroom":
        return [rng.choice(["Где находится ваш салон и до скольки работаете?", "Какой у вас адрес?",
                            "Хочу приехать посмотреть кухни вживую, где вы находитесь?"]), "Спасибо"]
    if kind == "terms":
        return ["Сколько по времени делаете кухню?", "Да, давайте замер", f"{st}, послезавтра в 11",
                f"{name}, {_phone(rng)}"]
    if kind == "warranty":
        return ["Какая гарантия на кухню?", "Спасибо"]
    if kind == "spam":
        return [rng.choice(["Увеличим продажи вашей компании в 3 раза! Продвижение сайтов и групп, бесплатный аудит",
                            "Пассивный доход от 300к в месяц, инвестиции в крипту, пишите",
                            "Продам базы клиентов вашего города, недорого"])]
    if kind == "vacancy":
        return ["Здравствуйте, у вас есть вакансии сборщика мебели? Опыт 5 лет"]
    if kind == "human":
        return ["Можно с живым человеком поговорить? У меня сложный проект кухни-гостиной"]
    raise ValueError(kind)


KINDS = [("price_full", 16), ("price_short", 12), ("measure", 9), ("order", 8), ("complaint", 4), ("materials", 7),
         ("installment", 5), ("showroom", 6), ("terms", 4), ("warranty", 3), ("spam", 6), ("vacancy", 2),
         ("human", 3)]

OPERATOR_FIX = {
    "complaint": "Добрый день! Меня зовут Игорь, я руководитель сервиса. Приношу извинения. Мастер приедет "
                 "бесплатно в ближайшие два дня и всё исправит. Когда вам удобно?",
    "human": "Здравствуйте! Я Анна, менеджер-дизайнер. С удовольствием помогу с кухней-гостиной: пришлите, "
             "пожалуйста, планировку или фото, и я предложу варианты.",
}


def _pick(rng: random.Random, items):
    total = sum(w for _, w in items)
    r = rng.uniform(0, total)
    for k, w in items:
        r -= w
        if r <= 0:
            return k
    return items[-1][0]


LOCAL_HOUR_WEIGHTS = [1, 0.5, 0.2, 0, 0, 0, 0.3, 1, 2, 4, 6, 7, 7, 6, 6, 6, 6, 7, 7, 8, 8, 7, 5, 3]


def run(days: int = 28, per_day: tuple[int, int] = (5, 11), seed: int = 7) -> dict:
    rng = random.Random(seed)
    random.seed(seed)
    # в демо показываем выгрузку в amoCRM (без ключей — запросы пишутся в журнал со статусом «демо»)
    db.set_setting("crm_target", "amocrm")
    ts = db.iso()
    for title, tags, body in KB_ARTICLES:
        db.ex("INSERT INTO kb(title, body, tags, updated_at) VALUES(?,?,?,?)", (title, body, tags, ts))
    for o in ORDERS:
        db.ex("INSERT INTO orders(number, phone, client, status, items, eta, amount) VALUES(?,?,?,?,?,?,?)", o)

    now = db.now()
    counter = 0
    for day in range(days, 0, -1):
        for _ in range(rng.randint(*per_day)):
            kind = _pick(rng, KINDS)
            ch = _pick(rng, CH_WEIGHTS)
            # местное время (МСК): пик днём и вечером, часть сообщений ночью — их закрывает AI
            local_hour = rng.choices(range(24), weights=LOCAL_HOUR_WEIGHTS)[0]
            local_day = (now + timedelta(hours=3) - timedelta(days=day)).replace(
                hour=local_hour, minute=rng.randint(0, 59), second=0, microsecond=0)
            start = local_day - timedelta(hours=3)
            counter += 1
            ext = f"sim-{ch}-{counter}"
            t = start
            res = None
            for i, text in enumerate(_scenario(kind, rng)):
                res = engine.process_incoming(ch, ext, text, handle=f"user{counter}", at=t, deliver=False)
                if res["draft"] and res["status"] == "operator":
                    # режим «Копилот»: менеджер проверил подсказку AI и отправил её одной кнопкой
                    t += timedelta(minutes=rng.randint(1, 4))
                    _operator(res["conversation_id"], res["draft"], rng.choice(["Анна Смирнова", "Игорь Белов"]), t)
                t += timedelta(minutes=rng.randint(1, 6))
            conv_id = res["conversation_id"]
            if kind in OPERATOR_FIX:
                _operator(conv_id, OPERATOR_FIX[kind], "Игорь Белов" if kind == "complaint" else "Анна Смирнова",
                          t + timedelta(minutes=rng.randint(2, 9)))
                _close(conv_id, t + timedelta(minutes=30), "operator")
            conv = db.one("SELECT status FROM conversations WHERE id=?", (conv_id,))
            if conv["status"] == "operator":
                # в истории все передачи менеджеру уже отработаны
                if not db.one("SELECT 1 FROM messages WHERE conversation_id=? AND author='operator'", (conv_id,)):
                    _operator(conv_id, "Здравствуйте! Это {оператор}, менеджер салона. Подключилась к диалогу, сейчас всё решим."
                              .replace("{оператор}", "Анна"), "Анна Смирнова", t + timedelta(minutes=rng.randint(2, 6)))
                _close(conv_id, t + timedelta(minutes=35), "operator")
            elif conv["status"] == "ai" and rng.random() < 0.85:
                _close(conv_id, t + timedelta(minutes=40), "ai")
            elif conv["status"] == "operator" and rng.random() < 0.8:
                _operator(conv_id, "Здравствуйте! Подключилась к диалогу, сейчас всё уточню.", "Анна Смирнова",
                          t + timedelta(minutes=rng.randint(1, 7)))
                _close(conv_id, t + timedelta(minutes=50), "operator")
    _advance_deals(rng)
    _live_inbox(now)
    return {"conversations": db.one("SELECT COUNT(*) n FROM conversations")["n"],
            "messages": db.one("SELECT COUNT(*) n FROM messages")["n"],
            "deals": db.one("SELECT COUNT(*) n FROM deals")["n"]}


def _operator(conv_id: int, text: str, op: str, at) -> None:
    engine.add_message(conv_id, "out", "operator", text, at=db.iso(at), operator=op)
    conv = db.one("SELECT * FROM conversations WHERE id=?", (conv_id,))
    first = conv["first_response_sec"]
    if first is None:
        first = (at - db.parse_iso(conv["created_at"])).total_seconds()
    db.ex("UPDATE conversations SET status='operator', assignee=?, waiting_since=NULL, first_response_sec=?, unread=0, "
          "draft=NULL WHERE id=?", (op, first, conv_id))


def _close(conv_id: int, at, by: str) -> None:
    db.ex("UPDATE conversations SET status='closed', closed_at=?, resolved_by=COALESCE(resolved_by, ?), unread=0, "
          "waiting_since=NULL, draft=NULL WHERE id=?", (db.iso(at), by, conv_id))


def _advance_deals(rng: random.Random) -> None:
    for d in db.q("SELECT * FROM deals ORDER BY id"):
        age = (db.now() - db.parse_iso(d["created_at"])).days
        amount = d["amount"] or rng.choice([118000, 146000, 172000, 205000, 236000, 289000])
        r = rng.random()
        stage = d["stage"]
        if d["stage"] == "measure":
            if age >= 9:
                stage = "won" if r < 0.45 else "contract" if r < 0.7 else "lost" if r < 0.85 else "proposal"
            elif age >= 4:
                stage = "proposal" if r < 0.55 else "contract" if r < 0.8 else "measure"
        elif d["stage"] == "qualified" and age >= 6:
            stage = "lost" if r < 0.35 else "measure" if r < 0.7 else "qualified"
        elif d["stage"] == "new" and age >= 3:
            stage = "lost" if r < 0.5 else "new"
        if stage != d["stage"] or not d["amount"]:
            amt = amount if stage in ("proposal", "contract", "won", "measure") else d["amount"]
            db.ex("UPDATE deals SET stage=?, amount=?, updated_at=? WHERE id=?",
                  (stage, amt, db.iso(db.parse_iso(d["created_at"]) + timedelta(days=min(age, rng.randint(2, 8)))),
                   d["id"]))


def _live_inbox(now) -> None:
    """Диалоги «прямо сейчас» — чтобы инбокс в демо был живым."""
    m = lambda minutes: now - timedelta(minutes=minutes)  # noqa: E731

    # 1. Жалоба ждёт менеджера уже 12 минут — красный SLA
    engine.process_incoming("whatsapp", "sim-live-1", "Добрый день. Кухню поставили в пятницу, а дверца над "
                            "посудомойкой висит криво и не закрывается, зазор 5 мм. Очень недовольна, договор 4790",
                            handle="+7 911 555-01-03", name="Марина Котова", at=m(12), deliver=False)
    db.ex("UPDATE contacts SET phone='+79115550103' WHERE name='Марина Котова'")

    # 2. Кросс-канал: расчёт в Telegram, назвал телефон, дописал адрес уже в WhatsApp — карточки склеились
    for i, text in enumerate(["Здравствуйте! Сколько будет стоить угловая кухня 3,4 на 2 м, фасады эмаль?",
                              "Да, давайте", "Меня зовут Кирилл, телефон +7 921 730-44-18"]):
        engine.process_incoming("telegram", "sim-live-2", text, handle="@kirill_ved", name=None,
                                at=m(95 - i * 4), deliver=False)
    engine.process_incoming("whatsapp", "sim-79217304418", "Это Кирилл из телеграма, тут удобнее. "
                            "Адрес ул. Конева, 15, кв 40, в субботу после 12",
                            handle="+7 921 730-44-18", at=m(41), deliver=False)

    # 3. Авито — режим «Копилот»: AI подготовил ответ, менеджер должен нажать «Отправить»
    engine.process_incoming("avito", "sim-live-3", "Здравствуйте, по объявлению «Кухня Сканди 3 м». "
                            "Есть рассрочка без переплаты?", handle="Авито · Павел", name="Павел", at=m(6),
                            deliver=False)

    # 4. VIP-клиент (повторный заказ) — AI ответил, но менеджер в курсе
    vip_id = db.ex("INSERT INTO contacts(name, phone, vip, note, tags, created_at) VALUES(?,?,?,?,?,?)",
                   ("Сергей Ветров", "+79115550104", 1, "Повторный клиент: кухня в 2025 г. на 312 000 ₽",
                    db.j(["повторный"]), db.iso(now - timedelta(days=300))))
    db.ex("INSERT INTO identities(contact_id, channel, external_id, handle) VALUES(?,?,?,?)",
          (vip_id, "telegram", "sim-live-4", "@sergey_dom"))
    engine.process_incoming("telegram", "sim-live-4", "Добрый день! Это Сергей, делали у вас кухню в прошлом "
                            "году. Теперь нужна кухня в загородный дом, П-образная, стены 3,5 и 2,5 м, шпон дуба",
                            handle="@sergey_dom", name="Сергей Ветров", at=m(25), deliver=False)

    # 5. Сбор данных для замера идёт прямо сейчас (VK)
    for i, text in enumerate(["Хочу записаться на замер", "ул. Гагарина, 83, кв 12"]):
        engine.process_incoming("vk", "sim-live-5", text, handle="vk.com/id48213", name="Екатерина Лебедева",
                                at=m(4 - i * 2), deliver=False)

    # 6. Статус заказа — AI нашёл заказ сам (Instagram)
    engine.process_incoming("instagram", "sim-live-6", "Подскажите, когда привезут кухню? Номер договора 4815",
                            handle="@denis.kuh", name="Денис", at=m(17), deliver=False)

    # 7. Сайт — вопрос про технику, ответ из базы знаний
    engine.process_incoming("web", "sim-live-7", "А встроенную технику Bosch у вас можно сразу заказать?",
                            handle="Посетитель сайта", at=m(9), deliver=False)

    # 8. E-mail — режим «Копилот» + просьба живого менеджера
    engine.process_incoming("email", "sim-live-8", "Добрый день! Мы строим коттеджный посёлок на 24 дома и ищем "
                            "подрядчика на кухни. Прошу связать с менеджером по оптовым заказам.",
                            handle="zakupki@severstroy.ru", name="ООО «СеверСтрой»", at=m(33), deliver=False)

    # 9. Спам — закрыт автоматически
    engine.process_incoming("vk", "sim-live-9", "Продвижение групп ВК под ключ! Увеличим продажи, бесплатный аудит",
                            handle="vk.com/smm_pro", at=m(14), deliver=False)
