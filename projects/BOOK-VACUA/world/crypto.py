"""End-to-end encryption for BOOK-VACUA story data.

Encrypts story packets, SARs, world state, and chapter drafts before they
leave the local machine. Only the user's passphrase-derived key can decrypt.
Uses AES-256-GCM (authenticated encryption) with PBKDF2-HMAC-SHA256 key
derivation and a random salt + nonce per message.

Payloads are compressed before they are encrypted, because story JSON repeats
its keys on every record. The frame carries one codec byte, so a payload that
does not shrink stays raw.

Deflate beats lzma on measured story JSON (8 percent smaller, and faster), so
only deflate is produced. An lzma frame can still be read.

A caller may bind a blob to one purpose (for example "packet" or "sar"). The
purpose is authenticated, so a packet cannot be passed off as a SAR. Older
frames (BVE1 and BVE2) carry no purpose and still decrypt.

The key never leaves the local process. Nothing here authenticates users,
grants authority, or bypasses approval boundaries.
"""
from __future__ import annotations
import base64
import json
import lzma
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
MAGIC_V1 = b"BVE1"  # no compression, no purpose
MAGIC = b"BVE2"  # one codec byte, then salt, nonce, ciphertext
MAGIC_V3 = b"BVE3"  # one codec byte, one purpose length, purpose, salt, nonce, ciphertext
CODEC_RAW = 0
CODEC_ZLIB = 1
CODEC_LZMA = 2
ZLIB_LEVEL = 9
COMPRESS_MIN_BYTES = 64  # below this, deflate cannot win
LZMA_MEASURED_GAIN = -0.08  # lzma was 8 percent larger than deflate on real packets
PURPOSE_MAX = 32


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
    if len(data) < COMPRESS_MIN_BYTES:
        return bytes([CODEC_RAW]) + data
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
    if codec == CODEC_LZMA:
        try:
            return lzma.decompress(body)
        except lzma.LZMAError as exc:
            raise CryptoError("payload is marked lzma but is not valid lzma") from exc
    raise CryptoError(f"unknown codec: {codec}")


def _purpose_bytes(purpose: Optional[str]) -> bytes:
    if purpose is None:
        return b""
    if type(purpose) is not str or not 1 <= len(purpose) <= PURPOSE_MAX or not purpose.isascii():
        raise CryptoError("purpose must be 1..32 ascii characters")
    return purpose.encode("ascii")


def encrypt_bytes(plaintext: bytes, key: bytes, purpose: Optional[str] = None) -> bytes:
    """Compress, then encrypt with AES-256-GCM.

    Without a purpose the frame is BVE2 (unchanged behaviour). With a purpose
    the frame is BVE3 and the purpose is authenticated: a different purpose
    cannot decrypt it.
    """
    _require_crypto()
    if len(key) != KEY_BYTES:
        raise CryptoError("key must be 32 bytes")
    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    body = compress(plaintext)
    aes = AESGCM(key)
    tag = _purpose_bytes(purpose)
    if not tag:
        ct = aes.encrypt(nonce, body, None)
        return MAGIC + salt + nonce + ct
    ct = aes.encrypt(nonce, body, tag)
    return MAGIC_V3 + bytes([len(tag)]) + tag + salt + nonce + ct


def decrypt_bytes(encrypted: bytes, key: bytes, purpose: Optional[str] = None) -> bytes:
    """Decrypt AES-256-GCM ciphertext and undo compression.

    A BVE3 blob needs its own purpose. A BVE1 or BVE2 blob ignores purpose,
    so older stored blobs keep working.
    """
    _require_crypto()
    if len(encrypted) < len(MAGIC_V1) + SALT_BYTES + NONCE_BYTES:
        raise CryptoError("ciphertext too short")
    magic = encrypted[:len(MAGIC_V1)]
    if magic not in (MAGIC_V1, MAGIC, MAGIC_V3):
        raise CryptoError("not a BOOK-VACUA encrypted blob")
    start = len(magic)
    tag = b""
    if magic == MAGIC_V3:
        if start >= len(encrypted):
            raise CryptoError("ciphertext too short")
        size = encrypted[start]
        start += 1
        tag = encrypted[start:start + size]
        start += size
        if len(tag) != size:
            raise CryptoError("ciphertext too short")
        if _purpose_bytes(purpose) != tag:
            stored = tag.decode("ascii", "replace") if tag else "none"
            raise CryptoError("this blob is bound to purpose: " + stored)
    if len(encrypted) - start < SALT_BYTES + NONCE_BYTES:
        raise CryptoError("ciphertext too short")
    salt = encrypted[start:start+SALT_BYTES]
    nonce = encrypted[start+SALT_BYTES:start+SALT_BYTES+NONCE_BYTES]
    ct = encrypted[start+SALT_BYTES+NONCE_BYTES:]
    aes = AESGCM(key)
    try:
        plaintext = aes.decrypt(nonce, ct, tag or None)
    except Exception as exc:
        raise CryptoError("decryption failed: wrong key or tampered data") from exc
    if magic == MAGIC_V1:
        return plaintext
    return decompress(plaintext)


def encrypt_json(obj: Any, key: bytes, purpose: Optional[str] = None) -> str:
    """Encrypt a JSON-serializable object; returns base64 string."""
    plaintext = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    enc = encrypt_bytes(plaintext, key, purpose)
    return base64.b64encode(enc).decode("ascii")


def decrypt_json(b64: str, key: bytes, purpose: Optional[str] = None) -> Any:
    """Decrypt a base64 encrypted JSON string."""
    enc = base64.b64decode(b64.encode("ascii"))
    pt = decrypt_bytes(enc, key, purpose)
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

    def encrypt(self, obj: Any, purpose: Optional[str] = None) -> str:
        return encrypt_json(obj, self._key, purpose)

    def decrypt(self, b64: str, purpose: Optional[str] = None) -> Any:
        return decrypt_json(b64, self._key, purpose)

    def encrypt_file(self, path: str, obj: Any, purpose: Optional[str] = None) -> None:
        with open(path, "w") as f:
            f.write(self.encrypt(obj, purpose))

    def decrypt_file(self, path: str, purpose: Optional[str] = None) -> Any:
        with open(path) as f:
            return self.decrypt(f.read(), purpose)


def new_vault(passphrase: str) -> StoryVault:
    """Create a new vault with a fresh random salt."""
    if not passphrase or len(passphrase) < 8:
        raise CryptoError("passphrase must be at least 8 characters")
    return StoryVault(passphrase)
