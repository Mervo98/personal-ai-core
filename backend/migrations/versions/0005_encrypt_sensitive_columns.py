"""Chiffrement des colonnes sensibles (ARCHITECTURE.md §5).

Revision ID: 0005_encrypt_sensitive_columns
Revises: 0004_knowledge_domains
Create Date: 2026-11-30

Remplace les colonnes text/jsonb sensibles par un triplet
(ciphertext bytea, nonce bytea, key_version smallint) chiffré
côté application en AES-256-GCM. L'AAD lie chaque chiffré à son
propriétaire (user_id), sa table et sa colonne.

Tables touchées : messages, memories, document_chunks, tool_calls.
Prérequis : toutes les tables doivent être vides (aucune donnée à migrer).
"""
from alembic import op

revision = "0005_encrypt_sensitive_columns"
down_revision = "0004_knowledge_domains"
branch_labels = None
depends_on = None

UPGRADE = """
do $$
begin
  if exists (select 1 from app.messages limit 1) then
    raise exception 'app.messages contient des données : migration de données requise';
  end if;
  if exists (select 1 from app.memories limit 1) then
    raise exception 'app.memories contient des données';
  end if;
  if exists (select 1 from app.document_chunks limit 1) then
    raise exception 'app.document_chunks contient des données';
  end if;
  if exists (select 1 from app.tool_calls limit 1) then
    raise exception 'app.tool_calls contient des données';
  end if;
end $$;

-- messages.content → triplet chiffré
alter table app.messages drop column content;
alter table app.messages
  add column content_ciphertext  bytea    not null check (length(content_ciphertext) >= 16),
  add column content_nonce       bytea    not null check (length(content_nonce) = 12),
  add column content_key_version smallint not null check (content_key_version >= 1);

-- memories.content → triplet chiffré
alter table app.memories drop column content;
alter table app.memories
  add column content_ciphertext  bytea    not null check (length(content_ciphertext) >= 16),
  add column content_nonce       bytea    not null check (length(content_nonce) = 12),
  add column content_key_version smallint not null check (content_key_version >= 1);

-- document_chunks.content → triplet chiffré
alter table app.document_chunks drop column content;
alter table app.document_chunks
  add column content_ciphertext  bytea    not null check (length(content_ciphertext) >= 16),
  add column content_nonce       bytea    not null check (length(content_nonce) = 12),
  add column content_key_version smallint not null check (content_key_version >= 1);

-- tool_calls.arguments → triplet chiffré
alter table app.tool_calls drop column arguments;
alter table app.tool_calls
  add column arguments_ciphertext  bytea    not null check (length(arguments_ciphertext) >= 16),
  add column arguments_nonce       bytea    not null check (length(arguments_nonce) = 12),
  add column arguments_key_version smallint not null check (arguments_key_version >= 1);

-- tool_calls.result → triplet chiffré (nullable)
alter table app.tool_calls drop column result;
alter table app.tool_calls
  add column result_ciphertext  bytea,
  add column result_nonce       bytea    check (result_nonce is null or length(result_nonce) = 12),
  add column result_key_version smallint check (result_key_version is null or result_key_version >= 1),
  add constraint tool_calls_result_all_or_none
    check ((result_ciphertext is null and result_nonce is null and result_key_version is null)
        or (result_ciphertext is not null and result_nonce is not null and result_key_version is not null));
"""

DOWNGRADE = """
-- messages : restaurer content text
alter table app.messages
  drop column content_ciphertext,
  drop column content_nonce,
  drop column content_key_version;
alter table app.messages add column content text not null default '';

-- memories : restaurer content text
alter table app.memories
  drop column content_ciphertext,
  drop column content_nonce,
  drop column content_key_version;
alter table app.memories add column content text not null default '';

-- document_chunks : restaurer content text
alter table app.document_chunks
  drop column content_ciphertext,
  drop column content_nonce,
  drop column content_key_version;
alter table app.document_chunks add column content text not null default '';

-- tool_calls : restaurer arguments jsonb et result jsonb
alter table app.tool_calls
  drop constraint tool_calls_result_all_or_none,
  drop column arguments_ciphertext,
  drop column arguments_nonce,
  drop column arguments_key_version,
  drop column result_ciphertext,
  drop column result_nonce,
  drop column result_key_version;
alter table app.tool_calls
  add column arguments jsonb not null default '{}'::jsonb,
  add column result jsonb;
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
