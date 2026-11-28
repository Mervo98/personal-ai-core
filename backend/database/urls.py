"""Manipulation des URL de connexion sans jamais les exposer."""
from sqlalchemy.engine import URL, make_url


def to_sqlalchemy_url(raw: str) -> URL:
    """Normalise une URL PostgreSQL vers le pilote psycopg 3."""
    url = make_url(raw)
    if url.drivername in ("postgres", "postgresql", "postgresql+psycopg2"):
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise ValueError(f"Pilote non supporté : {url.drivername}")
    return url


def describe(url: URL) -> str:
    """Représentation sûre pour les messages d'erreur : rôle@base, sans mot de passe ni hôte."""
    return f"{url.username or '?'}@{url.database or '?'}"
