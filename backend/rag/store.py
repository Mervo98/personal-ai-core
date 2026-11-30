"""Indexation et recherche dans app.document_chunks.

Toutes les fonctions reçoivent une Session ouverte par `user_session(user_id)` :
la RLS garantit qu'on n'indexe et ne retrouve que les données de cet utilisateur.
"""
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from rag.chunking import chunk_text
from rag.embeddings import Embedder, EmbeddingError, to_pgvector


@dataclass(frozen=True)
class SearchHit:
    chunk_id: UUID
    document_id: UUID
    document_title: str
    chunk_index: int
    content: str
    score: float  # similarité cosinus, 1 = identique


def _check_dim(embedder: Embedder, vectors: list[list[float]]) -> None:
    if any(len(v) != embedder.dimension for v in vectors):
        raise EmbeddingError("Dimension d'embedding inattendue.")


def index_document(session: Session, user_id: UUID, document_id: UUID, content: str, embedder: Embedder) -> int:
    """(Ré)indexe un document : remplace ses fragments, passe le statut à `ingested`."""
    from core.field_encryption import encrypt_field

    title = session.execute(text("select title from app.documents where id = :d"), {"d": document_id}).scalar_one_or_none()
    if title is None:
        raise LookupError("Document introuvable pour cet utilisateur.")
    chunks = chunk_text(content, title=title)
    if not chunks:
        raise ValueError("Document vide.")
    vectors = embedder.embed([c.content for c in chunks])
    _check_dim(embedder, vectors)

    session.execute(text("delete from app.document_chunks where document_id = :d"), {"d": document_id})
    params = []
    for c, v in zip(chunks, vectors):
        ct, nonce, kv = encrypt_field(c.content, user_id, "document_chunks", "content")
        params.append({"u": user_id, "d": document_id, "i": c.index,
                       "ct": ct, "nonce": nonce, "kv": kv,
                       "e": to_pgvector(v), "m": embedder.model_name})
    session.execute(
        text(
            "insert into app.document_chunks "
            "(user_id, document_id, chunk_index, "
            "content_ciphertext, content_nonce, content_key_version, "
            "embedding, embedding_model) "
            "values (:u, :d, :i, :ct, :nonce, :kv, cast(:e as extensions.vector), :m)"
        ),
        params,
    )
    updated = session.execute(
        text("update app.documents set status = 'ingested' where id = :d"), {"d": document_id}
    ).rowcount
    if updated != 1:
        raise LookupError("Document introuvable pour cet utilisateur.")
    return len(chunks)


def search(session: Session, query: str, embedder: Embedder, k: int = 5,
           domain: str | None = None, user_id: UUID | None = None) -> list[SearchHit]:
    from core.field_encryption import decrypt_field

    [vector] = embedder.embed([query])
    _check_dim(embedder, [vector])
    where = "c.embedding_model = :m"
    params: dict = {"q": to_pgvector(vector), "m": embedder.model_name, "k": k}
    if domain:
        where += " and d.domain = cast(:domain as app.knowledge_domain)"
        params["domain"] = domain
    rows = session.execute(
        text(
            "select c.id, c.document_id, d.title, c.chunk_index, "
            "c.content_ciphertext, c.content_nonce, c.content_key_version, "
            "1 - (c.embedding operator(extensions.<=>) cast(:q as extensions.vector)) as score "
            f"from app.document_chunks c join app.documents d on d.id = c.document_id "
            f"where {where} "
            "order by c.embedding operator(extensions.<=>) cast(:q as extensions.vector) "
            "limit :k"
        ),
        params,
    ).all()
    if user_id is None:
        user_id = session.execute(text("select app.current_user_id()")).scalar_one()
    return [
        SearchHit(r[0], r[1], r[2], r[3],
                  decrypt_field(r[4], r[5], r[6], user_id, "document_chunks", "content"),
                  score=float(r[7]))
        for r in rows
    ]
