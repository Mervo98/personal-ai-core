"""Catalogue des sources de connaissances cyber (publiques, licences libres/ouvertes).

Chaque entree declare l'identite, la licence et la page officielle d'une source.
Les connecteurs s'y referent. Les sources lourdes de type capture reseau (CIC-IDS,
CTU-13) ou binaires de malware ne sont PAS ici : ce sont des datasets d'entrainement
ML, pas de la connaissance texte pour le RAG.
"""
from collectors.base import Source

SOURCES: dict[str, Source] = {
    "mitre_attack": Source(
        key="mitre_attack",
        name="MITRE ATT&CK (Enterprise)",
        license="MITRE ATT&CK Terms of Use (gratuit, attribution)",
        homepage="https://attack.mitre.org/",
        description="Tactiques, techniques et procedures adverses (TTP).",
    ),
    "cisa_kev": Source(
        key="cisa_kev",
        name="CISA Known Exploited Vulnerabilities (KEV)",
        license="CISA / domaine public (US Gov)",
        homepage="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        description="Vulnerabilites activement exploitees dans la nature.",
    ),
    "cwe": Source(
        key="cwe",
        name="MITRE CWE (Common Weakness Enumeration)",
        license="MITRE CWE Terms of Use (gratuit, attribution)",
        homepage="https://cwe.mitre.org/",
        description="Catalogue des types de faiblesses logicielles.",
    ),
    "capec": Source(
        key="capec",
        name="MITRE CAPEC (Common Attack Pattern Enumeration)",
        license="MITRE CAPEC Terms of Use (gratuit, attribution)",
        homepage="https://capec.mitre.org/",
        description="Patterns d'attaque communs.",
    ),
}


def get(key: str) -> Source:
    if key not in SOURCES:
        raise KeyError(f"Source inconnue : {key}. Disponibles : {', '.join(SOURCES)}")
    return SOURCES[key]
