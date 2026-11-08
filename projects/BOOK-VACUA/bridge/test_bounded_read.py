import asyncio,unittest
from bounded_read import *
async def nos(d):pass
def run(op,**k):return asyncio.run(bounded_read(op,sleep=nos,**k))
class T(unittest.TestCase):
 def test_recovers(self):
  c=[0]
  async def op(t):
   c[0]+=1
   if c[0]<2:raise RetryableReadError('x')
   return 'ok'
  self.assertEqual(run(op),'ok');self.assertEqual(c[0],2)
 def test_exactly_three(self):
  c=[0]
  async def op(t):c[0]+=1;raise RetryableReadError('x')
  with self.assertRaises(ReadRetriesExhausted):run(op)
  self.assertEqual(c[0],3)
 def test_auth_not_retried(self):
  c=[0]
  async def op(t):c[0]+=1;raise PermissionError()
  with self.assertRaises(PermissionError):run(op)
  self.assertEqual(c[0],1)
 def test_retry_after_over_budget_stops(self):
  c=[0]
  async def op(t):c[0]+=1;raise RetryableReadError('x',retry_after=999)
  with self.assertRaises(ReadRetriesExhausted):run(op)
  self.assertEqual(c[0],1)
 def test_bad_retry_after(self):
  async def op(t):raise RetryableReadError('x',retry_after=float('nan'))
  with self.assertRaises(ValueError):run(op)
if __name__=='__main__':unittest.main()
