"""Ajout d'un embedding vectoriel aux memoires pour la recherche semantique.

Revision ID: 0006_memory_embeddings
Revises: 0005_encrypt_sensitive_columns
Create Date: 2026-11-30

Prerequis : extension vector deja presente (migration 0003).
La colonne est nullable : les memoires existantes et celles sauvees
quand l'embedder est indisponible n'ont pas d'embedding.
"""
from alembic import op

revision = "0006_memory_embeddings"
down_revision = "0005_encrypt_sensitive_columns"
branch_labels = None
depends_on = None

EMBEDDING_DIM = 1024

UPGRADE = f"""
alter table app.memories
  add column embedding extensions.vector({EMBEDDING_DIM}),
  add column embedding_model text check (embedding_model is null or length(embedding_model) between 1 and 200);

create index memories_embedding_hnsw on app.memories
  using hnsw (embedding extensions.vector_cosine_ops)
  where embedding is not null;
"""

DOWNGRADE = """
drop index if exists app.memories_embedding_hnsw;
alter table app.memories
  drop column if exists embedding,
  drop column if exists embedding_model;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
