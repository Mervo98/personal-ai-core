import base64

import pytest

from core.crypto import Cipher, CryptoError, EncryptedValue, build_aad, decode_key, generate_key


@pytest.fixture
def cipher():
    return Cipher({1: decode_key(generate_key())}, 1)


def test_roundtrip(cipher):
    aad = build_aad("user-1", "openai.api_key")
    value = cipher.encrypt("valeur sensible", aad)
    assert cipher.decrypt(value, aad) == "valeur sensible".encode()
    assert b"valeur sensible" not in value.ciphertext


def test_nonce_is_random(cipher):
    aad = build_aad("u")
    assert cipher.encrypt("x", aad).nonce != cipher.encrypt("x", aad).nonce


def test_wrong_aad_rejected(cipher):
    value = cipher.encrypt("x", build_aad("user-1", "a"))
    with pytest.raises(CryptoError):
        cipher.decrypt(value, build_aad("user-2", "a"))


def test_tampered_ciphertext_rejected(cipher):
    aad = build_aad("u")
    v = cipher.encrypt("x", aad)
    tampered = EncryptedValue(bytes([v.ciphertext[0] ^ 1]) + v.ciphertext[1:], v.nonce, v.key_version)
    with pytest.raises(CryptoError):
        cipher.decrypt(tampered, aad)


def test_unknown_key_version_rejected(cipher):
    v = cipher.encrypt("x", b"")
    with pytest.raises(CryptoError):
        cipher.decrypt(EncryptedValue(v.ciphertext, v.nonce, 99), b"")


def test_key_must_be_32_bytes():
    with pytest.raises(CryptoError):
        decode_key(base64.urlsafe_b64encode(b"court").decode())
    with pytest.raises(CryptoError):
        decode_key("pas du base64 !!")


def test_old_key_still_decrypts_after_rotation():
    k1, k2 = decode_key(generate_key()), decode_key(generate_key())
    old = Cipher({1: k1}, 1).encrypt("x", b"a")
    rotated = Cipher({1: k1, 2: k2}, 2)
    assert rotated.decrypt(old, b"a") == b"x"
    assert rotated.encrypt("x", b"a").key_version == 2


def test_repr_hides_content(cipher):
    v = cipher.encrypt("secret", b"")
    assert "secret" not in repr(v) and v.ciphertext.hex() not in repr(v)
