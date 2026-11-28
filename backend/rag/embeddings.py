"""Fournisseurs d'embeddings (ARCHITECTURE.md §12).

- `sentence_transformers` : modèle local (par défaut BAAI/bge-m3, 1024 dimensions,
  multilingue). Dépendances lourdes non installées par défaut (torch,
  sentence-transformers) : installation à décider explicitement.
- `hashing` : vecteurs déterministes NON sémantiques, réservés aux tests.
- `none` (défaut) : refuse toute indexation tant qu'aucun modèle n'est choisi.

Le texte ne quitte jamais le VPS : aucun fournisseur distant n'est prévu.
"""
import hashlib
import math
import os
import re
from typing import Protocol

EMBEDDING_DIM = 1024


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
    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu"):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError(
                "sentence-transformers n'est pas installé (voir ARCHITECTURE.md §12)."
            ) from exc
        self.model_name = model_name
        self._model = SentenceTransformer(model_name, device=device)
        self.dimension = self._model.get_sentence_embedding_dimension()
        if self.dimension != EMBEDDING_DIM:
            raise EmbeddingError(
                f"{model_name} produit {self.dimension} dimensions, le schéma en attend {EMBEDDING_DIM}."
            )

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True, batch_size=16)
        return [v.tolist() for v in vectors]


_cached: Embedder | None = None


def get_embedder() -> Embedder:
    global _cached
    if _cached is not None:
        return _cached
    provider = os.environ.get("EMBEDDING_PROVIDER", "none")
    if provider == "sentence_transformers":
        _cached = SentenceTransformersEmbedder(os.environ.get("EMBEDDING_MODEL", "BAAI/bge-m3"))
    elif provider == "hashing" and os.environ.get("APP_ENV", "development") != "production":
        _cached = HashingEmbedder()
    else:
        raise EmbeddingError("Aucun fournisseur d'embeddings configuré (EMBEDDING_PROVIDER).")
    return _cached


def to_pgvector(vec: list[float]) -> str:
    if not all(math.isfinite(v) for v in vec):
        raise EmbeddingError("Vecteur invalide (NaN ou infini).")
    return "[" + ",".join(f"{v:.7g}" for v in vec) + "]"
