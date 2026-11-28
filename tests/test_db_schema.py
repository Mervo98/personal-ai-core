"""Schéma et privilèges, vérifiés sur la base *_test."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

pytestmark = pytest.mark.db

PHASE1 = {"users", "conversations", "messages", "memories", "documents", "secrets", "tool_calls", "audit_log"}


@pytest.fixture
def EXPECTED(vector_available):
    return PHASE1 | ({"document_chunks"} if vector_available else set())


def test_alembic_at_head(migrated, mig_engine):
    from alembic.script import ScriptDirectory

    target = migrated.attributes["target"]
    expected = ScriptDirectory.from_config(migrated).get_current_head() if target == "head" else target
    with mig_engine.connect() as c:
        assert c.execute(text("select version_num from public.alembic_version")).scalar_one() == expected


def test_tables_exist_with_rls_forced(mig_engine, EXPECTED):
    with mig_engine.connect() as c:
        rows = c.execute(
            text(
                "select c.relname, c.relrowsecurity, c.relforcerowsecurity "
                "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                "where n.nspname = 'app' and c.relkind = 'r'"
            )
        ).all()
    assert {r[0] for r in rows} == EXPECTED
    assert all(r[1] and r[2] for r in rows), rows


def test_api_role_owns_nothing(mig_engine):
    with mig_engine.connect() as c:
        owned = c.execute(
            text(
                "select count(*) from pg_class c join pg_roles r on r.oid = c.relowner "
                "where r.rolname = 'personal_ai_user'"
            )
        ).scalar_one()
        nsp = c.execute(
            text("select count(*) from pg_namespace n join pg_roles r on r.oid = n.nspowner where r.rolname = 'personal_ai_user'")
        ).scalar_one()
    assert owned == 0 and nsp == 0


@pytest.mark.parametrize("schema", ["app", "public", "extensions"])
def test_api_cannot_create_objects(api_engine, schema):
    with api_engine.connect() as c:
        with pytest.raises(DBAPIError, match="permission denied"):
            c.execute(text(f"create table {schema}.intrus (id int)"))


def test_api_cannot_create_schema(api_engine):
    with api_engine.connect() as c:
        with pytest.raises(DBAPIError, match="permission denied"):
            c.execute(text("create schema intrus"))


def test_api_cannot_read_alembic_version(api_engine):
    with api_engine.connect() as c:
        with pytest.raises(DBAPIError, match="permission denied"):
            c.execute(text("select * from public.alembic_version"))


def test_api_role_attributes(api_engine):
    with api_engine.connect() as c:
        row = c.execute(
            text("select rolsuper, rolcreatedb, rolcreaterole, rolbypassrls from pg_roles where rolname = current_user")
        ).one()
    assert tuple(row) == (False, False, False, False)


def test_downgrade_then_upgrade_is_clean(migrated, mig_engine):
    from alembic import command

    command.downgrade(migrated, "base")
    with mig_engine.connect() as c:
        assert c.execute(text("select to_regnamespace('app')")).scalar_one() is None
    command.upgrade(migrated, migrated.attributes["target"])
    with mig_engine.connect() as c:
        assert c.execute(text("select to_regnamespace('app')")).scalar_one() is not None
