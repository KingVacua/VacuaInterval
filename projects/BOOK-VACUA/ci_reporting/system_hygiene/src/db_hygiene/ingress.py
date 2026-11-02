"""Adapter only: caller validates trusted metadata and owns transaction commit."""
from pathlib import Path
import re
from .core import HygieneError

def load_handler(directory):
    source=(Path(directory)/'handle_payload_collision.sql').read_text(encoding='utf-8')
    return re.sub(r'\$(\d+)\b',lambda m:f'%(p{m[1]})s',source)

def classify_conflict(connection,handler,bindings):
    if set(bindings)!={f'p{i}' for i in range(1,16)}:
        raise HygieneError('Collision handler requires exactly p1 through p15')
    # NEW READ COMMITTED statement after no-insert; durability requires caller commit.
    return connection.execute(handler,bindings).fetchone()
