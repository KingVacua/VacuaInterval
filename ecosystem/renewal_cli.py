'''Renewal sweep and bot plan. Report-only: writes at most the paths you name, nothing else.'''
import argparse
import json
import os
import sys
from datetime import date, datetime

import renewal_checks as checks
import renewal_core as core
import renewal_limits as limits
import renewal_qubo as qubo

BAR = 24


def run(items, today, capacity=8, seed=7, max_seconds=3.0, applied=(), root=None, state=None,
        now=None, kill=False):
    problems = core.validate(items)
    report = {'mode': 'report', 'today': today.isoformat(), 'problems': problems}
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


def _write(path, text):
    if os.path.islink(path):
        raise SystemExit('Refusing symlink output')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


def _read_json(path):
    if path and os.path.exists(path) and not os.path.islink(path) and os.path.getsize(path) <= 1048576:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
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
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    applied = []
    if a.ledger and os.path.exists(a.ledger):
        with open(a.ledger, encoding='utf-8') as fh:
            applied = [ln.strip() for ln in fh if ln.strip()]
    try:
        data = _read_json(a.items)
        items = data['items'] if isinstance(data, dict) else data
        if items is None:
            raise ValueError('MISSING')
    except (OSError, ValueError, KeyError) as exc:
        print('RENEWAL:UNREADABLE_ITEMS', type(exc).__name__)
        return 1 if a.strict else 0
    kill = os.environ.get('AUTOMATIONS_ENABLED', 'true').lower() in ('false', '0', 'no')
    report = run(items, today, a.capacity, a.seed, a.max_seconds, applied, a.root, _read_json(a.state), None, kill)
    print('RENEWAL:%s;BATCH:%s' % (report['status'], report.get('batch_id', '-')))
    if a.report:
        _write(a.report, json.dumps(report, indent=2))
    if a.summary:
        with open(a.summary, 'a', encoding='utf-8') as fh:
            fh.write(markdown(report))
    return 1 if a.strict and report['status'] == 'INVALID_SCHEMA' else 0


if __name__ == '__main__':
    sys.exit(main())
