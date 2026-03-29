from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.db.session import get_db
from app.main import app


@pytest.fixture
def client():
    def _db():
        yield MagicMock()

    app.dependency_overrides[get_db] = _db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_health():
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        assert r.json().get("status") == "ok"


@patch("app.main.get_daily_spend_total", return_value=Decimal("0"))
def test_ai_spend(mock_spend, client):
    r = client.get("/api/health/ai-spend")
    assert r.status_code == 200
    data = r.json()
    assert data.get("today_usd") == 0.0
    assert data.get("alert") is False


def test_health_db(client):
    r = client.get("/api/health/db")
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") == "ok"
    assert data.get("database") == "connected"
