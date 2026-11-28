"""Registre d'outils typés (sans base) et exécution journalisée (base *_test)."""
import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from database.session import user_session
from orchestrator import tools


def test_registry_whitelist_and_specs():
    names = {s["name"] for s in tools.tool_specs()}
    assert "knowledge.search" in names
    spec = next(s for s in tools.tool_specs() if s["name"] == "knowledge.search")
    assert spec["parameters"]["additionalProperties"] is False


def test_args_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        tools.KnowledgeSearchArgs.model_validate({"query": "x", "sql": "drop table app.users"})


@pytest.mark.parametrize("bad", [{"query": ""}, {"query": "x", "k": 0}, {"query": "x", "k": 1000}, {}])
def test_args_bounds(bad):
    with pytest.raises(ValidationError):
        tools.KnowledgeSearchArgs.model_validate(bad)


def test_duplicate_registration_refused():
    with pytest.raises(ValueError):
        tools.register(tools.REGISTRY["knowledge.search"])


@pytest.mark.db
def test_unknown_tool_rejected_and_logged(api_engine, two_users):
    alice = two_users[0]
    r = tools.execute_tool(api_engine, alice, "DROP TABLE users;--", {"x": 1})
    assert r.status == "rejected" and r.error == "Outil inconnu."
    with user_session(alice, api_engine) as s:
        row = s.execute(text("select tool_name, status from app.tool_calls where id = :i"), {"i": r.tool_call_id}).one()
    assert tuple(row) == ("invalid.tool_name", "rejected")


@pytest.mark.db
def test_invalid_args_rejected_and_logged(api_engine, two_users):
    r = tools.execute_tool(api_engine, two_users[0], "knowledge.search", {"query": "x", "sql": "1"})
    assert r.status == "rejected" and "sql" in r.error


@pytest.mark.db
def test_tool_failure_is_generic(api_engine, two_users, monkeypatch):
    import rag.embeddings as m

    monkeypatch.setattr(m, "_cached", None)
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    r = tools.execute_tool(api_engine, two_users[0], "knowledge.search", {"query": "x"})
    assert r.status == "failed" and r.error == "Échec de l'outil."


@pytest.fixture
def hashing(monkeypatch):
    import rag.embeddings as m

    monkeypatch.setattr(m, "_cached", m.HashingEmbedder())
    return m._cached


def _new_document(engine, uid, title, body, embedder):
    from rag.store import index_document

    with user_session(uid, engine) as s:
        doc = s.execute(
            text(
                "insert into app.documents (user_id, title, mime_type, sha256, size_bytes, storage_path) "
                "values (:u, :t, 'text/plain', :h, :n, :p) returning id"
            ),
            {"u": uid, "t": title, "h": uuid.uuid4().hex * 2, "n": len(body), "p": f"documents/{uuid.uuid4()}.txt"},
        ).scalar_one()
        n = index_document(s, uid, doc, body, embedder)
    return doc, n


@pytest.mark.db
def test_search_returns_only_own_chunks(requires_vector, api_engine, two_users, hashing):
    alice, bob = two_users
    _new_document(api_engine, alice, "Recettes", "La tarte aux pommes se cuit quarante minutes.", hashing)
    _new_document(api_engine, bob, "Secrets de Bob", "La tarte aux pommes de Bob est secrète.", hashing)
    r = tools.execute_tool(api_engine, alice, "knowledge.search", {"query": "tarte aux pommes", "k": 10})
    assert r.status == "succeeded"
    titles = {h["title"] for h in r.result["hits"]}
    assert titles == {"Recettes"}


@pytest.mark.db
def test_search_ranks_relevant_first(requires_vector, api_engine, two_users, hashing):
    alice = two_users[0]
    _new_document(api_engine, alice, "Impôts", "Déclaration des impôts sur le revenu avant mai.", hashing)
    _new_document(api_engine, alice, "Jardin", "Tailler les rosiers du jardin en mars.", hashing)
    r = tools.execute_tool(api_engine, alice, "knowledge.search", {"query": "rosiers jardin", "k": 2})
    assert r.result["hits"][0]["title"] == "Jardin"


@pytest.mark.db
def test_reindex_replaces_chunks_and_marks_ingested(requires_vector, api_engine, two_users, hashing):
    from rag.store import index_document

    alice = two_users[0]
    doc, _ = _new_document(api_engine, alice, "Doc", "Version un.", hashing)
    with user_session(alice, api_engine) as s:
        index_document(s, alice, doc, "Version deux.\n\n" + "Suite. " * 400, hashing)
    with user_session(alice, api_engine) as s:
        contents = s.execute(text("select content from app.document_chunks where document_id = :d order by chunk_index"), {"d": doc}).scalars().all()
        status = s.execute(text("select status from app.documents where id = :d"), {"d": doc}).scalar_one()
    assert len(contents) > 1 and contents[0].startswith("Version deux") and status == "ingested"


@pytest.mark.db
def test_cannot_index_into_others_document(requires_vector, api_engine, two_users, hashing):
    from sqlalchemy.exc import DBAPIError

    from rag.store import index_document

    alice, bob = two_users
    bob_doc, _ = _new_document(api_engine, bob, "B", "texte de bob", hashing)
    with pytest.raises((DBAPIError, LookupError)):
        with user_session(alice, api_engine) as s:
            index_document(s, alice, bob_doc, "injection", hashing)


@pytest.mark.db
def test_chunks_rls_forced(requires_vector, mig_engine):
    with mig_engine.connect() as c:
        row = c.execute(text("select relrowsecurity, relforcerowsecurity from pg_class where oid = 'app.document_chunks'::regclass")).one()
    assert tuple(row) == (True, True)
