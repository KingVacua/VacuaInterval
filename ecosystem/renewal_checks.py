'''Read-only verifier: lets a seed prove its own state. No network, no writes, no subprocess.'''
import os

MAX_BYTES = 1048576


def _safe_path(root, rel):
    if not isinstance(rel, str) or not rel or os.path.isabs(rel) or '\x00' in rel:
        return None
    if not isinstance(root, (str, bytes, os.PathLike)):
        return None
    try:
        base = os.path.realpath(root)
        full = os.path.realpath(os.path.join(base, rel))
    except (OSError, ValueError, TypeError):
        return None
    if full != base and not full.startswith(base + os.sep):
        return None
    return full


def run_check(spec, root):
    '''Return PASS, FAIL or UNKNOWN. UNKNOWN never counts as proof of freshness.'''
    if not isinstance(spec, dict):
        return 'UNKNOWN'
    kind = spec.get('type')
    path = _safe_path(root, spec.get('path'))
    if path is None:
        return 'UNKNOWN'
    try:
        if kind == 'file_exists':
            return 'PASS' if os.path.isfile(path) else 'FAIL'
        if kind not in ('file_contains', 'file_not_contains'):
            return 'UNKNOWN'
        text = spec.get('text')
        if not isinstance(text, str) or not text:
            return 'UNKNOWN'
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_BYTES:
            return 'UNKNOWN'
        with open(path, encoding='utf-8', errors='replace') as fh:
            found = text in fh.read(MAX_BYTES + 1)
    except OSError:
        return 'UNKNOWN'
    return 'PASS' if found == (kind == 'file_contains') else 'FAIL'


def run_all(items, root):
    results = {}
    for it in items or []:
        if not isinstance(it, dict):
            continue
        iid = it.get('id')
        if isinstance(iid, str) and iid and it.get('check'):
            results[iid] = run_check(it['check'], root)
    return results
