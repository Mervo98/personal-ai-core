"""Connecteur SigmaHQ : regles de detection generiques (YAML).

Telecharge l'archive du depot et produit un document par regle de detection :
titre, description, source de log, niveau, techniques ATT&CK, logique de detection.
"""
from __future__ import annotations

import logging
import shutil

import yaml

from collectors import base
from collectors.catalog import get

logger = logging.getLogger("personal_ai_core.collectors.sigma")

TAR_URL = "https://github.com/SigmaHQ/sigma/archive/refs/heads/master.tar.gz"


def _fmt_detection(detection: dict) -> str:
    try:
        return yaml.safe_dump(detection, sort_keys=False, allow_unicode=True, default_flow_style=False).strip()
    except Exception:  # noqa: BLE001
        return str(detection)


def collect() -> int:
    source = get("sigma")
    extract_dir = base.raw_dir(source) / "repo"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    base.download_tar(TAR_URL, extract_dir, timeout=240)

    rule_files = sorted(p for p in extract_dir.glob("*/rules/**/*.yml"))
    written = 0
    for path in rule_files:
        try:
            doc_yaml = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace"))
        except yaml.YAMLError:
            continue
        if not isinstance(doc_yaml, dict) or "detection" not in doc_yaml:
            continue
        title = doc_yaml.get("title", path.stem)
        rid = doc_yaml.get("id", "")
        desc = doc_yaml.get("description", "")
        level = doc_yaml.get("level", "")
        status = doc_yaml.get("status", "")
        logsource = doc_yaml.get("logsource", {})
        tags = doc_yaml.get("tags", [])
        attack_tags = [t for t in tags if isinstance(t, str) and t.startswith("attack.")]

        ls = ", ".join(f"{k}={v}" for k, v in logsource.items()) if isinstance(logsource, dict) else str(logsource)
        parts = [f"**Regle Sigma : {title}**\n",
                 f"- Niveau : {level or 'n/a'}   Statut : {status or 'n/a'}",
                 f"- Source de log : {ls or 'n/a'}"]
        if attack_tags:
            parts.append(f"- ATT&CK : {', '.join(attack_tags)}")
        parts.append("")
        if desc:
            parts.append("## Description\n" + desc)
        parts.append("\n## Logique de detection\n```yaml\n" + _fmt_detection(doc_yaml["detection"]) + "\n```")

        slug = f"sigma-{rid or title}"
        doc = base.write_doc(source, slug, f"Sigma : {title}", "\n".join(parts),
                             url="https://github.com/SigmaHQ/sigma",
                             extra_meta={"sigma_id": rid, "level": level, "attack": attack_tags})
        if doc:
            written += 1

    base.record_source(source, docs=written, notes=f"{len(rule_files)} fichiers de regles")
    logger.info("Sigma : %d regles ecrites", written)
    return written
