"""Connecteur MITRE CAPEC : patterns d'attaque communs (XML zippe).

Produit un document markdown par pattern d'attaque : description, severite,
prerequis, etapes d'execution, mitigations, faiblesses liees.
"""
from __future__ import annotations

import logging
from xml.etree import ElementTree as ET

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.capec")

CAPEC_XML_URL = "https://capec.mitre.org/data/xml/capec_latest.xml"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return " ".join("".join(el.itertext()).split())


def _find(parent: ET.Element, name: str) -> ET.Element | None:
    for child in parent.iter():
        if _local(child.tag) == name:
            return child
    return None


def _findall(parent: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in parent.iter() if _local(c.tag) == name]


def collect() -> int:
    source = get("capec")
    xml_path = base.raw_dir(source) / "capec_latest.xml"
    base.download(CAPEC_XML_URL, xml_path, timeout=180)

    root = ET.parse(xml_path).getroot()
    version = root.get("Version", "")

    written = 0
    for ap in root.iter():
        if _local(ap.tag) != "Attack_Pattern":
            continue
        pid = ap.get("ID", "")
        name = ap.get("Name", "")
        if not pid:
            continue
        status = ap.get("Status", "")
        likelihood = _text(_find(ap, "Likelihood_Of_Attack"))
        severity = _text(_find(ap, "Typical_Severity"))
        desc = _text(_find(ap, "Description"))

        prereqs = [_text(p) for p in _findall(_find(ap, "Prerequisites") or ET.Element("x"), "Prerequisite")]

        steps = []
        flow = _find(ap, "Execution_Flow")
        if flow is not None:
            for step in _findall(flow, "Attack_Step"):
                phase = _text(_find(step, "Phase"))
                d = _text(_find(step, "Description"))
                if d:
                    steps.append(f"- [{phase}] {d}" if phase else f"- {d}")

        mitigations = [_text(m) for m in _findall(_find(ap, "Mitigations") or ET.Element("x"), "Mitigation")]

        parts = [f"**CAPEC-{pid} — {name}**\n",
                 f"- Probabilite d'attaque : {likelihood or 'n/a'}   "
                 f"Severite typique : {severity or 'n/a'}   Statut : {status}", ""]
        if desc:
            parts.append("## Description\n" + desc)
        if prereqs:
            parts.append("\n## Prerequis\n" + "\n".join(f"- {p}" for p in prereqs if p))
        if steps:
            parts.append("\n## Etapes d'execution\n" + "\n".join(steps[:15]))
        if mitigations:
            parts.append("\n## Mitigations\n" + "\n".join(f"- {m}" for m in mitigations if m))

        url = f"https://capec.mitre.org/data/definitions/{pid}.html"
        doc = base.write_doc(source, f"CAPEC-{pid}-{name}", f"CAPEC-{pid} : {name}",
                             "\n".join(parts), url=url, version=version,
                             extra_meta={"capec": f"CAPEC-{pid}"})
        if doc:
            written += 1

    base.record_source(source, docs=written, version=version,
                       notes=f"{written} patterns d'attaque CAPEC ecrits")
    logger.info("CAPEC : %d patterns ecrits (version %s)", written, version)
    return written
