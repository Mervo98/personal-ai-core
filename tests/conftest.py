"""Fixtures communes.

Les tests base de données ne s'exécutent QUE sur une base dont le nom finit
par `_test`, désignée par deux variables d'environnement :
  TEST_MIGRATION_DATABASE_URL  (rôle personal_ai_migrator)
  TEST_DATABASE_URL            (rôle personal_ai_user)
Sans elles, ces tests sont ignorés (skip). Ils ne lisent jamais .env.
"""
import argparse
import os
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("APP_SECRET_KEY", "test-only-not-a-real-secret")
os.environ.setdefault("DATA_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("DATA_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from database.urls import to_sqlalchemy_url  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALEMBIC_INI = ROOT / "backend" / "alembic.ini"


def alembic_config(migration_url: str, *x_args: str) -> Config:
    cfg = Config(str(ALEMBIC_INI), cmd_opts=argparse.Namespace(x=list(x_args)))
    cfg.attributes["migration_url"] = migration_url
    cfg.attributes["skip_logging"] = True
    return cfg


def _urls_from_dotenv() -> tuple[str | None, str | None]:
    """PAI_TEST_FROM_ENV=1 : reprend les URL de .env en remplaçant la base par
    <base>_test, pour ne jamais exporter de mot de passe dans le shell."""
    from core.config import settings

    out = []
    for secret in (settings.migration_database_url, settings.database_url):
        if secret is None:
            out.append(None)
            continue
        url = to_sqlalchemy_url(secret.get_secret_value())
        name = url.database or ""
        if not name.endswith("_test"):
            url = url.set(database=f"{name}_test")
        out.append(url.render_as_string(hide_password=False))
    return out[0], out[1]


def _test_urls() -> tuple[str, str]:
    mig = os.environ.get("TEST_MIGRATION_DATABASE_URL")
    api = os.environ.get("TEST_DATABASE_URL")
    if (not mig or not api) and os.environ.get("PAI_TEST_FROM_ENV") == "1":
        mig, api = _urls_from_dotenv()
    if not mig or not api:
        pytest.skip("TEST_MIGRATION_DATABASE_URL / TEST_DATABASE_URL non définies")
    for raw in (mig, api):
        name = to_sqlalchemy_url(raw).database or ""
        if not name.endswith("_test"):
            pytest.exit(f"Refus : la base de test doit finir par _test (reçu : {name})", returncode=2)
    return mig, api


@pytest.fixture(scope="session")
def test_urls():
    return _test_urls()


LAST_REVISION_WITHOUT_VECTOR = "0002_admin_audit"


def _has_vector(mig_url: str) -> bool:
    engine = create_engine(to_sqlalchemy_url(mig_url), hide_parameters=True)
    try:
        with engine.connect() as c:
            return c.execute(text("select exists (select 1 from pg_extension where extname = 'vector')")).scalar_one()
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def vector_available(test_urls):
    return _has_vector(test_urls[0])


@pytest.fixture(scope="session")
def migrated(test_urls, vector_available):
    """Migre la base *_test jusqu'à head, ou jusqu'à 0002 si pgvector manque."""
    mig, _ = test_urls
    cfg = alembic_config(mig, "allow_data_loss=yes")
    cfg.attributes["target"] = "head" if vector_available else LAST_REVISION_WITHOUT_VECTOR
    command.downgrade(cfg, "base")
    command.upgrade(cfg, cfg.attributes["target"])
    yield cfg


@pytest.fixture
def requires_vector(vector_available, migrated):
    if not vector_available:
        pytest.skip("pgvector absent de la base de test (sql/02_pgvector_superuser.sql)")


@pytest.fixture(scope="session")
def mig_engine(test_urls, migrated):
    engine = create_engine(to_sqlalchemy_url(test_urls[0]), hide_parameters=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def api_engine(test_urls, migrated):
    from database.session import make_engine

    engine = make_engine(test_urls[1], pool_size=2, max_overflow=0)
    yield engine
    engine.dispose()


@pytest.fixture
def two_users(mig_engine):
    """Crée deux utilisateurs (via le migrator) et les supprime après le test."""
    ids = []
    with mig_engine.begin() as conn:
        for label in ("alice", "bob"):
            uid = conn.execute(
                text(
                    "insert into app.users (email, display_name) "
                    "values (:e, :n) returning id"
                ),
                {"e": f"{label}-{uuid.uuid4().hex[:8]}@example.test", "n": label},
            ).scalar_one()
            ids.append(uid)
    yield ids
    with mig_engine.begin() as conn:
        conn.execute(text("delete from app.users where id = any(:ids)"), {"ids": ids})
