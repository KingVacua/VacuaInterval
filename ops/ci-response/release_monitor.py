"""Read-only GitHub release snapshots. No merges, dispatches, or secret reads."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import subprocess
import time
import urllib.parse

def api(path, paged=False):
    args = ['gh', 'api', '--method', 'GET', path]
    if paged:
        args += ['--paginate', '--slurp']
    result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError('GitHub read failed: ' + path.split('?')[0])
    return json.loads(result.stdout)

def listing(path, key=None):
    result = []
    for page in api(path, True):
        result.extend(page[key] if key else page)
    return result

def check_summary(checks):
    return {'observed': len(checks), 'successful': sum(c.get('conclusion') == 'success' for c in checks), 'unfinished': sum(c.get('status') != 'completed' for c in checks), 'required_checks_satisfied': 'NOT_EVALUATED'}

def review_summary(reviews, sha):
    latest = {}
    for review in sorted(reviews, key=lambda r: r.get('submitted_at') or ''):
        if review.get('state') in {'APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'}:
            latest[review['user']['login']] = review
    return {'current_sha_approvals': sum(r['state'] == 'APPROVED' and r.get('commit_id') == sha for r in latest.values()), 'change_requests': sum(r['state'] == 'CHANGES_REQUESTED' for r in latest.values()), 'policy_satisfied': 'NOT_EVALUATED'}

def collect(repo, number):
    prefix = f'repos/{repo}'
    pr = api(f'{prefix}/pulls/{number}')
    sha = pr['head']['sha']
    checks = listing(f'{prefix}/commits/{sha}/check-runs?per_page=100', 'check_runs')
    reviews = listing(f'{prefix}/pulls/{number}/reviews?per_page=100')
    errors = []
    def optional(name, path, paged=False, key=None):
        try:
            return listing(path, key) if paged else api(path)
        except Exception:
            errors.append(name + ': UNKNOWN; inaccessible, absent, or unavailable')
            return None
    branch = urllib.parse.quote(pr['base']['ref'], safe='')
    protection = optional('branch protection', f'{prefix}/branches/{branch}/protection')
    rules = optional('effective branch rules', f'{prefix}/rules/branches/{branch}')
    workflows = optional('polling history', f'{prefix}/actions/workflows/ci-response-events.yml/runs?branch=main&per_page=100', True, 'workflow_runs')
    statuses = optional('commit statuses', f'{prefix}/commits/{sha}/statuses?per_page=100', True)
    release_sha = pr.get('merge_commit_sha') if pr.get('merged') else sha
    deployments = optional('deployments', f'{prefix}/deployments?sha={release_sha}&per_page=100', True)
    deployment_statuses = []
    for deployment in (deployments or [])[:20]:
        history = optional('deployment statuses', f'{prefix}/deployments/{deployment["id"]}/statuses?per_page=100', True)
        deployment_statuses.append({'id': deployment['id'], 'environment': deployment.get('environment'), 'sha': deployment.get('sha'), 'latest': history[0] if history else None})
    environments = optional('environments', f'{prefix}/environments?per_page=100', True, 'environments')
    if api(f'{prefix}/pulls/{number}')['head']['sha'] != sha:
        raise RuntimeError('PR head changed during collection; discard snapshot')
    return {'observed_at': datetime.now(timezone.utc).isoformat(), 'repository': repo, 'pr': number, 'head_sha': sha, 'draft': pr['draft'], 'merged': pr.get('merged', False), 'mergeable_state': pr.get('mergeable_state'), 'checks_summary': check_summary(checks), 'checks': [{'id': c['id'], 'name': c['name'], 'status': c['status'], 'conclusion': c.get('conclusion'), 'url': c.get('html_url')} for c in checks], 'review_summary': review_summary(reviews, sha), 'branch_protection': protection, 'effective_rules': rules, 'commit_statuses': statuses, 'environments': environments, 'deployments': deployment_statuses, 'deployment_scope_sha': release_sha, 'provider_adapter': 'NOT_CONFIGURED', 'recent_polling_runs': [{'id': r['id'], 'event': r['event'], 'status': r['status'], 'conclusion': r.get('conclusion'), 'head_sha': r['head_sha'], 'updated_at': r.get('updated_at'), 'url': r['html_url']} for r in (workflows or [])[:20]], 'unknowns': errors, 'activation_certified': False}

def write_snapshot(folder, payload):
    folder.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2)
    for name, content in [('status.json', raw + '\n'), ('index.html', '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="10"><title>Vacua release status</title><h1>Polling release monitor</h1><p>Read-only snapshots. Check observed_at and freshness before acting. Unknown is not passed.</p><pre>' + html.escape(raw) + '</pre>')]:
        temp = folder / (name + '.tmp')
        temp.write_text(content)
        temp.replace(folder / name)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', default='KingVacua/VacuaInterval')
    parser.add_argument('--pr', type=int, default=19)
    parser.add_argument('--output', default='release-monitor-output')
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--interval', type=int, default=30)
    args = parser.parse_args()
    last_good = None
    last_success = None
    while True:
        try:
            last_good = collect(args.repo, args.pr)
            last_success = time.time()
            payload = {'fetch_state': 'OK', 'last_success_epoch': last_success, 'data': last_good}
        except Exception as error:
            payload = {'fetch_state': 'ERROR', 'last_success_epoch': last_success, 'data': last_good, 'error': str(error)}
        payload['snapshot_written_at'] = datetime.now(timezone.utc).isoformat()
        payload['stale_after_seconds'] = 90
        write_snapshot(Path(args.output), payload)
        print(payload['fetch_state'], payload['snapshot_written_at'], flush=True)
        if not args.watch:
            if payload['fetch_state'] == 'ERROR':
                raise SystemExit(1)
            return
        time.sleep(max(30, args.interval))

if __name__ == '__main__':
    main()
