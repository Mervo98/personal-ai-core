"""Garde-fous de database/session.py et stockage des secrets chiffrés."""
import pytest
from sqlalchemy import text

from core.crypto import Cipher, EncryptedValue, build_aad, decode_key, generate_key
from database.session import ForbiddenDatabaseRole, make_engine, user_session

pytestmark = pytest.mark.db


def test_engine_refuses_migrator_role(test_urls, migrated):
    engine = make_engine(test_urls[0], pool_size=1, max_overflow=0)
    try:
        with pytest.raises(ForbiddenDatabaseRole):
            with engine.connect():
                pass
    finally:
        engine.dispose()


def test_user_id_must_be_uuid(api_engine):
    with pytest.raises(TypeError):
        with user_session("not-a-uuid", api_engine):
            pass


def test_user_context_is_transaction_local(api_engine, two_users):
    with user_session(two_users[0], api_engine) as s:
        assert s.execute(text("select app.current_user_id()")).scalar_one() == two_users[0]
    # La connexion revient au pool : le contexte ne doit pas fuir.
    with api_engine.connect() as c:
        assert c.execute(text("select app.current_user_id()")).scalar_one() is None


def test_secret_stored_encrypted_and_bound_to_user(api_engine, two_users):
    alice, bob = two_users
    cipher = Cipher({1: decode_key(generate_key())}, 1)
    enc = cipher.encrypt("sk-test-123", build_aad(alice, "openai.api_key"))
    with user_session(alice, api_engine) as s:
        s.execute(
            text("insert into app.secrets (user_id, name, ciphertext, nonce, key_version) values (:u, :n, :c, :o, :v)"),
            {"u": alice, "n": "openai.api_key", "c": enc.ciphertext, "o": enc.nonce, "v": enc.key_version},
        )
    with user_session(alice, api_engine) as s:
        ct, nonce, ver = s.execute(text("select ciphertext, nonce, key_version from app.secrets")).one()
    assert b"sk-test-123" not in ct
    value = EncryptedValue(bytes(ct), bytes(nonce), ver)
    assert cipher.decrypt(value, build_aad(alice, "openai.api_key")) == b"sk-test-123"
    with user_session(bob, api_engine) as s:
        assert s.execute(text("select count(*) from app.secrets")).scalar_one() == 0
