import asyncio
import unittest
from request_limits import RequestLimits

class RequestLimitTests(unittest.IsolatedAsyncioTestCase):
    async def run_request(self, chunks=(), headers=(), delay=0, stall=False,
                          method="POST", start_first=False):
        messages, calls = [], []
        pending = list(chunks)
        async def receive():
            if stall:
                await asyncio.sleep(1)
            if pending:
                return pending.pop(0)
            return {"type": "http.disconnect"}
        async def send(message):
            messages.append(message)
        async def app(scope, receive, send):
            calls.append(await receive())
            if start_first:
                await send({"type": "http.response.start", "status": 200, "headers": []})
            await asyncio.sleep(delay)
            if not start_first:
                await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})
        middleware = RequestLimits(app, max_bytes=4, body_timeout=.01, post_timeout=.02)
        await middleware({"type": "http", "method": method, "headers": headers}, receive, send)
        return messages, calls

    async def test_exact_limit(self):
        m,c = await self.run_request([{"type":"http.request","body":b"1234"}])
        self.assertEqual(m[0]["status"],200)
        self.assertEqual(c[0]["body"],b"1234")
    async def test_declared_oversize(self):
        m,c = await self.run_request(headers=[(b"content-length",b"5")])
        self.assertEqual(m[0]["status"],413); self.assertFalse(c)
    async def test_chunked_oversize(self):
        m,c = await self.run_request([{"type":"http.request","body":b"123","more_body":True},{"type":"http.request","body":b"45"}])
        self.assertEqual(m[0]["status"],413); self.assertFalse(c)
    async def test_duplicate_length(self):
        m,c = await self.run_request(headers=[(b"content-length",b"0")]*2)
        self.assertEqual(m[0]["status"],400); self.assertFalse(c)
    async def test_invalid_length(self):
        m,c = await self.run_request(headers=[(b"content-length",b"-1")])
        self.assertEqual(m[0]["status"],400)
    async def test_length_mismatch(self):
        m,c = await self.run_request([{"type":"http.request","body":b"x"}],[(b"content-length",b"2")])
        self.assertEqual(m[0]["status"],400); self.assertFalse(c)
    async def test_compression_denied(self):
        m,c = await self.run_request(headers=[(b"content-encoding",b"gzip")])
        self.assertEqual(m[0]["status"],415)
    async def test_body_timeout(self):
        m,c = await self.run_request(stall=True)
        self.assertEqual(m[0]["status"],408); self.assertFalse(c)
    async def test_post_timeout(self):
        m,c = await self.run_request([{"type":"http.request"}],delay=.05)
        self.assertEqual(m[0]["status"],504)
    async def test_get_stream_not_post_limited(self):
        m,c = await self.run_request([{"type":"http.request"}],delay=.04,method="GET")
        self.assertEqual(m[0]["status"],200)
    async def test_disconnect(self):
        m,c = await self.run_request()
        self.assertFalse(m); self.assertFalse(c)
    async def test_started_timeout_no_second_response(self):
        with self.assertRaisesRegex(RuntimeError,"POST deadline"):
            await self.run_request([{"type":"http.request"}],delay=.05,start_first=True)

if __name__ == "__main__":
    unittest.main()
