"""End-to-end encryption tests."""
import os, tempfile, unittest
from world.crypto import (CryptoError, StoryVault, decrypt_bytes, decrypt_json,
                          derive_key, encrypt_bytes, encrypt_json, new_vault)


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


if __name__ == "__main__":
    unittest.main()
