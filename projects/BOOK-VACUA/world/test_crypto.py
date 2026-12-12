"""End-to-end encryption tests, including the compression frame."""
import base64, json, os, tempfile, unittest
from pathlib import Path
from world.crypto import (CODEC_LZMA, CODEC_RAW, CODEC_ZLIB, MAGIC, MAGIC_V1, MAGIC_V3,
                          NONCE_BYTES, SALT_BYTES,
                          CryptoError, StoryVault, compress, decrypt_bytes,
                          decrypt_json, decompress, derive_key, encrypt_bytes,
                          encrypt_json, new_vault)


class CryptoTests(unittest.TestCase):
    def test_derive_key_length_and_determinism(self):
        salt = os.urandom(16)
        k1 = derive_key("passphrase-123", salt, iterations=1000)
        k2 = derive_key("passphrase-123", salt, iterations=1000)
        self.assertEqual(len(k1), 32)
        self.assertEqual(k1, k2)
        k3 = derive_key("different", salt, iterations=1000)
        self.assertNotEqual(k1, k3)

    def test_short_passphrase_rejected(self):
        with self.assertRaises(CryptoError):
            derive_key("short", os.urandom(16), iterations=100)

    def test_bad_salt_rejected(self):
        with self.assertRaises(CryptoError):
            derive_key("passphrase-123", b"tooshort", iterations=100)

    def test_encrypt_decrypt_roundtrip(self):
        key = os.urandom(32)
        pt = b"secret story content"
        ct = encrypt_bytes(pt, key)
        self.assertNotEqual(pt, ct)
        self.assertEqual(decrypt_bytes(ct, key), pt)

    def test_wrong_key_fails(self):
        key = os.urandom(32)
        wrong = os.urandom(32)
        ct = encrypt_bytes(b"data", key)
        with self.assertRaises(CryptoError):
            decrypt_bytes(ct, wrong)

    def test_tampered_ciphertext_fails(self):
        key = os.urandom(32)
        ct = bytearray(encrypt_bytes(b"data", key))
        ct[-1] ^= 0xFF
        with self.assertRaises(CryptoError):
            decrypt_bytes(bytes(ct), key)

    def test_truncated_ciphertext_fails(self):
        key = os.urandom(32)
        ct = encrypt_bytes(b"data", key)[:10]
        with self.assertRaises(CryptoError):
            decrypt_bytes(ct, key)

    def test_wrong_magic_fails(self):
        key = os.urandom(32)
        with self.assertRaises(CryptoError):
            decrypt_bytes(b"XXXX" + os.urandom(40), key)

    def test_wrong_key_length_fails(self):
        with self.assertRaises(CryptoError):
            encrypt_bytes(b"x", b"short")

    def test_json_roundtrip(self):
        key = os.urandom(32)
        obj = {"story": "chapter", "tick": 5, "nested": {"a": [1, 2, 3]}}
        enc = encrypt_json(obj, key)
        self.assertIsInstance(enc, str)
        self.assertEqual(decrypt_json(enc, key), obj)

    def test_vault_roundtrip_and_salt(self):
        v = new_vault("my-passphrase-123")
        obj = {"secret": "vacua story"}
        enc = v.encrypt(obj)
        self.assertEqual(v.decrypt(enc), obj)
        self.assertIsInstance(v.salt_b64, str)

    def test_vault_file_roundtrip(self):
        v = new_vault("my-passphrase-123")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "story.enc")
            v.encrypt_file(path, {"chapter": 1, "content": "text"})
            self.assertEqual(v.decrypt_file(path), {"chapter": 1, "content": "text"})

    def test_unique_nonce_per_encryption(self):
        key = os.urandom(32)
        ct1 = encrypt_bytes(b"same", key)
        ct2 = encrypt_bytes(b"same", key)
        self.assertNotEqual(ct1, ct2)  # different salt+nonce each time


class CompressionTests(unittest.TestCase):
    LENS = {"lens": "biology_ecology", "pass": True, "missing": [],
            "notes": "presence of fields, not semantic validity"}

    def packet(self, records=40):
        """A story packet shaped like the real one: many records, same keys."""
        return {"packet": {"chapter": 7, "reviews": [dict(self.LENS) for _ in range(records)],
                            "world": {"tick": 31, "facts": {"vacua_location": "restaurant"}}}}

    def test_repetitive_packet_shrinks_before_encryption(self):
        key = os.urandom(32)
        obj = self.packet()
        raw = len(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())
        blob = encrypt_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode(), key)
        self.assertEqual(decrypt_bytes(blob, key), json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())
        self.assertEqual(blob[:len(MAGIC)], MAGIC)
        self.assertLess(len(blob), raw, "compressed frame should be smaller than the raw JSON")

    def test_small_payload_stays_raw(self):
        key = os.urandom(32)
        self.assertEqual(compress(b"tiny")[0], CODEC_RAW, "a payload under the limit must stay raw")
        blob = encrypt_bytes(b"tiny", key)
        self.assertEqual(decrypt_bytes(blob, key), b"tiny")

    def test_old_v1_blob_still_decrypts(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key = os.urandom(32)
        salt, nonce = os.urandom(SALT_BYTES), os.urandom(NONCE_BYTES)
        plaintext = b'{"chapter":1,"content":"uncompressed"}'
        legacy = MAGIC_V1 + salt + nonce + AESGCM(key).encrypt(nonce, plaintext, None)
        self.assertEqual(decrypt_bytes(legacy, key), plaintext)

    def test_decompress_rejects_unknown_codec(self):
        with self.assertRaises(CryptoError):
            decompress(bytes([9, 1, 2, 3]))
        with self.assertRaises(CryptoError):
            decompress(b"")

    def test_compress_roundtrip_is_exact(self):
        data = (b"vacua:" * 200) + b"\x00\xff"
        self.assertEqual(decompress(compress(data)), data)


class PurposeTests(unittest.TestCase):
    """A blob bound to one purpose cannot be opened as another."""

    def test_purpose_roundtrip(self):
        key = os.urandom(32)
        blob = encrypt_bytes(b"a story packet", key, "packet")
        self.assertEqual(blob[:len(MAGIC_V3)], MAGIC_V3)
        self.assertEqual(decrypt_bytes(blob, key, "packet"), b"a story packet")

    def test_wrong_purpose_refused(self):
        key = os.urandom(32)
        blob = encrypt_bytes(b"packet", key, "packet")
        with self.assertRaises(CryptoError):
            decrypt_bytes(blob, key, "sar")
        with self.assertRaises(CryptoError):
            decrypt_bytes(blob, key)
        self.assertIn("purpose: packet", str(_captured(blob, key, "sar")))

    def test_legacy_blob_ignores_purpose(self):
        key = os.urandom(32)
        blob = encrypt_bytes(b"legacy", key)  # BVE2: no purpose recorded
        self.assertEqual(decrypt_bytes(blob, key, "packet"), b"legacy")

    def test_purpose_format_checked(self):
        key = os.urandom(32)
        with self.assertRaises(CryptoError):
            encrypt_bytes(b"x", key, "")
        with self.assertRaises(CryptoError):
            encrypt_bytes(b"x", key, "x" * 33)

    def test_large_payload_is_compressed(self):
        data = b"lens-record:" * 5000
        frame = compress(data)
        self.assertIn(frame[0], (CODEC_ZLIB, CODEC_LZMA))
        self.assertLess(len(frame), len(data))
        self.assertEqual(decompress(frame), data)

    def test_lzma_frame_roundtrip(self):
        import lzma
        data = b"packet:" * 4000
        frame = bytes([CODEC_LZMA]) + lzma.compress(data, preset=6)
        self.assertEqual(decompress(frame), data)
        with self.assertRaises(CryptoError):
            decompress(bytes([CODEC_LZMA]) + b"not lzma")


def _captured(blob, key, purpose):
    try:
        decrypt_bytes(blob, key, purpose)
    except CryptoError as exc:
        return exc
    return CryptoError("no error")


class FixtureTests(unittest.TestCase):
    """Stored blobs from older frames must keep opening, or the format broke."""

    folder = Path(__file__).with_name("fixtures")

    def open(self, name, purpose=None):
        import hashlib
        data = json.loads((self.folder / name).read_text(encoding="utf-8"))
        plain = decrypt_bytes(base64.b64decode(data["blob_b64"]),
                              bytes.fromhex(data["key_hex"]), purpose)
        self.assertEqual(hashlib.sha256(plain).hexdigest(), data["plaintext_sha256"])
        return plain

    def test_v1_fixture_still_decrypts(self):
        self.assertIn(b"legacy v1 payload", self.open("legacy-v1.json"))

    def test_v1_fixture_ignores_purpose(self):
        self.assertIn(b"kept", self.open("legacy-v1.json", "packet"))

    def test_v2_fixture_still_decrypts(self):
        self.assertIn(b"biology_ecology", self.open("v2-compressed.json"))


if __name__ == "__main__":
    unittest.main()
