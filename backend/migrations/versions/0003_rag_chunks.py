"""Phase 2 : fragments de documents et embeddings (pgvector).

Revision ID: 0003_rag_chunks
Revises: 0002_admin_audit
Create Date: 2026-11-28

Prérequis : extension `vector` dans le schéma `extensions`
(sql/02_pgvector_superuser.sql, superuser). Voir ARCHITECTURE.md §12.
"""
from alembic import op

revision = "0003_rag_chunks"
down_revision = "0002_admin_audit"
branch_labels = None
depends_on = None

API = "personal_ai_user"
# Dimension figée par le modèle d'embedding retenu (bge-m3 : 1024).
# Changer de modèle de dimension différente = nouvelle migration + ré-indexation.
EMBEDDING_DIM = 1024

UPGRADE = f"""
do $$
begin
  if not exists (select 1 from pg_extension where extname = 'vector') then
    raise exception 'Extension vector absente : exécuter sql/02_pgvector_superuser.sql';
  end if;
end $$;

alter table app.documents add constraint documents_id_user_key unique (id, user_id);

create table app.document_chunks (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null,
  document_id     uuid not null,
  chunk_index     integer not null check (chunk_index >= 0),
  content         text not null check (length(content) between 1 and 20000),
  token_count     integer check (token_count >= 0),
  embedding       extensions.vector({EMBEDDING_DIM}) not null,
  embedding_model text not null check (length(embedding_model) between 1 and 200),
  created_at      timestamptz not null default now(),
  unique (document_id, chunk_index),
  foreign key (document_id, user_id)
    references app.documents (id, user_id) on delete cascade
);
create index document_chunks_user_doc_idx on app.document_chunks (user_id, document_id);
create index document_chunks_embedding_hnsw on app.document_chunks
  using hnsw (embedding extensions.vector_cosine_ops);

alter table app.document_chunks enable row level security;
alter table app.document_chunks force row level security;
create policy document_chunks_owner on app.document_chunks to {API}
  using (user_id = app.current_user_id())
  with check (user_id = app.current_user_id());

grant select, insert, delete on app.document_chunks to {API};
"""

DOWNGRADE = """
drop table app.document_chunks;
alter table app.documents drop constraint documents_id_user_key;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
