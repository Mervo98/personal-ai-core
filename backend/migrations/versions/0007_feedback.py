"""Table de feedback pour l'auto-apprentissage.

Stocke les retours utilisateur (👍/👎) sur les réponses de l'IA.
Les paires (question, réponse, feedback positif) servent à enrichir
le dataset de fine-tuning.

Revision ID: 0007_feedback
Revises: 0006_memory_embeddings
Create Date: 2026-11-30
"""
from alembic import op

revision = "0007_feedback"
down_revision = "0006_memory_embeddings"
branch_labels = None
depends_on = None


UPGRADE = """
-- Table de feedback utilisateur
create table if not exists app.feedback (
    id          uuid primary key default gen_random_uuid(),
    user_id     uuid not null references app.users(id) on delete cascade,
    message_id  uuid not null references app.messages(id) on delete cascade,
    rating      smallint not null check (rating in (-1, 1)),
    comment     text,
    created_at  timestamptz not null default now(),
    unique (user_id, message_id)
);

-- Index pour l'export du dataset
create index idx_feedback_rating on app.feedback (rating) where rating = 1;

-- RLS
alter table app.feedback enable row level security;
alter table app.feedback force row level security;

create policy feedback_own on app.feedback
    using (user_id = current_setting('app.current_user_id')::uuid);

-- Droits
grant select, insert, update, delete on app.feedback to personal_ai_user;
"""

DOWNGRADE = """
drop table if exists app.feedback;
"""


def upgrade():
    op.execute(UPGRADE)


def downgrade():
    op.execute(DOWNGRADE)
