"""Connecteur OWASP Cheat Sheet Series (guides de securisation, markdown).

Telecharge l'archive du depot et produit un document par cheat sheet.
"""
from __future__ import annotations

import logging
import shutil

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.owasp")

TAR_URL = "https://github.com/OWASP/CheatSheetSeries/archive/refs/heads/master.tar.gz"


def collect() -> int:
    source = get("owasp_cheatsheets")
    extract_dir = base.raw_dir(source) / "repo"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=180)

    md_files = sorted(extract_dir.glob("*/cheatsheets/*.md"))
    written = 0
    for path in md_files:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue
        name = path.stem.replace("_Cheat_Sheet", "").replace("_", " ").strip()
        url = ("https://cheatsheetseries.owasp.org/cheatsheets/"
               f"{path.stem}.html")
        doc = base.write_doc(source, f"owasp-{name}", f"OWASP : {name}", text, url=url)
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(md_files)} cheat sheets")
    logger.info("OWASP : %d cheat sheets ecrites", written)
    return written
