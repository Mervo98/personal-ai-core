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
    monkeypatch.setenv("EMBEDDING_PROVIDER", "none")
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
        rows = s.execute(text(
            "select content_ciphertext, content_nonce, content_key_version "
            "from app.document_chunks where document_id = :d order by chunk_index"
        ), {"d": doc}).all()
        status = s.execute(text("select status from app.documents where id = :d"), {"d": doc}).scalar_one()
    from core.field_encryption import decrypt_field
    contents = [decrypt_field(r[0], r[1], r[2], alice, "document_chunks", "content") for r in rows]
    assert len(contents) > 1 and contents[0].startswith("Doc\n\nVersion deux") and status == "ingested"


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


def _new_document_with_domain(engine, uid, title, body, embedder, domain="general"):
    from rag.store import index_document

    with user_session(uid, engine) as s:
        doc = s.execute(
            text(
                "insert into app.documents (user_id, title, mime_type, sha256, size_bytes, storage_path, domain) "
                "values (:u, :t, 'text/plain', :h, :n, :p, cast(:dom as app.knowledge_domain)) returning id"
            ),
            {"u": uid, "t": title, "h": uuid.uuid4().hex * 2, "n": len(body),
             "p": f"documents/{uuid.uuid4()}.txt", "dom": domain},
        ).scalar_one()
        index_document(s, uid, doc, body, embedder)
    return doc


@pytest.mark.db
def test_search_filters_by_domain(requires_vector, api_engine, two_users, hashing):
    alice = two_users[0]
    _new_document_with_domain(api_engine, alice, "OWASP Top 10", "Injection SQL est la faille numéro un.", hashing, "cybersecurity")
    _new_document_with_domain(api_engine, alice, "Comptabilité", "Le bilan comptable résume les actifs.", hashing, "finance")
    r = tools.execute_tool(api_engine, alice, "knowledge.search", {"query": "injection SQL", "k": 10, "domain": "cybersecurity"})
    assert r.status == "succeeded"
    titles = {h["title"] for h in r.result["hits"]}
    assert "OWASP Top 10" in titles
    assert "Comptabilité" not in titles


@pytest.mark.db
def test_search_without_domain_returns_all(requires_vector, api_engine, two_users, hashing):
    alice = two_users[0]
    _new_document_with_domain(api_engine, alice, "Cyber doc", "Buffer overflow exploitation.", hashing, "cybersecurity")
    _new_document_with_domain(api_engine, alice, "Finance doc", "Analyse fondamentale des actions.", hashing, "finance")
    r = tools.execute_tool(api_engine, alice, "knowledge.search", {"query": "analyse", "k": 10})
    assert r.status == "succeeded"
    assert len(r.result["hits"]) >= 1


@pytest.mark.db
def test_search_invalid_domain(requires_vector, api_engine, two_users, hashing):
    r = tools.execute_tool(api_engine, two_users[0], "knowledge.search", {"query": "test", "domain": "invalid"})
    assert r.status == "succeeded" and "error" in r.result


def test_domain_field_optional():
    args = tools.KnowledgeSearchArgs.model_validate({"query": "test"})
    assert args.domain is None
    args2 = tools.KnowledgeSearchArgs.model_validate({"query": "test", "domain": "cybersecurity"})
    assert args2.domain == "cybersecurity"


def test_import_url_tool_registered():
    names = {s["name"] for s in tools.tool_specs()}
    assert "knowledge.import_url" in names
    spec = next(s for s in tools.tool_specs() if s["name"] == "knowledge.import_url")
    assert "url" in spec["parameters"]["properties"]
    assert "domain" in spec["parameters"]["properties"]


def test_import_url_args_validation():
    args = tools.KnowledgeImportURLArgs.model_validate({"url": "https://example.com/page"})
    assert args.domain == "general" and args.title is None
    with pytest.raises(ValidationError):
        tools.KnowledgeImportURLArgs.model_validate({"url": "x"})  # too short


# ---------------------------------------------------------------------------
# Outils mémoire
# ---------------------------------------------------------------------------
def test_memory_tools_registered():
    names = {s["name"] for s in tools.tool_specs()}
    assert {"memory.save", "memory.recall", "memory.list"} <= names


def test_memory_save_args_validation():
    args = tools.MemorySaveArgs.model_validate({"content": "test"})
    assert args.kind == "fact" and args.importance == 3
    with pytest.raises(ValidationError):
        tools.MemorySaveArgs.model_validate({"content": ""})
    with pytest.raises(ValidationError):
        tools.MemorySaveArgs.model_validate({"content": "x", "importance": 0})


def test_memory_recall_args_validation():
    args = tools.MemoryRecallArgs.model_validate({"query": "sujet"})
    assert args.limit == 5
    with pytest.raises(ValidationError):
        tools.MemoryRecallArgs.model_validate({"query": ""})


@pytest.mark.db
def test_memory_save_and_recall(api_engine, two_users):
    alice = two_users[0]
    r = tools.execute_tool(api_engine, alice, "memory.save",
                           {"content": "L'utilisateur préfère Python 3.12", "kind": "preference", "importance": 4})
    assert r.status == "succeeded" and r.result["saved"] is True

    r2 = tools.execute_tool(api_engine, alice, "memory.recall", {"query": "Python"})
    assert r2.status == "succeeded"
    assert any("Python 3.12" in m["content"] for m in r2.result["memories"])


@pytest.mark.db
def test_memory_list_filters_by_kind(api_engine, two_users):
    alice = two_users[0]
    tools.execute_tool(api_engine, alice, "memory.save",
                       {"content": "Fait un", "kind": "fact"})
    tools.execute_tool(api_engine, alice, "memory.save",
                       {"content": "Préférence une", "kind": "preference"})

    r = tools.execute_tool(api_engine, alice, "memory.list", {"kind": "preference"})
    assert r.status == "succeeded"
    assert all(m["kind"] == "preference" for m in r.result["memories"])


@pytest.mark.db
def test_memory_rls_isolation(api_engine, two_users):
    alice, bob = two_users
    tools.execute_tool(api_engine, alice, "memory.save", {"content": "Secret d'Alice"})
    r = tools.execute_tool(api_engine, bob, "memory.recall", {"query": "Alice"})
    assert r.status == "succeeded"
    assert all("Alice" not in m["content"] for m in r.result["memories"])


def test_memory_save_invalid_kind():
    args = tools.MemorySaveArgs.model_validate({"content": "test", "kind": "invalid_kind"})
    assert args.kind == "invalid_kind"


# ---------------------------------------------------------------------------
# Exécution shell
# ---------------------------------------------------------------------------
def test_shell_execute_registered():
    names = {s["name"] for s in tools.tool_specs()}
    assert "shell.execute" in names


def test_shell_execute_args_validation():
    args = tools.ShellExecuteArgs.model_validate({"command": "ls"})
    assert args.working_dir == "/opt/cyber-ai" and args.timeout == 120
    with pytest.raises(ValidationError):
        tools.ShellExecuteArgs.model_validate({"command": ""})
    with pytest.raises(ValidationError):
        tools.ShellExecuteArgs.model_validate({"command": "x", "timeout": 0})


@pytest.mark.db
def test_shell_execute_runs_command(api_engine, two_users):
    alice = two_users[0]
    r = tools.execute_tool(api_engine, alice, "shell.execute",
                           {"command": "echo hello_world", "working_dir": "/tmp"})
    assert r.status == "succeeded"
    assert r.result["exit_code"] == 0
    assert "hello_world" in r.result["stdout"]


@pytest.mark.db
def test_shell_execute_captures_stderr(api_engine, two_users):
    r = tools.execute_tool(api_engine, two_users[0], "shell.execute",
                           {"command": "echo erreur >&2 && exit 1", "working_dir": "/tmp"})
    assert r.status == "succeeded"
    assert r.result["exit_code"] == 1 and "erreur" in r.result["stderr"]


@pytest.mark.db
def test_shell_execute_timeout(api_engine, two_users):
    r = tools.execute_tool(api_engine, two_users[0], "shell.execute",
                           {"command": "sleep 10", "timeout": 1, "working_dir": "/tmp"})
    assert r.status == "succeeded" and "interrompue" in r.result.get("error", "")


@pytest.mark.db
def test_shell_execute_logged(api_engine, two_users):
    alice = two_users[0]
    r = tools.execute_tool(api_engine, alice, "shell.execute",
                           {"command": "echo logged", "working_dir": "/tmp"})
    with user_session(alice, api_engine) as s:
        row = s.execute(text("select tool_name, status from app.tool_calls where id = :i"),
                        {"i": r.tool_call_id}).one()
    assert tuple(row) == ("shell.execute", "succeeded")
