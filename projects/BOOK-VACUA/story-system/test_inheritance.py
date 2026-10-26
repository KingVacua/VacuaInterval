import tempfile
import unittest
from pathlib import Path
from inherit_sources import snapshot, blob

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.main = Path(self.tmp.name) / "main"
        self.work = Path(self.tmp.name) / "work"
        self.put(self.main, "canon/BRAIN.md", "## Law\nRules\n## Index\nNames\n## BOOK-VACUA\nOPEN\n## OTHER\nFORBIDDEN_CONTENT\n")
        self.put(self.main, "canon/BOOK-VACUA-TRUSTED-INJECTIONS.md", "Operational")
        self.put(self.main, "projects/BOOK-VACUA/WORKING-BIBLE.md", "Status: OPEN")
        self.put(self.work, "BOOK_VACUA_SESSION_ANCHOR.md", "Anchor")
        self.put(self.work, "Book_of_Vacua_Perplexity_Session_Instructions.md", "Instructions")
    def tearDown(self): self.tmp.cleanup()
    def put(self, root, name, content):
        path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(content.encode())
    def test_projection(self): self.assertNotIn("FORBIDDEN_CONTENT", str(snapshot(self.main, self.work)))
    def test_status(self): self.assertEqual(snapshot(self.main, self.work)["handoff_status"], "NO_SAVED_HANDOFF")
    def test_new_record_inherited(self):
        self.put(self.work, "projects/BOOK-VACUA/records/new.md", "New proposal")
        self.assertEqual(len(snapshot(self.main, self.work)["sources"]), 6)
    def test_handoff_inherited(self):
        self.put(self.work, "handoffs/BOOK-VACUA/one.md", "Synthetic handoff")
        self.assertEqual(snapshot(self.main, self.work)["handoff_status"], "AVAILABLE")
    def test_unrelated_project_excluded(self):
        self.put(self.work, "projects/OTHER/secret.md", "FORBIDDEN_CONTENT")
        self.assertNotIn("FORBIDDEN_CONTENT", str(snapshot(self.main, self.work)))
    def test_missing_source_fails(self):
        (self.main / "canon/BRAIN.md").unlink()
        with self.assertRaises(ValueError): snapshot(self.main, self.work)
    def test_symlink_denied(self):
        p = self.main / "canon/BRAIN.md"; p.unlink()
        p.symlink_to(self.main / "canon/BOOK-VACUA-TRUSTED-INJECTIONS.md")
        with self.assertRaises(ValueError): snapshot(self.main, self.work)
    def test_revision_refresh(self):
        first = snapshot(self.main, self.work)
        self.put(self.main, "projects/BOOK-VACUA/WORKING-BIBLE.md", "Status: OPEN; new working material")
        self.assertNotEqual(first["manifest"], snapshot(self.main, self.work)["manifest"])
    def test_selected_content_hash(self):
        for source in snapshot(self.main, self.work)["sources"].values():
            self.assertEqual(blob(source["content"].encode()), source["blob_sha"])

if __name__ == "__main__": unittest.main()
