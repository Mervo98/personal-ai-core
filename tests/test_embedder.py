"""Worker d'embeddings (modèle factice) et client HTTP."""
import httpx
import pytest
from fastapi.testclient import TestClient

from core.config import embedder_token
from rag.embeddings import EmbeddingError, HashingEmbedder, HttpEmbedder


class FakeModel(HashingEmbedder):
    model_name = "fake-model"


@pytest.fixture
def server():
    from embedder import server as srv

    srv.app.state.loader = FakeModel
    with TestClient(srv.app) as client:
        yield client
    srv.app.state.loader = srv.load_model


def auth():
    return {"X-Embedder-Token": embedder_token()}


def test_health_reports_model(server):
    assert server.get("/health").json() == {"status": "ready", "model": "fake-model"}


def test_embed_requires_token(server):
    assert server.post("/embed", json={"texts": ["a"]}).status_code == 401
    assert server.post("/embed", json={"texts": ["a"]}, headers={"X-Embedder-Token": "faux"}).status_code == 401


def test_embed_returns_vectors(server):
    r = server.post("/embed", json={"texts": ["bonjour", "salut"]}, headers=auth())
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "fake-model" and len(body["vectors"]) == 2 and len(body["vectors"][0]) == 1024


@pytest.mark.parametrize("payload", [
    {"texts": []}, {"texts": ["a"] * 65}, {"texts": ["   "]}, {"texts": ["x" * 20001]}, {"texts": ["a"], "extra": 1},
])
def test_embed_limits(server, payload):
    assert server.post("/embed", json=payload, headers=auth()).status_code == 422


def test_docs_disabled(server):
    assert server.get("/docs").status_code == 404


def _client(handler):
    return httpx.Client(base_url="http://embedder", transport=httpx.MockTransport(handler))


def test_http_client_batches_and_checks_model():
    calls = []

    def handler(req):
        texts = __import__("json").loads(req.content)["texts"]
        calls.append(len(texts))
        assert req.headers["X-Embedder-Token"] == "tok"
        return httpx.Response(200, json={"model": "m", "dimension": 1024, "vectors": [[0.0] * 1024] * len(texts)})

    e = HttpEmbedder("http://embedder", "m", "tok", client=_client(handler))
    assert len(e.embed(["t"] * 100)) == 100
    assert calls == [64, 36]


@pytest.mark.parametrize("response", [
    httpx.Response(401),
    httpx.Response(200, json={"model": "autre", "vectors": [[0.0] * 1024]}),
    httpx.Response(200, json={"model": "m", "vectors": [[0.0] * 10]}),
])
def test_http_client_rejects_bad_responses(response):
    e = HttpEmbedder("http://embedder", "m", "tok", client=_client(lambda req: response))
    with pytest.raises(EmbeddingError):
        e.embed(["t"])


def test_http_client_unreachable():
    def handler(req):
        raise httpx.ConnectError("refused")

    with pytest.raises(EmbeddingError, match="injoignable"):
        HttpEmbedder("http://embedder", "m", "tok", client=_client(handler)).embed(["t"])
