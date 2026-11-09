import asyncio,copy,hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from bridge_core import allowed,project_brain,context,Guard,Denied,validate_packet
BRAIN='## Law\nRules\n## Index\nBOOK-VACUA\n## BOOK-VACUA\nfacts: none\n'
def packet():
    records={}
    for path,text in [('canon/BRAIN.md',BRAIN),('canon/BOOK-VACUA-TRUSTED-INJECTIONS.md','OPEN'),('projects/BOOK-VACUA/WORKING-BIBLE.md','OPEN working source')]:records[path]={'text':text,'blob_sha':'a'*40,'projection_sha256':hashlib.sha256(text.encode()).hexdigest(),'projection':'LAW_INDEX_BOOK_VACUA' if path=='canon/BRAIN.md' else 'WHOLE_TEXT'}
    return {'schema_version':1,'project_id':'BOOK-VACUA','repository':'KingVacua/VacuaInterval','commit':'b'*40,'freshness':'DEPLOYMENT_SNAPSHOT_NOT_LIVE_HEAD_CHECK','records':records}
class Tests(unittest.TestCase):
 def test_scope(self):self.assertTrue(allowed('contexts/BOOK-VACUA/characters/VACUA.md'))
 def test_other_project_denied(self):self.assertFalse(allowed('contexts/OTHER/a.md'))
 def test_traversal_denied(self):self.assertFalse(allowed('contexts/BOOK-VACUA/../OTHER/a.md'))
 def test_code_denied(self):self.assertFalse(allowed('projects/BOOK-VACUA/adaptive/automation.py'))
 def test_hilt_allowed(self):self.assertTrue(allowed('projects/BOOK-VACUA/WORKING-BIBLE-HILT-CONFLICT.md'))
 def test_brain_projection(self):self.assertEqual(project_brain(BRAIN+'## OTHER\nPRIVATE\n'),BRAIN)
 def test_duplicate_heading_denied(self):
  with self.assertRaises(Denied):project_brain(BRAIN+'## Law\nAnother\n')
 def test_missing_heading_denied(self):
  with self.assertRaises(Denied):project_brain('## BOOK-VACUA\nOnly\n')
 def test_packet_valid(self):validate_packet(packet())
 def test_altered_snapshot_denied(self):
  p=packet();p['records']['canon/BRAIN.md']['text']+='bad'
  with self.assertRaises(Denied):validate_packet(p)
 def test_partial_context(self):
  r=context(packet(),'projects/BOOK-VACUA/WORKING-BIBLE.md',0,4);self.assertFalse(r['content_complete']);self.assertEqual(r['next_offset'],4)
 def test_full_context(self):self.assertTrue(context(packet(),'projects/BOOK-VACUA/WORKING-BIBLE.md')['content_complete'])
 def test_boolean_offset_denied(self):
  with self.assertRaises(Denied):context(packet(),'canon/BRAIN.md',True)
 def test_oversized_selection_denied(self):
  with self.assertRaises(Denied):context(packet(),'canon/BRAIN.md',0,12001)
 def test_unavailable_path_denied(self):
  with self.assertRaises(Denied):context(packet(),'contexts/BOOK-VACUA/characters/missing.md')
 def auth(self,keyhash,headers):
  messages=[]
  async def inner(scope,receive,send):await send({'type':'http.response.start','status':200,'headers':[]});await send({'type':'http.response.body','body':b'ok'})
  async def send(message):messages.append(message)
  with patch.dict(os.environ,{'MCP_API_KEY_SHA256':keyhash}):asyncio.run(Guard(inner)({'type':'http','headers':headers},None,send))
  return messages[0]['status']
 def test_unconfigured_closed(self):self.assertEqual(self.auth('',[]),503)
 def test_no_key_denied(self):self.assertEqual(self.auth('a'*64,[]),401)
 def test_matching_key(self):
  key=b'x'*43;self.assertEqual(self.auth(hashlib.sha256(key).hexdigest(),[(b'authorization',b'Bearer '+key)]),200)
 def test_duplicate_auth_denied(self):
  key=b'x'*43;self.assertEqual(self.auth(hashlib.sha256(key).hexdigest(),[(b'authorization',b'Bearer '+key)]*2),401)
 def test_wrong_key_denied(self):self.assertEqual(self.auth('a'*64,[(b'authorization',b'Bearer '+b'x'*43)]),401)

 def repo_fixture(self,root):
  import subprocess
  for p,t in [('canon/BRAIN.md',BRAIN+'## UNRELATED\nNEVER_EXPORT\n'),('canon/BOOK-VACUA-TRUSTED-INJECTIONS.md','OPEN'),('projects/BOOK-VACUA/WORKING-BIBLE.md','OPEN')]:
   path=root/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(t)
  def git(*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL).decode().strip()
  git('init','-q');git('config','user.name','Synthetic fixture');git('config','user.email','fixture@example.invalid');git('add','.');git('commit','-qm','fixture')
  return git
 def test_build_filters_real_git(self):
  import bridge_core as core
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'RENDER_GIT_COMMIT':''}):
   p=Path(d);self.repo_fixture(p);data=core.build(p);self.assertNotIn('NEVER_EXPORT',json.dumps(data));validate_packet(data)
 def test_build_rejects_symlink(self):
  import bridge_core as core
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'RENDER_GIT_COMMIT':''}):
   p=Path(d);git=self.repo_fixture(p);target=p/'contexts/BOOK-VACUA/sources/link.md';target.parent.mkdir(parents=True);target.symlink_to('../../../canon/BRAIN.md');git('add','.');git('commit','-qm','link fixture')
   with self.assertRaises(Denied):core.build(p)
 def test_keyfile_private_and_nooverwrite(self):
  from keygen import create
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'secret.key';digest=create(p);self.assertEqual(p.stat().st_mode&0o777,0o600);self.assertEqual(hashlib.sha256(p.read_text().strip().encode()).hexdigest(),digest)
   with self.assertRaises(FileExistsError):create(p)
 def test_snapshot_freshness_must_be_honest(self):
  p=packet();p['freshness']='LIVE'
  with self.assertRaises(Denied):validate_packet(p)
 def test_last_fragment_is_not_complete_source(self):
  p=packet();path='projects/BOOK-VACUA/WORKING-BIBLE.md';r=context(p,path,4,12000);self.assertTrue(r['selection_reaches_end']);self.assertFalse(r['content_complete'])

if __name__=='__main__':unittest.main()
