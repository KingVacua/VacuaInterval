import copy,hashlib,json,subprocess,tempfile,unittest
from pathlib import Path
import validate_round_trip as v
HERE=Path(__file__).resolve().parent.parent/'round-trip'/'BOOK-VACUA-RT-EXAMPLE-001'
class Tests(unittest.TestCase):
 def setUp(self):
  self.p=json.loads((HERE/'payload.json').read_text());self.w=json.loads((HERE/'write-receipt.json').read_text());self.r=json.loads((HERE/'retrieval-receipt.json').read_text());self.raw=(HERE/'payload.json').read_bytes()
 def run_validation(self):return v.validate(self.p,self.w,self.r,self.raw)
 def test_unexecuted_draft_valid(self):self.assertEqual(self.run_validation(),hashlib.sha256(self.raw).hexdigest())
 def test_extra_field(self):
  self.w['unexpected']=True
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_boolean_revision_denied(self):
  self.p['revision']=True
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_duplicate_keys(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'x.json';p.write_text('{"a":1,"a":2}')
   with self.assertRaises(v.Invalid):v.read(p)
 def test_identity_mismatch(self):
  self.r['test_id']='OTHER'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_unknown_state(self):
  self.w['save']['state']='PROBABLY_SAVED'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_false_verification(self):
  self.w['read_back']['state']='VERIFIED'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_digest_mismatch(self):
  self.w['expected_payload_sha256']='0'*64
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_interpretation_without_retrieval(self):
  self.r['interpretation']['signal_color']='amber'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_self_asserted_pass_denied(self):
  self.r['verification']['state']='PASS'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_symlink_denied(self):
  with tempfile.TemporaryDirectory() as d:
   link=Path(d)/'x';link.symlink_to(HERE/'payload.json')
   with self.assertRaises(v.Invalid):v.read(link)
 def test_git_evidence_still_not_session_proof(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);bundle=root/v.BASE/self.p['test_id'];bundle.mkdir(parents=True);(bundle/'payload.json').write_bytes(self.raw)
   def git(*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL).decode().strip()
   git('init','-q');git('config','user.name','Synthetic fixture');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-qm','Synthetic payload')
   commit=git('rev-parse','HEAD');blob=git('rev-parse',commit+':'+self.w['path']);digest=hashlib.sha256(self.raw).hexdigest()
   self.w['expected_payload_sha256']=digest;self.w['authorization']['state']='APPROVED';self.w['save']={'state':'SAVED','commit_sha':commit,'blob_sha':blob,'saved_at':git('show','-s','--format=%cI',commit)};self.w['read_back']={'state':'VERIFIED','observed_payload_sha256':digest,'bytes_match':True}
   self.r['retrieval'].update(state='RETRIEVED',observed_commit_sha=commit,observed_blob_sha=blob,observed_payload_sha256=digest,evidence_reference='synthetic-fixture-not-independent-evidence')
   (bundle/'write-receipt.json').write_text(json.dumps(self.w));(bundle/'retrieval-receipt.json').write_text(json.dumps(self.r))
   report=v.inspect_bundle(bundle,root);self.assertEqual(report['git_payload_references_checked'],2);self.assertEqual(report['round_trip_verdict'],'BLOCKED')

 def test_premature_save_evidence(self):
  self.w['save']['commit_sha']='a'*40
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_premature_readback_evidence(self):
  self.w['read_back']['bytes_match']=True
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_premature_retrieval_evidence(self):
  self.r['retrieval']['evidence_reference']='unverified'
  with self.assertRaises(v.Invalid):self.run_validation()
 def test_nonfinite_json(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'x.json';p.write_text('{"a":NaN}')
   with self.assertRaises(v.Invalid):v.read(p)

if __name__=='__main__':unittest.main()
