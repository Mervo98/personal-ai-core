"""Chiffrement applicatif des secrets (ARCHITECTURE.md §5).

AES-256-GCM, nonce aléatoire de 12 octets, données associées (AAD) qui lient
le chiffré à son propriétaire et à son usage : un chiffré copié vers une
autre ligne ou un autre utilisateur ne se déchiffre pas.
La clé ne transite jamais par PostgreSQL (pas de pgp_sym_encrypt côté SQL,
qui exposerait la clé dans les requêtes et les journaux).
"""
import base64
import binascii
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12
KEY_SIZE = 32


class CryptoError(Exception):
    pass


@dataclass(frozen=True)
class EncryptedValue:
    ciphertext: bytes
    nonce: bytes
    key_version: int

    def __repr__(self) -> str:  # ne jamais journaliser le contenu
        return f"EncryptedValue(len={len(self.ciphertext)}, key_version={self.key_version})"


def decode_key(encoded: str) -> bytes:
    try:
        key = base64.urlsafe_b64decode(encoded.encode("ascii"))
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise CryptoError("Clé de chiffrement mal encodée (base64 urlsafe attendu).") from exc
    if len(key) != KEY_SIZE:
        raise CryptoError(f"La clé de chiffrement doit faire {KEY_SIZE} octets.")
    return key


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(KEY_SIZE)).decode("ascii")


def build_aad(*parts: object) -> bytes:
    return "\x1f".join(str(p) for p in parts).encode("utf-8")


class Cipher:
    def __init__(self, keys: dict[int, bytes], current_version: int):
        if current_version not in keys:
            raise CryptoError("La version de clé courante n'a pas de clé associée.")
        self._keys = {v: AESGCM(k) for v, k in keys.items()}
        self._current = current_version

    def __repr__(self) -> str:
        return f"Cipher(versions={sorted(self._keys)}, current={self._current})"

    def encrypt(self, plaintext: str | bytes, aad: bytes) -> EncryptedValue:
        data = plaintext.encode("utf-8") if isinstance(plaintext, str) else plaintext
        nonce = os.urandom(NONCE_SIZE)
        ct = self._keys[self._current].encrypt(nonce, data, aad)
        return EncryptedValue(ciphertext=ct, nonce=nonce, key_version=self._current)

    def decrypt(self, value: EncryptedValue, aad: bytes) -> bytes:
        aes = self._keys.get(value.key_version)
        if aes is None:
            raise CryptoError(f"Version de clé inconnue : {value.key_version}")
        try:
            return aes.decrypt(value.nonce, value.ciphertext, aad)
        except InvalidTag as exc:
            raise CryptoError("Déchiffrement refusé (clé, nonce ou AAD invalide).") from exc


def cipher_from_settings() -> Cipher:
    from core.config import settings

    if settings.data_encryption_key is None:
        raise CryptoError("DATA_ENCRYPTION_KEY n'est pas configurée.")
    key = decode_key(settings.data_encryption_key.get_secret_value())
    version = settings.data_encryption_key_version
    return Cipher({version: key}, version)
