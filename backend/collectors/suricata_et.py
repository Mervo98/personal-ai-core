"""Connecteur Emerging Threats Open : signatures Suricata (IDS/IPS).

Telecharge l'archive ET Open et produit un document par categorie de regles
(un fichier .rules = une categorie). Pour rester exploitable par le RAG, chaque
document resume : nombre de regles, exemples complets, et la liste des detections
(champ msg) plafonnee. On ne dumpe pas des dizaines de milliers de lignes brutes.
"""
from __future__ import annotations

import logging
import re
import shutil

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.suricata")

TAR_URL = "https://rules.emergingthreats.net/open/suricata-7.0/emerging.rules.tar.gz"

_MSG = re.compile(r'msg:"([^"]+)"')
_MAX_MSGS = 150
_MAX_EXAMPLES = 4


def collect() -> int:
    source = get("suricata_et")
    extract_dir = base.raw_dir(source) / "rules"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=180)

    rule_files = sorted(extract_dir.glob("**/*.rules"))
    written = 0
    for path in rule_files:
        lines = [ln.strip() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()]
        rules = [ln for ln in lines if ln and not ln.startswith("#")]
        if not rules:
            continue
        category = path.stem.replace("emerging-", "").replace("-", " ")
        msgs: list[str] = []
        for r in rules:
            m = _MSG.search(r)
            if m and m.group(1) not in msgs:
                msgs.append(m.group(1))

        parts = [f"**Regles Suricata ET Open — categorie : {category}**\n",
                 f"- Nombre de signatures : {len(rules)}", ""]
        parts.append("## Exemples de signatures\n```\n" + "\n".join(rules[:_MAX_EXAMPLES]) + "\n```")
        if msgs:
            shown = msgs[:_MAX_MSGS]
            parts.append(f"\n## Detections couvertes ({len(msgs)} au total, {len(shown)} listees)\n"
                         + "\n".join(f"- {m}" for m in shown))

        doc = base.write_doc(source, f"suricata-et-{category}",
                             f"Suricata ET Open : {category}", "\n".join(parts),
                             url=source.homepage, extra_meta={"rules": len(rules)})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(rule_files)} categories de regles")
    logger.info("Suricata ET : %d categories ecrites", written)
    return written
