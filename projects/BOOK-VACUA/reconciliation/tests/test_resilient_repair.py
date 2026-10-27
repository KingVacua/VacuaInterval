import base64
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import resilient_repair as h

class HealingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.cwd=os.getcwd();os.chdir(self.tmp.name)
        self.env=patch.dict(os.environ,{},clear=True);self.env.start()
        self.api=h.HealingAPI('fixture-not-a-real-token')
    def tearDown(self):
        self.env.stop();os.chdir(self.cwd);self.tmp.cleanup()
    def test_read_retry(self):
        with patch.object(h.BaseAPI,'call',side_effect=[urllib.error.URLError('temporary'),{'ok':True}]) as call, patch.object(h.time,'sleep'):
            self.assertTrue(self.api.call('git/ref/heads/main')['ok'])
            self.assertEqual(call.call_count,2)
    def test_auth_no_retry(self):
        error=urllib.error.HTTPError('https://example.invalid',403,'forbidden',{},None)
        with patch.object(h.BaseAPI,'call',side_effect=error) as call:
            with self.assertRaises(urllib.error.HTTPError): self.api.call('git/ref/heads/main')
            self.assertEqual(call.call_count,1)
    def test_write_not_retried(self):
        with patch.object(h.BaseAPI,'call',side_effect=TimeoutError()) as call:
            with self.assertRaises(TimeoutError): self.api.call('git/refs/heads/main',{'sha':'c'*40,'force':False},'PATCH')
            self.assertEqual(call.call_count,1)
            self.assertTrue(Path('approved-repair-checkpoint.json').exists())
    def test_recover_saved(self):
        text='approved content';commit='c'*40;base='b'*40
        self.api.plan={'base_commit':base,'changes':[{'path':'canon/BRAIN.md','after_sha256':hashlib.sha256(text.encode()).hexdigest()}]}
        self.api.plan_hash='d'*64
        self.api.state.update(intended_commit=commit,expected_tree='t')
        responses=[{'object':{'sha':commit}},{'tree':{'sha':'t'},'parents':[{'sha':base}]},
                   {'type':'file','encoding':'base64','content':base64.b64encode(text.encode()).decode()}]
        with patch.object(self.api,'call',side_effect=responses):
            self.assertEqual(self.api.recover()['status'],'saved_verified_recovered')
    def test_not_applied(self):
        self.api.plan={'base_commit':'b'*40};self.api.state['intended_commit']='c'*40
        with patch.object(self.api,'call',return_value={'object':{'sha':'b'*40}}):
            self.assertEqual(self.api.recover()['status'],'not_applied_at_check')
    def test_no_attempt(self):
        self.assertEqual(self.api.recover()['status'],'blocked_no_publication_attempt')

if __name__=='__main__':unittest.main()
