"""Runtime authentication regression tests; synthetic credentials only.
These execute the real Guard but do not certify HTTP transport or OAuth.
"""
import hashlib
import os
import unittest
from unittest.mock import patch
from bridge_core import Guard

TOKEN = b'MixedCase-BridgeFixture-' * 2
DIGEST = hashlib.sha256(TOKEN).hexdigest()
CHALLENGE = (b'www-authenticate', b'Bearer realm="BOOK-VACUA"')

class AuthenticationInteropTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, headers=(), expected=DIGEST, method='POST', query=b''):
        messages, calls = [], []
        async def inner(scope, receive, send):
            calls.append(scope)
            await send({'type': 'http.response.start', 'status': 204, 'headers': []})
            await send({'type': 'http.response.body', 'body': b''})
        async def receive():
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        async def send(message):
            messages.append(message)
        scope = {'type': 'http', 'method': method, 'path': '/mcp',
                 'query_string': query, 'headers': list(headers)}
        with patch.dict(os.environ, {'MCP_API_KEY_SHA256': expected}):
            await Guard(inner)(scope, receive, send)
        starts = [m for m in messages if m['type'] == 'http.response.start']
        self.assertEqual(len(starts), 1)
        return starts[0], calls, messages

    async def test_scheme_spelling_is_case_insensitive(self):
        for scheme in (b'Bearer ', b'bearer ', b'BEARER ', b'BeArEr '):
            with self.subTest(scheme=scheme):
                response, calls, _ = await self.request([(b'authorization', scheme + TOKEN)])
                self.assertEqual(response['status'], 204)
                self.assertEqual(len(calls), 1)

    async def test_token_bytes_remain_case_sensitive(self):
        response, calls, _ = await self.request([(b'authorization', b'Bearer ' + TOKEN.swapcase())])
        self.assertEqual(response['status'], 401)
        self.assertEqual(calls, [])

    async def test_401_includes_bearer_challenge_and_no_store(self):
        response, calls, _ = await self.request()
        self.assertEqual(response['status'], 401)
        self.assertIn(CHALLENGE, response['headers'])
        self.assertIn((b'cache-control', b'no-store'), response['headers'])
        self.assertEqual(calls, [])

    async def test_bad_credentials_receive_same_challenge(self):
        for value in (b'Basic abc', b'Bearer', b'Bearer ', b'Bearer ' + TOKEN + b' ', b' Bearer ' + TOKEN):
            with self.subTest(length=len(value)):
                response, calls, _ = await self.request([(b'authorization', value)])
                self.assertEqual(response['status'], 401)
                self.assertIn(CHALLENGE, response['headers'])
                self.assertEqual(calls, [])

    async def test_duplicate_authorization_is_denied(self):
        response, calls, _ = await self.request([
            (b'authorization', b'Bearer ' + TOKEN),
            (b'Authorization', b'bearer ' + TOKEN)])
        self.assertEqual(response['status'], 401)
        self.assertEqual(calls, [])

    async def test_header_name_is_case_insensitive(self):
        response, calls, _ = await self.request([(b'Authorization', b'Bearer ' + TOKEN)])
        self.assertEqual(response['status'], 204)
        self.assertEqual(len(calls), 1)

    async def test_invalid_server_configuration_fails_closed(self):
        for value in ('', 'x' * 64, 'a' * 63, 'A' * 64):
            with self.subTest(length=len(value)):
                response, calls, _ = await self.request([(b'authorization', b'Bearer ' + TOKEN)], expected=value)
                self.assertEqual(response['status'], 503)
                self.assertNotIn(CHALLENGE, response['headers'])
                self.assertEqual(calls, [])

    async def test_token_length_boundaries(self):
        for length, status in ((31, 401), (32, 204), (256, 204), (257, 401)):
            token = b't' * length
            response, calls, _ = await self.request(
                [(b'authorization', b'Bearer ' + token)], expected=hashlib.sha256(token).hexdigest())
            self.assertEqual(response['status'], status)
            self.assertEqual(len(calls), int(status == 204))

    async def test_query_string_is_not_authentication(self):
        response, calls, _ = await self.request(query=b'access_token=' + TOKEN)
        self.assertEqual(response['status'], 401)
        self.assertEqual(calls, [])

    async def test_every_request_requires_authentication(self):
        response, _, _ = await self.request([(b'authorization', b'Bearer ' + TOKEN)])
        self.assertEqual(response['status'], 204)
        for method in ('GET', 'POST', 'DELETE', 'OPTIONS'):
            response, calls, _ = await self.request(method=method)
            self.assertEqual(response['status'], 401)
            self.assertEqual(calls, [])

    async def test_rotation_rejects_previous_token(self):
        response, calls, _ = await self.request(
            [(b'authorization', b'Bearer ' + TOKEN)], expected=hashlib.sha256(b'r' * 43).hexdigest())
        self.assertEqual(response['status'], 401)
        self.assertEqual(calls, [])

    async def test_denial_does_not_echo_credentials(self):
        invalid = b'z' * 43
        response, _, messages = await self.request([(b'authorization', b'Bearer ' + invalid)])
        self.assertEqual(response['status'], 401)
        body = b''.join(m.get('body', b'') for m in messages)
        for secret in (invalid, TOKEN, DIGEST.encode()):
            self.assertNotIn(secret, body)

if __name__ == '__main__':
    unittest.main(verbosity=2)
