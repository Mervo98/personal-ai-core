from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["name"] == "Personal AI Core"


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "healthy", "service": "personal-ai-core"}


def test_ready_hides_error_details(monkeypatch):
    import main

    def boom():
        raise RuntimeError("password authentication failed for secret-detail")

    monkeypatch.setattr(main, "get_engine", boom)
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable", "database": "down"}
    assert "secret-detail" not in r.text


def test_openapi_docs_disabled():
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
