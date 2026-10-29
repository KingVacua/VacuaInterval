"""Synthetic, read-only properties for the Brain/Bible structural validator."""
import os
from pathlib import Path
import sys
import unittest
from hypothesis import example, given, settings, strategies as st
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import document_checks as validator

settings.register_profile("book_ci", max_examples=100, derandomize=True, database=None, deadline=None, print_blob=True)
settings.register_profile("book_explore", max_examples=500, derandomize=False, database=None, deadline=None, print_blob=True)
settings.load_profile(os.environ.get("BOOK_PROPERTY_PROFILE", "book_ci"))
TEXT = st.text(alphabet=st.characters(categories=("L", "N", "P", "S")), max_size=64)
IDS = st.integers(min_value=1, max_value=9999)
FIELDS = ("project", "role", "what", "where", "how", "overlap-with", "hybrid-element", "source-project", "vacua-ref", "status")

def patch(number, text="fixture", status="OPEN"):
    values=("BOOK-VACUA", "Scribe", "Evidence "+text, validator.BIBLE, "ADD", "none", "none", "THIS", "synthetic fixture only", status)
    return "\n### BOOK-VACUA-%04d\n" % number + "".join(k+": "+v+"\n" for k,v in zip(FIELDS,values))

def brain(records=(), metadata=None, index=None):
    ids=", ".join("BOOK-VACUA-%04d (OPEN)" % number for number,body in records) or "none"
    meta={"status":"SEALED", "facts":"none", "patches":ids if index is None else index, "conflicts":"none", "retired":"none"}
    meta.update(metadata or {})
    return "# SYNTHETIC BRAIN\n\n## BOOK-VACUA\n" + "".join(k+": "+v+"\n" for k,v in meta.items()) + "".join(body for number,body in records) + "\n## OTHER\nunchanged\n"

def codes(old,new,old_bible="fixture bible\n",new_bible="fixture bible\n"):
    return {f["code"] for f in validator.inspect(old,new,old_bible,new_bible) if f["severity"]=="error"}

class DocumentProperties(unittest.TestCase):
    @given(IDS, TEXT)
    @example(11, "é — 王")
    def test_valid_append(self, number, text):
        self.assertFalse(codes(brain(),brain(((number,patch(number,text)),))))

    @given(IDS, TEXT)
    def test_unchanged(self, number, text):
        doc=brain(((number,patch(number,text)),))
        self.assertFalse(codes(doc,doc))

    @given(IDS, TEXT)
    def test_parent_edit(self, number, text):
        old=brain(((number,patch(number,text)),))
        new=brain(((number,patch(number,text+"!")),))
        self.assertIn("PARENT_CHANGED",codes(old,new))

    @given(TEXT)
    def test_outside_scope(self, text):
        self.assertIn("SCOPE_CHANGE",codes(brain(),brain().replace("# SYNTHETIC BRAIN", "# MODIFIED "+text)))

    @given(TEXT)
    def test_bible_rewrite(self, text):
        self.assertIn("BIBLE_REWRITE",codes(brain(),brain(),"ORIGINAL\n"+text,"REPLACEMENT\n"+text))

    @given(TEXT)
    def test_bible_append(self, text):
        self.assertFalse(codes(brain(),brain(),"ORIGINAL\n","ORIGINAL\n"+text))

    @given(IDS, TEXT)
    def test_duplicate_ids(self, number, text):
        record=(number,patch(number,text))
        self.assertIn("ID_COLLISION",codes(brain(),brain((record,record))))

    @given(IDS, TEXT, st.sampled_from(FIELDS))
    def test_duplicate_fields(self, number, text, field):
        body=patch(number,text)+field+": duplicate\n"
        self.assertIn("INVALID_FIELDS",codes(brain(),brain(((number,body),))))

    @given(IDS, TEXT, st.sampled_from(FIELDS))
    def test_missing_field(self, number, text, field):
        body="".join(line for line in patch(number,text).splitlines(keepends=True) if not line.startswith(field+":"))
        self.assertIn("INVALID_FIELDS",codes(brain(),brain(((number,body),))))

    @given(IDS, TEXT, st.sampled_from(("LOCKED","RETIRED")))
    def test_promotion(self, number, text, status):
        self.assertIn("PROMOTION_GATE",codes(brain(),brain(((number,patch(number,text,status)),))))

    @given(IDS, TEXT)
    def test_cross_project(self, number, text):
        body=patch(number,text).replace("source-project: THIS", "source-project: UNAUTHORIZED")
        self.assertIn("CROSS_PROJECT_REVIEW",codes(brain(),brain(((number,body),))))

    @given(IDS, TEXT)
    def test_unknown_patch_field(self, number, text):
        body=patch(number,text)+"x-unreviewed: "+text+"\n"
        self.assertTrue(codes(brain(),brain(((number,body),))), "Unknown patch field must block; known gap on audited validator")

    @given(st.sampled_from((("status","LOCKED"),("facts","asserted canon"),("retired","BOOK-VACUA-0011"))))
    def test_authority_metadata(self, change):
        key,value=change
        records=((11,patch(11)),)
        self.assertTrue(codes(brain(records),brain(records,metadata={key:value})), "Unauthorized metadata transition must block; known gap")

    @given(IDS)
    def test_index_consistency(self, number):
        records=((number,patch(number)),)
        self.assertTrue(codes(brain(records),brain(records,index="none")), "Missing actual record from index must block; known gap")

    @given(IDS, TEXT)
    def test_determinism(self, number, text):
        old=brain();new=brain(((number,patch(number,text)),))
        self.assertEqual(validator.inspect(old,new,"b","b"),validator.inspect(old,new,"b","b"))

    @given(st.sampled_from(("missing","duplicate")))
    def test_invalid_boundary(self, mutation):
        doc=brain()
        bad=doc.replace("## BOOK-VACUA", "## MISSING") if mutation=="missing" else doc.replace("## BOOK-VACUA", "## BOOK-VACUA\n\n## BOOK-VACUA")
        with self.assertRaises(ValueError): validator.inspect(doc,bad,"b","b")

if __name__=="__main__": unittest.main(verbosity=2)
