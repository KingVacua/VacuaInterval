"""Pure read-only projection of the existing monitor feed; no network or writes."""
from datetime import datetime, timezone

REPOSITORY = 'KingVacua/VacuaInterval'
BAD = {'failure', 'timed_out', 'startup_failure', 'action_required', 'cancelled', 'stale'}

def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return result.astimezone(timezone.utc) if result.tzinfo else None
    except (ValueError, OverflowError):
        return None

def project_status(feed, expected_workflows, *, now=None, stale_after=300):
    if not isinstance(feed, dict) or feed.get('repository') != REPOSITORY:
        raise ValueError('Wrong monitor feed scope')
    if not isinstance(expected_workflows, (list, tuple)) or not expected_workflows:
        raise ValueError('Explicit workflow coverage required')
    if any(not isinstance(x, str) or not x.endswith('.yml') or '/' in x for x in expected_workflows):
        raise ValueError('Invalid workflow name')
    if len(set(expected_workflows)) != len(expected_workflows) or len(expected_workflows) > 64:
        raise ValueError('Invalid workflow coverage')
    if type(stale_after) is not int or not 1 <= stale_after <= 86400:
        raise ValueError('Invalid freshness window')
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Timezone required')
    last_ok = timestamp(feed.get('last_successful_poll'))
    age = (now - last_ok).total_seconds() if last_ok else None
    phase = feed.get('phase')
    health = 'UNKNOWN'
    if phase == 'DEGRADED':
        health = 'DEGRADED'
    elif last_ok is not None and age < 0:
        health = 'INVALID_TIME'
    elif last_ok is not None and age > stale_after:
        health = 'STALE'
    elif phase == 'POLL_OK' and last_ok is not None:
        health = 'CURRENT'
    latest = feed.get('latest')
    latest = latest if isinstance(latest, dict) else {}
    rows = []
    for name in expected_workflows:
        item = latest.get(name)
        item = item if isinstance(item, dict) else {}
        status, conclusion = item.get('status'), item.get('conclusion')
        state = 'UNKNOWN'
        if status == 'completed':
            state = 'PASSED' if conclusion == 'success' else 'FAILED' if conclusion in BAD else 'SKIPPED' if conclusion == 'skipped' else 'UNKNOWN'
        elif status in {'queued', 'in_progress', 'waiting', 'pending', 'requested'}:
            state = 'PENDING'
        row = {'workflow': name, 'state': state}
        for key in ('id', 'run_attempt'):
            value = item.get(key)
            if type(value) is int and value > 0:
                row[key] = value
        sha = item.get('head_sha')
        if isinstance(sha, str) and len(sha) == 40 and all(c in '0123456789abcdef' for c in sha):
            row['head_sha'] = sha
        rows.append(row)
    pending = feed.get('pending_alerts')
    pending = pending if type(pending) is int and pending >= 0 else None
    summary = 'DEGRADED' if health != 'CURRENT' else 'FAILED' if any(r['state'] == 'FAILED' for r in rows) else 'INCOMPLETE' if any(r['state'] != 'PASSED' for r in rows) else 'PASSED'
    return {'schema_version': 1, 'repository': REPOSITORY, 'monitor_health': health,
            'last_successful_poll': last_ok.isoformat() if last_ok else None,
            'observation_age_seconds': age, 'stale_after_seconds': stale_after,
            'workflow_summary': summary, 'workflows': rows,
            'alert_delivery': 'UNKNOWN' if pending is None else 'PENDING' if pending else 'NO_PENDING_ALERTS',
            'pending_alerts': pending, 'github_writes_enabled': False,
            'deployment_verified': False, 'gateway_verified': False,
            'scope_note': 'Only explicitly supplied workflows; no live network verification or deployment inference.'}
