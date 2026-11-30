"""Chiffrement transparent des colonnes sensibles.

Fournit encrypt_field() et decrypt_field() pour les INSERT/SELECT.
L'AAD lie chaque chiffre a son proprietaire, sa table et sa colonne :
un chiffre copie vers une autre ligne, table ou utilisateur ne se
dechiffre pas.
"""
from uuid import UUID

from core.crypto import EncryptedValue, build_aad, cipher_from_settings


def encrypt_field(plaintext: str | bytes, user_id: UUID, table: str, column: str) -> tuple[bytes, bytes, int]:
    """Chiffre une valeur -> (ciphertext, nonce, key_version)."""
    cipher = cipher_from_settings()
    aad = build_aad(user_id, table, column)
    ev = cipher.encrypt(plaintext, aad)
    return ev.ciphertext, ev.nonce, ev.key_version


def decrypt_field(ciphertext: bytes, nonce: bytes, key_version: int,
                  user_id: UUID, table: str, column: str) -> str:
    """Dechiffre une valeur apres SELECT -> texte clair."""
    cipher = cipher_from_settings()
    aad = build_aad(user_id, table, column)
    return cipher.decrypt(EncryptedValue(ciphertext, nonce, key_version), aad).decode("utf-8")
