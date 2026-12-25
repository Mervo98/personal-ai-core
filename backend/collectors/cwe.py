"""Connecteur MITRE CWE : catalogue des faiblesses logicielles (XML zippe).

Produit un document markdown par faiblesse : description, consequences,
mitigations, exemples de detection.
"""
from __future__ import annotations

import io
import logging
import zipfile
from xml.etree import ElementTree as ET

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.cwe")

CWE_ZIP_URL = "https://cwe.mitre.org/data/xml/cwec_latest.xml.zip"


def _local(tag: str) -> str:
    """Nom de balise sans namespace."""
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
    source = get("cwe")
    zip_path = base.raw_dir(source) / "cwec_latest.xml.zip"
    base.download(CWE_ZIP_URL, zip_path, timeout=180)

    with zipfile.ZipFile(zip_path) as zf:
        xml_name = next(n for n in zf.namelist() if n.endswith(".xml"))
        xml_bytes = zf.read(xml_name)
    (base.raw_dir(source) / xml_name).write_bytes(xml_bytes)

    root = ET.parse(io.BytesIO(xml_bytes)).getroot()
    version = root.get("Version", "")

    written = 0
    for w in root.iter():
        if _local(w.tag) != "Weakness":
            continue
        cid = w.get("ID", "")
        name = w.get("Name", "")
        if not cid:
            continue
        abstraction = w.get("Abstraction", "")
        status = w.get("Status", "")

        desc = _text(_find(w, "Description"))
        ext = _text(_find(w, "Extended_Description"))

        consequences = []
        cons_block = _find(w, "Common_Consequences")
        if cons_block is not None:
            for c in _findall(cons_block, "Consequence"):
                scopes = ", ".join(_text(s) for s in _findall(c, "Scope"))
                impacts = ", ".join(_text(s) for s in _findall(c, "Impact"))
                if scopes or impacts:
                    consequences.append(f"- {scopes} : {impacts}")

        mitigations = []
        mit_block = _find(w, "Potential_Mitigations")
        if mit_block is not None:
            for m in _findall(mit_block, "Mitigation"):
                phase = _text(_find(m, "Phase"))
                desc_m = _text(_find(m, "Description"))
                if desc_m:
                    mitigations.append(f"- [{phase}] {desc_m}" if phase else f"- {desc_m}")

        parts = [f"**CWE-{cid} — {name}**\n",
                 f"- Abstraction : {abstraction}   Statut : {status}", ""]
        if desc:
            parts.append("## Description\n" + desc)
        if ext:
            parts.append("\n" + ext)
        if consequences:
            parts.append("\n## Consequences\n" + "\n".join(consequences[:12]))
        if mitigations:
            parts.append("\n## Mitigations\n" + "\n".join(mitigations[:12]))

        url = f"https://cwe.mitre.org/data/definitions/{cid}.html"
        doc = base.write_doc(source, f"CWE-{cid}-{name}", f"CWE-{cid} : {name}",
                             "\n".join(parts), url=url, version=version,
                             extra_meta={"cwe": f"CWE-{cid}"})
        if doc:
            written += 1

    base.record_source(source, docs=written, version=version,
                       notes=f"{written} faiblesses CWE ecrites")
    logger.info("CWE : %d faiblesses ecrites (version %s)", written, version)
    return written
