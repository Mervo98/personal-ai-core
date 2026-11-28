"""Worker d'embeddings (ARCHITECTURE.md §13).

    uvicorn embedder.server:app --host 127.0.0.1 --port 8766 --workers 1

Charge bge-m3 une seule fois, hors ligne. Seule l'API (jeton dérivé de
APP_SECRET_KEY) peut l'appeler. Un verrou sérialise les encodages : le CPU
est partagé avec les autres applications du VPS.
"""
import hmac
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from core.config import embedder_token, settings
from rag.embeddings import MAX_BATCH, MAX_TEXT_CHARS, Embedder, SentenceTransformersEmbedder

logger = logging.getLogger("personal_ai_core.embedder")

_state: dict = {}
_lock = threading.Lock()


def load_model() -> Embedder:
    return SentenceTransformersEmbedder(
        settings.embedding_model_path, settings.embedding_model_name, settings.embedder_threads
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _state["model"] = app.state.loader()
    _state["token"] = embedder_token()
    logger.info("modèle %s chargé", _state["model"].model_name)
    yield
    _state.clear()


app = FastAPI(title="Personal AI Core embedder", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.state.loader = load_model


class EmbedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texts: list[str] = Field(min_length=1, max_length=MAX_BATCH)


def _check_token(token: str | None) -> None:
    if not token or not hmac.compare_digest(token, _state.get("token", "")):
        raise HTTPException(status_code=401, detail="unauthorized")


@app.get("/health")
def health():
    model = _state.get("model")
    return {"status": "ready" if model else "loading", "model": getattr(model, "model_name", None)}


@app.post("/embed")
def embed(req: EmbedRequest, x_embedder_token: str | None = Header(default=None)):
    _check_token(x_embedder_token)
    if any(not t.strip() or len(t) > MAX_TEXT_CHARS for t in req.texts):
        raise HTTPException(status_code=422, detail="texte vide ou trop long")
    model = _state["model"]
    with _lock:
        vectors = model.embed(req.texts)
    return {"model": model.model_name, "dimension": model.dimension, "vectors": vectors}
