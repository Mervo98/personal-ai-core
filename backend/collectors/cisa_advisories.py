"""Connecteur CISA Cybersecurity Advisories (flux RSS).

Produit un document par avis : titre, resume, date, lien officiel.
"""
from __future__ import annotations

import logging

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.cisa_adv")

FEED_URL = "https://www.cisa.gov/cybersecurity-advisories/all.xml"


def collect() -> int:
    source = get("cisa_advisories")
    xml = base.fetch_text(FEED_URL, timeout=90)
    (base.raw_dir(source) / "all.xml").write_text(xml, encoding="utf-8")
    entries = base.parse_feed(xml)

    written = 0
    for e in entries:
        title = e.get("title", "").strip()
        summary = e.get("summary", "").strip()
        if not title:
            continue
        body = (f"**{title}**\n\n- Date : {e.get('date', '')}\n\n"
                f"## Resume\n{summary or '(voir lien officiel)'}")
        doc = base.write_doc(source, f"cisa-adv-{title}", f"CISA Advisory : {title}", body,
                             url=e.get("link", source.homepage))
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(entries)} avis du flux")
    logger.info("CISA Advisories : %d avis ecrits", written)
    return written
