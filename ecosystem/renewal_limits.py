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


def merged_policy(global_policy=None, lane_policy=None):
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
