import pytest
from pydantic import ValidationError

from core.config import Settings


def make(**env):
    return Settings(_env_file=None, **env)


def test_defaults_bind_localhost():
    s = make(app_secret_key="x")
    assert s.api_host == "127.0.0.1"
    assert s.api_port == 8765


def test_app_secret_key_required(monkeypatch):
    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        make()


def test_secrets_hidden_in_repr():
    s = make(
        app_secret_key="supersecret",
        database_url="postgresql://personal_ai_user:pw1@h/db",
        migration_database_url="postgresql://personal_ai_migrator:pw2@h/db",
        data_encryption_key="k" * 44,
    )
    shown = repr(s) + str(s.model_dump())
    for secret in ("supersecret", "pw1", "pw2", "k" * 44):
        assert secret not in shown


def test_migration_url_is_separate_field():
    s = make(app_secret_key="x", database_url="postgresql://a@h/d")
    assert s.migration_database_url is None
