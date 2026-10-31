"""Bounded ASGI request intake; no credentials or request content are logged."""
import asyncio

class RequestLimits:
    def __init__(self, app, max_bytes=65536, body_timeout=10, post_timeout=30):
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("Invalid body limit")
        if not (0 < body_timeout <= 300 and 0 < post_timeout <= 300):
            raise ValueError("Invalid timeout")
        self.app, self.max_bytes = app, max_bytes
        self.body_timeout, self.post_timeout = body_timeout, post_timeout

    async def reject(self, send, status):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": b'{"error":"Request limit exceeded or invalid request"}'})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = scope.get("headers", [])
        lengths = [v for k, v in headers if k.lower() == b"content-length"]
        if len(lengths) > 1 or (lengths and
                (not lengths[0] or len(lengths[0]) > 20 or
                 any(c < 48 or c > 57 for c in lengths[0]))):
            return await self.reject(send, 400)
        declared = int(lengths[0]) if lengths else None
        if declared is not None and declared > self.max_bytes:
            return await self.reject(send, 413)
        if any(k.lower() == b"content-encoding" and v.lower() != b"identity"
               for k, v in headers):
            return await self.reject(send, 415)
        body = bytearray()
        async def collect():
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return False
                if message["type"] != "http.request":
                    raise ValueError("Invalid ASGI message")
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > self.max_bytes:
                    raise OverflowError
                body.extend(chunk)
                if not message.get("more_body", False):
                    return True
        try:
            if not await asyncio.wait_for(collect(), self.body_timeout):
                return
        except asyncio.TimeoutError:
            return await self.reject(send, 408)
        except OverflowError:
            return await self.reject(send, 413)
        if declared is not None and declared != len(body):
            return await self.reject(send, 400)
        delivered = False
        started = False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()
        async def tracked_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)
        # Preserve GET/SSE streaming. Only finite JSON POST calls have this deadline.
        if scope.get("method") != "POST":
            return await self.app(scope, replay, tracked_send)
        try:
            await asyncio.wait_for(self.app(scope, replay, tracked_send), self.post_timeout)
        except asyncio.TimeoutError:
            if started:
                raise RuntimeError("POST deadline exceeded after response start") from None
            await self.reject(send, 504)
