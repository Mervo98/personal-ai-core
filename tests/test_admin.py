"""Outil d'administration cli.admin (rôle migrator, base *_test)."""
import uuid

import pytest
from sqlalchemy import text

from cli import admin

pytestmark = pytest.mark.db


@pytest.fixture
def engine(test_urls, migrated):
    eng = admin.admin_engine(test_urls[0])
    yield eng
    eng.dispose()


@pytest.fixture
def email(mig_engine):
    addr = f"admin-{uuid.uuid4().hex[:8]}@example.test"
    yield addr
    with mig_engine.begin() as c:
        c.execute(text("delete from app.users where email = :e"), {"e": addr})


def test_refuses_api_role(test_urls):
    with pytest.raises(admin.AdminError):
        admin.admin_engine(test_urls[1])


def test_create_user(engine, email, mig_engine):
    uid = admin.create_user(engine, email, "Admin Test")
    with mig_engine.connect() as c:
        row = c.execute(text("select email, display_name, is_active from app.users where id = :i"), {"i": uid}).one()
    assert tuple(row) == (email, "Admin Test", True)


def test_admin_action_audited_and_visible_to_user(engine, email, api_engine):
    # Le migrator ne peut pas relire audit_log : on vérifie avec le rôle de l'API.
    from database.session import user_session

    uid = admin.create_user(engine, email, "X")
    with user_session(uid, api_engine) as s:
        actions = s.execute(text("select action from app.audit_log")).scalars().all()
    assert actions == ["admin.user.create"]


def test_duplicate_email_rejected_case_insensitive(engine, email):
    admin.create_user(engine, email, "A")
    with pytest.raises(admin.AdminError, match="existe déjà"):
        admin.create_user(engine, email.upper(), "B")


@pytest.mark.parametrize("bad", ["pas-un-email", "a@b", "a b@c.d"])
def test_invalid_email_rejected(engine, bad):
    with pytest.raises(admin.AdminError, match="invalide"):
        admin.create_user(engine, bad, "A")


def test_set_active_and_cli(engine, email, capsys):
    assert admin.main(["create-user", "--email", email, "--name", "Cli"], engine=engine) == 0
    assert admin.main(["set-active", "--email", email, "--inactive"], engine=engine) == 0
    assert admin.main(["list-users"], engine=engine) == 0
    out = capsys.readouterr().out
    assert email in out and "inactif" in out
    assert admin.main(["set-active", "--email", "inconnu@example.test", "--active"], engine=engine) == 1


def test_migrator_cannot_read_or_alter_audit(engine, mig_engine, email):
    admin.create_user(engine, email, "A")
    with mig_engine.connect() as c:
        assert c.execute(text("select count(*) from app.audit_log")).scalar_one() == 0
        assert c.execute(text("delete from app.audit_log")).rowcount == 0
