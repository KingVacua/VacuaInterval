'''Renewal sweep and bot plan. Report-only: writes at most the paths you name, nothing else.'''
import argparse
import json
import math
import os
import sys
import tempfile
from datetime import date, datetime

import renewal_checks as checks
import renewal_core as core
import renewal_limits as limits
import renewal_qubo as qubo

BAR = 24
MAX_BYTES = checks.MAX_BYTES


class CliError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CliError('invalid arguments')


def _one_line(text):
    return ' '.join(str(text).split())


def _same_path(first, second):
    try:
        return os.path.realpath(os.path.abspath(os.fspath(first))) == os.path.realpath(os.path.abspath(os.fspath(second)))
    except (TypeError, ValueError, OSError):
        return False


def run(items, today, capacity=8, seed=7, max_seconds=3.0, applied=(), root=None, state=None,
        now=None, kill=False):
    problems = list(core.validate(items))
    if not (isinstance(capacity, int) and not isinstance(capacity, bool) and 1 <= capacity <= 1000):
        problems.append('CAPACITY:OUT_OF_RANGE')
    if not (isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed <= 2 ** 32 - 1):
        problems.append('SEED:OUT_OF_RANGE')
    if not (isinstance(max_seconds, (int, float)) and not isinstance(max_seconds, bool)
            and math.isfinite(max_seconds) and 0 < max_seconds <= 60):
        problems.append('MAX_SECONDS:OUT_OF_RANGE')
    if state is not None and not limits.validate_state(state):
        problems.append('STATE:INVALID')
    report = {'mode': 'report', 'today': today.isoformat() if hasattr(today, 'isoformat') else str(today),
              'problems': sorted(set(problems))}
    if problems:
        report['status'] = 'INVALID_SCHEMA'
        return report
    now = now or datetime(today.year, today.month, today.day, 12, 0, 0)
    results = checks.run_all(items, root) if root else {}
    rows = core.analyse(items, today, results)
    lane_policy = {r['lane']: next((it.get('policy') for it in items if it['id'] == r['id']), {}) or {}
                   for r in rows if r['kind'] == 'root'}
    counts = {s: sum(1 for r in rows if r['state'] == s) for s in core.STATES}
    stale = [r for r in rows if r['state'] != 'FRESH' and r['kind'] != 'root']
    owner = sorted((r for r in stale if not r['eligible_auto']), key=lambda r: -r['priority'])
    run_rows, blocked = core.split_blocked([r for r in stale if r['eligible_auto'] or r['state'] != 'FRESH'], capacity)
    units = core.make_units(run_rows, capacity) if run_rows else []
    prio = {u['uid']: u['priority'] for u in units}
    order = core.topo_order([u['uid'] for u in units], prio, {u['uid']: u['deps'] for u in units}) if units else []
    idx = {uid: k for k, uid in enumerate(order)}
    ordered = [next(u for u in units if u['uid'] == uid) for uid in order]
    cand = [{'p': u['priority'], 'e': u['effort'], 'deps': [idx[d] for d in u['deps']]} for u in ordered]
    chosen, diag = (qubo.solve(cand, capacity, list(range(len(cand))), seed, max_seconds)
                    if cand else ([], {'chosen': 'none', 'label': 'SIMULATED_CLASSICAL_CPU'}))
    selected = [u for u, on in zip(ordered, chosen) if on]
    deferred = [u for u, on in zip(ordered, chosen) if not on]
    batch_id, tasks = core.build_batch(selected)
    noop = batch_id in set(applied)
    plan = core.plan_capacity(ordered, list(order), capacity, rows, today, lane_policy, owner)
    bot = limits.bot_plan([] if noop else tasks, lane_policy, {'kill_switch': kill}, state, now)
    report.update({
        'status': 'NOOP_ALREADY_APPLIED' if noop else ('NOTHING_TO_DO' if not tasks else 'BATCH_READY'),
        'counts': counts, 'capacity': capacity, 'batch_id': batch_id, 'solver': diag,
        'tasks': [] if noop else tasks, 'bot_plan': bot, 'capacity_plan': plan,
        'checks': results,
        'blocked': [{'id': r['id'], 'why': r['blocked_reason']} for r in blocked],
        'owner_queue': [{'id': r['id'], 'state': r['state'], 'priority': r['priority'], 'reasons': r['reasons'],
                         'options': r['options']} for r in owner],
        'deferred_next_batch': [{'task_id': u['uid'], 'items': u['items']} for u in deferred],
        'ranked': sorted(({'id': r['id'], 'state': r['state'], 'priority': r['priority'], 'next': r['next']}
                          for r in stale), key=lambda r: -r['priority'])})
    return report


def markdown(report):
    out = ['## Renewal sweep', '', 'Mode: `report` (changes nothing). Status: `%s`' % report.get('status'), '']
    if report.get('problems'):
        return '\n'.join(out + ['Schema problems:'] + ['- `%s`' % p for p in report['problems'][:50]]) + '\n'
    total = max(1, sum(report['counts'].values()))
    out += ['| State | Items | Bar |', '|---|---|---|']
    for s in core.STATES:
        n = report['counts'][s]
        out.append('| %s | %d | %s |' % (s, n, '#' * round(BAR * n / total)))
    out += ['', 'Batch `%s` (capacity %s, solver `%s`, %s)' % (
        report['batch_id'], report['capacity'], report['solver'].get('chosen'), report['solver'].get('label')), '']
    if report['tasks']:
        allowed = {a['task_id'] for a in report['bot_plan']['allowed']}
        denied = {d['task_id']: d['reason'] for d in report['bot_plan']['denied']}
        out += ['| Task | Action | Target | Items | Bot |', '|---|---|---|---|---|']
        for t in report['tasks']:
            gate = 'allowed' if t['task_id'] in allowed else 'denied: ' + denied.get(t['task_id'], '?')
            out.append('| %s | %s | %s | %s | %s |' % (t['task_id'], t['action'], t['target'], ', '.join(t['items']), gate))
    plan = report['capacity_plan']
    out += ['', 'Capacity: backlog %s vs %s per batch, %s batch(es) to clear.' % (
        plan['backlog_effort'], plan['capacity'], plan['batches_to_clear'])]
    if plan['signals']:
        out += ['', '| Signal | What | When | Suggestion |', '|---|---|---|---|']
        out += ['| %s | %s | %s | %s |' % (s['code'], s['what'], s['when'], s['suggest']) for s in plan['signals']]
    if report['blocked']:
        out += ['', 'Blocked: ' + ', '.join('`%s` (%s)' % (b['id'], b['why']) for b in report['blocked'])]
    if report['owner_queue']:
        out += ['', 'Owner queue (never auto-applied):']
        out += ['- `%s` %s p=%s' % (r['id'], r['state'], r['priority']) for r in report['owner_queue']]
    return '\n'.join(out) + '\n'


def _read_bytes(path, what):
    if not isinstance(path, str) or not path or '\x00' in path:
        raise CliError(what + ' file missing')
    try:
        if not os.path.isfile(path):
            raise CliError(what + ' file missing')
        if os.path.getsize(path) > MAX_BYTES:
            raise CliError(what + ' file too large')
        with open(path, 'rb') as fh:
            raw = fh.read(MAX_BYTES + 1)
    except CliError:
        raise
    except OSError:
        raise CliError(what + ' file unreadable')
    if len(raw) > MAX_BYTES:
        raise CliError(what + ' file too large')
    return raw


def _read_text(path, what):
    raw = _read_bytes(path, what)
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise CliError(what + ' file is not valid UTF-8')


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate key')
        out[key] = value
    return out


def _bad_constant(value):
    raise ValueError('invalid JSON constant')


def _read_json(path, what):
    text = _read_text(path, what)
    if not text.strip():
        raise CliError(what + ' JSON is empty')
    try:
        return json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_bad_constant)
    except (ValueError, TypeError, RecursionError):
        raise CliError(what + ' JSON is invalid')


def _load_items(path):
    data = _read_json(path, 'items')
    if isinstance(data, dict):
        if any(key not in ('items', 'note', 'version') for key in data):
            raise CliError('items JSON has unknown field')
        if 'items' not in data:
            raise CliError('items JSON has no items list')
        items = data['items']
    elif isinstance(data, list):
        items = data
    else:
        raise CliError('items JSON has wrong type')
    if not isinstance(items, list):
        raise CliError('items JSON has wrong type')
    return items


def _load_ledger(path):
    if not path:
        return []
    return [line.strip() for line in _read_text(path, 'ledger').splitlines() if line.strip()]


def _load_state(path):
    if not path:
        return None
    state = _read_json(path, 'state')
    if state is None or not limits.validate_state(state):
        raise CliError('state JSON is invalid')
    return state


def _atomic_write(path, text, append=False):
    if not isinstance(path, str) or not path or '\x00' in path:
        raise CliError('invalid output path')
    if os.path.islink(path):
        raise CliError('output path is a symlink')
    file_path = os.path.abspath(path)
    directory = os.path.dirname(file_path) or '.'
    if not os.path.isdir(directory):
        raise CliError('output directory missing')
    old = ''
    if append and os.path.exists(path):
        if not os.path.isfile(path) or os.path.islink(path):
            raise CliError('output path is not a file')
        try:
            with open(path, encoding='utf-8') as fh:
                old = fh.read()
        except (OSError, UnicodeDecodeError):
            raise CliError('output file unreadable')
    fd = tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=directory, prefix='.tmp-')
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fd = None
            fh.write(old + text)
        if os.path.islink(path):
            raise CliError('output path is a symlink')
        os.replace(tmp, path)
        tmp = None
    except CliError:
        raise
    except OSError:
        raise CliError('cannot write output')
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def main(argv=None):
    ap = _Parser()
    ap.add_argument('--items', default='ecosystem/renewal_items.json')
    ap.add_argument('--root', help='repo checkout used by seed self-checks (read-only)')
    ap.add_argument('--today')
    ap.add_argument('--capacity', type=int, default=8)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--max-seconds', type=float, default=3.0)
    ap.add_argument('--ledger')
    ap.add_argument('--state')
    ap.add_argument('--report')
    ap.add_argument('--summary')
    ap.add_argument('--strict', action='store_true')
    try:
        a = ap.parse_args(argv)
        if not (1 <= a.capacity <= 1000):
            raise CliError('invalid capacity')
        if not (0 <= a.seed <= 2 ** 32 - 1):
            raise CliError('invalid seed')
        if not (math.isfinite(a.max_seconds) and 0 < a.max_seconds <= 60):
            raise CliError('invalid max-seconds')
        if a.today:
            try:
                today = date.fromisoformat(a.today)
            except (ValueError, TypeError):
                raise CliError('invalid today')
        else:
            today = date.today()
        if a.root is not None and not os.path.isdir(a.root):
            raise CliError('root directory missing')
        items = _load_items(a.items)
        applied = _load_ledger(a.ledger)
        state = _load_state(a.state)
        inputs = [a.items]
        if a.ledger:
            inputs.append(a.ledger)
        if a.state:
            inputs.append(a.state)
        if a.root:
            for it in items:
                if isinstance(it, dict):
                    chk = it.get('check')
                    if isinstance(chk, dict) and isinstance(chk.get('path'), str):
                        inputs.append(os.path.join(a.root, chk['path']))
        for out in (a.report, a.summary):
            if out and any(_same_path(out, inp) for inp in inputs):
                raise CliError('output path conflicts with input')
        kill = os.environ.get('AUTOMATIONS_ENABLED', 'true').lower() in ('false', '0', 'no')
        report = run(items, today, a.capacity, a.seed, a.max_seconds, applied, a.root, state, None, kill)
        if a.report:
            _atomic_write(a.report, json.dumps(report, indent=2, sort_keys=True) + '\n')
        if a.summary:
            _atomic_write(a.summary, markdown(report), append=True)
    except CliError as exc:
        print('Error: ' + _one_line(str(exc)), file=sys.stderr)
        return 2
    except Exception:
        print('Error: unexpected failure', file=sys.stderr)
        return 1
    print('RENEWAL:%s;BATCH:%s' % (report['status'], report.get('batch_id', '-')))
    return 1 if a.strict and report['status'] == 'INVALID_SCHEMA' else 0


if __name__ == '__main__':
    sys.exit(main())
