"""Vérifications sans base de données sur la migration et env.py."""
import importlib.util
import re

import pytest
from alembic import command

from conftest import ROOT, alembic_config

MIGRATION = ROOT / "backend" / "migrations" / "versions" / "0001_phase1.py"


@pytest.fixture(scope="module")
def mig():
    spec = importlib.util.spec_from_file_location("m0001", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def created_tables(mig) -> set[str]:
    return set(re.findall(r"create table app\.(\w+)", mig.SCHEMA))


def test_every_table_has_rls_enabled_and_forced(mig):
    rls = mig._rls_sql()
    for table in created_tables(mig):
        assert f"alter table app.{table} enable row level security;" in rls
        assert f"alter table app.{table} force row level security;" in rls


def test_every_tenant_table_has_user_id(mig):
    tables = created_tables(mig)
    assert set(mig.TENANT_TABLES) == tables - {"users"}
    for t in mig.TENANT_TABLES:
        body = mig.SCHEMA.split(f"create table app.{t} (")[1].split(");")[0]
        assert re.search(r"^\s*user_id\s+uuid not null", body, re.M), t


def test_no_dangerous_grants(mig):
    sql = (mig.SCHEMA + mig._rls_sql() + mig.GRANTS).lower()
    assert "to public" not in sql
    assert "bypassrls" not in sql and "superuser" not in sql
    assert "grant all" not in sql
    assert "delete on app.audit_log" not in sql


def test_downgrade_guards_data(mig):
    import inspect

    assert "allow_data_loss" in inspect.getsource(mig.downgrade)


def test_env_refuses_api_role():
    cfg = alembic_config("postgresql://personal_ai_user:x@127.0.0.1:1/personal_ai_core_test")
    with pytest.raises(RuntimeError, match="personal_ai_migrator"):
        command.upgrade(cfg, "head")


def test_env_requires_migration_url(monkeypatch):
    from core.config import settings

    monkeypatch.setattr(settings, "migration_database_url", None)
    cfg = alembic_config("unused")
    cfg.attributes.pop("migration_url")
    with pytest.raises(RuntimeError, match="MIGRATION_DATABASE_URL"):
        command.upgrade(cfg, "head")


def test_offline_sql_generation(capsys):
    cfg = alembic_config("unused")
    command.upgrade(cfg, "head", sql=True)
    out = capsys.readouterr().out
    assert "create schema app" in out
    assert "public.alembic_version" in out
