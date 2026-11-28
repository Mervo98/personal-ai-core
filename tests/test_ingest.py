"""cli.ingest sur la base *_test, avec l'embedder de test."""
import uuid

import pytest
from sqlalchemy import text

from cli import ingest
from cli.admin import AdminError, admin_engine, create_user
from database.session import user_session
from rag.embeddings import HashingEmbedder

pytestmark = pytest.mark.db


@pytest.fixture
def user(test_urls, migrated, mig_engine):
    eng = admin_engine(test_urls[0])
    email = f"ingest-{uuid.uuid4().hex[:8]}@example.test"
    uid = create_user(eng, email, "Ingest")
    yield email, uid, eng
    with mig_engine.begin() as c:
        c.execute(text("delete from app.users where id = :i"), {"i": uid})
    eng.dispose()


@pytest.fixture
def storage(tmp_path, monkeypatch):
    from core.config import settings

    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "storage"))
    return tmp_path / "storage"


def test_add_search_list(requires_vector, user, storage, api_engine, tmp_path, capsys, monkeypatch):
    import rag.embeddings as m

    monkeypatch.setattr(m, "_cached", HashingEmbedder())
    email, uid, admin = user
    f = tmp_path / "jardin.md"
    f.write_text("# Jardin\n\nTailler les rosiers en mars.\n\nArroser les tomates le soir.", encoding="utf-8")
    common = {"admin": admin, "api": api_engine, "embedder": HashingEmbedder()}

    assert ingest.main(["add", "--email", email, "--file", str(f)], **common) == 0
    stored = list(storage.glob(f"documents/{uid}/*.md"))
    assert len(stored) == 1 and oct(stored[0].stat().st_mode)[-3:] == "600"

    # Réingestion du même fichier : pas de doublon.
    assert ingest.main(["add", "--email", email, "--file", str(f), "--title", "Jardin v2"], **common) == 0
    with user_session(uid, api_engine) as s:
        assert s.execute(text("select title from app.documents")).scalars().all() == ["Jardin v2"]
        assert s.execute(text("select count(*) from app.audit_log where action = 'document.ingest'")).scalar_one() == 2

    assert ingest.main(["search", "--email", email, "rosiers", "-k", "1"], **common) == 0
    assert ingest.main(["list", "--email", email], **common) == 0
    out = capsys.readouterr().out
    assert "rosiers" in out and "ingested" in out


@pytest.mark.parametrize("name,content", [("a.pdf", b"%PDF"), ("vide.txt", b"  \n"), ("latin1.txt", "é".encode("latin-1"))])
def test_rejected_files(requires_vector, user, storage, api_engine, tmp_path, name, content):
    _, uid, _ = user
    f = tmp_path / name
    f.write_bytes(content)
    with pytest.raises(AdminError):
        ingest.add_document(api_engine, uid, f, None, HashingEmbedder(), str(storage))


def test_unknown_or_inactive_user(user):
    from cli.admin import set_active

    email, _, admin = user
    with pytest.raises(AdminError, match="introuvable"):
        ingest.resolve_user(admin, "personne@example.test")
    set_active(admin, email, False)
    with pytest.raises(AdminError, match="inactif"):
        ingest.resolve_user(admin, email)


def test_remove_document(requires_vector, user, storage, api_engine, tmp_path):
    email, uid, admin = user
    f = tmp_path / "a.txt"
    f.write_text("Contenu à supprimer.", encoding="utf-8")
    doc, _ = ingest.add_document(api_engine, uid, f, None, HashingEmbedder(), str(storage))
    assert len(list(storage.rglob("*.txt"))) == 1
    ingest.remove_document(api_engine, uid, doc, str(storage))
    assert list(storage.rglob("*.txt")) == []
    with user_session(uid, api_engine) as s:
        assert s.execute(text("select count(*) from app.document_chunks")).scalar_one() == 0
    with pytest.raises(AdminError, match="introuvable"):
        ingest.remove_document(api_engine, uid, doc, str(storage))


def test_add_with_domain(requires_vector, user, storage, api_engine, tmp_path):
    email, uid, admin = user
    f = tmp_path / "owasp.md"
    f.write_text("# OWASP\n\nInjection SQL est la première faille.", encoding="utf-8")
    doc, n = ingest.add_document(api_engine, uid, f, "OWASP Top 10", HashingEmbedder(), str(storage),
                                  domain="cybersecurity")
    with user_session(uid, api_engine) as s:
        domain = s.execute(text("select domain::text from app.documents where id = :d"), {"d": doc}).scalar_one()
    assert domain == "cybersecurity"


def test_add_invalid_domain(requires_vector, user, storage, api_engine, tmp_path):
    _, uid, _ = user
    f = tmp_path / "x.txt"
    f.write_text("contenu", encoding="utf-8")
    with pytest.raises(AdminError, match="Domaine inconnu"):
        ingest.add_document(api_engine, uid, f, None, HashingEmbedder(), str(storage), domain="invalid")


def test_cannot_remove_others_document(requires_vector, user, storage, api_engine, tmp_path, two_users):
    _, uid, _ = user
    f = tmp_path / "b.txt"
    f.write_text("Privé.", encoding="utf-8")
    doc, _ = ingest.add_document(api_engine, uid, f, None, HashingEmbedder(), str(storage))
    with pytest.raises(AdminError, match="introuvable"):
        ingest.remove_document(api_engine, two_users[0], doc, str(storage))
    assert len(list(storage.rglob("*.txt"))) == 1
