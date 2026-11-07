"""Synthetic GitHub transport tests; no credentials, network, dispatch or merge."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import approved_repair as core
import propose_repair_pr as pr
BASE='1'*40
BT='2'*40
NT='3'*40
HEAD='4'*40
BRAIN='# BRAIN\n\n## BOOK-VACUA\nstatus: SEALED\nfacts: none\npatches: none\nconflicts: none\nretired: none\n\n## OTHER\nunchanged\n'
DOCS={core.BRAIN:BRAIN,core.BIBLE:'base\n'}
BLOBS={p:pr.blob_sha(v) for p,v in DOCS.items()}

def make_plan(content='base\nApproved addendum.\n'):
 return {'version':1,'project':'BOOK-VACUA','base_commit':BASE,'changes':[
  {'path':core.BIBLE,'before_blob':BLOBS[core.BIBLE],
   'after_sha256':core.text_hash(content),'content':content}]}

def raw_plan(plan):
 raw=json.dumps(plan);return raw,core.text_hash(raw)

class Fake:
 def __init__(self,plan,digest):
  self.plan=plan;self.digest=digest;self.branch='book-vacua/repair/'+BASE+'/'+digest
  self.head=None;self.pr=False;self.current=BASE;self.writes=[];self.loss=None
  self.extra=False;self.truncated=False;self.closed=False;self.bad_content=False
  self.bad_pr=False;self.drift_on_commit=False;self.parents=[BASE]
 def call(self,path,data=None):
  if data is not None:
   if path not in {'git/blobs','git/trees','git/commits','git/refs','pulls'}:
    raise AssertionError('Forbidden write '+path)
   self.writes.append(path)
   if path=='git/blobs':result={'sha':pr.blob_sha(data['content'])}
   elif path=='git/trees':result={'sha':NT}
   elif path=='git/commits':
    result={'sha':HEAD}
    if self.drift_on_commit:self.current='9'*40
   elif path=='git/refs':
    if data['ref']!='refs/heads/'+self.branch:raise AssertionError('Wrong ref')
    self.head=data['sha'];result={}
   else:self.pr=True;result={'number':1}
   if self.loss==path:self.loss=None;raise TimeoutError('Synthetic lost response')
   return result
  if path=='git/ref/heads/main':return {'object':{'sha':self.current}}
  if path=='git/ref/heads/'+self.branch:
   if self.head is None:raise urllib.error.HTTPError('fake',404,'not found',{},None)
   return {'ref':'refs/heads/'+self.branch,'object':{'type':'commit','sha':self.head}}
  if path=='git/commits/'+BASE:return {'tree':{'sha':BT}}
  if path.startswith('git/commits/'):
   if path!='git/commits/'+HEAD:raise pr.Blocked('Unknown commit')
   return {'tree':{'sha':NT},'parents':[{'sha':x} for x in self.parents],
           'message':'Propose BOOK-VACUA repair '+self.digest}
  if path.startswith('git/trees/'):
   values={p:('blob','100644',b) for p,b in BLOBS.items()}
   if NT in path:
    for c in self.plan['changes']:values[c['path']]=('blob','100644',pr.blob_sha(c['content']))
    if self.extra:values['unexpected.txt']=('blob','100644','5'*40)
   return {'truncated':self.truncated,'tree':[{'path':p,'type':v[0],'mode':v[1],'sha':v[2]} for p,v in values.items()]}
  if path.startswith('git/blobs/'):
   c=next(c for c in self.plan['changes'] if pr.blob_sha(c['content'])==path.split('/')[-1])
   content=b'incorrect' if self.bad_content else c['content'].encode()
   return {'encoding':'base64','content':base64.b64encode(content).decode()}
  if path.startswith('pulls?'):return [{'number':1}] if self.pr else []
  if path=='pulls/1':return {'state':'closed' if self.closed else 'open','merged':False,
   'base':{'ref':'main','repo':{'full_name':core.REPO}},
   'head':{'ref':self.branch,'sha':'9'*40 if self.bad_pr else self.head,'repo':{'full_name':core.REPO}},
   'html_url':'https://github.com/'+core.REPO+'/pull/1'}
  raise AssertionError('Unexpected read '+path)

class ProposalTests(unittest.TestCase):
 def setUp(self):
  self.cwd=os.getcwd();self.tmp=tempfile.TemporaryDirectory();os.chdir(self.tmp.name)
  self.plan=make_plan();self.raw,self.digest=raw_plan(self.plan);self.fake=Fake(self.plan,self.digest)
 def tearDown(self):os.chdir(self.cwd);self.tmp.cleanup()
 def run_proposal(self):return pr.propose(self.fake,self.raw,self.digest,DOCS,BLOBS)
 def change(self,fn):
  fn(self.plan);self.raw,self.digest=raw_plan(self.plan);self.fake=Fake(self.plan,self.digest)
 def assert_rejected_no_write(self):
  with self.assertRaises((ValueError,TypeError,KeyError)):self.run_proposal()
  self.assertEqual(self.fake.writes,[])
 def test_valid(self):
  r=self.run_proposal();self.assertEqual(r['status'],'proposal_verified')
  self.assertEqual(self.fake.current,BASE);self.assertFalse(r['main_update_attempted']);self.assertFalse(r['merge_attempted'])
 def test_digest(self):self.digest='0'*64;self.assert_rejected_no_write()
 def test_unknown_envelope(self):self.change(lambda p:p.update(unknown=True));self.assert_rejected_no_write()
 def test_bool_version(self):self.change(lambda p:p.update(version=True));self.assert_rejected_no_write()
 def test_duplicate_json(self):
  self.raw=self.raw[:-1]+',"version":1}';self.digest=core.text_hash(self.raw);self.assert_rejected_no_write()
 def test_disallowed_path(self):self.change(lambda p:p['changes'][0].update(path='.github/workflows/x.yml'));self.assert_rejected_no_write()
 def test_duplicate_path(self):self.change(lambda p:p['changes'].append(copy.deepcopy(p['changes'][0])));self.assert_rejected_no_write()
 def test_bad_content_hash(self):self.change(lambda p:p['changes'][0].update(after_sha256='0'*64));self.assert_rejected_no_write()
 def test_stale_blob(self):self.change(lambda p:p['changes'][0].update(before_blob='0'*40));self.assert_rejected_no_write()
 def test_bible_rewrite(self):self.plan=make_plan('replacement');self.raw,self.digest=raw_plan(self.plan);self.assert_rejected_no_write()
 def test_noop(self):self.plan=make_plan(DOCS[core.BIBLE]);self.raw,self.digest=raw_plan(self.plan);self.assert_rejected_no_write()
 def test_oversized(self):self.plan=make_plan('x'*500001);self.raw,self.digest=raw_plan(self.plan);self.assert_rejected_no_write()
 def test_stale_main(self):self.fake.current='9'*40;self.assert_rejected_no_write()
 def test_matching_existing(self):
  self.fake.head=HEAD;self.fake.pr=True
  self.assertEqual(self.run_proposal()['status'],'proposal_verified');self.assertEqual(self.fake.writes,[])
 def test_conflicting_existing(self):self.fake.head='8'*40;self.assert_rejected_no_write()
 def test_closed_pr(self):self.fake.head=HEAD;self.fake.pr=True;self.fake.closed=True;self.assert_rejected_no_write()
 def test_wrong_pr_head(self):self.fake.head=HEAD;self.fake.pr=True;self.fake.bad_pr=True;self.assert_rejected_no_write()
 def test_wrong_parent(self):self.fake.head=HEAD;self.fake.parents=['8'*40];self.assert_rejected_no_write()
 def test_extra_tree_path(self):self.fake.head=HEAD;self.fake.extra=True;self.assert_rejected_no_write()
 def test_truncated_tree(self):self.fake.head=HEAD;self.fake.truncated=True;self.assert_rejected_no_write()
 def test_content_readback(self):self.fake.head=HEAD;self.fake.bad_content=True;self.assert_rejected_no_write()
 def test_branch_response_loss(self):
  self.fake.loss='git/refs';self.assertEqual(self.run_proposal()['status'],'proposal_verified');self.assertEqual(self.fake.writes.count('git/refs'),1)
 def test_pr_response_loss(self):
  self.fake.loss='pulls';self.assertEqual(self.run_proposal()['status'],'proposal_verified');self.assertEqual(self.fake.writes.count('pulls'),1)
 def test_commit_response_loss(self):
  self.fake.loss='git/commits'
  with self.assertRaises(TimeoutError):self.run_proposal()
  self.assertEqual(self.fake.writes.count('git/commits'),1);self.assertIsNone(self.fake.head)
 def test_blob_response_loss(self):
  self.fake.loss='git/blobs'
  with self.assertRaises(TimeoutError):self.run_proposal()
  self.assertEqual(self.fake.writes,['git/blobs'])
 def test_tree_response_loss(self):
  self.fake.loss='git/trees'
  with self.assertRaises(TimeoutError):self.run_proposal()
  self.assertEqual(self.fake.writes.count('git/trees'),1);self.assertIsNone(self.fake.head)
 def test_main_advance_before_branch(self):
  self.fake.drift_on_commit=True
  with self.assertRaises(pr.Blocked):self.run_proposal()
  self.assertNotIn('git/refs',self.fake.writes);self.assertFalse(self.fake.pr)
 def test_existing_proposal_main_advanced(self):
  self.fake.head=HEAD;self.fake.pr=True;self.fake.current='9'*40
  self.assertEqual(self.run_proposal()['status'],'proposal_verified_base_advanced');self.assertEqual(self.fake.writes,[])
 def test_forbidden_endpoints(self):
  a=pr.GuardedAPI(self.fake,self.plan,self.digest)
  for endpoint in ['git/refs/heads/main','pulls/1/merge','pulls/1/reviews','branches/main/protection','actions/workflows/x/dispatches']:
   with self.assertRaises(pr.Blocked):a.post(endpoint,{})
  self.assertEqual(self.fake.writes,[])
 def test_forbidden_ref(self):
  a=pr.GuardedAPI(self.fake,self.plan,self.digest);a.commit=HEAD
  with self.assertRaises(pr.Blocked):a.post('git/refs',{'ref':'refs/heads/main','sha':HEAD})
  self.assertEqual(self.fake.writes,[])
 def test_receipt_does_not_contain_content(self):
  r=self.run_proposal();pr.save('receipt.json',r)
  self.assertNotIn(self.plan['changes'][0]['content'],Path('receipt.json').read_text())
 def test_symlink_receipt_rejected(self):
  Path('target').write_text('keep');Path('receipt.json').symlink_to('target')
  with self.assertRaises(pr.Blocked):pr.save('receipt.json',{})
  self.assertEqual(Path('target').read_text(),'keep')
 def test_existing_local_receipt_preserved(self):
  Path('approved-repair-pr-report.json').write_text('keep')
  self.assertEqual(pr.main(),1);self.assertEqual(Path('approved-repair-pr-report.json').read_text(),'keep')
 def test_auth_context_rejected(self):
  valid={'GITHUB_REPOSITORY':core.REPO,'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REF':'refs/heads/main','GITHUB_ACTOR_ID':str(core.OWNER_ID),'GITHUB_RUN_ATTEMPT':'1'}
  for key in valid:
   env=dict(valid);env[key]='invalid'
   with patch.dict(os.environ,env,clear=True):
    with self.assertRaises(pr.Blocked):pr.load_inputs()

if __name__=='__main__':unittest.main(verbosity=2)
