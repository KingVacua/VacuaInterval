import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from approved_repair import parse_plan,text_hash,validate_documents,BRAIN,BIBLE,publish

BRAIN_TEXT = '# BRAIN\n\n## BOOK-VACUA\nstatus: SEALED\nfacts: none\npatches: none\nconflicts: none\nretired: none\n\n## OTHER\nunchanged\n'
class RepairTests(unittest.TestCase):
    def plan(self):
        return {'version':1,'project':'BOOK-VACUA','base_commit':'a'*40,'changes':[{'path':BIBLE,'before_blob':'b'*40,'after_sha256':text_hash('old plus'),'content':'old plus'}]}
    def test_valid(self):
        p=self.plan();raw=json.dumps(p)
        self.assertEqual(parse_plan(raw,text_hash(raw)),p)
        validate_documents(p,{BRAIN:BRAIN_TEXT,BIBLE:'old'},{BRAIN:'c'*40,BIBLE:'b'*40})
    def test_tampered(self):
        with self.assertRaises(ValueError):parse_plan(json.dumps(self.plan()),'0'*64)
    def test_disallowed(self):
        p=self.plan();p['changes'][0]['path']='.github/workflows/evil.yml';raw=json.dumps(p)
        with self.assertRaises(ValueError):parse_plan(raw,text_hash(raw))
    def test_duplicates(self):
        p=self.plan();p['changes']*=2;raw=json.dumps(p)
        with self.assertRaises(ValueError):parse_plan(raw,text_hash(raw))
    def test_stale_blob(self):
        with self.assertRaises(ValueError):validate_documents(self.plan(),{BRAIN:BRAIN_TEXT,BIBLE:'old'},{BRAIN:'c'*40,BIBLE:'d'*40})
    def test_rewrite_blocked(self):
        p=self.plan();p['changes'][0]['content']='replacement'
        with self.assertRaises(ValueError):validate_documents(p,{BRAIN:BRAIN_TEXT,BIBLE:'old'},{BRAIN:'c'*40,BIBLE:'b'*40})
    def test_stale_base_no_writes(self):
        class Fake:
            def call(self,path,data=None,method=None):
                assert data is None
                return {'object':{'sha':'d'*40}}
        with self.assertRaises(ValueError):publish(Fake(),self.plan(),'hash',{BRAIN:BRAIN_TEXT,BIBLE:'old'},{BRAIN:'c'*40,BIBLE:'b'*40})

if __name__=='__main__':unittest.main()
