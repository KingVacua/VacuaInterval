"""Bounded, sanitized same-run CI diagnosis. No network or external writes."""
import json
import os
from pathlib import Path
import re

STATES = {'PASS', 'FAIL', 'ERROR', 'INCOMPLETE'}
FRESHNESS = {'CURRENT_WITHIN_DECLARED_SCOPE', 'REASSESSMENT_REQUIRED',
             'BLOCKED_MISSING_SOURCE', 'BLOCKED'}


def safe(value, limit=80):
    value = str(value)
    value = re.sub(r'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}', 'REDACTED', value)
    return re.sub(r'[^A-Za-z0-9_.:-]', '_', value)[:limit]


def read_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1048576:
        raise ValueError('Unavailable JSON')
    data = json.loads(path.read_text(encoding='utf-8'))
    if type(data) is not dict:
        raise ValueError('Invalid JSON object')
    return data


def first_preflight_failure(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1048576:
        return 'DETAIL_UNAVAILABLE'
    match = re.search(r'^(?:FAIL|ERROR): (test_[A-Za-z0-9_]+)',
                      path.read_text(encoding='utf-8', errors='replace'), re.M)
    return safe(match.group(1), 70) if match else 'DETAIL_UNAVAILABLE'


def diagnose(folder, lane, outcomes):
    if lane not in ('security', 'regression', 'freshness'):
        return 'INVALID_LANE'
    for key, label in (('checkout', 'CHECKOUT'), ('prepare', 'PREPARE')):
        if outcomes.get(key) != 'success':
            return label + '_NOT_SUCCESSFUL'
    if lane == 'security' and outcomes.get('dependencies') != 'success':
        return 'SECURITY_PARSER_INSTALL_NOT_SUCCESSFUL'
    folder = Path(folder)
    if outcomes.get('preflight') != 'success':
        return 'REPORTING_PREFLIGHT:' + first_preflight_failure(folder / 'preflight.log')
    try:
        report = read_json(folder / 'report.json')
        if report.get('schema_version') != 1 or report.get('lane') != lane or report.get('status') not in STATES:
            return 'REPORT_SCHEMA_INVALID'
        if report['status'] == 'ERROR':
            error = report.get('error', '')
            match = re.search(r'required suite missing: (test_[A-Za-z0-9_]+)', str(error))
            if match:
                return 'REQUIRED_SUITE_MISSING:' + safe(match.group(1))
            if str(error).startswith('ValueError: test import failed:'):
                return 'TEST_IMPORT_FAILED'
            return 'LANE_EXECUTION_ERROR'
        tests = report.get('tests', {})
        if type(tests) is not dict:
            return 'TEST_REPORT_INVALID'
        parts = []
        if tests.get('status') != 'PASS':
            cases = tests.get('cases', [])
            first = next((c for c in cases if isinstance(c, dict) and c.get('status') != 'PASS'), {})
            name = str(first.get('id', 'DETAIL_UNAVAILABLE')).split('.')[-1]
            parts.append('TEST_NOT_PASS:' + safe(name, 70))
        stages = report.get('stages', {})
        if type(stages) is not dict:
            return 'STAGE_REPORT_INVALID'
        if lane == 'security' and stages.get('workflow_scan') != 'PASS':
            findings = read_json(folder / 'findings.json').get('findings', [])
            high = next((f for f in findings if isinstance(f, dict) and f.get('severity') == 'HIGH'), None)
            if high:
                filename = Path(str(high.get('file', 'unknown'))).name
                parts.append('POLICY_HIGH:' + safe(high.get('rule', 'UNKNOWN'), 20) + ':' + safe(filename, 55))
            else:
                parts.append('WORKFLOW_SCAN_NOT_PASS')
        if lane == 'freshness' and stages.get('review_checkpoint') != 'PASS':
            freshness = read_json(folder / 'freshness-evidence.json').get('status')
            parts.append('CHECKPOINT:' + (freshness if freshness in FRESHNESS else 'UNKNOWN'))
        if not parts:
            parts.append('LANE_PASS' if report['status'] == 'PASS' else 'LANE_NOT_PASS')
        return ';'.join(parts)[:200]
    except (ValueError, OSError, TypeError, AttributeError):
        return 'DIAGNOSTIC_DATA_UNAVAILABLE'


def main():
    lane = os.environ.get('CI_LANE', '')
    outcomes = {k: os.environ.get(k.upper() + '_OUTCOME', '')
                for k in ('checkout', 'prepare', 'dependencies', 'preflight')}
    result = diagnose(Path('ci-results') / lane, lane, outcomes)
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a', encoding='utf-8') as f:
            f.write('diagnostic=' + result + '\n')
    print(result)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
