"""HMAC verification for GitHub webhook deliveries (X-Hub-Signature-256)."""
import hashlib
import hmac


def verify_signature(secret: bytes, body: bytes, header: str | None) -> bool:
    """True only if header == sha256=HMAC(secret, raw body); constant-time compare."""
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode())
