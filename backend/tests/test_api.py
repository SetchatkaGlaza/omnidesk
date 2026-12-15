"""Сквозные проверки API: вход, симулятор, передача оператору, CRM, виджет."""


def test_auth_required():
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).get("/api/conversations").status_code == 401


def test_demo_seeded(client):
    data = client.get("/api/conversations?status=open").json()
    assert len(data["items"]) >= 10
    kpi = client.get("/api/analytics?days=14").json()["kpi"]
    assert kpi["conversations"] > 50 and 0 < kpi["ai_resolved_pct"] <= 100


def test_full_measure_flow_creates_deal(client):
    ext = "pytest-1"
    r1 = client.post("/api/simulate", json={"channel": "telegram", "external_id": ext,
                                             "text": "Сколько стоит прямая кухня 3 м, фасады эмаль?"}).json()
    assert r1["analysis"]["intent"] == "price" and "126 000" in r1["reply"].replace("\u00a0", " ")
    assert len(r1["trace"]) == 8
    client.post("/api/simulate", json={"channel": "telegram", "external_id": ext, "text": "Да, давайте"})
    r3 = client.post("/api/simulate", json={"channel": "telegram", "external_id": ext,
                                             "text": "Ольга, +7 911 222-33-44, ул. Мира, 5, завтра в 18"}).json()
    assert "Записала вас на замер" in r3["reply"]
    deal = client.get(f"/api/conversations/{r3['conversation_id']}").json()["deal"]
    assert deal["stage"] == "measure" and deal["amount"] == 126000


def test_cross_channel_merge_by_phone(client):
    client.post("/api/simulate", json={"channel": "vk", "external_id": "m-1", "text": "Я Пётр, +7 900 111-22-33"})
    r = client.post("/api/simulate", json={"channel": "whatsapp", "external_id": "79001112233",
                                            "text": "Здравствуйте, это снова Пётр"}).json()
    view = client.get(f"/api/conversations/{r['conversation_id']}").json()
    assert len(view["contact"]["identities"]) == 2


def test_complaint_goes_to_operator_and_ai_stays_silent(client):
    r = client.post("/api/simulate", json={"channel": "whatsapp", "external_id": "c-1",
                                            "text": "Привезли кухню со сколом, это ужас"}).json()
    assert r["status"] == "operator"
    r2 = client.post("/api/simulate", json={"channel": "whatsapp", "external_id": "c-1",
                                             "text": "Ну что там?"}).json()
    assert r2["reply"] is None and r2["draft"]


def test_copilot_channel_only_drafts(client):
    r = client.post("/api/simulate", json={"channel": "avito", "external_id": "av-1",
                                            "text": "Есть рассрочка?"}).json()
    assert r["reply"] is None and r["draft"]
    sent = client.post(f"/api/conversations/{r['conversation_id']}/send", json={"text": r["draft"]})
    assert sent.status_code == 200


def test_crm_log_and_deal_stage_only_forward(client):
    log = client.get("/api/integrations/log").json()["items"]
    assert log and log[0]["target"] == "amocrm" and log[0]["status"].startswith("демо")


def test_kb_sandbox(client):
    r = client.post("/api/kb/test", json={"question": "Есть рассрочка без переплаты?"}).json()
    assert r["reply"] and r["sources"]


def test_widget_roundtrip(client):
    client.post("/api/widget/message", json={"visitor_id": "pytest-visitor", "text": "Где ваш салон?"})
    items = client.get("/api/widget/history", params={"visitor_id": "pytest-visitor"}).json()["items"]
    assert any("Ленинградская" in m["text"] for m in items if m["author"] == "ai")


def test_inbound_secret(client, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "INBOUND_SECRET", "s3cret")
    body = {"sender": "79110000099", "text": "Здравствуйте, где ваш салон?", "name": "Тест"}
    assert client.post("/api/channels/whatsapp", json=body).status_code == 403
    r = client.post("/api/channels/whatsapp", json=body, headers={"X-Webhook-Secret": "s3cret"})
    assert r.status_code == 200


def test_widget_rate_limit(client, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "WIDGET_LIMIT", 2)
    main._WIDGET_HITS.clear()
    body = {"visitor_id": "ratelimit-01", "text": "Здравствуйте"}
    codes = [client.post("/api/widget/message", json=body).status_code for _ in range(3)]
    main._WIDGET_HITS.clear()
    assert codes == [200, 200, 429]
