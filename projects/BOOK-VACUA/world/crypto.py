"""End-to-end encryption for BOOK-VACUA story data.

Encrypts story packets, SARs, world state, and chapter drafts before they
leave the local machine. Only the user's passphrase-derived key can decrypt.
Uses AES-256-GCM (authenticated encryption) with PBKDF2-HMAC-SHA256 key
derivation and a random salt + nonce per message.

Payloads are compressed before they are encrypted, because story JSON repeats
its keys on every record. The frame carries one codec byte, so a payload that
does not shrink stays raw. Old BVE1 blobs (no compression) still decrypt.

The key never leaves the local process. Nothing here authenticates users,
grants authority, or bypasses approval boundaries.
"""
from __future__ import annotations
import base64
import json
import os
import zlib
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
MAGIC_V1 = b"BVE1"  # BOOK-VACUA ENCRYPTED v1: no compression
MAGIC = b"BVE2"  # BOOK-VACUA ENCRYPTED v2: one codec byte, then salt, nonce, ciphertext
CODEC_RAW = 0
CODEC_ZLIB = 1
ZLIB_LEVEL = 9
COMPRESS_MIN_BYTES = 64  # below this, deflate cannot win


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


def compress(data: bytes) -> bytes:
    """Return one codec byte plus the shortest safe body.

    A body that does not shrink stays raw, so small payloads never grow by more
    than the codec byte.
    """
    if len(data) >= COMPRESS_MIN_BYTES:
        packed = zlib.compress(data, ZLIB_LEVEL)
        if len(packed) < len(data):
            return bytes([CODEC_ZLIB]) + packed
    return bytes([CODEC_RAW]) + data


def decompress(frame: bytes) -> bytes:
    """Read the codec byte and return the original bytes."""
    if not frame:
        raise CryptoError("empty payload frame")
    codec, body = frame[0], frame[1:]
    if codec == CODEC_RAW:
        return body
    if codec == CODEC_ZLIB:
        try:
            return zlib.decompress(body)
        except zlib.error as exc:
            raise CryptoError("payload is marked compressed but is not valid deflate") from exc
    raise CryptoError(f"unknown codec: {codec}")


def encrypt_bytes(plaintext: bytes, key: bytes) -> bytes:
    """Compress, then encrypt with AES-256-GCM. Returns MAGIC + codec + salt + nonce + ciphertext."""
    _require_crypto()
    if len(key) != KEY_BYTES:
        raise CryptoError("key must be 32 bytes")
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    aes = AESGCM(key)
    ct = aes.encrypt(nonce, compress(plaintext), None)
    return MAGIC + salt + nonce + ct


def decrypt_bytes(encrypted: bytes, key: bytes) -> bytes:
    """Decrypt AES-256-GCM ciphertext and undo compression. Raises on tamper or wrong key."""
    _require_crypto()
    if len(encrypted) < len(MAGIC_V1) + SALT_BYTES + NONCE_BYTES:
        raise CryptoError("ciphertext too short")
    magic = encrypted[:len(MAGIC_V1)]
    if magic not in (MAGIC_V1, MAGIC):
        raise CryptoError("not a BOOK-VACUA encrypted blob")
    start = len(magic) + SALT_BYTES + NONCE_BYTES
    salt = encrypted[len(magic):len(magic)+SALT_BYTES]
    nonce = encrypted[len(magic)+SALT_BYTES:len(magic)+SALT_BYTES+NONCE_BYTES]
    ct = encrypted[start:]
    aes = AESGCM(key)
    try:
        plaintext = aes.decrypt(nonce, ct, None)
    except Exception as exc:
        raise CryptoError("decryption failed: wrong key or tampered data") from exc
    if magic == MAGIC_V1:
        return plaintext
    return decompress(plaintext)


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
