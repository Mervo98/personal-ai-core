"""Isolation par utilisateur (RLS), vérifiée avec le rôle de l'API."""
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from database.session import user_session

pytestmark = pytest.mark.db


def new_conversation(engine, uid, title="t"):
    with user_session(uid, engine) as s:
        return s.execute(
            text("insert into app.conversations (user_id, title) values (:u, :t) returning id"),
            {"u": uid, "t": title},
        ).scalar_one()


def test_user_sees_only_own_rows(api_engine, two_users):
    alice, bob = two_users
    new_conversation(api_engine, alice, "a")
    new_conversation(api_engine, bob, "b")
    with user_session(alice, api_engine) as s:
        titles = s.execute(text("select title from app.conversations")).scalars().all()
    assert titles == ["a"]


def test_no_user_context_sees_nothing(api_engine, two_users):
    new_conversation(api_engine, two_users[0])
    with api_engine.connect() as c:
        assert c.execute(text("select count(*) from app.conversations")).scalar_one() == 0
        assert c.execute(text("select count(*) from app.users")).scalar_one() == 0


def test_cannot_insert_for_another_user(api_engine, two_users):
    alice, bob = two_users
    with pytest.raises(DBAPIError, match="row-level security"):
        with user_session(alice, api_engine) as s:
            s.execute(text("insert into app.conversations (user_id) values (:u)"), {"u": bob})


def test_cannot_update_or_delete_others_rows(api_engine, two_users):
    alice, bob = two_users
    conv = new_conversation(api_engine, bob, "b")
    with user_session(alice, api_engine) as s:
        assert s.execute(text("update app.conversations set title = 'x' where id = :i"), {"i": conv}).rowcount == 0
        assert s.execute(text("delete from app.conversations where id = :i"), {"i": conv}).rowcount == 0
    with user_session(bob, api_engine) as s:
        assert s.execute(text("select title from app.conversations where id = :i"), {"i": conv}).scalar_one() == "b"


def test_cannot_reassign_row_to_another_user(api_engine, two_users):
    alice, bob = two_users
    conv = new_conversation(api_engine, alice)
    with pytest.raises(DBAPIError, match="row-level security"):
        with user_session(alice, api_engine) as s:
            s.execute(text("update app.conversations set user_id = :b where id = :i"), {"b": bob, "i": conv})


def test_message_cannot_point_to_others_conversation(api_engine, two_users):
    alice, bob = two_users
    bob_conv = new_conversation(api_engine, bob)
    from core.field_encryption import encrypt_field
    ct, nonce, kv = encrypt_field("hi", alice, "messages", "content")
    with pytest.raises(DBAPIError):
        with user_session(alice, api_engine) as s:
            s.execute(
                text("insert into app.messages (conversation_id, user_id, role, "
                     "content_ciphertext, content_nonce, content_key_version) "
                     "values (:c, :u, 'user', :ct, :nonce, :kv)"),
                {"c": bob_conv, "u": alice, "ct": ct, "nonce": nonce, "kv": kv},
            )


def test_audit_log_is_append_only(api_engine, two_users):
    alice = two_users[0]
    with user_session(alice, api_engine) as s:
        s.execute(text("insert into app.audit_log (user_id, action) values (:u, 'test.event')"), {"u": alice})
    for stmt in ("update app.audit_log set action = 'x.y'", "delete from app.audit_log"):
        with pytest.raises(DBAPIError, match="permission denied"):
            with user_session(alice, api_engine) as s:
                s.execute(text(stmt))


def test_tool_calls_cannot_be_deleted(api_engine, two_users):
    alice = two_users[0]
    from core.field_encryption import encrypt_field
    a_ct, a_nonce, a_kv = encrypt_field("{}", alice, "tool_calls", "arguments")
    with user_session(alice, api_engine) as s:
        s.execute(text(
            "insert into app.tool_calls (user_id, tool_name, "
            "arguments_ciphertext, arguments_nonce, arguments_key_version) "
            "values (:u, 'web.search', :ct, :nonce, :kv)"
        ), {"u": alice, "ct": a_ct, "nonce": a_nonce, "kv": a_kv})
    with pytest.raises(DBAPIError, match="permission denied"):
        with user_session(alice, api_engine) as s:
            s.execute(text("delete from app.tool_calls"))


def test_tool_name_must_be_identifier(api_engine, two_users):
    from core.field_encryption import encrypt_field
    alice = two_users[0]
    a_ct, a_nonce, a_kv = encrypt_field("{}", alice, "tool_calls", "arguments")
    with pytest.raises(DBAPIError, match="check constraint"):
        with user_session(alice, api_engine) as s:
            s.execute(text(
                "insert into app.tool_calls (user_id, tool_name, "
                "arguments_ciphertext, arguments_nonce, arguments_key_version) "
                "values (:u, 'DROP TABLE;', :ct, :nonce, :kv)"
            ), {"u": alice, "ct": a_ct, "nonce": a_nonce, "kv": a_kv})


def test_user_can_rename_self_but_not_change_email(api_engine, two_users):
    alice, bob = two_users
    with user_session(alice, api_engine) as s:
        assert s.execute(text("update app.users set display_name = 'Alice'")).rowcount == 1
        assert s.execute(text("select count(*) from app.users")).scalar_one() == 1
    with pytest.raises(DBAPIError, match="permission denied"):
        with user_session(alice, api_engine) as s:
            s.execute(text("update app.users set email = 'x@example.test'"))


def test_api_cannot_create_users(api_engine, two_users):
    with pytest.raises(DBAPIError, match="permission denied"):
        with user_session(two_users[0], api_engine) as s:
            s.execute(text("insert into app.users (email, display_name) values ('n@example.test', 'n')"))


def test_storage_path_traversal_rejected(api_engine, two_users):
    alice = two_users[0]
    with pytest.raises(DBAPIError, match="check constraint"):
        with user_session(alice, api_engine) as s:
            s.execute(
                text(
                    "insert into app.documents (user_id, title, mime_type, sha256, size_bytes, storage_path) "
                    "values (:u, 'd', 'text/plain', :h, 1, '../../etc/passwd')"
                ),
                {"u": alice, "h": "0" * 64},
            )


def test_unknown_user_id_sees_nothing(api_engine, two_users):
    new_conversation(api_engine, two_users[0])
    with user_session(uuid.uuid4(), api_engine) as s:
        assert s.execute(text("select count(*) from app.conversations")).scalar_one() == 0
