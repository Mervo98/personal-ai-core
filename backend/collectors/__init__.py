"""Collecte automatisee de connaissances cyber depuis des sources publiques autorisees.

Chaque connecteur telecharge une source, conserve l'original, et produit des
documents markdown normalises (provenance, licence, date, version) prets a etre
indexes dans le RAG via cli.ingest.add_document.

Regles : uniquement des donnees textuelles/structurees publiques. Aucun binaire
de malware, aucun secret, aucune donnee personnelle, aucune execution.
"""
