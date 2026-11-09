import os,sys,tempfile,unittest
sys.path.insert(0,os.path.dirname(__file__))
import run_monitor as m
class P(Exception):permanent=True
class T(unittest.TestCase):
 def setUp(self):
  self.d=tempfile.mkdtemp();self.s=m.Store(os.path.join(self.d,'s.db'))
 def test_permanent_failure_dead_letters(self):
  self.s.queue('a',{});self.s.deliver(lambda k,b:(_ for _ in ()).throw(P()),now=1)
  self.assertEqual(self.s.pending(),0);self.assertEqual(self.s.dead_letters(),['a'])
 def test_transient_failure_stops_after_cap(self):
  self.s.queue('b',{})
  def f(k,b):raise OSError('x')
  for i in range(m.MAX_DELIVERY_ATTEMPTS+3):self.s.deliver(f,now=10**9*(i+1))
  self.assertEqual(self.s.dead_letters(),['b'])
  n=self.s.db.execute('SELECT attempts FROM alerts').fetchone()[0];self.assertEqual(n,m.MAX_DELIVERY_ATTEMPTS)
 def test_weak_key_rejected(self):
  with self.assertRaises(ValueError):m.signing_key({'ALERT_HMAC_KEY':'short'})
  self.assertEqual(len(m.signing_key({'ALERT_HMAC_KEY':'k'*32})),32)
if __name__=='__main__':unittest.main()
