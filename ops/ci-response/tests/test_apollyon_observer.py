import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('observer',ROOT/'apollyon_observer.py')
o=importlib.util.module_from_spec(spec);spec.loader.exec_module(o)

def fake(path):
    if 'pulls?state=' in path:return []
    if '/actions/runs?' in path:return {'workflow_runs':[]}
    if '/check-runs?' in path:return {'check_runs':[{'id':1,'name':'test','status':'queued','conclusion':None},{'id':2,'name':'test','status':'completed','conclusion':'success'}]}
    if '/reviews?' in path:return []
    return {'head':{'sha':'a'*40},'state':'open','draft':True,'merged':False}

class ObserverTests(unittest.TestCase):
    def test_read_only(self):
        r=o.collect(fake);self.assertFalse(r['writes_performed']);self.assertFalse(r['release_approved']);self.assertTrue(all(q['method']=='GET' for q in r['queries']))
    def test_duplicate_checks_preserved(self):self.assertEqual(len(o.collect(fake)['pr19']['check_runs']),2)
    def test_unavailable_not_green(self):
        def fail(path):raise RuntimeError('unavailable')
        r=o.collect(fail);self.assertEqual(r['fetch_state'],'UNKNOWN');self.assertTrue(r['unknowns'])
    def test_head_change_discards_evidence(self):
        count=0
        def moving(path):
            nonlocal count
            if path==o.PATHS['pr19']:
                count+=1;r=fake(path);r['head']['sha']=('a' if count==1 else 'b')*40;return r
            return fake(path)
        r=o.collect(moving);self.assertIsNone(r['pr19']['check_runs']);self.assertEqual(r['fetch_state'],'UNKNOWN')
    def test_summary_does_not_authorize(self):self.assertIn('No release approval is inferred',o.summary(o.collect(fake)))
    def test_bounded_requests(self):self.assertEqual(len(o.collect(fake)['queries']),6)
    def test_names_not_interpolated_into_markdown(self):
        r=o.collect(fake);r['pr19']['check_runs'][0]['name']='![external](https://untrusted.invalid/image)'
        self.assertNotIn('https://untrusted.invalid',o.summary(r))
