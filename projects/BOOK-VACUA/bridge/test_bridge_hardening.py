"""Rotation, rate limits, readiness and receipt fields. Synthetic credentials only."""
import asyncio,hashlib,json,os,unittest
from unittest.mock import patch
from bridge_core import Guard,Window,key_hashes,readiness,snapshot_digest,context
from test_bridge_core import packet
A=b'A'*40;B=b'B'*40
HA=hashlib.sha256(A).hexdigest();HB=hashlib.sha256(B).hexdigest()
class Clock:
    t=0.0
    def __call__(self):return self.t
class Hardening(unittest.IsolatedAsyncioTestCase):
    def test_key_hashes(self):
        self.assertEqual(key_hashes(HA),[HA]);self.assertEqual(key_hashes(HA+','+HB),[HA,HB])
        for bad in ('',HA+',',HA+','+HA,HA+','+HB+','+HA,'x'*64,HA+', '+HB,None):self.assertIsNone(key_hashes(bad))
    async def test_rotation_both_keys(self):
        env={'MCP_API_KEY_SHA256':HA+','+HB}
        for t in (A,B):
            r=await self.run_one(t,env);self.assertEqual(r['status'],204)
        self.assertEqual((await self.run_one(b'C'*40,env))['status'],401)
        self.assertEqual((await self.run_one(A,{'MCP_API_KEY_SHA256':HB}))['status'],401)
    async def run_one(self,token,env):
        out=[]
        async def inner(scope,receive,send):
            await send({'type':'http.response.start','status':204,'headers':[]});await send({'type':'http.response.body','body':b''})
        async def send(m):out.append(m)
        h=[(b'authorization',b'Bearer '+token)]
        with patch.dict(os.environ,env):await Guard(inner)({'type':'http','method':'POST','path':'/mcp','headers':h},None,send)
        return out[0]
    async def test_rate_limit_and_recovery(self):
        clock=Clock();out=[]
        async def inner(scope,receive,send):
            await send({'type':'http.response.start','status':204,'headers':[]});await send({'type':'http.response.body','body':b''})
        async def send(m):out.append(m)
        env={'MCP_API_KEY_SHA256':HA,'BRIDGE_RATE_LIMIT_PER_MIN':'3'}
        with patch.dict(os.environ,env):
            g=Guard(inner,clock=clock);scope={'type':'http','method':'POST','path':'/mcp','headers':[(b'authorization',b'Bearer '+A)]}
            for _ in range(4):await g(scope,None,send)
            statuses=[m['status'] for m in out if m['type']=='http.response.start']
            self.assertEqual(statuses,[204,204,204,429])
            retry=[m for m in out if m['type']=='http.response.start'][-1]['headers']
            self.assertTrue(any(k==b'retry-after' for k,_ in retry))
            clock.t=61;out.clear();await g(scope,None,send);self.assertEqual(out[0]['status'],204)
    async def test_failed_auth_throttle_never_blocks_valid_key(self):
        clock=Clock();out=[]
        async def inner(scope,receive,send):
            await send({'type':'http.response.start','status':204,'headers':[]});await send({'type':'http.response.body','body':b''})
        async def send(m):out.append(m)
        with patch.dict(os.environ,{'MCP_API_KEY_SHA256':HA,'BRIDGE_FAILED_AUTH_PER_MIN':'2'}):
            g=Guard(inner,clock=clock);bad={'type':'http','method':'POST','path':'/mcp','headers':[]};good={'type':'http','method':'POST','path':'/mcp','headers':[(b'authorization',b'Bearer '+A)]}
            for _ in range(3):await g(bad,None,send)
            self.assertEqual([m['status'] for m in out if m['type']=='http.response.start'],[401,401,429])
            out.clear();await g(good,None,send);self.assertEqual(out[0]['status'],204)
    def test_window(self):
        c=Clock();w=Window(1,10,clock=c);self.assertEqual(w.take(),0);self.assertGreater(w.take(),0);c.t=11;self.assertEqual(w.take(),0)
    def test_readiness(self):
        p=packet();ok,c=readiness(p,{'MCP_API_KEY_SHA256':HA});self.assertTrue(ok)
        ok,c=readiness(p,{});self.assertFalse(c['auth_configured']);self.assertFalse(ok)
        ok,c=readiness(p,{'MCP_API_KEY_SHA256':HA,'RENDER_GIT_COMMIT':'c'*40});self.assertFalse(c['deployed_commit_matches_snapshot'])
        ok,c=readiness(p,{'MCP_API_KEY_SHA256':HA,'RENDER_GIT_COMMIT':'b'*40});self.assertTrue(ok)
        p['records']['canon/BRAIN.md']['text']+='x';ok,c=readiness(p,{'MCP_API_KEY_SHA256':HA});self.assertFalse(c['snapshot_valid'])
    def test_snapshot_digest_changes_with_content(self):
        p=packet();d=snapshot_digest(p);self.assertEqual(d,snapshot_digest(packet()))
        t='OPEN changed';r=p['records']['canon/BOOK-VACUA-TRUSTED-INJECTIONS.md'];r['text']=t;r['projection_sha256']=hashlib.sha256(t.encode()).hexdigest()
        self.assertNotEqual(d,snapshot_digest(p))
    def test_receipt_fields(self):
        r=context(packet(),'projects/BOOK-VACUA/WORKING-BIBLE.md',0,4)
        self.assertEqual(r['remaining_characters'],len('OPEN working source')-4);self.assertEqual(r['total_projection_sha256'],r['projection_sha256'])
        self.assertEqual(context(packet(),'projects/BOOK-VACUA/WORKING-BIBLE.md')['remaining_characters'],0)
if __name__=='__main__':unittest.main()
