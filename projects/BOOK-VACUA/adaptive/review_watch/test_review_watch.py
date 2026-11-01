import copy,json,tempfile,unittest,subprocess
from pathlib import Path
import review_watch as w
class Tests(unittest.TestCase):
 def setUp(self):
  self.c=json.loads(Path(__file__).with_name('registry.json').read_text());self.base={p:{'blob':h,'regular':True} for p,h in self.c['sources'].items()};self.now=copy.deepcopy(self.base);self.now[self.c['review_path']]={'blob':self.c['review_blob'],'regular':True}
 def fresh_source_path(self):
  n=0
  while True:
   p='projects/BOOK-VACUA/UNREVIEWED-HILT-FIXTURE-'+str(n)+'.md'
   if p not in self.base and p!=self.c['review_path']:return p
   n+=1
 def assess(self):return w.evaluate(self.c,self.base,self.now,'a'*40)
 def test_unchanged_is_not_publication_approval(self):
  r=self.assess();self.assertEqual(r['status'],'CURRENT_WITHIN_DECLARED_SCOPE');self.assertFalse(r['publication_ready']);self.assertTrue(all(f['editorial_status']=='OPEN' for f in r['findings']))
 def test_new_hilt_addendum_reopens_coverage(self):
  p=self.fresh_source_path();self.assertNotIn(p,self.base);self.now[p]={'blob':'b'*40,'regular':True};r=self.assess();self.assertIn(p,r['added_sources']);self.assertTrue(all(f['freshness']=='REASSESSMENT_REQUIRED' for f in r['findings']))
 def test_deleted_source_blocks(self):
  del self.now['projects/BOOK-VACUA/WORKING-BIBLE.md'];self.assertEqual(self.assess()['status'],'BLOCKED_MISSING_SOURCE')
 def test_changed_policy_invalidates(self):
  self.now['canon/BRAIN.md']['blob']='c'*40;self.assertTrue(all(f['freshness']=='REASSESSMENT_REQUIRED' for f in self.assess()['findings']))
 def test_changed_scene_affects_dependencies(self):
  self.now['contexts/BOOK-VACUA/scenes/VACUA-PRECAPTURE-WORK-HANDOFF.md']['blob']='c'*40;r=self.assess();self.assertEqual(r['findings'][0]['freshness'],'REASSESSMENT_REQUIRED');self.assertEqual(r['findings'][3]['freshness'],'CURRENT_WITHIN_DECLARED_SCOPE')
 def test_tampered_review_blocks(self):
  self.now[self.c['review_path']]['blob']='d'*40
  with self.assertRaises(w.Blocked):self.assess()
 def test_wrong_baseline_blocks(self):
  self.base['canon/BRAIN.md']['blob']='e'*40
  with self.assertRaises(w.Blocked):self.assess()
 def test_no_self_resolution(self):
  self.c['findings'][0]['editorial_status']='RESOLVED'
  with self.assertRaises(w.Blocked):self.assess()
 def test_unknown_dependency(self):
  self.c['findings'][0]['dependencies'].append('other/project.md')
  with self.assertRaises(w.Blocked):self.assess()
 def test_cross_project_denied(self):
  self.c['sources']['projects/OTHER/x.md']='a'*40
  with self.assertRaises(w.Blocked):self.assess()
 def test_symlink_source_blocks(self):
  self.now['canon/BRAIN.md']['regular']=False
  with self.assertRaises(w.Blocked):self.assess()
 def test_registry_unknown_fields(self):
  self.c['automatic_approval']=True
  with self.assertRaises(w.Blocked):self.assess()
 def test_duplicate_finding(self):
  self.c['findings'].append(self.c['findings'][0])
  with self.assertRaises(w.Blocked):self.assess()
 def test_traversal_denied(self):
  self.c['sources']['projects/BOOK-VACUA/../OTHER.md']='a'*40
  with self.assertRaises(w.Blocked):self.assess()
 def test_stable_task_ids(self):self.assertEqual(self.assess(),self.assess())
 def test_generated_index_does_not_invalidate(self):
  self.now['contexts/BOOK-VACUA/INDEX.md']={'blob':'d'*40,'regular':True};self.assertEqual(self.assess()['status'],'CURRENT_WITHIN_DECLARED_SCOPE')
 def test_new_conflict_record_detected(self):
  self.now['contexts/BOOK-VACUA/conflicts/new.md']={'blob':'d'*40,'regular':True};self.assertEqual(self.assess()['status'],'REASSESSMENT_REQUIRED')
 def test_real_git_tree_metadata(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);p=root/'projects/BOOK-VACUA/a.md';p.parent.mkdir(parents=True);p.write_text('synthetic')
   def git(*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL).decode().strip()
   git('init','-q');git('config','user.name','Synthetic test');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-qm','fixture')
   rows=w.tree(root,git('rev-parse','HEAD'));self.assertTrue(rows['projects/BOOK-VACUA/a.md']['regular'])

 def test_new_source_revision_changes_task_identity(self):
  p=self.fresh_source_path();self.assertNotIn(p,self.base);self.now[p]={'blob':'b'*40,'regular':True};first=self.assess()['findings'][0]['task_id'];self.now[p]['blob']='c'*40;self.assertNotEqual(first,self.assess()['findings'][0]['task_id'])
 def test_new_structured_note_detected(self):
  p='contexts/BOOK-VACUA/sources/new.json';self.now[p]={'blob':'b'*40,'regular':True};self.assertIn(p,self.assess()['added_sources'])

if __name__=='__main__':unittest.main()
