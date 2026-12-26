"""Catalogue des sources de connaissances cyber (publiques, licences libres/ouvertes).

category : offensive | defensive | detection | response | threat_intel | reference

Les sources lourdes de type capture reseau (CIC-IDS, CTU-13) et les binaires de
malware ne sont PAS ici : datasets d'entrainement ML, pas de la connaissance texte.
"""
from collectors.base import Source

SOURCES: dict[str, Source] = {
    # --- Offensif (TTP et patterns d'attaque, usage autorise) -------------------
    "mitre_attack": Source(
        key="mitre_attack", name="MITRE ATT&CK (Enterprise)",
        license="MITRE ATT&CK Terms of Use (gratuit, attribution)",
        homepage="https://attack.mitre.org/", category="offensive",
        description="Tactiques, techniques et procedures adverses (TTP)."),
    "capec": Source(
        key="capec", name="MITRE CAPEC (Common Attack Pattern Enumeration)",
        license="MITRE CAPEC Terms of Use (gratuit, attribution)",
        homepage="https://capec.mitre.org/", category="offensive",
        description="Patterns d'attaque communs."),
    "payloads_all_the_things": Source(
        key="payloads_all_the_things", name="PayloadsAllTheThings",
        license="MIT",
        homepage="https://github.com/swisskyrepo/PayloadsAllTheThings",
        category="offensive",
        description="Payloads modernes d'exploitation (SQLi, XSS, SSRF, SSTI, bypass WAF...)."),
    "hacktricks": Source(
        key="hacktricks", name="HackTricks",
        license="CC BY-NC-SA 4.0 (attribution, non-commercial)",
        homepage="https://book.hacktricks.xyz/",
        category="offensive",
        description="Methodologies de pentest detaillees et a jour."),

    # --- Defensif (faiblesses, contre-mesures, bonnes pratiques) ----------------
    "cwe": Source(
        key="cwe", name="MITRE CWE (Common Weakness Enumeration)",
        license="MITRE CWE Terms of Use (gratuit, attribution)",
        homepage="https://cwe.mitre.org/", category="defensive",
        description="Catalogue des types de faiblesses logicielles."),
    "d3fend": Source(
        key="d3fend", name="MITRE D3FEND",
        license="MITRE D3FEND Terms of Use (gratuit, attribution)",
        homepage="https://d3fend.mitre.org/", category="defensive",
        description="Contre-mesures defensives (knowledge graph)."),
    "owasp_cheatsheets": Source(
        key="owasp_cheatsheets", name="OWASP Cheat Sheet Series",
        license="CC BY-SA 4.0",
        homepage="https://cheatsheetseries.owasp.org/", category="defensive",
        description="Guides pratiques de securisation applicative."),

    # --- Detection (regles IDS/IPS, SIEM) ---------------------------------------
    "sigma": Source(
        key="sigma", name="SigmaHQ (regles de detection)",
        license="Detection Rule License (DRL 1.1)",
        homepage="https://github.com/SigmaHQ/sigma", category="detection",
        description="Regles de detection SIEM generiques."),
    "suricata_et": Source(
        key="suricata_et", name="Emerging Threats Open (regles Suricata)",
        license="Emerging Threats Open (BSD-like)",
        homepage="https://rules.emergingthreats.net/", category="detection",
        description="Signatures IDS/IPS Suricata, regroupees par categorie."),
    "zeek": Source(
        key="zeek", name="Zeek (documentation detection reseau)",
        license="BSD-3-Clause",
        homepage="https://docs.zeek.org/", category="detection",
        description="Concepts et framework de detection reseau Zeek."),

    # --- Threat intelligence / reponse a incident -------------------------------
    "cisa_kev": Source(
        key="cisa_kev", name="CISA Known Exploited Vulnerabilities (KEV)",
        license="CISA / domaine public (US Gov)",
        homepage="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        category="threat_intel",
        description="Vulnerabilites activement exploitees dans la nature."),
    "cisa_advisories": Source(
        key="cisa_advisories", name="CISA Cybersecurity Advisories",
        license="CISA / domaine public (US Gov)",
        homepage="https://www.cisa.gov/news-events/cybersecurity-advisories",
        category="response",
        description="Alertes et avis de securite CISA."),
    "cert_fr": Source(
        key="cert_fr", name="CERT-FR (ANSSI)",
        license="CERT-FR / Etalab (Licence Ouverte)",
        homepage="https://www.cert.ssi.gouv.fr/", category="response",
        description="Avis et alertes de securite du CERT-FR."),
    "feodo_tracker": Source(
        key="feodo_tracker", name="Feodo Tracker (abuse.ch)",
        license="CC0 (domaine public)",
        homepage="https://feodotracker.abuse.ch/", category="threat_intel",
        description="IOC : IPs de C2 de botnets (Emotet, Dridex, QakBot...)."),
    "urlhaus": Source(
        key="urlhaus", name="URLhaus (abuse.ch)",
        license="CC0 (domaine public) — Auth-Key abuse.ch requise",
        homepage="https://urlhaus.abuse.ch/", category="threat_intel",
        description="IOC : URLs de distribution de malware (metadonnees)."),
    "threatfox": Source(
        key="threatfox", name="ThreatFox (abuse.ch)",
        license="CC0 (domaine public) — Auth-Key abuse.ch requise",
        homepage="https://threatfox.abuse.ch/", category="threat_intel",
        description="IOC : indicateurs de compromission (metadonnees)."),
}


def get(key: str) -> Source:
    if key not in SOURCES:
        raise KeyError(f"Source inconnue : {key}. Disponibles : {', '.join(SOURCES)}")
    return SOURCES[key]
