"""Envelope encryption (AES-256-GCM).

Each blob gets its own random data key, wrapped by a master key. The caller's context string (the
storage key, or the user id for MFA secrets) is authenticated, so a ciphertext moved to another
record fails to decrypt.

Layout: b"AIP1" | len(key_id) | key_id | nonce(12) | wrapped key(48) | nonce(12) | ciphertext
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

MAGIC = b"AIP1"


class DecryptionError(Exception):
    pass


def encrypt(plaintext: bytes, context: str) -> bytes:
    key_id, master = next(iter(get_settings().master_key_ring().items()))
    aad = context.encode()
    data_key = AESGCM.generate_key(bit_length=256)
    wrap_nonce, nonce = os.urandom(12), os.urandom(12)
    wrapped = AESGCM(master).encrypt(wrap_nonce, data_key, aad)
    kid = key_id.encode()
    return b"".join(
        [
            MAGIC,
            bytes([len(kid)]),
            kid,
            wrap_nonce,
            wrapped,
            nonce,
            AESGCM(data_key).encrypt(nonce, plaintext, aad),
        ]
    )


def decrypt(blob: bytes, context: str) -> bytes:
    if blob[:4] != MAGIC:
        raise DecryptionError("not an encrypted blob")
    pos = 5 + blob[4]
    key_id = blob[5:pos].decode()
    master = get_settings().master_key_ring().get(key_id)
    if master is None:
        raise DecryptionError(f"master key {key_id!r} is not configured")
    aad = context.encode()
    try:
        data_key = AESGCM(master).decrypt(blob[pos : pos + 12], blob[pos + 12 : pos + 60], aad)
        return AESGCM(data_key).decrypt(blob[pos + 60 : pos + 72], blob[pos + 72 :], aad)
    except InvalidTag as exc:
        raise DecryptionError("ciphertext failed authentication") from exc
