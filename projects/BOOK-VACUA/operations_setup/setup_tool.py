"""Governed setup helper: Python 3.11+ and authenticated GitHub CLI."""
import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

REPO = 'KingVacua/VacuaInterval'
ENVIRONMENT = 'db-hygiene-audit'
SECRET = 'DB_HYGIENE_AUDIT_DATABASE_URL'
TASKS = {'test': 'database-hygiene-ci.yml', 'audit': 'database-hygiene-audit.yml'}
BASE = 'repos/' + REPO
ENV_PATH = BASE + '/environments/' + ENVIRONMENT

class SetupError(Exception):
    """Only safe, noncredential messages are used."""

class Gh:
    def run(self, arguments, body=None):
        try:
            result = subprocess.run(['gh', *arguments], input=body, capture_output=True,
                                    text=True, timeout=45, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise SetupError('GitHub CLI unavailable or timed out; no success is assumed') from None
        if result.returncode:
            raise SetupError('GitHub operation failed; verify login, access and feature support in GitHub settings')
        return result.stdout

    def api(self, path, method='GET', body=None):
        if not path.startswith(BASE + '/') and path != BASE:
            raise SetupError('API path outside the fixed repository')
        args = ['api', '--hostname', 'github.com', '--method', method,
                '-H', 'Accept: application/vnd.github+json',
                '-H', 'X-GitHub-Api-Version: 2022-11-28', path]
        payload = None
        if body is not None:
            args += ['--input', '-']
            payload = json.dumps(body)
        value = self.run(args, payload)
        return json.loads(value) if value.strip() else {}

def default_branch(gh):
    data = gh.api(BASE)
    if data.get('full_name', '').lower() != REPO.lower():
        raise SetupError('Repository identity did not match')
    branch = data.get('default_branch')
    if not isinstance(branch, str) or not branch or any(c in branch for c in '\r\n'):
        raise SetupError('Default branch unavailable')
    return branch

def safe_secret_metadata(value):
    return {key: value[key] for key in ('name', 'created_at', 'updated_at') if key in value}

def check_protections(environment, policies, branch):
    if environment.get('name') != ENVIRONMENT:
        raise SetupError('Expected environment is not configured')
    reviewers = next((r for r in environment.get('protection_rules', [])
                      if r.get('type') == 'required_reviewers'), {})
    if not reviewers.get('reviewers'):
        raise SetupError('Required environment reviewers are missing or unsupported by this plan')
    if reviewers.get('prevent_self_review') is not True:
        raise SetupError('Independent-review policy requires Prevent self-review')
    policy = environment.get('deployment_branch_policy') or {}
    if policy.get('custom_branch_policies') is not True or policy.get('protected_branches') is not False:
        raise SetupError('Environment must use selected deployment branches/tags')
    entries = policies.get('branch_policies', [])
    if len(entries) != 1 or entries[0].get('name') != branch or entries[0].get('type') != 'branch':
        raise SetupError('Environment must permit exactly the default branch, not tags or wildcards')
    return {'reviewer_rule': 'PASS', 'self_review_blocked': True,
            'branch_rule': 'PASS', 'administrator_bypass': 'MANUAL_VERIFICATION_REQUIRED'}

def guard(gh):
    branch = default_branch(gh)
    environment = gh.api(ENV_PATH)
    policies = gh.api(ENV_PATH + '/deployment-branch-policies?per_page=100')
    if policies.get('total_count', len(policies.get('branch_policies', []))) != 1:
        raise SetupError('Unexpected deployment-branch policy count')
    return branch, check_protections(environment, policies, branch)

def doctor(gh):
    report = {'repository': REPO, 'environment': ENVIRONMENT, 'checks': {}}
    report['default_branch'] = default_branch(gh)
    try:
        _, protection = guard(gh)
        report['checks']['environment_protections'] = protection
    except SetupError as exc:
        report['checks']['environment_protections'] = {'status': 'BLOCKED_OR_UNKNOWN', 'reason': str(exc)}
    try:
        meta = gh.api(ENV_PATH + '/secrets/' + SECRET)
        if meta.get('name') != SECRET:
            raise SetupError('Expected environment secret not found')
        report['checks']['environment_secret'] = {'status': 'PRESENT_METADATA_ONLY', **safe_secret_metadata(meta)}
    except SetupError as exc:
        report['checks']['environment_secret'] = {'status': 'UNKNOWN', 'reason': str(exc)}
    try:
        value = gh.api(BASE + '/actions/variables/DB_HYGIENE_DATABASE').get('value', '')
        report['checks']['database_variable'] = 'PRESENT' if value else 'MISSING'
    except SetupError:
        report['checks']['database_variable'] = 'UNKNOWN'
    checks = report['checks']
    complete = (checks.get('environment_protections', {}).get('reviewer_rule') == 'PASS'
                and checks.get('environment_secret', {}).get('status') == 'PRESENT_METADATA_ONLY'
                and checks.get('database_variable') == 'PRESENT')
    report['outcome'] = 'METADATA_CHECKS_PASSED' if complete else 'REVIEW_REQUIRED'
    report['note'] = ('No connectivity test. Admin bypass, secret fallback scopes, workflow integrity '
                      'and actual approval require separate verification.')
    return report

def validate_database_url(value):
    if not isinstance(value, str) or not value or any(c in value for c in '\r\n\x00') or len(value) > 16384:
        raise SetupError('Database URL is empty, multiline or oversized')
    try:
        url = urlsplit(value)
        if url.scheme not in ('postgres', 'postgresql') or not url.hostname or not url.path.strip('/') or not url.username:
            raise ValueError()
        _ = url.port
    except ValueError:
        raise SetupError('Expected a valid PostgreSQL URL; value was not printed') from None
    return value

def set_secret(gh, value, apply=False):
    validate_database_url(value)
    branch, protection = guard(gh)
    if not apply:
        return {'outcome': 'DRY_RUN', 'target_secret': SECRET, 'environment': ENVIRONMENT,
                'default_branch': branch, 'checks': protection}
    gh.run(['secret', 'set', SECRET, '--repo', REPO, '--env', ENVIRONMENT, '--app', 'actions'], value)
    try:
        meta = gh.api(ENV_PATH + '/secrets/' + SECRET)
        if meta.get('name') != SECRET:
            raise SetupError('Secret metadata did not match')
    except SetupError:
        raise SetupError('Secret write submitted but metadata verification failed; inspect before retrying') from None
    return {'outcome': 'STORED_METADATA_VERIFIED', 'secret': safe_secret_metadata(meta),
            'note': 'Stored value, connectivity and database password rotation were NOT verified'}

def run_task(gh, task, apply=False):
    if task not in TASKS:
        raise SetupError('Task is not allowlisted')
    branch = default_branch(gh)
    workflow = TASKS[task]
    if task == 'audit':
        guard(gh)
    if not apply:
        return {'outcome': 'DRY_RUN', 'workflow': workflow, 'branch': branch}
    gh.api(BASE + '/actions/workflows/' + workflow + '/dispatches', 'POST', {'ref': branch})
    return {'outcome': 'REQUEST_SUBMITTED', 'workflow': workflow, 'branch': branch,
            'note': 'Submission is not completion; inspect the target Actions run and approvals'}

def write_report(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.setup-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(value, output, indent=2); output.write('\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)

def menu():
    print('VACUA GITHUB SETUP')
    print('1. Check setup (read-only)')
    print('2. Store/replace the audit secret (private prompt)')
    print('3. Request database tests')
    print('4. Request read-only database audit')
    print('5. Open environment settings')
    print('0. Exit')
    choice = input('Choose a number: ').strip()
    gh = Gh()
    if choice == '0': return {'outcome': 'CANCELLED'}
    if choice == '1': return doctor(gh)
    if choice == '5':
        import webbrowser
        webbrowser.open('https://github.com/' + REPO + '/settings/environments')
        return {'outcome': 'SETTINGS_OPEN_REQUESTED'}
    if choice == '2':
        if not sys.stdin.isatty():
            raise SetupError('Private entry requires an interactive terminal; use GitHub settings instead')
        print(json.dumps({'repository': REPO, 'environment': ENVIRONMENT, 'secret': SECRET}, indent=2))
        if input('Type STORE to authorize this exact replacement: ').strip() != 'STORE':
            return {'outcome': 'CANCELLED'}
        return set_secret(gh, getpass.getpass('Database URL (hidden): '), True)
    tasks = {'3': 'test', '4': 'audit'}
    if choice not in tasks: raise SetupError('Unknown menu option')
    print(json.dumps(run_task(gh, tasks[choice]), indent=2))
    if input('Type RUN to submit this task: ').strip() != 'RUN':
        return {'outcome': 'CANCELLED'}
    return run_task(gh, tasks[choice], True)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', nargs='?', default='menu', choices=['menu', 'doctor', 'secret', 'run'])
    parser.add_argument('--task', choices=list(TASKS))
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--report', default='setup-report.json')
    args = parser.parse_args(argv)
    try:
        if args.command == 'menu': report = menu()
        elif args.command == 'doctor': report = doctor(Gh())
        elif args.command == 'secret':
            report = set_secret(Gh(), os.environ.get('HYGIENE_DATABASE_URL_NEXT', ''), args.apply)
        else: report = run_task(Gh(), args.task, args.apply)
        report['recorded_at'] = datetime.now(timezone.utc).isoformat()
        write_report(args.report, report)
        print(json.dumps(report, indent=2))
        return 2 if report.get('outcome') == 'REVIEW_REQUIRED' else 0
    except SetupError as exc:
        error = {'outcome': 'FAILED_OR_UNKNOWN', 'reason': str(exc)}
    except Exception as exc:
        error = {'outcome': 'UNKNOWN', 'error_type': type(exc).__name__, 'reason': 'Inspect setup before retrying'}
    try: write_report(args.report, error)
    except OSError: pass
    print(json.dumps(error), file=sys.stderr)
    return 1

if __name__ == '__main__':
    raise SystemExit(main())
