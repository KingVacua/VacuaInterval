"""End-to-end encryption for BOOK-VACUA story data.

Encrypts story packets, SARs, world state, and chapter drafts before they
leave the local machine. Only the user's passphrase-derived key can decrypt.
Uses AES-256-GCM (authenticated encryption) with PBKDF2-HMAC-SHA256 key
derivation and a random salt + nonce per message.

The key never leaves the local process. Nothing here authenticates users,
grants authority, or bypasses approval boundaries.
"""
from __future__ import annotations
import base64
import json
import os
from typing import Any, Dict, Optional

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    _HAS_CRYPTO = True
except ImportError:
    _HAS_CRYPTO = False


class CryptoError(ValueError):
    pass


PBKDF2_ITERATIONS = 600_000
SALT_BYTES = 16
NONCE_BYTES = 12
KEY_BYTES = 32
MAGIC = b"BVE1"  # BOOK-VACUA ENCRYPTED v1


def _require_crypto() -> None:
    if not _HAS_CRYPTO:
        raise CryptoError("cryptography package required: pip install cryptography")


def derive_key(passphrase: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    """Derive a 256-bit key from a passphrase using PBKDF2-HMAC-SHA256."""
    if not passphrase or len(passphrase.encode()) < 8:
        raise CryptoError("passphrase must be at least 8 characters")
    if len(salt) != SALT_BYTES:
        raise CryptoError("salt must be 16 bytes")
    import hashlib
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt, iterations, dklen=KEY_BYTES)


def encrypt_bytes(plaintext: bytes, key: bytes) -> bytes:
    """Encrypt bytes with AES-256-GCM. Returns MAGIC + salt + nonce + ciphertext."""
    _require_crypto()
    if len(key) != KEY_BYTES:
        raise CryptoError("key must be 32 bytes")
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    aes = AESGCM(key)
    ct = aes.encrypt(nonce, plaintext, None)
    return MAGIC + salt + nonce + ct


def decrypt_bytes(encrypted: bytes, key: bytes) -> bytes:
    """Decrypt AES-256-GCM ciphertext. Raises on tamper or wrong key."""
    _require_crypto()
    if len(encrypted) < len(MAGIC) + SALT_BYTES + NONCE_BYTES:
        raise CryptoError("ciphertext too short")
    if encrypted[:len(MAGIC)] != MAGIC:
        raise CryptoError("not a BOOK-VACUA encrypted blob")
    salt = encrypted[len(MAGIC):len(MAGIC)+SALT_BYTES]
    nonce = encrypted[len(MAGIC)+SALT_BYTES:len(MAGIC)+SALT_BYTES+NONCE_BYTES]
    ct = encrypted[len(MAGIC)+SALT_BYTES+NONCE_BYTES:]
    aes = AESGCM(key)
    try:
        return aes.decrypt(nonce, ct, None)
    except Exception as exc:
        raise CryptoError("decryption failed: wrong key or tampered data") from exc


def encrypt_json(obj: Any, key: bytes) -> str:
    """Encrypt a JSON-serializable object; returns base64 string."""
    plaintext = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    enc = encrypt_bytes(plaintext, key)
    return base64.b64encode(enc).decode("ascii")


def decrypt_json(b64: str, key: bytes) -> Any:
    """Decrypt a base64 encrypted JSON string."""
    enc = base64.b64decode(b64.encode("ascii"))
    pt = decrypt_bytes(enc, key)
    return json.loads(pt.decode("utf-8"))


class StoryVault:
    """Manages a passphrase-derived key and encrypts/decrypts story objects."""

    def __init__(self, passphrase: str, salt: Optional[bytes] = None):
        self._salt = salt if salt is not None else os.urandom(SALT_BYTES)
        self._key = derive_key(passphrase, self._salt)
        self._salt_b64 = base64.b64encode(self._salt).decode("ascii")

    @property
    def salt_b64(self) -> str:
        """The salt (safe to store alongside ciphertext; not secret)."""
        return self._salt_b64

    def encrypt(self, obj: Any) -> str:
        return encrypt_json(obj, self._key)

    def decrypt(self, b64: str) -> Any:
        return decrypt_json(b64, self._key)

    def encrypt_file(self, path: str, obj: Any) -> None:
        with open(path, "w") as f:
            f.write(self.encrypt(obj))

    def decrypt_file(self, path: str) -> Any:
        with open(path) as f:
            return self.decrypt(f.read())


def new_vault(passphrase: str) -> StoryVault:
    """Create a new vault with a fresh random salt."""
    if not passphrase or len(passphrase) < 8:
        raise CryptoError("passphrase must be at least 8 characters")
    return StoryVault(passphrase)
