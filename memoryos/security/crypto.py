from __future__ import annotations

import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC_HEADER = b"MEMOSENC01"  # 10 bytes versioned encrypted package header
SALT_LEN = 16
NONCE_LEN = 12


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_bytes(plaintext: bytes, passphrase: str) -> bytes:
    """Encrypt payload with AES-256-GCM + Scrypt KDF (authenticated encryption)."""
    if not passphrase:
        raise ValueError("加密口令不能为空")
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    key = _derive_key(passphrase, salt)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, MAGIC_HEADER)
    return MAGIC_HEADER + salt + nonce + ciphertext


def decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    """Decrypt and authenticate AES-256-GCM payload; raises on tamper or wrong passphrase."""
    if len(blob) < len(MAGIC_HEADER) + SALT_LEN + NONCE_LEN + 16:
        raise ValueError("加密文件损坏或长度异常")
    if blob[: len(MAGIC_HEADER)] != MAGIC_HEADER:
        raise ValueError("无效的 MemoryOS 加密包头部标识")
    offset = len(MAGIC_HEADER)
    salt = blob[offset : offset + SALT_LEN]
    offset += SALT_LEN
    nonce = blob[offset : offset + NONCE_LEN]
    offset += NONCE_LEN
    ciphertext = blob[offset:]
    key = _derive_key(passphrase, salt)
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, MAGIC_HEADER)
