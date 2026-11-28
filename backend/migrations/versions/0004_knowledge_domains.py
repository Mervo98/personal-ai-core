"""Domaines de connaissance pour les documents.

Revision ID: 0004_knowledge_domains
Revises: 0003_rag_chunks
Create Date: 2026-11-28

Ajoute un enum `knowledge_domain` et une colonne `domain` sur app.documents
pour classer les documents par domaine (cybersécurité, finance, programmation,
entrepreneuriat, général). La recherche pourra filtrer par domaine.
"""
from alembic import op

revision = "0004_knowledge_domains"
down_revision = "0003_rag_chunks"
branch_labels = None
depends_on = None

API = "personal_ai_user"

UPGRADE = f"""
create type app.knowledge_domain as enum (
  'general', 'cybersecurity', 'finance', 'programming', 'entrepreneurship'
);

alter table app.documents
  add column domain app.knowledge_domain not null default 'general';

create index documents_user_domain_idx on app.documents (user_id, domain);
"""

DOWNGRADE = """
drop index app.documents_user_domain_idx;
alter table app.documents drop column domain;
drop type app.knowledge_domain;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
