"""Strict Story Addition Records. Record flags are not authorization receipts."""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import time
import uuid

SAR_KINDS = ('event', 'character', 'rule', 'location', 'relationship', 'clue', 'visual', 'seed', 'revision')
CONFIDENCE_LEVELS = ('low', 'medium', 'high')
REQUIRED_FIELDS = ('sar_id', 'session_id', 'base_ledger_rev', 'kind', 'entities', 'content')
MAX_RECORD_BYTES = 65536
FIELDS = set(REQUIRED_FIELDS) | {'time_anchor', 'origin', 'user_approved', 'supersedes', 'changes', 'content_hash'}

class SALError(ValueError):
    pass

def identifier(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', value) is not None

def new_sar_id():
    return f'{int(time.time() * 1000):013d}-{uuid.uuid4().hex[:8]}'

def normalize_content(content):
    if type(content) is not str:
        raise SALError('content must be a string')
    return re.sub(r'\s+', ' ', content).strip().lower()

def content_hash(content):
    return hashlib.sha256(normalize_content(content).encode('utf-8')).hexdigest()

def check_anchor(anchor):
    if anchor is None:
        return
    if type(anchor) is not dict or set(anchor) - {'thread', 'after', 'before', 'confidence'}:
        raise SALError('invalid time_anchor fields')
    if anchor.get('confidence') not in CONFIDENCE_LEVELS:
        raise SALError('invalid time_anchor confidence')
    values = [anchor.get(k) for k in ('thread', 'after', 'before')]
    if any(v is not None and (type(v) is not str or not v.strip() or len(v)>256) for v in values) or not any(values):
        raise SALError('invalid time_anchor placement')

def check_entities(entities):
    if type(entities) is not list or not 1 <= len(entities) <= 128:
        raise SALError('entities must be a bounded list')
    if any(not identifier(e) for e in entities) or len(set(entities)) != len(entities):
        raise SALError('invalid or duplicate entity identifiers')

@dataclass
class SAR:
    sar_id: str
    session_id: str
    base_ledger_rev: str
    kind: str
    entities: list
    content: str
    time_anchor: dict | None = None
    origin: str = 'assistant-proposal'  # fail closed: approval needs explicit user origin
    user_approved: bool = False
    supersedes: str | None = None
    changes: dict | None = None
    content_hash: str = ''

    def __post_init__(self):
        if self.content_hash == '':
            self.content_hash = content_hash(self.content)

    def validate(self):
        if not identifier(self.sar_id) or not identifier(self.session_id):
            raise SALError('invalid record/session identifier')
        if type(self.base_ledger_rev) is not str or re.fullmatch(r'(0|[1-9][0-9]{0,19})', self.base_ledger_rev) is None:
            raise SALError('base_ledger_rev must be a decimal revision string')
        if type(self.kind) is not str or self.kind not in SAR_KINDS:
            raise SALError('invalid record kind')
        check_entities(self.entities)
        if type(self.content) is not str or not self.content.strip():
            raise SALError('content must be nonempty text')
        if type(self.content_hash) is not str or self.content_hash != content_hash(self.content):
            raise SALError('content digest mismatch')
        if type(self.user_approved) is not bool:
            raise SALError('user_approved must be a JSON boolean; not an authorization receipt')
        if self.user_approved and self.origin != 'user':
            raise SALError('assistant proposals cannot grant approval')
        if type(self.origin) is not str or self.origin not in ('user', 'assistant-proposal'):
            raise SALError('invalid origin')
        check_anchor(self.time_anchor)
        if self.kind == 'revision':
            if not identifier(self.supersedes) or type(self.changes) is not dict or not self.changes:
                raise SALError('revision requires target and changes')
            if set(self.changes) - {'content', 'entities', 'time_anchor'}:
                raise SALError('revision cannot change identity, approval or authority fields')
            if 'content' in self.changes and (type(self.changes['content']) is not str or not self.changes['content'].strip()):
                raise SALError('invalid changed content')
            if 'entities' in self.changes:
                check_entities(self.changes['entities'])
            if 'time_anchor' in self.changes:
                check_anchor(self.changes['time_anchor'])
        elif self.supersedes is not None or self.changes is not None:
            raise SALError('only revisions may carry target/changes')
        try:
            encoded = json.dumps(self.to_dict(), ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (TypeError, ValueError, UnicodeError) as exc:
            raise SALError('invalid record encoding') from exc
        if len(encoded) > MAX_RECORD_BYTES:
            raise SALError('record exceeds 64 KiB')

    def to_dict(self):
        return {name: getattr(self, name) for name in ('sar_id', 'session_id', 'base_ledger_rev', 'kind', 'entities', 'content', 'time_anchor', 'origin', 'user_approved', 'supersedes', 'changes', 'content_hash')}

    @classmethod
    def from_dict(cls, value):
        if type(value) is not dict or set(value)-FIELDS or not set(REQUIRED_FIELDS)<=set(value):
            raise SALError('missing or unknown record fields')
        if 'content_hash' in value and (type(value['content_hash']) is not str or re.fullmatch(r'[0-9a-f]{64}', value['content_hash']) is None):
            raise SALError('invalid supplied digest')
        result = cls(**value)
        result.validate()
        return result

    def inbox_path(self):
        self.validate()
        return f'storyflow/inbox/{self.session_id}/{self.sar_id}.json'

    def save(self, driver):
        self.validate()
        path = self.inbox_path()
        def same_record():
            existing = load_sar(path, driver)
            if existing.to_dict() != self.to_dict():
                raise SALError('inbox identity collision: complete envelopes differ')
            return path
        if driver.exists(path):
            return same_record()
        try:
            driver.write_once(path, json.dumps(self.to_dict(), ensure_ascii=False, allow_nan=False, indent=2))
        except FileExistsError:
            return same_record()
        return path

def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise SALError('duplicate JSON key')
            result[key] = value
        return result
    def nonfinite(_):
        raise SALError('nonfinite JSON number')
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)
    except (TypeError, ValueError, RecursionError) as exc:
        raise SALError('invalid record JSON') from exc

def load_sar(path, driver):
    raw = driver.read(path)
    if len(raw.encode('utf-8')) > MAX_RECORD_BYTES:
        raise SALError('record exceeds 64 KiB')
    record = SAR.from_dict(strict_json(raw))
    if path != record.inbox_path():
        raise SALError('record identity does not match inbox path')
    return record
