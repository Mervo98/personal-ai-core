"""Connecteur Feodo Tracker (abuse.ch) : IPs de C2 de botnets (public, sans cle).

Regroupe les indicateurs par famille de malware : un document par famille listant
les serveurs de commande et controle connus (IP, port, pays, statut).
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.feodo")

JSON_URL = "https://feodotracker.abuse.ch/downloads/ipblocklist.json"


def collect() -> int:
    source = get("feodo_tracker")
    raw_path = base.raw_dir(source) / "ipblocklist.json"
    base.download(JSON_URL, raw_path, timeout=60)
    entries = json.loads(raw_path.read_text(encoding="utf-8"))

    by_malware: dict[str, list[dict]] = defaultdict(list)
    for e in entries:
        by_malware[e.get("malware") or "Inconnu"].append(e)

    written = 0
    for malware, iocs in by_malware.items():
        lines = [f"**C2 de botnet — {malware}**\n",
                 f"- Indicateurs actifs : {len(iocs)}",
                 f"- Type : serveurs de commande et controle (C2)", "",
                 "## Serveurs C2 (IP:port, pays, statut, vu le)"]
        for i in sorted(iocs, key=lambda x: x.get("last_online") or "", reverse=True):
            lines.append(f"- {i.get('ip_address')}:{i.get('port')} "
                         f"({i.get('country', '?')}, AS{i.get('as_number', '?')} {i.get('as_name', '')}) "
                         f"— {i.get('status', '?')}, premier vu {i.get('first_seen', '?')[:10]}")
        doc = base.write_doc(source, f"feodo-{malware}", f"Feodo Tracker : C2 {malware}",
                             "\n".join(lines), url=source.homepage,
                             extra_meta={"malware": malware, "iocs": len(iocs)})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(entries)} IPs C2, {written} familles")
    logger.info("Feodo Tracker : %d familles de C2 ecrites", written)
    return written
