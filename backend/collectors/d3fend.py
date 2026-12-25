"""Connecteur MITRE D3FEND : contre-mesures defensives (ontologie JSON-LD).

Produit un document par technique defensive D3FEND : definition, identifiant,
techniques ATT&CK contrees, faiblesses CWE liees.
"""
from __future__ import annotations

import json
import logging

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.d3fend")

JSON_URL = "https://d3fend.mitre.org/ontologies/d3fend.json"


def _val(v) -> str:
    """Normalise une valeur JSON-LD (str, {'@value':..}, liste) en texte."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return str(v.get("@value", ""))
    if isinstance(v, list):
        return "; ".join(_val(x) for x in v if _val(x))
    return str(v)


def collect() -> int:
    source = get("d3fend")
    raw_path = base.raw_dir(source) / "d3fend.json"
    base.download(JSON_URL, raw_path, timeout=120)

    data = json.loads(raw_path.read_text(encoding="utf-8"))
    graph = data.get("@graph", [])

    written = 0
    for o in graph:
        did = _val(o.get("d3f:d3fend-id"))
        if not did:
            continue
        label = _val(o.get("rdfs:label"))
        definition = _val(o.get("d3f:definition"))
        if not definition:
            continue
        attack = _val(o.get("d3f:attack-id"))
        cwe = _val(o.get("d3f:cwe-id"))
        synonyms = _val(o.get("d3f:synonym"))

        parts = [f"**{did} — {label}**\n"]
        if synonyms:
            parts.append(f"- Synonymes : {synonyms}")
        if attack:
            parts.append(f"- Contre les techniques ATT&CK : {attack}")
        if cwe:
            parts.append(f"- Faiblesses CWE liees : {cwe}")
        parts.append("\n## Definition\n" + definition)

        url = f"https://d3fend.mitre.org/technique/{did}/"
        doc = base.write_doc(source, f"{did}-{label}", f"D3FEND {did} : {label}",
                             "\n".join(parts), url=url, extra_meta={"d3fend_id": did})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{written} techniques defensives")
    logger.info("D3FEND : %d techniques defensives ecrites", written)
    return written
