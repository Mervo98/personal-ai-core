"""Connecteur CISA KEV : vulnerabilites activement exploitees.

Produit un document markdown par vulnerabilite connue exploitee (CVE, produit,
action requise, echeance, rancongiciel connu).
"""
from __future__ import annotations

import json
import logging

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.kev")

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def collect() -> int:
    source = get("cisa_kev")
    raw_path = base.raw_dir(source) / "known_exploited_vulnerabilities.json"
    base.download(KEV_URL, raw_path, timeout=120)

    data = json.loads(raw_path.read_text(encoding="utf-8"))
    version = data.get("catalogVersion", "")
    vulns = data.get("vulnerabilities", [])

    written = 0
    for v in vulns:
        cve = v.get("cveID", "")
        if not cve:
            continue
        name = v.get("vulnerabilityName", cve)
        parts = [
            f"**{cve} — {name}**\n",
            f"- Editeur : {v.get('vendorProject', '')}",
            f"- Produit : {v.get('product', '')}",
            f"- Ajoute le : {v.get('dateAdded', '')}",
            f"- Echeance correctif : {v.get('dueDate', '')}",
            f"- Utilise par rancongiciel : {v.get('knownRansomwareCampaignUse', 'Unknown')}",
            "",
            "## Description\n" + v.get("shortDescription", ""),
            "\n## Action requise\n" + v.get("requiredAction", ""),
        ]
        notes = v.get("notes", "")
        if notes:
            parts.append("\n## References\n" + notes)

        url = f"https://nvd.nist.gov/vuln/detail/{cve}"
        doc = base.write_doc(source, f"{cve}-{name}", f"KEV {cve} : {name}",
                             "\n".join(parts), url=url, version=version,
                             extra_meta={"cve": cve})
        if doc:
            written += 1

    base.record_source(source, docs=written, version=version,
                       notes=f"{len(vulns)} CVE exploitees, {written} ecrites")
    logger.info("CISA KEV : %d vulnerabilites ecrites (version %s)", written, version)
    return written
