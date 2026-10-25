import hashlib
import hmac
import json
from pathlib import Path
import tempfile
import unittest
from graphic_novel.intake_auth import IntakeRejected, SQLiteReplayGuard, verify_input
from graphic_novel.runtime import accept_input

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name)/'replay.sqlite')
        self.guard = SQLiteReplayGuard(self.path)
        self.keys = {'test-key':{'secret':b'x'*32,'project_id':'BOOK-GRAPHIC','principal':'test-source'}}
        self.raw = json.dumps({'event_id':'event-1','event_type':'scene.input','schema_version':1,'payload':{'text':'test only'}}).encode()

    def tearDown(self):
        self.guard.close()
        self.tmp.cleanup()

    def headers(self, nonce='abcdefghijklmnop', timestamp='1000', raw=None, project='BOOK-GRAPHIC'):
        raw = self.raw if raw is None else raw
        message = ('intake-v1\ntest-key\n'+project+'\n'+timestamp+'\n'+nonce+'\n').encode()+raw
        return {'x-key-id':'test-key','x-project-id':project,'x-timestamp':timestamp,'x-nonce':nonce,'x-signature':hmac.new(b'x'*32,message,hashlib.sha256).hexdigest()}

    def test_valid_runtime(self):
        result = accept_input(self.raw,self.headers(),keys=self.keys,guard=self.guard,now=1000)
        self.assertEqual(result['verification_status'],'verified_not_persisted')
        self.assertEqual(result['authority_claim'],'proposed')

    def test_tampered_body(self):
        with self.assertRaises(IntakeRejected):
            verify_input(self.raw+b' ',self.headers(),self.keys,self.guard,now=1000)

    def test_wrong_project(self):
        with self.assertRaises(IntakeRejected):
            verify_input(self.raw,self.headers(project='OTHER'),self.keys,self.guard,now=1000)

    def test_expired_and_future(self):
        for timestamp in ('1','2000'):
            with self.assertRaises(IntakeRejected):
                verify_input(self.raw,self.headers(timestamp=timestamp),self.keys,self.guard,now=1000)

    def test_replay_persists(self):
        verify_input(self.raw,self.headers(),self.keys,self.guard,now=1000)
        self.guard.close()
        self.guard = SQLiteReplayGuard(self.path)
        with self.assertRaises(IntakeRejected):
            verify_input(self.raw,self.headers(),self.keys,self.guard,now=1000)

    def test_rate_limit(self):
        verify_input(self.raw,self.headers(),self.keys,self.guard,now=1000,rate_limit=1)
        with self.assertRaises(IntakeRejected):
            verify_input(self.raw,self.headers(nonce='abcdefghijklmnop2'),self.keys,self.guard,now=1000,rate_limit=1)

    def test_size_limit(self):
        with self.assertRaises(IntakeRejected):
            verify_input(self.raw,self.headers(),self.keys,self.guard,now=1000,max_bytes=1)

    def test_duplicate_json_keys(self):
        raw = b'{"event_id":"one","event_id":"two"}'
        with self.assertRaises(IntakeRejected):
            verify_input(raw,self.headers(raw=raw),self.keys,self.guard,now=1000)

    def test_cannot_assert_approval(self):
        body = json.loads(self.raw)
        body['authority_claim'] = 'approved'
        raw = json.dumps(body).encode()
        with self.assertRaises(IntakeRejected):
            verify_input(raw,self.headers(raw=raw),self.keys,self.guard,now=1000)
