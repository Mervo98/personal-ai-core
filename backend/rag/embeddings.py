"""Fournisseurs d'embeddings (ARCHITECTURE.md §12-13).

- `http` (défaut) : appelle le worker local `embedder.server` (127.0.0.1:8766),
  qui charge bge-m3 une seule fois. Authentifié par un jeton dérivé de APP_SECRET_KEY.
- `sentence_transformers` : charge le modèle dans le processus courant (worker).
- `hashing` : vecteurs déterministes NON sémantiques, réservés aux tests.
- `none` : refuse toute indexation.

Le texte ne quitte jamais le VPS : aucun fournisseur distant n'est prévu.
"""
import hashlib
import math
import os
import re
from typing import Protocol

EMBEDDING_DIM = 1024
MAX_BATCH = 64
MAX_TEXT_CHARS = 20000


class EmbeddingError(RuntimeError):
    pass


class Embedder(Protocol):
    model_name: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Sac de mots haché, normalisé L2. Pour les tests uniquement."""

    model_name = "test-hashing-v1"

    def __init__(self, dimension: int = EMBEDDING_DIM):
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dimension
            for token in re.findall(r"\w+", text.lower()):
                h = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big")
                vec[h % self.dimension] += 1.0 if (h >> 63) == 0 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class SentenceTransformersEmbedder:
    """Modèle chargé localement, hors ligne. Utilisé par le worker d'embeddings."""

    def __init__(self, model_path: str, model_name: str, threads: int = 4):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError(
                "sentence-transformers n'est pas installé (backend/requirements-embeddings.txt)."
            ) from exc
        torch.set_num_threads(threads)
        self.model_name = model_name
        self._model = SentenceTransformer(model_path, device="cpu", local_files_only=True)
        self._model.max_seq_length = 2048  # les fragments font ~1 500 caractères
        self.dimension = self._model.get_sentence_embedding_dimension()
        if self.dimension != EMBEDDING_DIM:
            raise EmbeddingError(f"Le modèle produit {self.dimension} dimensions, le schéma en attend {EMBEDDING_DIM}.")

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True, batch_size=16, show_progress_bar=False)
        return [v.tolist() for v in vectors]


class HttpEmbedder:
    """Client du worker d'embeddings local."""

    dimension = EMBEDDING_DIM

    def __init__(self, base_url: str, model_name: str, token: str, client=None, timeout: float = 120.0):
        import httpx

        self.model_name = model_name
        self._client = client or httpx.Client(base_url=base_url, timeout=timeout)
        self._headers = {"X-Embedder-Token": token}

    def embed(self, texts: list[str]) -> list[list[float]]:
        import httpx

        out: list[list[float]] = []
        for i in range(0, len(texts), MAX_BATCH):
            batch = texts[i:i + MAX_BATCH]
            try:
                r = self._client.post("/embed", json={"texts": batch}, headers=self._headers)
            except httpx.HTTPError as exc:
                raise EmbeddingError("Worker d'embeddings injoignable.") from exc
            if r.status_code != 200:
                raise EmbeddingError(f"Worker d'embeddings : HTTP {r.status_code}.")
            body = r.json()
            if body.get("model") != self.model_name:
                raise EmbeddingError("Le worker n'utilise pas le modèle attendu.")
            vectors = body.get("vectors") or []
            if len(vectors) != len(batch) or any(len(v) != self.dimension for v in vectors):
                raise EmbeddingError("Réponse du worker incohérente.")
            out.extend(vectors)
        return out


_cached: Embedder | None = None


def get_embedder() -> Embedder:
    global _cached
    if _cached is not None:
        return _cached
    from core.config import embedder_token, settings

    provider = os.environ.get("EMBEDDING_PROVIDER", settings.embedding_provider)
    if provider == "http":
        _cached = HttpEmbedder(settings.embedder_url, settings.embedding_model_name, embedder_token())
    elif provider == "sentence_transformers":
        _cached = SentenceTransformersEmbedder(
            settings.embedding_model_path, settings.embedding_model_name, settings.embedder_threads
        )
    elif provider == "hashing" and os.environ.get("APP_ENV", settings.app_env) != "production":
        _cached = HashingEmbedder()
    else:
        raise EmbeddingError("Aucun fournisseur d'embeddings utilisable (EMBEDDING_PROVIDER).")
    return _cached


def to_pgvector(vec: list[float]) -> str:
    if not all(math.isfinite(v) for v in vec):
        raise EmbeddingError("Vecteur invalide (NaN ou infini).")
    return "[" + ",".join(f"{v:.7g}" for v in vec) + "]"
