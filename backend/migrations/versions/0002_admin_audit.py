"""Audit des actions d'administration (migrator) dans app.audit_log.

Revision ID: 0002_admin_audit
Revises: 0001_phase1
Create Date: 2026-11-28

L'outil `python -m cli.admin` agit avec personal_ai_migrator. La RLS forcée
sur app.audit_log l'empêchait d'y écrire : on lui accorde l'INSERT seul
(ni lecture, ni modification, ni suppression via une politique).
"""
from alembic import op

revision = "0002_admin_audit"
down_revision = "0001_phase1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "create policy audit_log_admin_insert on app.audit_log "
        "for insert to personal_ai_migrator with check (true);"
    )


def downgrade() -> None:
    op.execute("drop policy audit_log_admin_insert on app.audit_log;")
