"""HTTP-level tests. Skipped automatically if FastAPI is not installed."""
import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def client(fresh_db, monkeypatch):
    from app import config
    from app.main import app

    monkeypatch.setattr(config.settings, "admin_token", "secret")
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["stats"]["passages"] == 5


def test_library(client):
    assert client.get("/api/diseases/pandu").json()["name"] == "Pandu Roga"
    assert len(client.get("/api/yogas/punarnava_mandura").json()["ingredients"]) == 15
    assert client.get("/api/diseases/nope").status_code == 404


def test_ask(client):
    r = client.post("/api/ask", json={"query": "Pandu chikitsa"}).json()
    assert r["sources"] and not r["abstained"]


def test_frontend_served(client):
    assert "AyurSetu" in client.get("/").text
