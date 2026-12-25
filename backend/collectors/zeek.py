"""Connecteur Zeek : documentation du moteur de detection reseau (RST).

Telecharge la doc officielle Zeek et produit un document par page, en nettoyant
sommairement le balisage reStructuredText pour rester exploitable par le RAG.
"""
from __future__ import annotations

import logging
import re
import shutil

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.zeek")

TAR_URL = "https://github.com/zeek/zeek-docs/archive/refs/heads/master.tar.gz"

# Nettoyage leger du reStructuredText.
_DIRECTIVE = re.compile(r"^\s*\.\.\s+[\w:-]+::.*$", re.M)
_FIELDLIST = re.compile(r"^\s*:[\w-]+:\s*.*$", re.M)   # :tocdepth: 3, :orphan:
_ROLE = re.compile(r":[\w:-]+:`([^`]+)`")
_UNDERLINE = re.compile(r"^[=~\-^\"'`#*+]{3,}\s*$", re.M)
_MIN_CHARS = 400


def _clean_rst(text: str) -> str:
    text = _DIRECTIVE.sub("", text)
    text = _FIELDLIST.sub("", text)
    text = _ROLE.sub(r"\1", text)
    text = _UNDERLINE.sub("", text)
    text = text.replace("``", "`")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _title(cleaned: str, fallback: str) -> str:
    for ln in cleaned.splitlines():
        s = ln.strip()
        if s and any(c.isalnum() for c in s) and not s.startswith((".", ":", "=", "-")):
            return s[:120]
    return fallback


def collect() -> int:
    source = get("zeek")
    extract_dir = base.raw_dir(source) / "repo"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=180)

    rst_files = sorted(extract_dir.glob("**/*.rst"))
    written = 0
    for path in rst_files:
        raw = path.read_text(encoding="utf-8", errors="replace")
        body = _clean_rst(raw)
        if len(body) < _MIN_CHARS:
            continue
        rel = path.relative_to(extract_dir).as_posix().split("/", 1)[-1]
        title = _title(body, path.stem)
        doc = base.write_doc(source, f"zeek-{rel}", f"Zeek : {title}", body,
                             url=f"https://docs.zeek.org/en/master/{rel.replace('.rst', '.html')}")
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(rst_files)} pages RST")
    logger.info("Zeek : %d pages de documentation ecrites", written)
    return written
