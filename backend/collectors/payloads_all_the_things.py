"""Connecteur PayloadsAllTheThings : payloads modernes d'exploitation (markdown).

Produit un document par fichier markdown du depot (un par type de vulnerabilite
et sous-technique) : payloads SQLi, XSS, SSRF, SSTI, bypass WAF, etc.
Usage : pentest autorise et recherche de securite.
"""
from __future__ import annotations

import logging
import shutil

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.patt")

TAR_URL = ("https://github.com/swisskyrepo/PayloadsAllTheThings/"
           "archive/refs/heads/master.tar.gz")
_MIN_CHARS = 200


def collect() -> int:
    source = get("payloads_all_the_things")
    extract_dir = base.raw_dir(source) / "repo"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=300)

    md_files = sorted(extract_dir.glob("*/**/*.md"))
    written = 0
    for path in md_files:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if len(text) < _MIN_CHARS:
            continue
        rel = path.relative_to(extract_dir).as_posix().split("/", 1)[-1]
        title = (rel.replace("/README.md", "").replace(".md", "")
                 .replace("/", " / ").replace("_", " "))
        url = f"https://github.com/swisskyrepo/PayloadsAllTheThings/blob/master/{rel}"
        doc = base.write_doc(source, f"patt-{rel}", f"PayloadsAllTheThings : {title}",
                             text, url=url)
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(md_files)} fichiers markdown")
    logger.info("PayloadsAllTheThings : %d documents ecrits", written)
    return written
