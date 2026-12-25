"""Connecteur URLhaus (abuse.ch) : URLs de distribution de malware (metadonnees).

Depuis le 21/10/2026, abuse.ch exige une Auth-Key gratuite (compte abuse.ch).
Sans cle (settings.abuse_ch_auth_key), ce connecteur est ignore proprement.
On ne collecte que des metadonnees (URL, hote, menace, famille) — jamais de binaire.
Les indicateurs sont regroupes par famille de menace pour rester exploitables.
"""
from __future__ import annotations

import csv
import io
import logging
from collections import defaultdict

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.urlhaus")

# Export recent (CSV) ; necessite l'en-tete Auth-Key depuis octobre 2026.
CSV_URL = "https://urlhaus.abuse.ch/downloads/csv_recent/"
_MAX_PER_GROUP = 200


def _auth_key() -> str | None:
    from core.config import settings
    if settings.abuse_ch_auth_key:
        return settings.abuse_ch_auth_key.get_secret_value()
    return None


def collect() -> int:
    source = get("urlhaus")
    key = _auth_key()
    if not key:
        logger.warning("URLhaus ignore : ABUSE_CH_AUTH_KEY absente "
                       "(cle gratuite sur https://auth.abuse.ch/).")
        base.record_source(source, docs=0, notes="ignore : Auth-Key abuse.ch absente")
        return 0

    text = base.fetch_text(CSV_URL, timeout=120, headers={"Auth-Key": key})
    (base.raw_dir(source) / "csv_recent.csv").write_text(text, encoding="utf-8")

    rows = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    reader = csv.reader(rows)
    by_threat: dict[str, list[dict]] = defaultdict(list)
    for row in reader:
        # id,dateadded,url,url_status,last_online,threat,tags,urlhaus_link,reporter
        if len(row) < 7:
            continue
        by_threat[row[5] or "inconnu"].append(
            {"url": row[2], "status": row[3], "tags": row[6], "added": row[1]})

    written = 0
    for threat, iocs in by_threat.items():
        shown = iocs[:_MAX_PER_GROUP]
        lines = [f"**URLhaus — menace : {threat}**\n",
                 f"- Indicateurs : {len(iocs)} (regroupes, {len(shown)} listes)",
                 f"- Type : URLs de distribution de malware", "",
                 "## URLs malveillantes (metadonnees)"]
        for i in shown:
            lines.append(f"- {i['url']} — statut {i['status']}, tags {i['tags']}, ajoute {i['added'][:10]}")
        doc = base.write_doc(source, f"urlhaus-{threat}", f"URLhaus : {threat}",
                             "\n".join(lines), url=source.homepage,
                             extra_meta={"threat": threat, "iocs": len(iocs)})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{sum(len(v) for v in by_threat.values())} URLs IOC")
    logger.info("URLhaus : %d familles de menace ecrites", written)
    return written
