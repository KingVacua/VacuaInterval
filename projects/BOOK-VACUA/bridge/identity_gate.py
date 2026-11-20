"""SEEL read-only service-identity candidate; not wired into server.py yet."""
import hashlib
import hmac
import json
import logging
import os
import re
import time
import uuid

LOG = logging.getLogger("seel.identity")
READ = "book-vacua:read"

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate policy key")
        result[key] = value
    return result

def load_policy(raw):
    if not raw or len(raw) > 32768:
        raise ValueError("policy unavailable")
    policy = json.loads(raw, object_pairs_hook=unique_object)
    if type(policy) is not dict or set(policy) != {"version", "principals"}:
        raise ValueError("invalid policy")
    if type(policy["version"]) is not int or policy["version"] != 1:
        raise ValueError("invalid version")
    rows = policy["principals"]
    if type(rows) is not list or not 1 <= len(rows) <= 32:
        raise ValueError("invalid principals")
    ids, digests = set(), set()
    for row in rows:
        if type(row) is not dict or set(row) != {"id", "sha256", "expires_at", "enabled", "scopes"}:
            raise ValueError("invalid principal")
        name, digest = row["id"], row["sha256"]
        if type(name) is not str or not re.fullmatch(r"[a-z0-9_-]{1,64}", name) or name in ids:
            raise ValueError("invalid principal id")
        if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", digest) or digest in digests:
            raise ValueError("invalid digest")
        if type(row["expires_at"]) is not int or row["expires_at"] <= 0 or type(row["enabled"]) is not bool:
            raise ValueError("invalid lifetime")
        if type(row["scopes"]) is not list or row["scopes"] not in ([], [READ]):
            raise ValueError("unsupported scope")
        ids.add(name)
        digests.add(digest)
    return rows

class IdentityGate:
    def __init__(self, app, environ=None, clock=None):
        self.app = app
        self.env = os.environ if environ is None else environ
        self.clock = time.time if clock is None else clock

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            raise RuntimeError("Mount IdentityGate on HTTP routes, not ASGI lifespan")
        request_id = uuid.uuid4().hex
        principal, status, reason = None, 503, "policy_unavailable"
        rows = None
        if self.env.get("SEEL_STOP", "0") != "0":
            reason = "stopped"
        else:
            try:
                rows = load_policy(self.env.get("SEEL_IDENTITIES_JSON", ""))
            except (ValueError, TypeError, KeyError):
                pass
        if rows is not None:
            status, reason = 401, "credential_denied"
            values = [v for k, v in scope.get("headers", []) if k.lower() == b"authorization"]
            if len(values) == 1 and values[0][:7].lower() == b"bearer ":
                token = values[0][7:]
                if 32 <= len(token) <= 256:
                    digest = hashlib.sha256(token).hexdigest()
                    matched = None
                    for row in rows:
                        if hmac.compare_digest(digest, row["sha256"]):
                            matched = row
                    if matched and matched["enabled"] and self.clock() < matched["expires_at"]:
                        principal = matched["id"]
                        status, reason = 403, "scope_denied"
                        if READ in matched["scopes"]:
                            LOG.info(json.dumps(dict(request_id=request_id, principal=principal, decision="allow", reason="reader")))
                            child = dict(scope)
                            child["seel.identity"] = dict(principal=principal, scopes=[READ], request_id=request_id)
                            return await self.app(child, receive, send)
        LOG.info(json.dumps(dict(request_id=request_id, principal=principal, decision="deny", reason=reason)))
        headers = [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]
        if status == 401:
            headers.append((b"www-authenticate", b'Bearer realm="BOOK-VACUA"'))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": b'{"error":"access_denied"}'})
