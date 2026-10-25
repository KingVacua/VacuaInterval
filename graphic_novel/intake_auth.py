"""INT-01: signed intake verification, not durable event acceptance."""
import hashlib
import hmac
import json
import re
import sqlite3
import time

class IntakeRejected(ValueError):
    pass

class SQLiteReplayGuard:
    """Single SQLite database on durable local storage; not a multi-host backend."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""CREATE TABLE IF NOT EXISTS intake_nonce(
            key_id TEXT, nonce TEXT, expires INTEGER NOT NULL,
            PRIMARY KEY(key_id,nonce));
            CREATE TABLE IF NOT EXISTS intake_rate(
            key_id TEXT, bucket INTEGER, count INTEGER NOT NULL,
            PRIMARY KEY(key_id,bucket));""")
        self.db.commit()

    def consume(self, key_id, nonce, now, expires, limit):
        bucket = now // 60
        try:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('DELETE FROM intake_nonce WHERE expires < ?', (now,))
            self.db.execute('DELETE FROM intake_rate WHERE bucket < ?', (bucket - 1,))
            if self.db.execute('SELECT 1 FROM intake_nonce WHERE key_id=? AND nonce=?', (key_id,nonce)).fetchone():
                raise IntakeRejected('replay')
            row = self.db.execute('SELECT count FROM intake_rate WHERE key_id=? AND bucket=?', (key_id,bucket)).fetchone()
            if row and row[0] >= limit:
                raise IntakeRejected('rate_limit')
            self.db.execute('INSERT INTO intake_nonce VALUES(?,?,?)', (key_id,nonce,expires))
            self.db.execute('INSERT INTO intake_rate VALUES(?,?,1) ON CONFLICT(key_id,bucket) DO UPDATE SET count=count+1', (key_id,bucket))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()

def _object(pairs):
    obj = {}
    for key,value in pairs:
        if key in obj:
            raise IntakeRejected('duplicate_json_key')
        obj[key] = value
    return obj

def verify_input(raw, headers, keys, guard, *, now=None, max_bytes=262144, window=300, rate_limit=60):
    """keys: trusted key_id -> {secret:bytes, project_id:str, principal:str}."""
    if type(raw) is not bytes or len(raw) > max_bytes:
        raise IntakeRejected('body_size_or_type')
    if window < 1 or rate_limit < 1:
        raise ValueError('invalid verifier configuration')
    now = int(time.time()) if now is None else int(now)
    names = ('x-key-id','x-project-id','x-timestamp','x-nonce','x-signature')
    if not isinstance(headers,dict) or any(not isinstance(headers.get(n),str) for n in names):
        raise IntakeRejected('missing_headers')
    key_id,project,timestamp,nonce,signature = (headers[n] for n in names)
    if any(not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', s) for s in (key_id,project)):
        raise IntakeRejected('invalid_identifier')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,128}',nonce) or not re.fullmatch(r'[0-9]{1,12}',timestamp):
        raise IntakeRejected('invalid_nonce_or_timestamp')
    if not re.fullmatch(r'[0-9a-f]{64}', signature):
        raise IntakeRejected('invalid_signature_format')
    key = keys.get(key_id)
    if not key or key.get('project_id') != project:
        raise IntakeRejected('unauthorized')
    secret = key.get('secret')
    if not isinstance(secret,bytes) or len(secret) < 32 or not key.get('principal'):
        raise ValueError('invalid trusted key configuration')
    ts = int(timestamp)
    if abs(now-ts) > window:
        raise IntakeRejected('expired_timestamp')
    message = ('intake-v1\n'+key_id+'\n'+project+'\n'+timestamp+'\n'+nonce+'\n').encode() + raw
    expected = hmac.new(secret,message,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,signature):
        raise IntakeRejected('unauthorized')
    try:
        body = json.loads(raw.decode('utf-8'),object_pairs_hook=_object,parse_constant=lambda x: (_ for _ in ()).throw(IntakeRejected('nonfinite_json')))
    except (UnicodeError,ValueError,RecursionError) as exc:
        raise IntakeRejected('invalid_json') from exc
    if not isinstance(body,dict) or set(body) != {'event_id','event_type','schema_version','payload'}:
        raise IntakeRejected('invalid_envelope')
    if any(not isinstance(body[k],str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',body[k]) for k in ('event_id','event_type')):
        raise IntakeRejected('invalid_event_identifier')
    if type(body['schema_version']) is not int or body['schema_version'] != 1 or not isinstance(body['payload'],dict):
        raise IntakeRejected('invalid_schema')
    # Reserve only after all checks; backend failure propagates, never permits input.
    guard.consume(key_id,nonce,now,ts+window,rate_limit)
    return {'verification_status':'verified_not_persisted','project_id':project,
            'authenticated_principal':key['principal'],'source':key_id,
            'source_event_id':body['event_id'],'event_type':body['event_type'],
            'schema_version':body['schema_version'],'payload':body['payload'],
            'payload_sha256':hashlib.sha256(raw).hexdigest(),
            'authority_claim':'proposed'}
