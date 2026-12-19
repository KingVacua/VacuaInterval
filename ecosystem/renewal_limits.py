'''Limiters for an autonomously managed bot. Pure functions: time and state are passed in.

The bot only PLANS. It returns which tasks it may attempt and why others are denied.
Execution stays in reviewed pull requests; nothing here writes to a repo.
'''
import copy
from datetime import datetime, timedelta

DEFAULT_POLICY = {'kill_switch': False, 'max_tasks_per_run': 5, 'max_effort_per_day': 8,
                  'max_effort_per_batch': 8, 'breaker_failures': 3, 'breaker_cooldown_hours': 24,
                  'retry_max': 2, 'retry_backoff_minutes': [15, 60], 'lease_ttl_minutes': 30}


def new_state():
    return {'lanes': {}, 'day': None, 'effort_today': 0, 'lease': None, 'attempts': {}}


def _iso(dt):
    return dt.isoformat(timespec='seconds')


def _parse(s):
    return datetime.fromisoformat(s) if s else None


def _valid_iso(value):
    if not isinstance(value, str) or not value:
        return False
    try:
        datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return False
    return True


def validate_state(state):
    if state is None:
        return True
    if not isinstance(state, dict):
        return False
    if any(k not in {'lanes', 'day', 'effort_today', 'lease', 'attempts'} for k in state):
        return False
    day = state.get('day')
    if day is not None and not _valid_iso(day):
        return False
    effort = state.get('effort_today', 0)
    if not isinstance(effort, int) or isinstance(effort, bool) or effort < 0:
        return False
    lanes = state.get('lanes', {})
    if not isinstance(lanes, dict):
        return False
    for lane, br in lanes.items():
        if not isinstance(lane, str) or not isinstance(br, dict):
            return False
        if any(k not in {'failures', 'opened_at'} for k in br):
            return False
        failures = br.get('failures', 0)
        if not isinstance(failures, int) or isinstance(failures, bool) or failures < 0:
            return False
        opened = br.get('opened_at')
        if opened is not None and not _valid_iso(opened):
            return False
    lease = state.get('lease')
    if lease is not None:
        if not isinstance(lease, dict) or any(k not in {'holder', 'expires'} for k in lease):
            return False
        if not isinstance(lease.get('holder'), str) or not lease['holder'] or not _valid_iso(lease.get('expires')):
            return False
    attempts = state.get('attempts', {})
    if not isinstance(attempts, dict):
        return False
    for tid, att in attempts.items():
        if not isinstance(tid, str) or not isinstance(att, dict):
            return False
        if any(k not in {'n', 'next_at'} for k in att):
            return False
        n = att.get('n', 0)
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            return False
        next_at = att.get('next_at')
        if next_at is not None and not _valid_iso(next_at):
            return False
    return True


LIMIT_RANGES = {
    'max_tasks_per_run': (1, 1000),
    'max_effort_per_day': (1, 100000),
    'max_effort_per_batch': (0, 10000),
    'breaker_failures': (1, 100),
    'breaker_cooldown_hours': (1, 8760),
    'retry_max': (0, 20),
    'lease_ttl_minutes': (1, 1440),
}


def _valid_policy(policy):
    if policy is None:
        return True
    if not isinstance(policy, dict):
        return False
    for key, val in policy.items():
        if key not in DEFAULT_POLICY:
            return False
        if key == 'kill_switch':
            if not isinstance(val, bool):
                return False
        elif key == 'retry_backoff_minutes':
            if not isinstance(val, list) or not (1 <= len(val) <= 20):
                return False
            if any(not isinstance(x, int) or isinstance(x, bool) or not 1 <= x <= 1440 for x in val):
                return False
        else:
            lo, hi = LIMIT_RANGES[key]
            if not isinstance(val, int) or isinstance(val, bool) or not lo <= val <= hi:
                return False
    return True


def merged_policy(global_policy=None, lane_policy=None):
    if not _valid_policy(global_policy) or not _valid_policy(lane_policy):
        raise ValueError('invalid policy')
    out = dict(DEFAULT_POLICY)
    out.update(global_policy or {})
    out.update(lane_policy or {})
    return out


def _rollover(state, now):
    state = copy.deepcopy(state or new_state())
    for key, val in new_state().items():
        state.setdefault(key, val)
    if state['day'] != now.date().isoformat():
        state['day'], state['effort_today'] = now.date().isoformat(), 0
    return state


def bot_plan(tasks, lane_policies, global_policy, state, now, holder='bot'):
    '''tasks: dicts with task_id, lane, effort, priority. Returns allowed, denied, escalate.'''
    state = _rollover(state, now)
    gp = merged_policy(global_policy)
    allowed, denied, escalate = [], [], []
    lease = state['lease']
    lease_blocked = bool(lease and lease.get('holder') != holder and _parse(lease['expires']) > now)
    lane_effort, probes, total_effort = {}, set(), 0
    for task in sorted(tasks, key=lambda t: (-t['priority'], t['task_id'])):
        lane = task.get('lane', 'general')
        pol = merged_policy(global_policy, lane_policies.get(lane))
        reason = None
        br = state['lanes'].get(lane, {})
        att = state['attempts'].get(task['task_id'], {})
        if gp['kill_switch'] or pol['kill_switch']:
            reason = 'KILL_SWITCH'
        elif lease_blocked:
            reason = 'LEASE_HELD'
        elif br.get('opened_at'):
            reopen = _parse(br['opened_at']) + timedelta(hours=pol['breaker_cooldown_hours'])
            if now < reopen:
                reason = 'BREAKER_OPEN'
            elif lane in probes:
                reason = 'BREAKER_HALF_OPEN_PROBE_USED'
        if reason is None and att.get('n', 0) > pol['retry_max']:
            reason = 'RETRY_BUDGET_EXHAUSTED'
        if reason is None and att.get('next_at') and now < _parse(att['next_at']):
            reason = 'BACKOFF'
        if reason is None and len(allowed) >= gp['max_tasks_per_run']:
            reason = 'RUN_CAP'
        if reason is None and lane_effort.get(lane, 0) + task['effort'] > pol['max_effort_per_batch']:
            reason = 'LANE_CAP'
        if reason is None and state['effort_today'] + total_effort + task['effort'] > gp['max_effort_per_day']:
            reason = 'DAILY_CAP'
        if reason:
            denied.append({'task_id': task['task_id'], 'lane': lane, 'reason': reason})
            if reason in ('BREAKER_OPEN', 'RETRY_BUDGET_EXHAUSTED'):
                escalate.append(task['task_id'])
            continue
        if br.get('opened_at'):
            probes.add(lane)
        allowed.append({'task_id': task['task_id'], 'lane': lane, 'effort': task['effort'],
                        'mode': 'PROBE' if lane in probes else 'NORMAL'})
        lane_effort[lane] = lane_effort.get(lane, 0) + task['effort']
        total_effort += task['effort']
    return {'allowed': allowed, 'denied': denied, 'escalate': escalate}


def record(state, task, ok, now, lane_policy=None, global_policy=None):
    '''Return a new state after one attempt. ok=True closes the breaker for that lane.'''
    state = _rollover(state, now)
    lane = task.get('lane', 'general')
    pol = merged_policy(global_policy, lane_policy)
    br = state['lanes'].setdefault(lane, {'failures': 0, 'opened_at': None})
    if ok:
        br['failures'], br['opened_at'] = 0, None
        state['attempts'].pop(task['task_id'], None)
        state['effort_today'] += task['effort']
        return state
    br['failures'] += 1
    if br['failures'] >= pol['breaker_failures']:
        br['opened_at'] = _iso(now)
    att = state['attempts'].setdefault(task['task_id'], {'n': 0, 'next_at': None})
    att['n'] += 1
    back = pol['retry_backoff_minutes']
    att['next_at'] = _iso(now + timedelta(minutes=back[min(att['n'] - 1, len(back) - 1)]))
    return state
