"""Connecteur MITRE ATT&CK Enterprise (bundle STIX 2.1).

Produit un document markdown par technique (et sous-technique) : description,
tactiques, plateformes, detection, mitigations liees, references.
"""
from __future__ import annotations

import json
import logging

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.attack")

STIX_URL = ("https://raw.githubusercontent.com/mitre-attack/attack-stix-data/"
            "master/enterprise-attack/enterprise-attack.json")


def _ext_id(obj: dict) -> tuple[str, str]:
    """Retourne (identifiant ATT&CK, url) depuis external_references."""
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("external_id", ""), ref.get("url", "")
    return "", ""


def collect() -> int:
    source = get("mitre_attack")
    raw_path = base.raw_dir(source) / "enterprise-attack.json"
    base.download(STIX_URL, raw_path, timeout=180)

    bundle = json.loads(raw_path.read_text(encoding="utf-8"))
    objects = bundle.get("objects", [])

    # Version du bundle (x_mitre_version sur l'objet collection / marking).
    version = ""
    for o in objects:
        if o.get("type") == "x-mitre-collection":
            version = o.get("x_mitre_version", "")
            break

    # Index des mitigations (course-of-action) et des relations.
    mitigations: dict[str, dict] = {}
    for o in objects:
        if o.get("type") == "course-of-action":
            mitigations[o["id"]] = o
    mitigates: dict[str, list[str]] = {}
    for o in objects:
        if o.get("type") == "relationship" and o.get("relationship_type") == "mitigates":
            mitigates.setdefault(o.get("target_ref", ""), []).append(o.get("source_ref", ""))

    written = 0
    for o in objects:
        if o.get("type") != "attack-pattern" or o.get("revoked") or o.get("x_mitre_deprecated"):
            continue
        tid, url = _ext_id(o)
        if not tid:
            continue
        name = o.get("name", tid)
        tactics = [p.get("phase_name", "") for p in o.get("kill_chain_phases", [])
                   if p.get("kill_chain_name") == "mitre-attack"]
        platforms = o.get("x_mitre_platforms", [])
        detection = o.get("x_mitre_detection", "")
        desc = o.get("description", "")

        linked = [mitigations[m]["name"] for m in mitigates.get(o["id"], []) if m in mitigations]

        parts = [f"**{tid} — {name}**\n"]
        if tactics:
            parts.append(f"- Tactiques : {', '.join(tactics)}")
        if platforms:
            parts.append(f"- Plateformes : {', '.join(platforms)}")
        parts.append("")
        if desc:
            parts.append("## Description\n" + desc)
        if detection:
            parts.append("\n## Detection\n" + detection)
        if linked:
            parts.append("\n## Mitigations\n" + "\n".join(f"- {m}" for m in sorted(set(linked))))

        doc = base.write_doc(source, f"{tid}-{name}", f"ATT&CK {tid} : {name}",
                             "\n".join(parts), url=url, version=version)
        if doc:
            written += 1

    base.record_source(source, docs=written, version=version,
                       notes=f"{len(objects)} objets STIX, {written} techniques ecrites")
    logger.info("ATT&CK : %d techniques ecrites (version %s)", written, version)
    return written
