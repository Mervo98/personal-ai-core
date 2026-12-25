"""Connecteur CERT-FR (ANSSI) : avis et alertes de securite (flux RSS).

Produit un document par entree du flux : titre, resume, date, lien officiel.
"""
from __future__ import annotations

import logging

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.certfr")

FEED_URL = "https://www.cert.ssi.gouv.fr/feed/"


def collect() -> int:
    source = get("cert_fr")
    xml = base.fetch_text(FEED_URL, timeout=60)
    (base.raw_dir(source) / "feed.xml").write_text(xml, encoding="utf-8")
    entries = base.parse_feed(xml)

    written = 0
    for e in entries:
        title = e.get("title", "").strip()
        summary = e.get("summary", "").strip()
        if not title:
            continue
        body = (f"**{title}**\n\n- Date : {e.get('date', '')}\n\n"
                f"## Resume\n{summary or '(voir lien officiel)'}")
        doc = base.write_doc(source, f"certfr-{title}", f"CERT-FR : {title}", body,
                             url=e.get("link", source.homepage))
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(entries)} entrees du flux")
    logger.info("CERT-FR : %d avis ecrits", written)
    return written
