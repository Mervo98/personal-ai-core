"""Connecteur HackTricks : methodologies de pentest detaillees (markdown).

Produit un document par page markdown du depot. Volumineux : filtre les pages
trop courtes et les repertoires de traduction pour garder le contenu anglais.
Usage : pentest autorise et recherche de securite.
"""
from __future__ import annotations

import logging
import shutil

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.hacktricks")

TAR_URL = "https://github.com/carlospolop/hacktricks/archive/refs/heads/master.tar.gz"
_MIN_CHARS = 300
# Repertoires de traduction (on garde l'anglais uniquement).
_SKIP_DIRS = {"translations", "af", "de", "es", "fr", "hi", "it", "ja", "ko",
              "pl", "pt", "sr", "sw", "tr", "uk", "zh"}


def collect() -> int:
    source = get("hacktricks")
    extract_dir = base.raw_dir(source) / "repo"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=300)

    md_files = sorted(extract_dir.glob("*/**/*.md"))
    written = 0
    for path in md_files:
        rel = path.relative_to(extract_dir).as_posix().split("/", 1)[-1]
        parts = rel.split("/")
        # Saute les traductions (ex: fr/..., translations/...).
        if parts and parts[0] in _SKIP_DIRS:
            continue
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if len(text) < _MIN_CHARS:
            continue
        title = (rel.replace("/README.md", "").replace(".md", "")
                 .replace("/", " / ").replace("-", " "))
        url = f"https://book.hacktricks.xyz/{rel.replace('.md', '')}"
        doc = base.write_doc(source, f"hacktricks-{rel}", f"HackTricks : {title}",
                             text, url=url)
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(md_files)} fichiers markdown")
    logger.info("HackTricks : %d documents ecrits", written)
    return written
