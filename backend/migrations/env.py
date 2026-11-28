"""Environnement Alembic.

Les migrations s'exécutent UNIQUEMENT avec le rôle personal_ai_migrator
(MIGRATION_DATABASE_URL). Le rôle de l'API (DATABASE_URL) est refusé,
de même que tout superuser. Cf. ARCHITECTURE.md §3 et §8.
"""
from logging.config import fileConfig
from pathlib import Path
import sys

from alembic import context
from sqlalchemy import create_engine, pool, text

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from core.config import MIGRATOR_ROLE, settings  # noqa: E402
from database.base import Base  # noqa: E402
from database.urls import describe, to_sqlalchemy_url  # noqa: E402

config = context.config

if config.config_file_name is not None and not config.attributes.get("skip_logging"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

VERSION_TABLE_SCHEMA = "public"


def _resolve_url():
    # Les tests passent l'URL de la base *_test via config.attributes.
    raw = config.attributes.get("migration_url")
    if raw is None:
        if settings.migration_database_url is None:
            raise RuntimeError(
                "MIGRATION_DATABASE_URL n'est pas configurée. "
                "Les migrations ne passent jamais par DATABASE_URL."
            )
        raw = settings.migration_database_url.get_secret_value()
        if settings.database_url is not None and raw == settings.database_url.get_secret_value():
            raise RuntimeError("MIGRATION_DATABASE_URL ne doit pas être identique à DATABASE_URL.")
    url = to_sqlalchemy_url(raw)
    if url.username != MIGRATOR_ROLE:
        raise RuntimeError(
            f"Les migrations doivent utiliser le rôle {MIGRATOR_ROLE} (reçu : {describe(url)})."
        )
    return url


def _check_connected_role(connection) -> None:
    role, is_super = connection.execute(
        text("select current_user, rolsuper from pg_roles where rolname = current_user")
    ).one()
    # Fermer la transaction implicite (autobegin) : sinon Alembic croit qu'une
    # transaction externe existe, ne fait pas le COMMIT et tout est annulé.
    connection.rollback()
    if role != MIGRATOR_ROLE or is_super:
        raise RuntimeError(f"Rôle connecté refusé pour les migrations : {role} (superuser={is_super}).")


def run_migrations_offline() -> None:
    # Le mode --sql génère le script pour relecture ; aucune connexion.
    context.configure(
        url=config.attributes.get("offline_url", "postgresql+psycopg://"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=VERSION_TABLE_SCHEMA,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _resolve_url()
    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
        hide_parameters=True,
        connect_args={"options": "-c lock_timeout=10000 -c statement_timeout=300000"},
    )
    try:
        with connectable.connect() as connection:
            _check_connected_role(connection)
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                version_table_schema=VERSION_TABLE_SCHEMA,
                transaction_per_migration=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
