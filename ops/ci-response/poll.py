"""Trusted-main polling adapter for the metadata-only incident reporter."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import report

WATCHED = {'.github/workflows/ci-response-check.yml', '.github/workflows/project-retry-safe-ci.yml', '.github/workflows/project-security-scan.yml'}
BOT = 'github-actions[bot]'

def eligible(run, repo, cutoff):
    try:
        return (run.get('path', '').split('@')[0] in WATCHED
                and run.get('status') == 'completed'
                and run.get('conclusion') in {'failure', 'timed_out'}
                and run.get('head_branch') == 'main'
                and run.get('event') in {'push', 'workflow_dispatch', 'schedule'}
                and run.get('head_repository', {}).get('full_name') == repo
                and datetime.fromisoformat(run['updated_at'].replace('Z', '+00:00')) >= cutoff)
    except (KeyError, ValueError, TypeError, AttributeError):
        return False

def delivery_marker(run):
    return f'<!-- ci-poll-delivered:{int(run["id"])}:{int(run["run_attempt"])} -->'

def delivered(comments, marker):
    return any(c.get('user', {}).get('login') == BOT and c.get('body') == marker for c in comments)

def main():
    repo = os.environ['GH_REPO']
    if os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise SystemExit('polling requires main')
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    query = cutoff.strftime('%Y-%m-%dT%H:%M:%SZ')
    candidates = []
    for path in sorted(WATCHED):
        filename = path.rsplit('/', 1)[-1]
        workflows = report.pages(f'repos/{repo}/actions/workflows', 'workflows') if not candidates and path == sorted(WATCHED)[0] else None
        if workflows is not None:
            installed = {w['path'] for w in workflows}
        if path not in installed:
            continue
        runs = report.pages(f'repos/{repo}/actions/workflows/{filename}/runs?branch=main&status=completed&created=%3E%3D{query}', 'workflow_runs')
        candidates.extend(r for r in runs if eligible(r, repo, cutoff))
    issues = report.pages(f'repos/{repo}/issues?state=all')
    output = Path('response-output').resolve()
    output.mkdir(exist_ok=True)
    errors = []
    original_event = os.environ.get('GITHUB_EVENT_PATH')
    original_cwd = Path.cwd()
    for run in sorted(candidates, key=lambda r: int(r['id'])):
        rid = int(run['id'])
        marker = delivery_marker(run)
        issue_marker = f'<!-- ci-response:{rid} -->'
        issue = next((i for i in issues if 'pull_request' not in i and i.get('user', {}).get('login') == BOT and issue_marker in (i.get('body') or '')), None)
        if issue and delivered(report.pages(f'repos/{repo}/issues/{issue["number"]}/comments'), marker):
            continue
        folder = output / f'{rid}-{int(run["run_attempt"])}'
        folder.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory() as temp:
                event = Path(temp) / 'event.json'
                event.write_text(json.dumps({'workflow_run': run}))
                os.environ['GITHUB_EVENT_PATH'] = str(event)
                os.chdir(folder)
                report.main()
            receipt = folder / 'response-output' / 'incident.json'
            if not receipt.exists():
                continue
            fresh = report.api(f'repos/{repo}/actions/runs/{rid}')
            if fresh['run_attempt'] != run['run_attempt'] or fresh['conclusion'] != run['conclusion']:
                continue
            current_issues = report.pages(f'repos/{repo}/issues?state=all')
            target = next(i for i in current_issues if 'pull_request' not in i and i.get('user', {}).get('login') == BOT and issue_marker in (i.get('body') or ''))
            report.api(f'repos/{repo}/issues/{target["number"]}/comments', 'POST', {'body': marker})
        except (Exception, SystemExit):
            errors.append(rid)
            print(f'::error::Polling delivery failed for run {rid}; details suppressed')
        finally:
            os.chdir(original_cwd)
            if original_event is None:
                os.environ.pop('GITHUB_EVENT_PATH', None)
            else:
                os.environ['GITHUB_EVENT_PATH'] = original_event
    (output / 'poll-summary.json').write_text(json.dumps({'candidate_count': len(candidates), 'failed_run_ids': errors, 'lookback_hours': 24}, indent=2))
    if errors:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
