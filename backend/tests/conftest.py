import os
import sys
import tempfile
from pathlib import Path

import pytest

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="omnidesk-test-")
os.environ["ACCESS_PASSWORD"] = "test"
os.environ["DEMO_MODE"] = "1"
for k in ("LLM_API_KEY", "AMO_TOKEN", "BITRIX_WEBHOOK", "TELEGRAM_BOT_TOKEN", "VK_GROUP_TOKEN"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        token = c.post("/api/login", json={"operator": "Анна Смирнова", "password": "test"}).json()["token"]
        c.headers["Authorization"] = "Bearer " + token
        yield c
