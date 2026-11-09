"""Boundary tests load just SAR/drivers; no network or repository credentials."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest

HERE = Path(__file__).resolve().parent

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value

s = module('boundary_sar', HERE/'sar.py')
d = module('boundary_drivers', HERE/'drivers.py')

class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.driver = d.LocalFS(str(self.root))
        self.record = s.SAR('record-1', 'session-1', '0', 'event', ['vacua'], 'An OPEN proposal.', user_approved=False)

    def test_roundtrip(self):
        path = self.record.save(self.driver)
        self.assertEqual(s.load_sar(path,self.driver).to_dict(), self.record.to_dict())
    def test_approval_types(self):
        for value in ('false', 'true', 0, 1, None, [], {}):
            with self.subTest(value=value), self.assertRaises(s.SALError):
                s.SAR.from_dict(dict(self.record.to_dict(), user_approved=value))
    def test_bad_identifiers(self):
        for key in ('sar_id','session_id'):
            for value in ('../escape','a/b','a\\b','.','..','', 'a'*129):
                with self.subTest(key=key,value=value), self.assertRaises(s.SALError):
                    s.SAR.from_dict(dict(self.record.to_dict(), **{key:value}))
    def test_fields_and_revision_types(self):
        for update in ({'extra':True},{'base_ledger_rev':0},{'base_ledger_rev':''},{'entities':'vacua'},{'entities':['vacua','vacua']}):
            with self.subTest(update=update), self.assertRaises(s.SALError):
                s.SAR.from_dict(dict(self.record.to_dict(), **update))
    def test_missing_required(self):
        value=self.record.to_dict(); del value['base_ledger_rev']
        with self.assertRaises(s.SALError): s.SAR.from_dict(value)
    def test_invalid_hash(self):
        with self.assertRaises(s.SALError): s.SAR.from_dict(dict(self.record.to_dict(),content_hash='a'*64))
    def test_duplicate_json(self):
        with self.assertRaises(s.SALError): s.strict_json('{"x":1,"x":2}')
    def test_nonfinite_json(self):
        with self.assertRaises(s.SALError): s.strict_json('{"x":NaN}')
    def test_oversize(self):
        record=s.SAR('record-2','session-1','0','event',['vacua'],'x'*65536)
        with self.assertRaises(s.SALError): record.save(self.driver)
    def test_path_identity_mismatch(self):
        path='storyflow/inbox/other/record-1.json'
        self.driver.write_atomic(path,json.dumps(self.record.to_dict()))
        with self.assertRaises(s.SALError): s.load_sar(path,self.driver)
    def test_envelope_collision(self):
        self.record.save(self.driver)
        other=s.SAR.from_dict(dict(self.record.to_dict(),origin='user',user_approved=True))
        with self.assertRaises(s.SALError): other.save(self.driver)
    def test_revision_authority_denied(self):
        record=s.SAR('rev-1','session-1','0','revision',['vacua'],'Proposed edit.',supersedes='bov-record-1',changes={'status':'LOCKED'})
        with self.assertRaises(s.SALError): record.validate()
    def test_valid_revision(self):
        record=s.SAR('rev-1','session-1','0','revision',['vacua'],'Proposed edit.',supersedes='bov-record-1',changes={'content':'edited','time_anchor':{'thread':'main','confidence':'high'}})
        record.validate()
    def test_driver_traversal(self):
        for path in ('../x','/tmp/x','a/../b','a//b','a/./b','a\\b'):
            with self.subTest(path=path), self.assertRaises(ValueError): self.driver.write_atomic(path,'bad')
    def test_parent_symlink(self):
        with tempfile.TemporaryDirectory() as outside:
            (self.root/'linked').symlink_to(outside,target_is_directory=True)
            with self.assertRaises(ValueError): self.driver.write_atomic('linked/x','bad')
            self.assertFalse((Path(outside)/'x').exists())
    def test_leaf_symlink(self):
        (self.root/'target').write_text('safe')
        (self.root/'link').symlink_to(self.root/'target')
        with self.assertRaises(ValueError): self.driver.read('link')
        with self.assertRaises(ValueError): self.driver.write_atomic('link','bad')
        self.assertEqual((self.root/'target').read_text(),'safe')
    def test_once_concurrent(self):
        def attempt(text):
            try: self.driver.write_once('inbox/one',text); return True
            except FileExistsError: return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            values=list(pool.map(attempt,['a','b']))
        self.assertEqual(sum(values),1)
        self.assertIn(self.driver.read('inbox/one'),('a','b'))
    def test_identical_concurrent_sar(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            paths=list(pool.map(lambda _: self.record.save(self.driver),range(2)))
        self.assertEqual(paths[0],paths[1])
    def test_no_temporary_files(self):
        self.record.save(self.driver)
        self.assertEqual(list(self.root.rglob('.tmp-*')),[])

if __name__=='__main__': unittest.main(verbosity=2)
