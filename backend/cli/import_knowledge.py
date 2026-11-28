"""Import par lot des documents de connaissance publique.

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m cli.import_knowledge --email moi@example.org [--domain cybersecurity] [--dry-run]

Parcourt knowledge/<domain>/*.md et ingère chaque fichier dans le domaine
correspondant. Les fichiers déjà ingérés (même sha256) sont mis à jour
(titre + domaine) sans doublon.
"""
import argparse
import sys
from pathlib import Path

from cli.admin import AdminError, admin_engine
from cli.ingest import VALID_DOMAINS, add_document, resolve_user
from core.config import settings
from rag.embeddings import EmbeddingError, get_embedder

KNOWLEDGE_ROOT = Path("/opt/cyber-ai/knowledge")

DOMAIN_DIRS = {
    "cybersecurity": KNOWLEDGE_ROOT / "cybersecurity",
    "finance": KNOWLEDGE_ROOT / "finance",
    "programming": KNOWLEDGE_ROOT / "programming",
    "entrepreneurship": KNOWLEDGE_ROOT / "entrepreneurship",
    "general": KNOWLEDGE_ROOT / "general",
}


def discover_files(domain: str | None = None) -> list[tuple[str, Path]]:
    pairs: list[tuple[str, Path]] = []
    dirs = {domain: DOMAIN_DIRS[domain]} if domain else DOMAIN_DIRS
    for dom, d in dirs.items():
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            if f.stat().st_size > 0:
                pairs.append((dom, f))
    return pairs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cli.import_knowledge",
                                     description="Importe les documents de connaissance publique.")
    parser.add_argument("--email", required=True, help="Compte propriétaire des documents")
    parser.add_argument("--domain", choices=VALID_DOMAINS, help="Importer un seul domaine")
    parser.add_argument("--dry-run", action="store_true", help="Lister sans importer")
    args = parser.parse_args(argv)

    files = discover_files(args.domain)
    if not files:
        print("Aucun fichier .md trouvé dans les répertoires de connaissance.", file=sys.stderr)
        return 1

    if args.dry_run:
        for dom, f in files:
            print(f"[{dom:18}] {f.name}")
        print(f"\n{len(files)} document(s) à importer.")
        return 0

    from database.session import get_engine

    admin = admin_engine()
    try:
        user_id = resolve_user(admin, args.email)
    except AdminError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    finally:
        admin.dispose()

    api = get_engine()
    embedder = get_embedder()
    ok, errors = 0, 0

    for dom, f in files:
        title = f.stem.replace("_", " ").title()
        try:
            doc_id, n = add_document(api, user_id, f, title, embedder, settings.storage_dir, domain=dom)
            print(f"  [OK] {dom:18}  {n:3} fragments  {title}")
            ok += 1
        except (AdminError, EmbeddingError, OSError) as exc:
            print(f"  [KO] {dom:18}  {title} : {exc}", file=sys.stderr)
            errors += 1

    print(f"\n{ok} importé(s), {errors} erreur(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
