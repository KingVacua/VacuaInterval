'''Renewal engine: keeps every registered item from silently falling behind.

Stdlib only and read-only. It validates records, classifies freshness, lets seeds verify
themselves, groups work so one target is never split without need, and plans capacity.
'''
import hashlib
import heapq
import math
import os
import re
from datetime import date, timedelta

KINDS = ('workflow', 'repo', 'env', 'decision', 'page', 'dependency', 'doc', 'automation', 'service', 'root')
TIERS = ('self-serve', 'auto-fix-review', 'owner-only')
CANON = ('WORKING_SELECTION', 'CANON')
ACTIONS = ('renew', 'restructure', 'relocate', 'retire', 're-examine')
STATES = ('FRESH', 'DUE', 'STALE', 'EXPIRED')
CHECKS = ('file_exists', 'file_contains', 'file_not_contains')
REQUIRED = ('id', 'kind', 'title', 'tier', 'canon_status', 'risk', 'review_interval_days')
FLOOR = {'FRESH': 0.0, 'DUE': 0.7, 'STALE': 1.0, 'EXPIRED': 1.5}
THRESHOLDS = (0.7, 1.0, 1.5)
MAX_ITEMS = 2000
ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
ITEM_FIELDS = frozenset((
    'id', 'kind', 'title', 'tier', 'canon_status', 'risk', 'review_interval_days',
    'last_verified_at', 'changed_at', 'depends_on', 'successor_id', 'failing', 'effort',
    'action', 'target', 'lane', 'options', 'check', 'policy'))
CHECK_FIELDS = frozenset(('type', 'path', 'text'))
OPTION_FIELDS = frozenset(('id', 'effect'))
POLICY_FIELDS = frozenset((
    'kill_switch', 'max_tasks_per_run', 'max_effort_per_day', 'max_effort_per_batch',
    'breaker_failures', 'breaker_cooldown_hours', 'retry_max', 'retry_backoff_minutes',
    'lease_ttl_minutes'))
POLICY_LIMITS = {
    'max_tasks_per_run': (1, 1000),
    'max_effort_per_day': (1, 100000),
    'max_effort_per_batch': (0, 10000),
    'breaker_failures': (1, 100),
    'breaker_cooldown_hours': (1, 8760),
    'retry_max': (0, 20),
    'lease_ttl_minutes': (1, 1440),
}


def parse_day(value):
    return date.fromisoformat(value) if value else None


def _int(v, lo, hi=None):
    return isinstance(v, int) and not isinstance(v, bool) and v >= lo and (hi is None or v <= hi)


def _bad_rel_path(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        return True
    if '\x00' in value or '\\' in value or value.startswith('/') or os.path.isabs(value):
        return True
    return any(part in ('', '.', '..') for part in value.split('/'))


def _valid_check(check):
    if not isinstance(check, dict) or any(k not in CHECK_FIELDS for k in check):
        return False
    kind = check.get('type')
    if kind not in CHECKS or _bad_rel_path(check.get('path')):
        return False
    if kind in ('file_contains', 'file_not_contains'):
        text = check.get('text')
        return isinstance(text, str) and bool(text)
    if 'text' in check:
        return isinstance(check['text'], str) and bool(check['text'])
    return True


def _valid_options(options):
    if not isinstance(options, list):
        return False
    seen = set()
    for opt in options:
        if not isinstance(opt, dict) or any(k not in OPTION_FIELDS for k in opt):
            return False
        oid, effect = opt.get('id'), opt.get('effect')
        if not isinstance(oid, str) or not oid or not isinstance(effect, str) or not effect:
            return False
        if oid in seen:
            return False
        seen.add(oid)
    return True


def _valid_policy(policy):
    if not isinstance(policy, dict):
        return False
    for key, val in policy.items():
        if key not in POLICY_FIELDS:
            return False
        if key == 'kill_switch':
            if not isinstance(val, bool):
                return False
        elif key == 'retry_backoff_minutes':
            if not isinstance(val, list) or not (1 <= len(val) <= 20):
                return False
            if any(not _int(x, 1, 1440) for x in val):
                return False
        else:
            lo, hi = POLICY_LIMITS[key]
            if not _int(val, lo, hi):
                return False
    return True


def _safe_field(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', value) else '?'


def validate(items):
    problems, ids = [], {}
    if not isinstance(items, list):
        return ['ITEMS:NOT_A_LIST']
    if len(items) > MAX_ITEMS:
        return ['ITEMS:TOO_MANY']
    for n, it in enumerate(items):
        label = 'item[%d]' % n
        if not isinstance(it, dict):
            problems.append(label + ':NOT_OBJECT')
            continue
        raw_id = it.get('id')
        if 'id' not in it:
            iid = label
        elif not isinstance(raw_id, str) or not ID_RE.fullmatch(raw_id):
            iid = label
            problems.append(label + ':BAD_ID')
        else:
            iid = raw_id
            if iid in ids:
                problems.append('%s:DUPLICATE_ID' % iid)
            else:
                ids[iid] = it
        problems += ['%s:MISSING_%s' % (iid, k) for k in REQUIRED if k not in it]
        problems += ['%s:UNKNOWN_FIELD:%s' % (iid, _safe_field(field)) for field in it if field not in ITEM_FIELDS]
        for field, allowed in (('kind', KINDS), ('tier', TIERS), ('canon_status', CANON)):
            if field in it and (not isinstance(it[field], str) or it[field] not in allowed):
                problems.append('%s:BAD_%s' % (iid, field.upper()))
        if 'title' in it and (not isinstance(it['title'], str) or not it['title'].strip() or len(it['title']) > 500):
            problems.append('%s:BAD_TITLE' % iid)
        if 'risk' in it and not _int(it['risk'], 1, 5):
            problems.append('%s:BAD_RISK' % iid)
        if 'review_interval_days' in it and not _int(it['review_interval_days'], 1, 3650):
            problems.append('%s:BAD_INTERVAL' % iid)
        if 'effort' in it and not _int(it['effort'], 1, 5):
            problems.append('%s:BAD_EFFORT' % iid)
        if 'action' in it and it['action'] is not None and (not isinstance(it['action'], str) or it['action'] not in ACTIONS):
            problems.append('%s:BAD_ACTION' % iid)
        if it.get('check') is not None and not _valid_check(it['check']):
            problems.append('%s:BAD_CHECK' % iid)
        if it.get('options') is not None and not _valid_options(it['options']):
            problems.append('%s:BAD_OPTIONS' % iid)
        if it.get('policy') is not None and not _valid_policy(it['policy']):
            problems.append('%s:BAD_POLICY' % iid)
        for field in ('last_verified_at', 'changed_at'):
            if field in it and it[field] is not None:
                val = it[field]
                if not isinstance(val, str) or not val:
                    problems.append('%s:BAD_DATE_%s' % (iid, field))
                else:
                    try:
                        parse_day(val)
                    except (ValueError, TypeError):
                        problems.append('%s:BAD_DATE_%s' % (iid, field))
        if 'depends_on' in it and it['depends_on'] is not None:
            deps = it['depends_on']
            if not isinstance(deps, list):
                problems.append('%s:BAD_DEPENDS_ON' % iid)
            else:
                seen = set()
                for ref in deps:
                    if not isinstance(ref, str) or not ID_RE.fullmatch(ref):
                        problems.append('%s:BAD_DEPENDS_ON' % iid)
                    elif ref in seen:
                        problems.append('%s:DUPLICATE_DEPENDENCY' % iid)
                    else:
                        seen.add(ref)
        if 'successor_id' in it and it['successor_id'] is not None:
            succ = it['successor_id']
            if not isinstance(succ, str) or not ID_RE.fullmatch(succ):
                problems.append('%s:BAD_SUCCESSOR_ID' % iid)
        if 'failing' in it and not isinstance(it['failing'], bool):
            problems.append('%s:BAD_FAILING' % iid)
        if 'lane' in it and it['lane'] is not None and (not isinstance(it['lane'], str) or not it['lane'].strip() or len(it['lane']) > 128):
            problems.append('%s:BAD_LANE' % iid)
        if 'target' in it and it['target'] is not None and (not isinstance(it['target'], str) or not it['target'].strip() or len(it['target']) > 512):
            problems.append('%s:BAD_TARGET' % iid)
    for iid, it in sorted(ids.items()):
        deps = it.get('depends_on')
        if isinstance(deps, list):
            for ref in deps:
                if isinstance(ref, str) and ID_RE.fullmatch(ref) and ref not in ids:
                    problems.append('%s:UNKNOWN_DEPENDENCY:%s' % (iid, ref))
        succ = it.get('successor_id')
        if isinstance(succ, str) and ID_RE.fullmatch(succ) and succ not in ids:
            problems.append('%s:UNKNOWN_SUCCESSOR:%s' % (iid, succ))
        if it.get('action') == 'retire' and not succ:
            problems.append('%s:RETIRE_WITHOUT_SUCCESSOR' % iid)
    return sorted(set(problems + _cycles(ids)))


def _cycles(ids):
    state, found = {}, []

    def refs(node):
        deps = ids[node].get('depends_on')
        if not isinstance(deps, list):
            return []
        return [ref for ref in deps if isinstance(ref, str) and ref in ids]

    for start in sorted(ids):
        if start in state:
            continue
        state[start] = 1
        stack = [(start, iter(refs(start)))]
        while stack:
            node, it = stack[-1]
            try:
                ref = next(it)
            except StopIteration:
                state[node] = 2
                stack.pop()
                continue
            if state.get(ref) == 1:
                found.append('%s:CYCLE_VIA:%s' % (node, ref))
            elif ref not in state:
                state[ref] = 1
                stack.append((ref, iter(refs(ref))))
    return found


def classify(item, today, by_id, check=None):
    reasons = []
    last = parse_day(item.get('last_verified_at'))
    interval = item['review_interval_days']
    if last is None:
        ratio, st = None, 'EXPIRED'
        reasons.append('NEVER_VERIFIED')
    else:
        ratio = (today - last).days / interval
        st = 'FRESH' if ratio < 0.7 else 'DUE' if ratio < 1.0 else 'STALE' if ratio < 1.5 else 'EXPIRED'
    if item.get('failing'):
        st = 'EXPIRED'
        reasons.append('FAILING')
    for ref in item.get('depends_on', []) or []:
        dep = by_id.get(ref)
        changed = parse_day(dep.get('changed_at')) if dep else None
        if changed and (last is None or changed > last):
            reasons.append('UPSTREAM_CHANGED:' + ref)
            if STATES.index(st) < STATES.index('STALE'):
                st = 'STALE'
    if check == 'PASS':
        st, reasons = 'FRESH', ['CHECK_PASSED']
    elif check == 'FAIL':
        st = 'EXPIRED'
        reasons.append('CHECK_FAILED')
    elif check is not None:
        reasons.append('CHECK_UNKNOWN')
        if STATES.index(st) < STATES.index('STALE'):
            st = 'STALE'
    return st, ratio, reasons


def dependents_count(items):
    reverse = {it['id']: [] for it in items}
    for it in items:
        for ref in it.get('depends_on', []) or []:
            if ref in reverse:
                reverse[ref].append(it['id'])
    counts = {}
    for root in reverse:
        seen, stack = set(), list(reverse[root])
        while stack:
            cur = stack.pop()
            if cur not in seen and cur != root:
                seen.add(cur)
                stack.extend(reverse.get(cur, []))
        counts[root] = len(seen)
    return counts


def next_transition(item, today):
    last = parse_day(item.get('last_verified_at'))
    if last is None or item.get('failing'):
        return None
    ratio = (today - last).days / item['review_interval_days']
    for th in THRESHOLDS:
        if ratio < th:
            return {'to': STATES[THRESHOLDS.index(th) + 1],
                    'on': (last + timedelta(days=math.ceil(th * item['review_interval_days']))).isoformat()}
    return None


def analyse(items, today, checks=None):
    checks = checks or {}
    by_id = {it['id']: it for it in items}
    deps = dependents_count(items)
    rows = []
    for it in items:
        st, ratio, reasons = classify(it, today, by_id, checks.get(it['id']))
        eff = 3.0 if ratio is None else min(max(ratio, FLOOR[st]), 3.0)
        pr = round(it['risk'] * (0.5 + eff) * (1 + deps[it['id']]), 3) if st != 'FRESH' else 0.0
        rows.append({'id': it['id'], 'title': it['title'], 'kind': it['kind'], 'tier': it['tier'],
                     'canon_status': it['canon_status'], 'state': st, 'lane': it.get('lane', 'general'),
                     'age_ratio': None if ratio is None else round(ratio, 3), 'reasons': reasons,
                     'dependents': deps[it['id']], 'priority': pr,
                     'eligible_auto': it['tier'] != 'owner-only' and it['canon_status'] != 'CANON',
                     'effort': it.get('effort', 1), 'action': it.get('action') or 're-examine',
                     'target': it.get('target') or 'item:' + it['id'],
                     'depends_on': list(it.get('depends_on', []) or []),
                     'options': it.get('options') or [], 'check_result': checks.get(it['id']),
                     'next': next_transition(it, today)})
    return rows


def topo_order(nodes, prio, deps):
    '''nodes: ids; prio: id->priority; deps: id->iterable of ids. Dependencies first.'''
    indeg = {n: 0 for n in nodes}
    out = {n: [] for n in nodes}
    for n in nodes:
        for d in deps[n]:
            if d in indeg and d != n:
                indeg[n] += 1
                out[d].append(n)
    heap = [(-prio[n], n) for n in nodes if indeg[n] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        _, cur = heapq.heappop(heap)
        order.append(cur)
        for nxt in out[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(heap, (-prio[nxt], nxt))
    return order


def split_blocked(stale_rows, capacity):
    '''Rows the bot may plan vs rows blocked on an owner decision or too big for any batch.'''
    by_id = {r['id']: r for r in stale_rows}
    blocked = {}
    for r in stale_rows:
        if r['eligible_auto'] and r['effort'] > capacity:
            blocked[r['id']] = 'EXCEEDS_CAPACITY'
    changed = True
    while changed:
        changed = False
        for r in stale_rows:
            if not r['eligible_auto'] or r['id'] in blocked:
                continue
            for d in r['depends_on']:
                dep = by_id.get(d)
                if dep and (not dep['eligible_auto'] or d in blocked):
                    blocked[r['id']] = 'BLOCKED_BY:' + d
                    changed = True
                    break
    run = [r for r in stale_rows if r['eligible_auto'] and r['id'] not in blocked]
    return run, [dict(r, blocked_reason=blocked[r['id']]) for r in stale_rows if r['id'] in blocked]


def make_units(rows, capacity):
    '''Group by (action, target). Groups stay whole unless they exceed capacity or form a cycle.'''
    by_id = {r['id']: r for r in rows}
    order = topo_order([r['id'] for r in rows], {r['id']: r['priority'] for r in rows},
                       {r['id']: r['depends_on'] for r in rows})
    pos = {i: k for k, i in enumerate(order)}
    parent = {}
    keyed = {}
    for r in rows:
        keyed.setdefault((r['action'], r['target']), []).append(r['id'])
    for key, ids in keyed.items():
        for i in ids:
            parent[i] = ids[0]

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    while True:
        graph = {}
        for r in rows:
            u = find(r['id'])
            graph.setdefault(u, set())
            for d in r['depends_on']:
                if d in by_id and find(d) != u:
                    graph[u].add(find(d))
        cycle = _find_cycle(graph)
        if not cycle:
            break
        for node in cycle[1:]:
            parent[find(node)] = find(cycle[0])
    groups = {}
    for r in rows:
        groups.setdefault(find(r['id']), []).append(r['id'])
    units = []
    for ids in groups.values():
        ids = sorted(ids, key=lambda i: pos[i])
        chunks, cur, used = [], [], 0
        for i in ids:
            e = by_id[i]['effort']
            if cur and used + e > capacity:
                chunks.append(cur)
                cur, used = [], 0
            cur.append(i)
            used += e
        chunks.append(cur)
        for k, chunk in enumerate(chunks):
            head = by_id[chunk[0]]
            units.append({'action': head['action'], 'target': head['target'], 'items': chunk,
                          'part': [k + 1, len(chunks)], 'effort': sum(by_id[i]['effort'] for i in chunk),
                          'priority': round(sum(by_id[i]['priority'] for i in chunk), 3),
                          'lane': max((by_id[i] for i in chunk), key=lambda r: r['priority'])['lane']})
    for u in units:
        u['uid'] = _digest(u['action'], u['target'], ','.join(sorted(u['items'])))[:12]
    where = {i: u['uid'] for u in units for i in u['items']}
    for u in units:
        deps = {where[d] for i in u['items'] for d in by_id[i]['depends_on'] if d in where} - {u['uid']}
        if u['part'][0] > 1:
            deps.add(next(v['uid'] for v in units if v['action'] == u['action'] and v['target'] == u['target']
                          and v['part'] == [u['part'][0] - 1, u['part'][1]]))
        u['deps'] = sorted(deps)
    return units


def _find_cycle(graph):
    state = {}
    for start in sorted(graph):
        if start in state:
            continue
        state[start] = 1
        path = [start]
        stack = [(start, iter(sorted(graph.get(start, ()))))]
        while stack:
            node, refs = stack[-1]
            try:
                nxt = next(refs)
            except StopIteration:
                state[node] = 2
                path.pop()
                stack.pop()
                continue
            if state.get(nxt) == 1:
                return path[path.index(nxt):]
            if nxt not in state:
                state[nxt] = 1
                path.append(nxt)
                stack.append((nxt, iter(sorted(graph.get(nxt, ())))))
    return None


def _digest(*parts):
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()


def build_batch(selected_units):
    tasks = []
    for u in selected_units:
        tasks.append({'task_id': u['uid'], 'action': u['action'], 'target': u['target'], 'items': u['items'],
                      'effort': u['effort'], 'priority': u['priority'], 'lane': u['lane'],
                      'merged': len(u['items']) > 1, 'partial': u['part'][1] > 1, 'part': u['part']})
    tasks.sort(key=lambda t: (-t['priority'], t['task_id']))
    return (_digest(*sorted(t['task_id'] for t in tasks))[:16] if tasks else 'empty'), tasks


def batches_needed(units, order, cap, limit=60):
    done, rounds = set(), 0
    byu = {u['uid']: u for u in units}
    while len(done) < len(units):
        used, picked = 0, set()
        for uid in order:
            u = byu[uid]
            if uid in done or used + u['effort'] > cap or not all(d in done or d in picked for d in u['deps']):
                continue
            picked.add(uid)
            used += u['effort']
        if not picked or rounds >= limit:
            return None
        done |= picked
        rounds += 1
    return rounds


def merged_lane_cap(lane_policy, capacity):
    return (lane_policy or {}).get('max_effort_per_batch', capacity)


def plan_capacity(units, order, capacity, rows, today, lane_policies, owner_rows, horizon=7):
    total = sum(u['effort'] for u in units)
    need = {}
    for n in (1, 2, 4):
        need[n] = next((c for c in range(max([u['effort'] for u in units] + [1]), total + 1)
                        if batches_needed(units, order, c) is not None and batches_needed(units, order, c) <= n), None)
    cur = batches_needed(units, order, capacity) if units else 0
    arrivals = sorted((it['next']['on'], it['id'], it['effort']) for it in rows
                      if it['state'] == 'FRESH' and it['eligible_auto'] and it['kind'] != 'root' and it['next']
                      and it['next']['to'] == 'DUE' and it['next']['on'] <= (today + timedelta(days=horizon)).isoformat())
    arrive_effort = sum(a[2] for a in arrivals)
    lane_load = {}
    for u in units:
        lane_load[u['lane']] = lane_load.get(u['lane'], 0) + u['effort']
    owner_effort = sum(r['effort'] for r in owner_rows)
    signals = []
    if units and total > 1.5 * capacity:
        signals.append({'code': 'PRESSURE_HIGH', 'what': 'all lanes', 'when': today.isoformat(),
                        'detail': 'backlog effort %d vs capacity %d' % (total, capacity),
                        'suggest': 'raise capacity to %s to clear in 2 batches, or defer low-risk items' % need[2]})
    if arrive_effort > capacity:
        signals.append({'code': 'ARRIVALS_EXCEED_CAPACITY', 'what': arrivals[0][1], 'when': arrivals[0][0],
                        'detail': '%d effort arrives within %d days' % (arrive_effort, horizon),
                        'suggest': 'raise capacity or run the sweep more often before %s' % arrivals[0][0]})
    for lane, load in sorted(lane_load.items()):
        cap = merged_lane_cap(lane_policies.get(lane), capacity)
        if load > cap:
            signals.append({'code': 'LANE_OVERLOAD', 'what': 'lane:' + lane, 'when': today.isoformat(),
                            'detail': 'lane effort %d vs lane cap %d' % (load, cap),
                            'suggest': 'raise the lane cap in its root policy or split the lane'})
    for u in units:
        if u['part'][1] > 1 and u['part'][0] == 1:
            signals.append({'code': 'GROUP_SPLIT', 'what': u['target'], 'when': today.isoformat(),
                            'detail': 'group exceeds capacity and runs in %d parts' % u['part'][1],
                            'suggest': 'raise capacity to keep it whole, or accept ordered parts'})
    if owner_effort and owner_effort >= max(1, total):
        signals.append({'code': 'OWNER_DECISIONS_DOMINATE', 'what': 'owner queue', 'when': today.isoformat(),
                        'detail': 'owner effort %d vs bot effort %d' % (owner_effort, total),
                        'suggest': 'capacity is not the bottleneck; decisions are'})
    burn, left, done = [], total, set()
    byu = {u['uid']: u for u in units}
    for _ in range(12):
        if not byu or len(done) == len(units):
            break
        used, picked = 0, set()
        for uid in order:
            u = byu[uid]
            if uid not in done and used + u['effort'] <= capacity and all(d in done or d in picked for d in u['deps']):
                picked.add(uid)
                used += u['effort']
        if not picked:
            break
        done |= picked
        left -= used
        burn.append(left)
    return {'backlog_effort': total, 'capacity': capacity, 'pressure': round(total / capacity, 2) if capacity else None,
            'batches_to_clear': cur, 'capacity_to_clear_in': {str(k): v for k, v in need.items()},
            'arrivals_next_%dd' % horizon: [{'on': a[0], 'id': a[1]} for a in arrivals], 'lane_load': lane_load,
            'burndown_effort_after_each_batch': burn, 'signals': signals}
