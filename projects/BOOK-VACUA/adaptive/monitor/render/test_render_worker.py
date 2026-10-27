import json,sqlite3,tempfile,threading,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import render_worker as w
class Store:
 def __init__(self,p):
  self.db=sqlite3.connect(p);self.db.executescript('CREATE TABLE kv(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE alerts(k TEXT PRIMARY KEY,sent REAL);')
 def get(self,k,d=None):
  r=self.db.execute('SELECT v FROM kv WHERE k=?',(k,)).fetchone();return json.loads(r[0]) if r else d
 def set(self,k,v):self.db.execute('INSERT OR REPLACE INTO kv VALUES (?,?)',(k,json.dumps(v)));self.db.commit()
 def queue(self,k,v):self.db.execute('INSERT OR IGNORE INTO alerts VALUES (?,NULL)',(k,));self.db.commit()
 def pending(self):return self.db.execute('SELECT COUNT(*) FROM alerts WHERE sent IS NULL').fetchone()[0]
 def deliver(self,sender):pass
class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  self.env={'GH_MONITOR_TOKEN':'test-not-live','ALERT_WEBHOOK_URL':'https://hooks.example.org/approved','ALERT_WEBHOOK_HOST':'hooks.example.org','ALERT_HMAC_KEY':'x'*32,'MONITOR_STATE_DIR':str(self.root)}
 def test_valid_config(self):self.assertEqual(w.config(self.env),(self.root,60))
 def test_missing_secret(self):
  with self.assertRaises(ValueError):w.config({})
 def test_short_signing_secret(self):
  with self.assertRaises(ValueError):w.config({**self.env,'ALERT_HMAC_KEY':'short'})
 def test_render_ephemeral_path_denied(self):
  with self.assertRaises(ValueError):w.config({**self.env,'RENDER':'true'})
  with self.assertRaises(ValueError):w.config({**self.env,'RENDER':'true','MONITOR_STATE_DIR':'/var/data/../tmp'})
 def test_log_excerpt_opt_in_denied(self):
  with self.assertRaises(ValueError):w.config({**self.env,'INCLUDE_REDACTED_EXCERPTS':'1'})
 def test_webhook_and_poll_policy(self):
  for patchenv in ({'ALERT_WEBHOOK_URL':'http://hooks.example.org/x'},{'ALERT_WEBHOOK_HOST':'other.example.org'},{'POLL_SECONDS':'1'}):
   with self.assertRaises(ValueError):w.config({**self.env,**patchenv})
 def test_symlink_state_denied(self):
  path=self.root/'link';path.symlink_to(self.root)
  with self.assertRaises(ValueError):w.config({**self.env,'MONITOR_STATE_DIR':str(path)})
 def test_disk_floor(self):
  with patch.object(w.shutil,'disk_usage',return_value=SimpleNamespace(free=1)):
   with self.assertRaises(OSError):w.capacity(self.root)
 def test_sqlite_backup_and_restore(self):
  store=Store(self.root/'monitor.sqlite3');self.addCleanup(store.db.close);store.set('proof',{'revision':'verified'})
  w.backup(store,self.root,time.time());backups=list((self.root/'backups').glob('*.sqlite3'));self.assertEqual(len(backups),1)
  db=sqlite3.connect(backups[0]);self.assertEqual(json.loads(db.execute('SELECT v FROM kv WHERE k="proof"').fetchone()[0]),{'revision':'verified'});db.close()
 def test_prune_keeps_undelivered(self):
  store=Store(self.root/'monitor.sqlite3');self.addCleanup(store.db.close)
  store.queue('pending',{});store.db.execute('INSERT INTO alerts VALUES (?,?)',('old',1));store.db.commit()
  w.prune(store,time.time());self.assertEqual(store.pending(),1);self.assertEqual(store.db.execute('SELECT COUNT(*) FROM alerts WHERE k="old"').fetchone()[0],0)
 def test_cycle_degrades_and_respects_backoff(self):
  store=Store(self.root/'monitor.sqlite3');self.addCleanup(store.db.close)
  class RateError(Exception):retry=3600;code=429
  class Monitor:
   def poll(self):raise RateError()
  module=SimpleNamespace(REPO='KingVacua/VacuaInterval',stamp=lambda t=None:str(t),webhook=lambda *a:None,snapshot=lambda p,v:p.write_text(json.dumps(v)))
  delay=w.cycle(module,Monitor(),store,self.root,threading.Event(),60)
  status=json.loads((self.root/'status.json').read_text());self.assertEqual(status['phase'],'DEGRADED');self.assertEqual(delay,3600);self.assertEqual(status['http_status'],429)
if __name__=='__main__':unittest.main()
