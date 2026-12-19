"""Adversarial hardening tests for the ecosystem lint and renewal tools."""
import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import lint_workflows as L
import renewal_checks as checks
import renewal_cli as cli
import renewal_core as core
import renewal_limits as limits

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = date(2026, 11, 28)
NOW = datetime(2026, 11, 28, 12, 0, 0)

GOOD_WORKFLOW = """name: ok
on:
  pull_request:
permissions:
  contents: read
concurrency:
  group: x
  cancel-in-progress: true
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683
"""


def item(iid='a', **kw):
    base = {'id': iid, 'kind': 'workflow', 'title': iid, 'tier': 'auto-fix-review',
            'canon_status': 'WORKING_SELECTION', 'risk': 3, 'review_interval_days': 10,
            'last_verified_at': '2026-11-01'}
    base.update(kw)
    return base


def write(path, data):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode) as fh:
        fh.write(data)


def run_script(name, args, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    return subprocess.run([sys.executable, os.path.join(HERE, name)] + list(args),
                          capture_output=True, text=True, cwd=HERE, env=full_env,
                          timeout=20)


def one_error_line(test, result, forbidden=()):
    test.assertNotEqual(result.returncode, 0)
    output = result.stdout + result.stderr
    rows = [row for row in output.splitlines() if row.strip()]
    test.assertEqual(len(rows), 1, output)
    test.assertTrue(rows[0].startswith('Error:'), output)
    lowered = output.lower()
    for bad in ('traceback', 'usage:', 'error: the following arguments'):
        test.assertNotIn(bad, lowered)
    for text in forbidden:
        test.assertNotIn(text, output)


def assert_sorted_keys(obj):
    if isinstance(obj, dict):
        assert list(obj.keys()) == sorted(obj.keys()), list(obj.keys())
        for value in obj.values():
            assert_sorted_keys(value)
    elif isinstance(obj, list):
        for value in obj:
            assert_sorted_keys(value)


class LintFaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, 'root')
        self.wf = os.path.join(self.root, '.github', 'workflows')
        os.makedirs(self.wf)
        write(os.path.join(self.wf, 'a.yml'), GOOD_WORKFLOW)
        self.registry = os.path.join(self.tmp, 'registry.json')
        write(self.registry, json.dumps({'workflows': {'a.yml': {}}}))

    def test_missing_and_bad_registry_files_fail_plainly(self):
        cases = {
            'missing': None,
            'empty': '',
            'whitespace': '   \n',
            'corrupt': '{"workflows":',
            'wrong root type': '[]',
            'wrong workflows type': '{"workflows": []}',
            'wrong entry type': '{"workflows": {"a.yml": []}}',
            'bad mode': '{"mode": "nope", "workflows": {}}',
            'bad json constants': '{"workflows": {}, "x": NaN}',
            'duplicate keys': '{"workflows": {}, "workflows": {}}',
            'non utf8': b'\xff\xfe\x00',
            'too large': ' ' * (1048576 + 1),
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                path = os.path.join(self.tmp, 'case.json')
                if os.path.exists(path):
                    os.remove(path)
                if body is not None:
                    write(path, body)
                res = run_script('lint_workflows.py', ['--root', self.root, '--registry', path])
                one_error_line(self, res, (self.tmp, 'case.json'))

    def test_missing_root_and_workflow_dir_fail_plainly(self):
        res = run_script('lint_workflows.py', ['--root', os.path.join(self.tmp, 'nope'),
                                               '--registry', self.registry])
        one_error_line(self, res, (self.tmp, 'nope'))
        res = run_script('lint_workflows.py', ['--root', self.tmp, '--registry', self.registry])
        one_error_line(self, res, (self.tmp,))
        empty_root = os.path.join(self.tmp, 'empty')
        os.makedirs(os.path.join(empty_root, '.github', 'workflows'))
        res = run_script('lint_workflows.py', ['--root', empty_root, '--registry', self.registry])
        one_error_line(self, res, (empty_root, self.tmp))

    def test_bad_workflow_files_fail_plainly(self):
        cases = {
            'empty': '',
            'whitespace': '\n\n',
            'binary': b'\xff\xfe\x00name: x\n',
            'nul byte': 'name: x\n\x00\n',
            'not mapping': '- a\n- b\n',
            'scalar': 'just some text\n',
            'too large': 'name: x\n' + ('#' + 'x' * 1024 + '\n') * 1100,
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                write(os.path.join(self.wf, 'bad.yml'), body)
                res = run_script('lint_workflows.py', ['--root', self.root, '--registry', self.registry])
                one_error_line(self, res, (self.tmp, 'bad.yml'))

    def test_bad_args_print_one_error_and_no_usage(self):
        for args in (
            ['--root', self.root, '--registry', self.registry, '--bogus'],
            ['--root', self.root, '--registry', self.registry, '--report'],
            ['--root', self.root, '--registry', self.registry, 'extra'],
            ['--root'],
        ):
            with self.subTest(args=args):
                res = run_script('lint_workflows.py', args)
                one_error_line(self, res, (self.tmp,))

    def test_output_is_atomic_clean_and_read_only(self):
        report = os.path.join(self.tmp, 'report.json')
        before = Path(self.registry).read_text()
        wf_before = Path(self.wf, 'a.yml').read_text()
        res = run_script('lint_workflows.py', ['--root', self.root, '--registry', self.registry,
                                                '--report', report])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['registry.json', 'report.json', 'root'])
        self.assertEqual(Path(self.registry).read_text(), before)
        self.assertEqual(Path(self.wf, 'a.yml').read_text(), wf_before)
        data = json.loads(Path(report).read_text())
        assert_sorted_keys(data)

    def test_symlink_output_and_failed_replace_leave_inputs_untouched(self):
        target = os.path.join(self.tmp, 'target.json')
        write(target, 'old')
        link = os.path.join(self.tmp, 'link.json')
        os.symlink(target, link)
        res = run_script('lint_workflows.py', ['--root', self.root, '--registry', self.registry,
                                                '--report', link])
        one_error_line(self, res, (self.tmp, 'link.json', 'target.json'))
        self.assertEqual(Path(target).read_text(), 'old')

        old_report = os.path.join(self.tmp, 'old.json')
        write(old_report, 'old')
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(L.os, 'replace', side_effect=OSError('boom')):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = L.main(['--root', self.root, '--registry', self.registry, '--report', old_report])
        self.assertNotEqual(code, 0)
        rows = [r for r in (out.getvalue() + err.getvalue()).splitlines() if r.strip()]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith('Error:'))
        self.assertEqual(Path(old_report).read_text(), 'old')
        self.assertFalse(any(name.startswith('.tmp') for name in os.listdir(self.tmp)))

    def test_deterministic_output_and_key_order(self):
        first = os.path.join(self.tmp, 'r1.json')
        second = os.path.join(self.tmp, 'r2.json')
        for out in (first, second):
            res = run_script('lint_workflows.py', ['--root', self.root, '--registry', self.registry,
                                                    '--report', out])
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(Path(first).read_text(), Path(second).read_text())
        assert_sorted_keys(json.loads(Path(first).read_text()))


class RenewalCliFaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.items = os.path.join(self.tmp, 'items.json')
        write(self.items, json.dumps({'items': [item('a', target='t1')]}))
        self.secret = 'SECRET_VALUE_9f31'

    def cli(self, *args, env=None):
        return run_script('renewal_cli.py', ['--items', self.items, '--today', '2026-11-28', *args],
                          env=env)

    def test_missing_empty_corrupt_wrong_type_and_large_items_fail_plainly(self):
        cases = {
            'missing': None,
            'empty': '',
            'whitespace': ' \n',
            'corrupt': '{"items": [',
            'wrong root type': '"hello"',
            'wrong items type': '{"items": {}}',
            'no items field': '{}',
            'unknown top field': '{"items": [], "surprise": 1}',
            'duplicate json key': '{"items": [], "items": []}',
            'bad constant': '{"items": [], "x": NaN}',
            'non utf8': b'\xff\xfe',
            'too large': ' ' * (1048576 + 1),
        }
        for name, body in cases.items():
            with self.subTest(name=name):
                path = os.path.join(self.tmp, 'case.json')
                if os.path.exists(path):
                    os.remove(path)
                if body is not None:
                    write(path, body)
                res = run_script('renewal_cli.py', ['--items', path, '--today', '2026-11-28'],
                                 env={'SECRET_TOKEN': self.secret})
                one_error_line(self, res, (self.tmp, 'case.json', self.secret))

    def test_optional_ledger_and_state_bad_files_fail_plainly(self):
        for flag, body in (('--ledger', b'\xff\xfe'), ('--state', b'{bad'), ('--state', b'[]')):
            with self.subTest(flag=flag, body=body):
                path = os.path.join(self.tmp, 'extra')
                write(path, body)
                res = self.cli(flag, path, env={'SECRET_TOKEN': self.secret})
                one_error_line(self, res, (self.tmp, 'extra', self.secret))
        for flag in ('--ledger', '--state'):
            res = self.cli(flag, os.path.join(self.tmp, 'absent'))
            one_error_line(self, res, (self.tmp, 'absent'))

    def test_bad_args_and_bad_limits_fail_plainly(self):
        cases = [
            ['--bogus'], ['--items'], ['extra'], ['--capacity', '0'], ['--capacity', '-1'],
            ['--capacity', 'abc'], ['--capacity', '1000000'], ['--seed', '-1'],
            ['--seed', 'abc'], ['--max-seconds', '0'], ['--max-seconds', '-1'],
            ['--max-seconds', 'nan'], ['--max-seconds', 'inf'], ['--today', 'not-a-date'],
        ]
        for extra in cases:
            with self.subTest(extra=extra):
                if '--today' in extra:
                    cutoff = extra.index('--today')
                    args = ['--items', self.items] + extra[:cutoff + 2]
                else:
                    args = ['--items', self.items, '--today', '2026-11-28'] + extra
                res = run_script('renewal_cli.py', args, env={'SECRET_TOKEN': self.secret})
                one_error_line(self, res, (self.tmp, 'items.json', self.secret))

    def test_outputs_are_atomic_safe_and_inputs_stay_read_only(self):
        report = os.path.join(self.tmp, 'r.json')
        summary = os.path.join(self.tmp, 's.md')
        before = Path(self.items).read_text()
        res = self.cli('--report', report, '--summary', summary)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['items.json', 'r.json', 's.md'])
        self.assertEqual(Path(self.items).read_text(), before)
        data = json.loads(Path(report).read_text())
        assert_sorted_keys(data)

        target = os.path.join(self.tmp, 'target')
        write(target, 'old')
        link = os.path.join(self.tmp, 'link')
        os.symlink(target, link)
        res = self.cli('--report', link)
        one_error_line(self, res, (self.tmp, 'target', self.secret))
        self.assertEqual(Path(target).read_text(), 'old')

        res = self.cli('--report', self.items)
        one_error_line(self, res, (self.tmp, 'items.json', self.secret))
        self.assertEqual(Path(self.items).read_text(), before)

        res = self.cli('--report', os.path.join(self.tmp, 'no-dir', 'r.json'))
        one_error_line(self, res, (self.tmp, 'no-dir'))

        old_report = os.path.join(self.tmp, 'old.json')
        write(old_report, 'old')
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.os, 'replace', side_effect=OSError('boom')):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(['--items', self.items, '--today', '2026-11-28', '--report', old_report])
        self.assertNotEqual(code, 0)
        rows = [r for r in (out.getvalue() + err.getvalue()).splitlines() if r.strip()]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith('Error:'))
        self.assertEqual(Path(old_report).read_text(), 'old')
        self.assertFalse(any(name.startswith('.tmp') for name in os.listdir(self.tmp)))

    def test_deterministic_bytes_and_sorted_keys(self):
        first = os.path.join(self.tmp, 'r1.json')
        second = os.path.join(self.tmp, 'r2.json')
        for out in (first, second):
            res = self.cli('--report', out)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(Path(first).read_text(), Path(second).read_text())
        assert_sorted_keys(json.loads(Path(first).read_text()))

    def test_invalid_schema_is_refused_without_traceback(self):
        bad = os.path.join(self.tmp, 'bad.json')
        write(bad, json.dumps({'items': [item('a', unknown_field=True)]}))
        report = os.path.join(self.tmp, 'report.json')
        args = ['--items', bad, '--today', '2026-11-28', '--report', report]
        res = run_script('renewal_cli.py', args)
        self.assertNotIn('Traceback', res.stdout + res.stderr)
        self.assertIn('INVALID_SCHEMA', res.stdout + res.stderr)
        data = json.loads(Path(report).read_text())
        self.assertEqual(data['status'], 'INVALID_SCHEMA')
        self.assertTrue(any('UNKNOWN_FIELD' in p for p in data['problems']))
        res = run_script('renewal_cli.py', args + ['--strict'])
        self.assertNotEqual(res.returncode, 0)


class SchemaAndLimitTests(unittest.TestCase):
    def codes(self, items):
        return ' '.join(core.validate(items))

    def test_bad_ids_are_refused_without_echoing_paths(self):
        for bad_id in ('', 'has space', '../secret', 'x' * 200, 7, ['a']):
            with self.subTest(bad_id=bad_id):
                text = self.codes([item(bad_id)])
                self.assertIn('BAD_ID', text)
                self.assertNotIn('../secret', text)

    def test_duplicates_and_unknown_fields_are_refused(self):
        text = self.codes([item('a'), item('a')])
        self.assertIn('DUPLICATE_ID', text)
        text = self.codes([item('a', surprise=1), item('b', check={'type': 'file_exists', 'path': 'x', 'extra': 1}),
                           item('c', options=[{'id': 'x', 'effect': 'y', 'extra': 1}]),
                           item('d', policy={'max_effort_per_batch': 1, 'extra': 2})])
        for code in ('UNKNOWN_FIELD', 'BAD_CHECK', 'BAD_OPTIONS', 'BAD_POLICY'):
            self.assertIn(code, text)

    def test_bad_limits_are_refused(self):
        bad_policies = [
            {'max_effort_per_batch': -1}, {'max_effort_per_batch': '4'},
            {'max_effort_per_batch': True}, {'max_effort_per_batch': 10 ** 9},
            {'max_tasks_per_run': 0}, {'max_tasks_per_run': 10 ** 6},
            {'max_effort_per_day': 0}, {'max_effort_per_day': -2},
            {'breaker_failures': 0}, {'breaker_failures': '3'},
            {'breaker_cooldown_hours': -1}, {'retry_max': -1}, {'retry_max': 99},
            {'retry_backoff_minutes': []}, {'retry_backoff_minutes': '15'},
            {'retry_backoff_minutes': [0]}, {'retry_backoff_minutes': [15, -1]},
            {'lease_ttl_minutes': 0}, {'kill_switch': 'yes'}, 'not-a-policy',
        ]
        for policy in bad_policies:
            with self.subTest(policy=policy):
                self.assertIn('BAD_POLICY', self.codes([item('a', policy=policy)]))
        for field, value in (('risk', 0), ('risk', 6), ('risk', '3'), ('risk', True),
                             ('review_interval_days', 0), ('review_interval_days', 4000),
                             ('review_interval_days', '10'), ('effort', 0), ('effort', 9),
                             ('effort', True)):
            with self.subTest(field=field, value=value):
                text = self.codes([item('a', **{field: value})])
                self.assertTrue('BAD_' in text and ('RISK' in text or 'INTERVAL' in text or 'EFFORT' in text), text)

    def test_wrong_type_fields_are_refused_without_crashing(self):
        bad_items = [
            item('a', depends_on='b'), item('a', depends_on=5), item('a', depends_on=[1]),
            item('a', depends_on=['a', 'a']), item('a', successor_id=['b']),
            item('a', title=5), item('a', title=''), item('a', lane={}),
            item('a', target=[]), item('a', failing='yes'),
            item('a', options='x'), item('a', options=['x']),
            item('a', options=[{'id': 'x', 'effect': ''}]),
            item('a', options=[{'id': 'x', 'effect': 'y'}, {'id': 'x', 'effect': 'z'}]),
            item('a', check='x'), item('a', check={'type': 'file_exists'}),
            item('a', check={'type': 'file_contains', 'path': 'x'}),
            item('a', check={'type': 'file_contains', 'path': 'x', 'text': 5}),
            item('a', check={'type': 'file_exists', 'path': '../x'}),
            item('a', last_verified_at=''), item('a', last_verified_at=5),
            item('a', changed_at='not-a-date'), item('a', action='retire'),
            item('a', successor_id='missing'),
        ]
        for bad in bad_items:
            with self.subTest(bad=bad):
                problems = core.validate([bad])
                self.assertTrue(problems)
                self.assertNotIn('Traceback', ' '.join(problems))

    def test_real_check_fault_is_reported_and_never_counts_as_fresh(self):
        it = item('x', check={'type': 'file_exists', 'path': 'x'}, last_verified_at='2026-11-27')
        st, _, reasons = core.classify(it, TODAY, {'x': it}, 'UNKNOWN')
        self.assertEqual(st, 'STALE')
        self.assertIn('CHECK_UNKNOWN', reasons)
        with mock.patch('builtins.open', side_effect=OSError('no access')):
            self.assertEqual(checks.run_check({'type': 'file_contains', 'path': 'x', 'text': 'y'}, HERE), 'UNKNOWN')
        self.assertEqual(checks.run_all([{'id': 'x', 'check': {'type': 'file_exists', 'path': 'x'}}], HERE), {'x': 'FAIL'})
        self.assertEqual(checks.run_all([None, {'check': {}}], HERE), {})

    def test_run_refuses_bad_run_limits(self):
        for kwargs in ({'capacity': 0}, {'capacity': -1}, {'capacity': 10 ** 7},
                       {'seed': -1}, {'max_seconds': 0}, {'max_seconds': float('nan')},
                       {'state': {'lanes': []}}):
            with self.subTest(kwargs=kwargs):
                rep = cli.run([item('a')], TODAY, **kwargs)
                self.assertEqual(rep['status'], 'INVALID_SCHEMA')
                self.assertNotIn('tasks', rep)
        for policy in ({'max_effort_per_batch': -1}, {'max_tasks_per_run': 'x'},
                       {'kill_switch': 'yes'}, {'unknown': 1}, []):
            with self.subTest(policy=policy):
                with self.assertRaises(ValueError):
                    limits.merged_policy(policy)
        for kwargs in ({'capacity': -1}, {'capacity': 10 ** 7}, {'seed': -1},
                       {'max_seconds': 0}, {'max_seconds': float('nan')}):
            args = {'capacity': 8, 'order': [0]}
            args.update(kwargs)
            cand = [{'p': 1.0, 'e': 1, 'deps': []}]
            with self.subTest(qubo=kwargs):
                with self.assertRaises(ValueError):
                    import renewal_qubo as qubo
                    qubo.solve(cand, args['capacity'], args['order'], seed=args.get('seed', 7),
                               max_seconds=args.get('max_seconds', 3.0))


class NoNetworkAndStateTests(unittest.TestCase):
    def test_no_network_or_subprocess_imports(self):
        forbidden = {'socket', 'urllib', 'http', 'requests', 'subprocess', 'httpx', 'aiohttp'}
        for name in ('lint_workflows.py', 'renewal_checks.py', 'renewal_cli.py', 'renewal_core.py',
                     'renewal_limits.py', 'renewal_qubo.py'):
            tree = ast.parse(Path(HERE, name).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split('.')[0], forbidden, (name, alias.name))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split('.')[0], forbidden, (name, node.module))

    def test_bad_state_does_not_create_output_or_allow_plan(self):
        tmp = tempfile.mkdtemp()
        items = os.path.join(tmp, 'items.json')
        state = os.path.join(tmp, 'state.json')
        report = os.path.join(tmp, 'r.json')
        write(items, json.dumps({'items': [item('a')]}))
        write(state, json.dumps({'lanes': []}))
        res = run_script('renewal_cli.py', ['--items', items, '--today', '2026-11-28',
                                            '--state', state, '--report', report])
        one_error_line(self, res, (tmp, 'state.json'))
        self.assertFalse(os.path.exists(report))


if __name__ == '__main__':
    unittest.main()
