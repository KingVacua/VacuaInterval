import json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import run_monitor as m
class Tests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.s=m.Store(Path(self.temp.name)/'state.db');self.addCleanup(self.s.db.close)
 def test_outbox_deduplicates(self):
  self.s.queue('x',{'kind':'FAIL'});self.s.queue('x',{'kind':'FAIL'});self.assertEqual(self.s.pending(),1)
 def test_delivery_success(self):
  self.s.queue('x',{});sent=[];self.s.deliver(lambda k,b:sent.append(k));self.assertEqual(sent,['x']);self.assertEqual(self.s.pending(),0)
 def test_failed_delivery_retained(self):
  self.s.queue('x',{})
  def fail(*args):raise m.RemoteError(429,600)
  self.s.deliver(fail,now=100);self.assertEqual(self.s.pending(),1)
  due=self.s.db.execute('SELECT due FROM alerts').fetchone()[0];self.assertGreaterEqual(due,700)
 def test_restart_persists(self):
  self.s.queue('x',{});other=m.Store(Path(self.temp.name)/'state.db')
  self.assertEqual(other.pending(),1);other.db.close()
 def test_redacts_credentials(self):
  with patch.dict(os.environ,{'GH_MONITOR_TOKEN':'MY-SECRET'}):
   text=m.redact('Authorization: Bearer MY-SECRET https://hooks.example.org/private ghp_abc123')
   self.assertNotIn('MY-SECRET',text);self.assertNotIn('private',text);self.assertNotIn('ghp_',text)
 def test_trace_parser(self):
  out=m.traces('Traceback (most recent call last):\n File "a.py", line 1\nModuleNotFoundError: x')
  self.assertTrue(out);self.assertIn('ModuleNotFoundError',out[0])
 def test_webhook_target_policy(self):
  for url,host in [('http://hooks.example.org/x','hooks.example.org'),('https://127.0.0.1/x','127.0.0.1'),('https://a.example.org/x','b.example.org'),('https://u:p@a.example.org/x','a.example.org')]:
   with self.assertRaises(ValueError):m.target(url,host)
 def test_private_dns_denied(self):
  with patch.object(m.socket,'getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',443))]):
   with self.assertRaises(ValueError):m.public_dns('hooks.example.org')
 def test_hmac_and_idempotency(self):
  with patch.dict(os.environ,{'ALERT_WEBHOOK_URL':'https://hooks.example.org/a','ALERT_WEBHOOK_HOST':'hooks.example.org','ALERT_HMAC_KEY':'k'*32}),patch.object(m,'public_dns'),patch.object(m,'request',return_value=b'') as request:
   m.webhook('event-1',b'{}');headers=request.call_args.args[1]
   self.assertEqual(headers['Idempotency-Key'],'event-1');self.assertTrue(headers['X-Monitor-Signature'].startswith('sha256='))
 def test_run_attempts_are_distinct(self):
  class Fake:
   def pages(self,*args):return []
  observer=m.Monitor(Fake(),self.s)
  run={'id':7,'head_repository':{'full_name':m.REPO},'head_branch':'main','status':'completed','conclusion':'failure'}
  observer.check({**run,'run_attempt':1});observer.check({**run,'run_attempt':2});observer.check({**run,'run_attempt':1})
  self.assertEqual(self.s.pending(),2)
 def test_logs_unavailable_still_alerts(self):
  class Fake:
   def pages(self,*args):return [{'id':8,'conclusion':'failure'}]
   def logs(self,*args):raise m.RemoteError(404)
  run={'id':7,'head_repository':{'full_name':m.REPO},'head_branch':'main','status':'completed','conclusion':'failure'}
  m.Monitor(Fake(),self.s).check(run)
  body=json.loads(self.s.db.execute('SELECT body FROM alerts').fetchone()[0]);self.assertEqual(body['jobs'][0]['log_status'],'UNAVAILABLE_OR_LIMITED')
 def test_missing_baseline_alert(self):
  class Fake:
   def pages(self,*args):return []
  run={'id':7,'head_repository':{'full_name':m.REPO},'head_branch':'main','status':'completed','conclusion':'success','path':'.github/workflows/book-vacua-adaptive.yml'}
  m.Monitor(Fake(),self.s).check(run);self.assertEqual(self.s.pending(),1)
 def test_foreign_repo_rejected(self):
  with self.assertRaises(ValueError):m.Monitor(None,self.s).check({'id':1,'head_repository':{'full_name':'other/repo'}})
 def test_stuck_run_alert(self):
  run={'id':7,'head_repository':{'full_name':m.REPO},'head_branch':'main','status':'queued','created_at':m.stamp(time.time()-3600)}
  m.Monitor(None,self.s).check(run);self.assertEqual(self.s.pending(),1)
 def test_atomic_status(self):
  p=Path(self.temp.name)/'status.json';m.snapshot(p,{'phase':'POLL_OK'});self.assertEqual(json.loads(p.read_text())['phase'],'POLL_OK');self.assertFalse(p.with_suffix('.tmp').exists())
 def test_pagination_fails_closed(self):
  api=m.API('test');api.get=lambda p:{'jobs':[{}]*100,'total_count':400}
  with self.assertRaises(ValueError):api.pages('/actions/jobs','jobs')
 def test_secrets_absent_in_default_payload(self):
  class Fake:
   def pages(self,*args):return [{'id':8,'conclusion':'failure'}]
   def logs(self,*args):return 'Traceback (most recent call last):\nValueError: arbitrary-password'
  with patch.dict(os.environ,{'INCLUDE_REDACTED_EXCERPTS':'0'}):
   m.Monitor(Fake(),self.s).check({'id':1,'status':'completed','conclusion':'failure','head_branch':'main','head_repository':{'full_name':m.REPO}})
  self.assertNotIn('arbitrary-password',self.s.db.execute('SELECT body FROM alerts').fetchone()[0])

class PollTests(unittest.TestCase):
 def test_latest_failure_outside_scan_window(self):
  class Fake:
   deadline=0
   def pages(self,path,key):return []
   def get(self,path):return {'workflow_runs':[{'id':1,'run_attempt':1,'status':'completed','conclusion':'failure','head_repository':{'full_name':m.REPO},'head_branch':'main','created_at':m.stamp(time.time()-172800)}]}
  with tempfile.TemporaryDirectory() as d:
   s=m.Store(Path(d)/'db');m.Monitor(Fake(),s).poll()
   kinds=[json.loads(r[0])['kind'] for r in s.db.execute('SELECT body FROM alerts')]
   self.assertIn('BUILD_FAILED',kinds);self.assertIn('MONITOR_HEARTBEAT',kinds);s.db.close()
 def test_pagination_failure_keeps_watermark(self):
  class Fake:
   deadline=0
   def pages(self,*args):raise ValueError('incomplete')
  with tempfile.TemporaryDirectory() as d:
   s=m.Store(Path(d)/'db');s.set('since:'+m.WORKFLOWS[0],123)
   with self.assertRaises(ValueError):m.Monitor(Fake(),s).poll()
   self.assertEqual(s.get('since:'+m.WORKFLOWS[0]),123);s.db.close()

if __name__=='__main__':unittest.main()
