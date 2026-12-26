"""CLI de collecte des connaissances cyber.

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m collectors.cli list
    ../.venv/bin/python -m collectors.cli fetch mitre_attack
    ../.venv/bin/python -m collectors.cli fetch all
    ../.venv/bin/python -m collectors.cli status
    ../.venv/bin/python -m collectors.cli ingest --email moi@example.org [--source mitre_attack] [--limit 500]

`fetch` ne touche pas la base : il telecharge et normalise seulement (utilisable
partout). `ingest` indexe les documents normalises dans le RAG (base + embeddings,
a lancer sur le VPS). Reprend ou il s'est arrete grace a la deduplication.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from collectors import base
from collectors.catalog import SOURCES

# Registre des connecteurs : cle -> fonction collect().
CONNECTORS: dict[str, str] = {
    "mitre_attack": "collectors.mitre_attack",
    "cisa_kev": "collectors.cisa_kev",
    "cwe": "collectors.cwe",
    "capec": "collectors.capec",
    "payloads_all_the_things": "collectors.payloads_all_the_things",
    "hacktricks": "collectors.hacktricks",
    "d3fend": "collectors.d3fend",
    "owasp_cheatsheets": "collectors.owasp_cheatsheets",
    "sigma": "collectors.sigma",
    "suricata_et": "collectors.suricata_et",
    "zeek": "collectors.zeek",
    "cisa_advisories": "collectors.cisa_advisories",
    "cert_fr": "collectors.cert_fr",
    "feodo_tracker": "collectors.feodo_tracker",
    "urlhaus": "collectors.urlhaus",
    "threatfox": "collectors.threatfox",
}


def _run_connector(key: str) -> int:
    import importlib
    mod = importlib.import_module(CONNECTORS[key])
    return mod.collect()


def cmd_list() -> int:
    print(f"{'CLE':16} {'DOCS':>6}  NOM")
    manifest = base.load_manifest()
    for key, src in SOURCES.items():
        implemented = "oui" if key in CONNECTORS else "a venir"
        state = manifest.get(key, {})
        docs = state.get("docs_on_disk", "-")
        print(f"{key:16} {str(docs):>6}  {src.name}  [{implemented}]")
    return 0


def cmd_status() -> int:
    manifest = base.load_manifest()
    if not manifest:
        print("Aucune collecte effectuee. Lance : fetch <source>")
        return 0
    total_docs = total_bytes = 0
    by_cat: dict[str, int] = {}
    for key, st in sorted(manifest.items(), key=lambda kv: kv[1].get("category", "")):
        docs = st.get("docs_on_disk", 0)
        kb = st.get("bytes_on_disk", 0) / 1024
        cat = st.get("category", "?")
        total_docs += docs
        total_bytes += st.get("bytes_on_disk", 0)
        by_cat[cat] = by_cat.get(cat, 0) + docs
        print(f"{key:18} [{cat:12}] v{st.get('version', '?'):10} {docs:>6} docs  "
              f"{kb:>8.0f} Ko  maj {st.get('last_run', '?')[:10]}")
    print("\nPar categorie :")
    for cat, n in sorted(by_cat.items()):
        print(f"  {cat:14} {n:>6} docs")
    print(f"\nTOTAL : {total_docs} documents, {total_bytes/1024/1024:.1f} Mo (hors index)")
    return 0


def cmd_fetch(targets: list[str]) -> int:
    keys = list(CONNECTORS) if targets == ["all"] else targets
    rc = 0
    for key in keys:
        if key not in CONNECTORS:
            print(f"Connecteur indisponible : {key}", file=sys.stderr)
            rc = 1
            continue
        try:
            print(f"→ {key} …", flush=True)
            n = _run_connector(key)
            print(f"  {key} : {n} nouveaux/maj documents")
        except Exception as exc:  # noqa: BLE001 — on continue les autres sources
            print(f"  ERREUR {key} : {str(exc)[:300]}", file=sys.stderr)
            rc = 1
    return rc


def _indexed_shas(api, user_id) -> set[str]:
    """sha256 des documents de l'utilisateur deja indexes (ayant des fragments)."""
    from sqlalchemy import text
    from database.session import user_session
    with user_session(user_id, api) as s:
        rows = s.execute(text(
            "select distinct d.sha256 from app.documents d "
            "where exists (select 1 from app.document_chunks c where c.document_id = d.id)"
        )).all()
    return {r[0] for r in rows}


def cmd_ingest(email: str, source: str | None, limit: int | None,
               skip_existing: bool = False) -> int:
    """Indexe les documents normalises dans le RAG (necessite base + embedder)."""
    import hashlib

    from cli.admin import admin_engine
    from cli.ingest import add_document, resolve_user
    from core.config import settings
    from database.session import get_engine
    from rag.embeddings import get_embedder

    keys = [source] if source else list(CONNECTORS)
    files: list[Path] = []
    for key in keys:
        d = base.DOCS_DIR / key
        if d.exists():
            files.extend(sorted(d.glob("*.md")))
    if limit:
        files = files[:limit]
    if not files:
        print("Aucun document normalise. Lance d'abord : fetch <source>")
        return 1

    admin = admin_engine()
    try:
        user_id = resolve_user(admin, email)
    finally:
        admin.dispose()
    # Moteur dedie a l'ingestion : l'embedding (lent, sur CPU) se fait pendant que
    # la transaction est ouverte ; on desactive idle_in_transaction_session_timeout
    # pour ces connexions uniquement (le chat garde get_engine() et son comportement).
    from database.session import make_engine
    api = make_engine(settings.database_url.get_secret_value(),
                      extra_connect_options="-c idle_in_transaction_session_timeout=0")
    embedder = get_embedder()

    seen: set[str] = set()
    if skip_existing:
        seen = _indexed_shas(api, user_id)
        print(f"Reprise : {len(seen)} documents deja indexes seront sautes.", flush=True)

    done = failed = skipped = 0
    total = len(files)
    for i, path in enumerate(files, 1):
        try:
            if skip_existing:
                sha = hashlib.sha256(path.read_bytes()).hexdigest()
                if sha in seen:
                    skipped += 1
                    continue
            _doc, n = add_document(api, user_id, path, path.stem, embedder,
                                   settings.storage_dir, domain="cybersecurity")
            done += 1
            if done % 25 == 0 or i == total:
                print(f"  {i}/{total} ({done} indexes, {skipped} sautes, {failed} erreurs)", flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            logging.warning("ingest %s : %s", path.name, str(exc)[:200])
    print(f"Indexation terminee : {done} indexes, {skipped} sautes, {failed} erreurs.")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(prog="collectors.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("status")
    sub.add_parser("validate")
    f = sub.add_parser("fetch")
    f.add_argument("targets", nargs="+", help="cles de sources, ou 'all'")
    ig = sub.add_parser("ingest")
    ig.add_argument("--email", required=True)
    ig.add_argument("--source", default=None)
    ig.add_argument("--limit", type=int, default=None)
    ig.add_argument("--skip-existing", action="store_true",
                    help="saute les documents deja indexes (reprise)")
    args = parser.parse_args(argv)

    if args.cmd == "list":
        return cmd_list()
    if args.cmd == "status":
        return cmd_status()
    if args.cmd == "validate":
        from collectors.validate import run
        return run()
    if args.cmd == "fetch":
        return cmd_fetch(args.targets)
    if args.cmd == "ingest":
        return cmd_ingest(args.email, args.source, args.limit, args.skip_existing)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
