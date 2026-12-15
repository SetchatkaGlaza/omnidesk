"""Движок правил: намерения, сущности, сценарии."""
from app import brain


def test_entities_phone_name_address_length():
    e = brain.extract_entities("Меня зовут Кирилл, телефон 8 (921) 730-44-18, ул. Конева, 15, кв 40")
    assert e["name"] == "Кирилл"
    assert e["phone"] == "+79217304418"
    assert e["address"].startswith("ул. Конева, 15")
    assert brain.extract_entities("угловая кухня 3,4 на 2 м")["length_m"] == 5.4
    assert brain.extract_entities("стены 3,5 и 2,5 м")["length_m"] == 6.0


def test_no_false_address_or_name():
    e = brain.extract_entities("сколько стоит прямая кухня 3 метра?")
    assert "address" not in e and "name" not in e
    assert "name" not in brain.extract_entities("Я хочу кухню")


def test_intents():
    cases = {
        "Сколько стоит кухня 3 метра?": "price",
        "Хочу записаться на замер": "measure",
        "Где находится ваш салон?": "showroom",
        "Кухню поставили криво, очень недовольна": "complaint",
        "Соедините с живым человеком": "human",
        "Пассивный доход от 300к в месяц, пишите": "spam",
        "Когда привезут заказ 4815?": "order_status",
    }
    for text, intent in cases.items():
        assert brain.analyze(text)["intent"] == intent, text


def test_price_reply_keeps_numbers():
    a = brain.analyze("прямая кухня 3 метра, фасады эмаль, сколько?")
    d = brain.decide("", a, {"state": "{}", "status": "ai"}, {}, brain.db.all_settings())
    assert d.action == "reply"
    assert "126 000" in d.reply.replace("\u00a0", " ") and d.deal["amount"] == 126000


def test_short_name_skips_company():
    assert brain.short_name("ООО Ромашка") is None
    assert brain.short_name("Сергей Ветров") == "Сергей"
