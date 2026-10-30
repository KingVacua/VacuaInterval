"""Deterministic regression checks for the strict document policy."""
import random
import re
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import document_checks as v

class Fixture:
    def patch(self):
        values={'project':'BOOK-VACUA','role':'Scribe','what':'Reference','where':'projects/BOOK-VACUA/WORKING-BIBLE.md','how':'ADD','overlap-with':'none','hybrid-element':'none','source-project':'THIS','vacua-ref':'synthetic fixture only','status':'OPEN'}
        return '\n### BOOK-VACUA-0011\n'+''.join(k+': '+value+'\n' for k,value in values.items())
    def brain(self,patch=''):
        ids=re.findall(r'^### (BOOK-VACUA-[0-9]{4,})',patch,re.M)
        index=', '.join(ident+' (OPEN)' for ident in ids) or 'none'
        return '# BRAIN\n\n## BOOK-VACUA\nstatus: SEALED\nfacts: none\npatches: '+index+'\nconflicts: none\nretired: none\n'+patch+'\n## OTHER\nunchanged\n'

class ValidationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.fixture=Fixture();self.body=self.fixture.patch();self.base=self.fixture.brain(self.body)
    def errors(self,new,old=None):
        return {f['code'] for f in v.inspect(old or self.base,new,'bible','bible') if f['severity']=='error'}
    def test_authority_metadata(self):
        for old,new in [('status: SEALED','status: LOCKED'),('facts: none','facts: asserted'),('retired: none','retired: BOOK-VACUA-0011'),('conflicts: none','conflicts: resolved')]:
            with self.subTest(field=old): self.assertIn('METADATA_AUTHORITY_CHANGE',self.errors(self.base.replace(old,new,1)))
    def test_unknown_fields(self):
        for i in range(25):
            with self.subTest(i=i): self.assertIn('INVALID_FIELDS',self.errors(self.fixture.brain(self.body+'x-'+chr(97+i)+': unreviewed\n')))
    def test_missing_metadata(self): self.assertIn('INVALID_METADATA',self.errors(self.base.replace('facts: none\n','',1)))
    def test_duplicate_metadata(self): self.assertIn('INVALID_METADATA',self.errors(self.base.replace('facts: none','facts: none\nfacts: none',1)))
    def test_unknown_metadata(self): self.assertIn('INVALID_METADATA',self.errors(self.base.replace('facts: none','facts: none\nx-unreviewed: yes',1)))
    def test_index_missing_record(self): self.assertIn('PATCH_INDEX_MISMATCH',self.errors(self.base.replace('patches: BOOK-VACUA-0011 (OPEN)','patches: none',1)))
    def test_index_extra_record(self): self.assertIn('PATCH_INDEX_MISMATCH',self.errors(self.base.replace('patches: BOOK-VACUA-0011 (OPEN)','patches: BOOK-VACUA-0011 (OPEN), BOOK-VACUA-0012 (OPEN)',1)))
    def test_index_duplicate_record(self): self.assertIn('PATCH_INDEX_MISMATCH',self.errors(self.base.replace('patches: BOOK-VACUA-0011 (OPEN)','patches: BOOK-VACUA-0011 (OPEN), BOOK-VACUA-0011 (OPEN)',1)))
    def test_index_wrong_status(self): self.assertIn('PATCH_INDEX_MISMATCH',self.errors(self.base.replace('patches: BOOK-VACUA-0011 (OPEN)','patches: BOOK-VACUA-0011 (LOCKED)',1)))
    def test_heading_preserved(self): self.assertIn('PARENT_CHANGED',self.errors(self.base.replace('### BOOK-VACUA-0011','### BOOK-VACUA-0011 changed',1)))
    def test_unparsed_patch_text(self): self.assertIn('UNPARSED_PATCH_TEXT',self.errors(self.fixture.brain(self.body+'unparsed statement\n'),self.fixture.brain()))
    def test_unparsed_metadata(self): self.assertIn('INVALID_METADATA',self.errors(self.base.replace('facts: none','facts: none\nunparsed statement',1)))
    def test_parent_order(self):
        second=self.body.replace('0011','0012');old=self.fixture.brain(self.body+second)
        self.assertIn('PARENT_ORDER_CHANGED',self.errors(self.fixture.brain(second+self.body),old))
    def test_insert_before_parent(self):
        second=self.body.replace('0011','0012')
        self.assertIn('PARENT_ORDER_CHANGED',self.errors(self.fixture.brain(second+self.body)))
    def test_valid_unicode_additions(self):
        rng=random.Random(20261030)
        for i in range(100):
            value=''.join(rng.choice('abcé王—Ω012!') for _ in range(32))
            body=self.body.replace('what: Reference','what: '+value)
            with self.subTest(i=i): self.assertFalse(self.errors(self.fixture.brain(body),self.fixture.brain()))
    def test_document_type(self):
        with self.assertRaises(ValueError):v.inspect(None,self.base,'b','b')
    def test_document_size(self):
        with self.assertRaises(ValueError):v.inspect(self.base,self.base,'b','x'*2000001)
    def test_unchanged(self): self.assertFalse(self.errors(self.base))
    def test_valid_deepening(self): self.assertFalse(self.errors(self.fixture.brain(self.body+self.body.replace('0011','0012').replace('how: ADD','how: DEEPEN'))))
    def test_no_automatic_write_claim(self):
        findings=v.inspect(self.base,self.base.replace('facts: none','facts: asserted',1),'b','b')
        self.assertTrue(findings);self.assertTrue(all(x['automatic_write'] is False for x in findings))

if __name__=='__main__':unittest.main()
