import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import automation as a
BIBLE='main:projects/BOOK-VACUA/WORKING-BIBLE.md'
def snapshot(rows):return {'schema_version':1,'project_id':'BOOK-VACUA','kind':'FILE_REVISION_METADATA','manifest':[{'source_id':s,'selected_content_blob_sha':h} for s,h in rows]}
class Tests(unittest.TestCase):
 def test_new_bible_manifest(self):
  old=snapshot([(BIBLE,'72aa2de1d7a9b21200bb60bc10ec31613ea18aa1')]);new=snapshot([(BIBLE,'8b20d5e5f99e88d8effd659d72330a14e25d6104')])
  r=a.plan(old,new);self.assertEqual([t['operation'] for t in r['tasks']],['REFRESH_REVISION_INDEX','REQUEST_CONTINUITY_REVIEW'])
 def test_no_change(self):
  m=snapshot([(BIBLE,'a'*40)]);self.assertEqual(a.plan(m,m)['tasks'],[])
 def test_cold_start(self):self.assertEqual(a.plan(None,snapshot([]))['baseline'],'FIRST_OBSERVATION')
 def test_removal_not_delete(self):self.assertEqual(a.plan(snapshot([(BIBLE,'a'*40)]),snapshot([]))['tasks'][0]['operation'],'REQUEST_REMOVAL_REVIEW')
 def test_scope_denied(self):
  with self.assertRaises(PermissionError):a.validate(snapshot([('main:projects/OTHER/a.md','a'*40)]))
 def test_traversal_denied(self):
  with self.assertRaises(ValueError):a.validate(snapshot([('main:projects/BOOK-VACUA/../a.md','a'*40)]))
 def test_duplicate(self):
  with self.assertRaises(ValueError):a.validate(snapshot([(BIBLE,'a'*40),(BIBLE,'b'*40)]))
 def test_bad_revision(self):
  with self.assertRaises(ValueError):a.validate(snapshot([(BIBLE,'bad')]))
 def test_projection_kind_not_conflated(self):
  m=snapshot([]);m['kind']='PROJECTED_CONTENT'
  with self.assertRaises(ValueError):a.validate(m)
 def test_unrecognized_feature_proposal(self):
  r=a.plan(snapshot([]),snapshot([('main:projects/BOOK-VACUA/new-operation.md','a'*40)]))
  self.assertEqual(r['tasks'][0]['operation'],'PROPOSE_WORKFLOW_EXTENSION');self.assertFalse(r['workflows_enabled'])
 def test_nonmutating_and_stable(self):
  x=snapshot([(BIBLE,'a'*40)]);y=snapshot([(BIBLE,'b'*40)]);before=copy.deepcopy((x,y))
  self.assertEqual(a.plan(x,y),a.plan(x,y));self.assertEqual((x,y),before)
 def test_no_external_effect(self):
  r=a.plan(snapshot([]),snapshot([(BIBLE,'a'*40)]));self.assertTrue(all(not t['external_effect'] and not t['canon_approved'] for t in r['tasks']))
 def test_size_guard(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'large';p.write_bytes(b' '*1048577)
   with self.assertRaises(ValueError):a.bounded_json(p)
 def test_symlink_guard(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'x').write_text('{}');(p/'link').symlink_to(p/'x')
   with self.assertRaises(ValueError):a.bounded_json(p/'link')
 def test_baseline_expiry_blocks(self):
  run={'id':1,'head_branch':'main','head_repository':{'full_name':a.REPO},'event':'push','path':'.github/workflows/'+a.WORKFLOW,'head_sha':'a'*40}
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'GITHUB_REPOSITORY':a.REPO,'GITHUB_RUN_ID':'2','GITHUB_OUTPUT':str(Path(d)/'out')}),patch.object(a,'api',side_effect=[{'workflow_runs':[run],'total_count':1},{'artifacts':[]}]):
   with self.assertRaises(ValueError):a.discover_baseline()
 def test_fresh_baseline_discovery(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'out'
   with patch.dict(os.environ,{'GITHUB_REPOSITORY':a.REPO,'GITHUB_OUTPUT':str(p)}),patch.object(a,'api',return_value={'workflow_runs':[],'total_count':0}):a.discover_baseline()
   self.assertIn('has_baseline=false',p.read_text())
 def test_finalize_failure(self):
  with tempfile.TemporaryDirectory() as d:
   a.write(Path(d)/'status.json',{'task_count':1,'proposal_count':1})
   with patch.dict(os.environ,{'GITHUB_STEP_SUMMARY':str(Path(d)/'summary')}):a.finalize(d,'failure')
   self.assertEqual(a.bounded_json(Path(d)/'status.json')['phase'],'BLOCKED')

class IntegrationTests(unittest.TestCase):
 def test_git_collection_and_full_local_run(self):
  import subprocess
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);main=base/'main';support=base/'support'
   for root in (main,support):
    root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
    subprocess.run(['git','-C',str(root),'config','user.email','fixture@example.invalid'],check=True)
    subprocess.run(['git','-C',str(root),'config','user.name','Synthetic test'],check=True)
   for sid in a.EXACT:
    ref,path=sid.split(':');root=main if ref=='main' else support
    target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text('SYNTHETIC FIXTURE')
   for root in (main,support):
    subprocess.run(['git','-C',str(root),'add','.'],check=True)
    subprocess.run(['git','-C',str(root),'commit','-qm','fixture'],check=True)
   m=a.collect(main,support);self.assertEqual(len(m['manifest']),5)
   out=base/'out';a.run(main,support,'-',out)
   self.assertEqual(a.bounded_json(out/'plan.json')['baseline'],'FIRST_OBSERVATION')
   with patch.dict(os.environ,{'GITHUB_STEP_SUMMARY':str(base/'summary')}):a.finalize(out,'success')
   self.assertEqual(a.bounded_json(out/'status.json')['phase'],'COMPLETE')
 def test_output_cannot_overwrite_source(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d)
   with self.assertRaises(ValueError):a.run(root,root,'-',root/'out')

if __name__=='__main__':unittest.main()
