"""Connecteur ThreatFox (abuse.ch) : indicateurs de compromission (metadonnees).

Depuis le 21/10/2026, abuse.ch exige une Auth-Key gratuite (compte abuse.ch).
Sans cle (settings.abuse_ch_auth_key), ce connecteur est ignore proprement.
On ne collecte que des metadonnees (IOC, type, famille) — jamais de binaire.
Les indicateurs sont regroupes par famille de malware.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict

import httpx

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.threatfox")

API_URL = "https://threatfox-api.abuse.ch/api/v1/"
_MAX_PER_GROUP = 200


def _auth_key() -> str | None:
    from core.config import settings
    if settings.abuse_ch_auth_key:
        return settings.abuse_ch_auth_key.get_secret_value()
    return None


def collect() -> int:
    source = get("threatfox")
    key = _auth_key()
    if not key:
        logger.warning("ThreatFox ignore : ABUSE_CH_AUTH_KEY absente "
                       "(cle gratuite sur https://auth.abuse.ch/).")
        base.record_source(source, docs=0, notes="ignore : Auth-Key abuse.ch absente")
        return 0

    r = httpx.post(API_URL, json={"query": "get_iocs", "days": 1},
                   headers={"Auth-Key": key, "User-Agent": "CyberAI-KnowledgeCollector/1.0"},
                   timeout=120)
    r.raise_for_status()
    data = r.json()
    (base.raw_dir(source) / "iocs_recent.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8")
    iocs = data.get("data", []) if isinstance(data, dict) else []

    by_malware: dict[str, list[dict]] = defaultdict(list)
    for ioc in iocs:
        by_malware[ioc.get("malware_printable") or "inconnu"].append(ioc)

    written = 0
    for malware, items in by_malware.items():
        shown = items[:_MAX_PER_GROUP]
        lines = [f"**ThreatFox — famille : {malware}**\n",
                 f"- Indicateurs : {len(items)} (regroupes, {len(shown)} listes)", "",
                 "## IOC (type, valeur, confiance)"]
        for i in shown:
            lines.append(f"- [{i.get('ioc_type', '?')}] {i.get('ioc', '')} "
                         f"— confiance {i.get('confidence_level', '?')}%, "
                         f"vu {str(i.get('first_seen', ''))[:10]}")
        doc = base.write_doc(source, f"threatfox-{malware}", f"ThreatFox : {malware}",
                             "\n".join(lines), url=source.homepage,
                             extra_meta={"malware": malware, "iocs": len(items)})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(iocs)} IOC sur 1 jour")
    logger.info("ThreatFox : %d familles ecrites", written)
    return written
