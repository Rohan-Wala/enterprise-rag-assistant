from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

DB_OK = {"ok": True, "pgvector": "0.8.0", "latency_ms": 1}
LLM_OK = {"ok": True, "model": "llama3.2:1b", "model_available": True, "latency_ms": 1}


def test_liveness_needs_no_dependencies():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_is_200_when_dependencies_are_up(monkeypatch):
    monkeypatch.setattr("app.health.check_database", lambda settings: DB_OK)
    monkeypatch.setattr("app.health.check_ollama", lambda settings: LLM_OK)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_readiness_is_503_when_database_is_down(monkeypatch):
    monkeypatch.setattr(
        "app.health.check_database", lambda settings: {"ok": False, "error": "Cannot connect"}
    )
    monkeypatch.setattr("app.health.check_ollama", lambda settings: LLM_OK)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["database"]["ok"] is False


def test_missing_model_is_reported_but_does_not_fail_readiness(monkeypatch):
    monkeypatch.setattr("app.health.check_database", lambda settings: DB_OK)
    monkeypatch.setattr(
        "app.health.check_ollama", lambda settings: {**LLM_OK, "model_available": False}
    )

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["ollama"]["model_available"] is False


def test_protected_endpoint_rejects_missing_and_wrong_tokens():
    assert client.get("/internal/ping").status_code == 401
    wrong = client.get("/internal/ping", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    assert client.get("/internal/ping", headers={"Authorization": "test-token"}).status_code == 401


def test_protected_endpoint_accepts_the_service_token():
    response = client.get("/internal/ping", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 200
    assert response.json() == {"pong": True}
