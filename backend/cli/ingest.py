"""Ingestion et recherche de documents en ligne de commande (ARCHITECTURE.md §13).

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m cli.ingest add    --email moi@example.org --file notes.md [--title "Notes"]
    ../.venv/bin/python -m cli.ingest search --email moi@example.org "ma question" [-k 5]
    ../.venv/bin/python -m cli.ingest list   --email moi@example.org

L'e-mail est résolu en identifiant avec le rôle migrator (lecture de app.users) ;
toutes les écritures et lectures de documents se font ensuite avec le rôle de
l'API dans user_session(), donc sous la RLS. La recherche passe par l'outil
typé `knowledge.search`, comme le ferait l'orchestrateur, et est journalisée.
"""
import argparse
import hashlib
import mimetypes
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine, text

from cli.admin import AdminError, admin_engine
from core.config import settings

ALLOWED = {".txt": "text/plain", ".md": "text/markdown", ".pdf": "application/pdf",
           ".html": "text/html", ".htm": "text/html"}
MAX_BYTES = 10 * 1024 * 1024


def resolve_user(admin: Engine, email: str) -> UUID:
    with admin.connect() as c:
        row = c.execute(text("select id, is_active from app.users where email = :e"), {"e": email.strip()}).first()
    if row is None:
        raise AdminError("Utilisateur introuvable.")
    if not row.is_active:
        raise AdminError("Utilisateur inactif.")
    return row.id


VALID_DOMAINS = ("general", "cybersecurity", "finance", "programming", "entrepreneurship")


def add_document(api: Engine, user_id: UUID, path: Path, title: str | None, embedder, storage_dir: str,
                 domain: str = "general") -> tuple[UUID, int]:
    from database.session import user_session
    from rag.store import index_document

    suffix = path.suffix.lower()
    if suffix not in ALLOWED:
        raise AdminError(f"Type de fichier non pris en charge ({', '.join(ALLOWED)}).")
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise AdminError("Fichier trop volumineux (10 Mo maximum).")
    if suffix == ".pdf":
        from rag.extract import extract_pdf
        try:
            content = extract_pdf(path)
        except RuntimeError as exc:
            raise AdminError(str(exc)) from exc
    elif suffix in (".html", ".htm"):
        from rag.extract import extract_html
        content = extract_html(raw.decode("utf-8", errors="replace"))
    else:
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AdminError("Le fichier doit être encodé en UTF-8.") from exc
    if not content.strip():
        raise AdminError("Fichier vide.")

    sha = hashlib.sha256(raw).hexdigest()
    rel = f"documents/{user_id}/{sha}{suffix}"
    dest = Path(storage_dir) / rel
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not dest.exists():
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(raw)
        os.chmod(tmp, 0o600)
        tmp.replace(dest)

    if domain not in VALID_DOMAINS:
        raise AdminError(f"Domaine inconnu : {domain}. Valeurs : {', '.join(VALID_DOMAINS)}")

    with user_session(user_id, api) as s:
        doc_id = s.execute(
            text(
                "insert into app.documents (user_id, title, source_uri, mime_type, sha256, size_bytes, storage_path, domain) "
                "values (:u, :t, :src, :m, :h, :n, :p, cast(:dom as app.knowledge_domain)) "
                "on conflict (user_id, sha256) do update set title = excluded.title, domain = excluded.domain "
                "returning id"
            ),
            {"u": user_id, "t": (title or path.stem)[:500], "src": f"file:{path.name}",
             "m": ALLOWED.get(suffix) or mimetypes.guess_type(path.name)[0], "h": sha,
             "n": len(raw), "p": rel, "dom": domain},
        ).scalar_one()
        n = index_document(s, user_id, doc_id, content, embedder)
        s.execute(
            text("insert into app.audit_log (user_id, action, target_type, target_id) "
                 "values (:u, 'document.ingest', 'document', :d)"),
            {"u": user_id, "d": doc_id},
        )
    return doc_id, n


def import_url(api: Engine, user_id: UUID, url: str, title: str | None, embedder, storage_dir: str,
               domain: str = "general") -> tuple[UUID, int]:
    import tempfile
    import httpx
    from rag.extract import extract_html

    if domain not in VALID_DOMAINS:
        raise AdminError(f"Domaine inconnu : {domain}. Valeurs : {', '.join(VALID_DOMAINS)}")
    if not url.startswith(("http://", "https://")):
        raise AdminError("URL invalide (http:// ou https:// attendu).")

    try:
        r = httpx.get(url, timeout=30, follow_redirects=True,
                       headers={"User-Agent": "PersonalAICore/0.1"})
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise AdminError(f"Impossible de récupérer l'URL : {exc}") from exc

    raw = r.content
    if len(raw) > MAX_BYTES:
        raise AdminError("Contenu trop volumineux (10 Mo maximum).")

    ct = r.headers.get("content-type", "")
    if "pdf" in ct:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = Path(tmp.name)
        try:
            from rag.extract import extract_pdf
            content = extract_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
        suffix = ".pdf"
    else:
        content = extract_html(raw.decode("utf-8", errors="replace"))
        suffix = ".html"

    if not content.strip():
        raise AdminError("Aucun texte exploitable dans cette page.")

    sha = hashlib.sha256(raw).hexdigest()
    rel = f"documents/{user_id}/{sha}{suffix}"
    dest = Path(storage_dir) / rel
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not dest.exists():
        tmp_dest = dest.with_suffix(dest.suffix + ".tmp")
        tmp_dest.write_bytes(raw)
        os.chmod(tmp_dest, 0o600)
        tmp_dest.replace(dest)

    from database.session import user_session
    from rag.store import index_document

    final_title = (title or url.split("//", 1)[-1].split("?")[0])[:500]
    mime = "application/pdf" if suffix == ".pdf" else "text/html"
    with user_session(user_id, api) as s:
        doc_id = s.execute(
            text(
                "insert into app.documents (user_id, title, source_uri, mime_type, sha256, size_bytes, storage_path, domain) "
                "values (:u, :t, :src, :m, :h, :n, :p, cast(:dom as app.knowledge_domain)) "
                "on conflict (user_id, sha256) do update set title = excluded.title, domain = excluded.domain "
                "returning id"
            ),
            {"u": user_id, "t": final_title, "src": url,
             "m": mime, "h": sha, "n": len(raw), "p": rel, "dom": domain},
        ).scalar_one()
        n = index_document(s, user_id, doc_id, content, embedder)
        s.execute(
            text("insert into app.audit_log (user_id, action, target_type, target_id, details) "
                 "values (:u, 'document.import_url', 'document', :d, cast(:det as jsonb))"),
            {"u": user_id, "d": doc_id, "det": f'{{"url": "{url[:500]}"}}'.replace("\\", "\\\\")},
        )
    return doc_id, n


def remove_document(api: Engine, user_id: UUID, document_id: UUID, storage_dir: str) -> None:
    """Supprime un document de l'utilisateur, ses fragments (cascade) et son fichier."""
    from database.session import user_session

    with user_session(user_id, api) as s:
        path = s.execute(text("delete from app.documents where id = :d returning storage_path"),
                         {"d": document_id}).scalar_one_or_none()
        if path is None:
            raise AdminError("Document introuvable.")
        still_used = s.execute(text("select 1 from app.documents where storage_path = :p"), {"p": path}).first()
        s.execute(
            text("insert into app.audit_log (user_id, action, target_type, target_id) "
                 "values (:u, 'document.remove', 'document', :d)"),
            {"u": user_id, "d": document_id},
        )
    root = Path(storage_dir).resolve()
    target = (root / path).resolve()
    if not still_used and root in target.parents and target.is_file():
        target.unlink()


def main(argv: Sequence[str] | None = None, admin: Engine | None = None, api: Engine | None = None, embedder=None) -> int:
    parser = argparse.ArgumentParser(prog="cli.ingest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--email", required=True)
    a.add_argument("--file", required=True, type=Path)
    a.add_argument("--title")
    a.add_argument("--domain", default="general", choices=VALID_DOMAINS)
    s = sub.add_parser("search")
    s.add_argument("--email", required=True)
    s.add_argument("query")
    s.add_argument("-k", type=int, default=5)
    li = sub.add_parser("list")
    li.add_argument("--email", required=True)
    rm = sub.add_parser("remove")
    rm.add_argument("--email", required=True)
    rm.add_argument("--document-id", required=True, type=UUID)
    iu = sub.add_parser("import-url")
    iu.add_argument("--email", required=True)
    iu.add_argument("--url", required=True)
    iu.add_argument("--title")
    iu.add_argument("--domain", default="general", choices=VALID_DOMAINS)
    args = parser.parse_args(argv)

    from database.session import get_engine, user_session
    from orchestrator.tools import execute_tool
    from rag.embeddings import EmbeddingError, get_embedder

    try:
        own_admin = admin is None
        admin = admin or admin_engine()
        try:
            user_id = resolve_user(admin, args.email)
        finally:
            if own_admin:
                admin.dispose()
        api = api or get_engine()

        if args.cmd == "import-url":
            doc_id, n = import_url(api, user_id, args.url, args.title, embedder or get_embedder(),
                                   settings.storage_dir, domain=args.domain)
            print(f"Document {doc_id} importé depuis URL : {n} fragment(s), domaine={args.domain}.")
        elif args.cmd == "remove":
            remove_document(api, user_id, args.document_id, settings.storage_dir)
            print(f"Document {args.document_id} supprimé (fragments et fichier inclus).")
        elif args.cmd == "add":
            doc_id, n = add_document(api, user_id, args.file, args.title, embedder or get_embedder(),
                                     settings.storage_dir, domain=args.domain)
            print(f"Document {doc_id} indexé : {n} fragment(s), domaine={args.domain}.")
        elif args.cmd == "list":
            with user_session(user_id, api) as sess:
                rows = sess.execute(text(
                    "select d.id, d.title, d.status, d.domain::text, count(c.id) from app.documents d "
                    "left join app.document_chunks c on c.document_id = d.id "
                    "group by d.id order by d.created_at")).all()
            for doc_id, title, status, domain, n in rows:
                print(f"{doc_id}  {status:8}  {domain:18}  {n:4} fragment(s)  {title}")
        else:
            r = execute_tool(api, user_id, "knowledge.search", {"query": args.query, "k": args.k})
            if r.status != "succeeded":
                print(f"Erreur : {r.error}", file=sys.stderr)
                return 1
            for h in r.result["hits"]:
                excerpt = " ".join(h["content"].split())[:160]
                print(f"[{h['score']:.3f}] {h['title']} #{h['chunk_index']} : {excerpt}")
    except (AdminError, EmbeddingError, OSError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
