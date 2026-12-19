'''Renewal package tests: schema, states, self-checks, groups, capacity, limiters, CLI safety.'''
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta

import renewal_checks as checks
import renewal_cli as cli
import renewal_core as core
import renewal_limits as limits
import renewal_qubo as qubo

TODAY = date(2026, 11, 28)
NOW = datetime(2026, 11, 28, 12, 0, 0)
HERE = os.path.dirname(os.path.abspath(__file__))


def item(iid, **kw):
    base = {'id': iid, 'kind': 'workflow', 'title': iid, 'tier': 'auto-fix-review',
            'canon_status': 'WORKING_SELECTION', 'risk': 3, 'review_interval_days': 10,
            'last_verified_at': '2026-11-01'}
    base.update(kw)
    return base


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as fh:
        fh.write(text)


def picked(rep):
    return {i for t in rep['tasks'] for i in t['items']}


class SchemaTests(unittest.TestCase):
    def test_valid_items(self):
        self.assertEqual(core.validate([item('a'), item('b', depends_on=['a'])]), [])

    def test_each_defect_reported(self):
        bad = [item('a', risk=9), item('a'), item('c', depends_on=['zzz']), item('d', action='retire'),
               item('e', tier='root'), {'id': 'f'}, item('g', last_verified_at='x'),
               item('h', check={'type': 'run_shell'}), item('i', options=[{'id': 'x'}])]
        text = ' '.join(core.validate(bad))
        for code in ('BAD_RISK', 'DUPLICATE_ID', 'UNKNOWN_DEPENDENCY', 'RETIRE_WITHOUT_SUCCESSOR', 'BAD_TIER',
                     'MISSING_kind', 'BAD_DATE_last_verified_at', 'BAD_CHECK', 'BAD_OPTIONS'):
            self.assertIn(code, text)

    def test_cycle_detected(self):
        self.assertTrue(any('CYCLE' in p for p in core.validate(
            [item('a', depends_on=['b']), item('b', depends_on=['a'])])))


class StateTests(unittest.TestCase):
    def state(self, check=None, **kw):
        it = item('x', **kw)
        return core.classify(it, TODAY, {'x': it}, check)

    def test_thresholds(self):
        for last, want in (('2026-11-25', 'FRESH'), ('2026-11-20', 'DUE'), ('2026-11-15', 'STALE'), ('2026-10-01', 'EXPIRED')):
            self.assertEqual(self.state(last_verified_at=last)[0], want)

    def test_never_verified_and_failing_expired(self):
        self.assertEqual(self.state(last_verified_at=None)[0], 'EXPIRED')
        self.assertEqual(self.state(last_verified_at='2026-11-27', failing=True)[0], 'EXPIRED')

    def test_root_change_redates_dependents(self):
        root = item('r', kind='root', changed_at='2026-11-27')
        b = item('b', depends_on=['r'], last_verified_at='2026-11-26')
        st, _, reasons = core.classify(b, TODAY, {'r': root, 'b': b})
        self.assertEqual(st, 'STALE')
        self.assertIn('UPSTREAM_CHANGED:r', reasons)

    def test_same_day_change_does_not_redate(self):
        root = item('r', kind='root', changed_at='2026-11-28')
        b = item('b', depends_on=['r'], last_verified_at='2026-11-28')
        self.assertEqual(core.classify(b, TODAY, {'r': root, 'b': b})[0], 'FRESH')

    def test_check_pass_renews_and_fail_expires(self):
        self.assertEqual(self.state(check='PASS', last_verified_at=None)[0], 'FRESH')
        self.assertEqual(self.state(check='FAIL', last_verified_at='2026-11-27')[0], 'EXPIRED')
        self.assertEqual(self.state(check='UNKNOWN', last_verified_at=None)[0], 'EXPIRED')

    def test_next_transition_dates(self):
        nxt = core.next_transition(item('x', last_verified_at='2026-11-25'), TODAY)
        self.assertEqual(nxt, {'to': 'DUE', 'on': '2026-12-02'})


class CheckTests(unittest.TestCase):
    def test_checks_and_path_safety(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, 'a/b.txt'), 'hello old-branch')
        self.assertEqual(checks.run_check({'type': 'file_contains', 'path': 'a/b.txt', 'text': 'old-branch'}, d), 'PASS')
        self.assertEqual(checks.run_check({'type': 'file_not_contains', 'path': 'a/b.txt', 'text': 'old-branch'}, d), 'FAIL')
        self.assertEqual(checks.run_check({'type': 'file_exists', 'path': 'a/none.txt'}, d), 'FAIL')
        for bad in ('../x', '/etc/passwd', 'a/../../x', ''):
            self.assertEqual(checks.run_check({'type': 'file_exists', 'path': bad}, d), 'UNKNOWN')
        self.assertEqual(checks.run_check({'type': 'run_shell', 'path': 'a/b.txt'}, d), 'UNKNOWN')

    def test_symlink_escape_is_blocked(self):
        d, outside = tempfile.mkdtemp(), tempfile.mkdtemp()
        write(os.path.join(outside, 's.txt'), 'secret')
        os.symlink(os.path.join(outside, 's.txt'), os.path.join(d, 'link.txt'))
        self.assertEqual(checks.run_check({'type': 'file_contains', 'path': 'link.txt', 'text': 'secret'}, d), 'UNKNOWN')


class GroupTests(unittest.TestCase):
    def test_group_stays_whole_and_merges(self):
        items = [item(n, action='renew', target='dependabot') for n in ('p1', 'p2', 'p3')]
        rep = cli.run(items, TODAY, capacity=3)
        self.assertEqual(len(rep['tasks']), 1)
        self.assertEqual(picked(rep), {'p1', 'p2', 'p3'})

    def test_group_never_half_selected_when_it_fits(self):
        items = [item(n, action='renew', target='g', effort=2) for n in ('a', 'b', 'c')]
        items += [item('z', action='re-examine', target='zz', risk=5)]
        rep = cli.run(items, TODAY, capacity=7)
        got = picked(rep) & {'a', 'b', 'c'}
        self.assertIn(len(got), (0, 3))

    def test_oversize_group_splits_in_order_and_signals(self):
        items = [item(n, action='renew', target='g', effort=2) for n in ('a', 'b', 'c', 'd')]
        rep = cli.run(items, TODAY, capacity=4)
        self.assertTrue(any(t['partial'] for t in rep['tasks']))
        self.assertEqual(sum(t['effort'] for t in rep['tasks']), 4)
        self.assertIn('GROUP_SPLIT', [s['code'] for s in rep['capacity_plan']['signals']])

    def test_group_cycle_is_merged_not_looped(self):
        items = [item('a', action='renew', target='t1', depends_on=['b']),
                 item('b', action='renew', target='t2', depends_on=['c']),
                 item('c', action='renew', target='t1')]
        rep = cli.run(items, TODAY, capacity=8)
        self.assertEqual(picked(rep), {'a', 'b', 'c'})

    def test_owner_dependency_blocks_dependents(self):
        items = [item('own', tier='owner-only'), item('dep', depends_on=['own']), item('ok')]
        rep = cli.run(items, TODAY)
        self.assertEqual(picked(rep), {'ok'})
        self.assertEqual(rep['blocked'], [{'id': 'dep', 'why': 'BLOCKED_BY:own'}])

    def test_owner_and_canon_never_batched(self):
        items = [item('own', tier='owner-only'), item('can', canon_status='CANON'), item('ok')]
        rep = cli.run(items, TODAY)
        self.assertEqual(picked(rep), {'ok'})
        self.assertEqual({r['id'] for r in rep['owner_queue']}, {'own', 'can'})

    def test_item_larger_than_capacity_is_blocked_not_dropped(self):
        rep = cli.run([item('big', effort=5), item('ok')], TODAY, capacity=3)
        self.assertEqual(picked(rep), {'ok'})
        self.assertEqual(rep['blocked'][0]['why'], 'EXCEEDS_CAPACITY')

    def test_deterministic_and_ledger_noop(self):
        items = [item('a'), item('b', target='other')]
        first = cli.run(items, TODAY)
        self.assertEqual(first['batch_id'], cli.run(json.loads(json.dumps(items)), TODAY)['batch_id'])
        again = cli.run(items, TODAY, applied=[first['batch_id']])
        self.assertEqual((again['status'], again['tasks']), ('NOOP_ALREADY_APPLIED', []))

    def test_invalid_schema_blocks_plan(self):
        rep = cli.run([item('a', risk=0)], TODAY)
        self.assertEqual(rep['status'], 'INVALID_SCHEMA')
        self.assertNotIn('tasks', rep)


class CapacityTests(unittest.TestCase):
    def test_capacity_needed_and_burndown(self):
        items = [item('a', effort=3, target='t1'), item('b', effort=3, target='t2'), item('c', effort=3, target='t3')]
        plan = cli.run(items, TODAY, capacity=4)['capacity_plan']
        self.assertEqual(plan['backlog_effort'], 9)
        self.assertEqual(plan['batches_to_clear'], 3)
        self.assertEqual(plan['capacity_to_clear_in']['1'], 9)
        self.assertEqual(plan['capacity_to_clear_in']['2'], 6)
        self.assertEqual(plan['burndown_effort_after_each_batch'], [6, 3, 0])
        self.assertIn('PRESSURE_HIGH', [s['code'] for s in plan['signals']])

    def test_arrivals_signal_has_what_and_when(self):
        items = [item('f%d' % n, effort=3, target='t%d' % n, last_verified_at='2026-11-25') for n in range(3)]
        sig = [s for s in cli.run(items, TODAY, capacity=4)['capacity_plan']['signals']
               if s['code'] == 'ARRIVALS_EXCEED_CAPACITY']
        self.assertEqual(sig[0]['when'], '2026-12-02')

    def test_roots_never_count_as_work(self):
        items = [item('r', kind='root', last_verified_at='2026-11-25', lane='ci')]
        plan = cli.run(items, TODAY)['capacity_plan']
        self.assertEqual(plan['arrivals_next_7d'], [])

    def test_owner_dominance_signal(self):
        items = [item('o%d' % n, tier='owner-only', effort=2) for n in range(3)] + [item('ok')]
        codes = [s['code'] for s in cli.run(items, TODAY)['capacity_plan']['signals']]
        self.assertIn('OWNER_DECISIONS_DOMINATE', codes)


class SolverTests(unittest.TestCase):
    def cand(self, n, seed):
        import random
        rng = random.Random(seed)
        out = [{'p': round(rng.uniform(1, 20), 2), 'e': rng.randint(1, 4), 'deps': []} for _ in range(n)]
        for i in range(2, n):
            if rng.random() < 0.3:
                out[i]['deps'] = [rng.randrange(0, i)]
        return out

    def test_never_worse_than_greedy(self):
        for n in (6, 12, 30, 60):
            c = self.cand(n, n)
            x, diag = qubo.solve(c, 10, list(range(n)), max_seconds=1.0)
            top = max(i['p'] for i in c)
            self.assertTrue(qubo.feasible(x, c, 10))
            self.assertLessEqual(qubo.energy(x, c, 10, 10 * (top + 1), 10 * (top + 1)), diag['greedy_energy'] + 1e-9)

    def test_matches_exact_on_small(self):
        for seed in range(4):
            c = self.cand(10, seed)
            x, _ = qubo.solve(c, 9, list(range(10)), max_seconds=1.0)
            top = max(i['p'] for i in c)
            _, ex_e = qubo.exact(c, 9, 10 * (top + 1), 10 * (top + 1))
            self.assertAlmostEqual(qubo.energy(x, c, 9, 10 * (top + 1), 10 * (top + 1)), ex_e, places=6)


class LimiterTests(unittest.TestCase):
    def tasks(self, n=3, lane='ci', effort=2):
        return [{'task_id': 't%d' % i, 'lane': lane, 'effort': effort, 'priority': 10 - i} for i in range(n)]

    def test_kill_switch_denies_everything(self):
        plan = limits.bot_plan(self.tasks(), {}, {'kill_switch': True}, None, NOW)
        self.assertEqual(plan['allowed'], [])
        self.assertEqual({d['reason'] for d in plan['denied']}, {'KILL_SWITCH'})

    def test_lane_and_daily_and_run_caps(self):
        plan = limits.bot_plan(self.tasks(4), {'ci': {'max_effort_per_batch': 4}}, {}, None, NOW)
        self.assertEqual(len(plan['allowed']), 2)
        self.assertEqual(plan['denied'][0]['reason'], 'LANE_CAP')
        plan = limits.bot_plan(self.tasks(6, effort=1), {}, {'max_tasks_per_run': 3}, None, NOW)
        self.assertEqual(len(plan['allowed']), 3)
        self.assertEqual(plan['denied'][0]['reason'], 'RUN_CAP')
        plan = limits.bot_plan(self.tasks(3, effort=3), {'ci': {'max_effort_per_batch': 99}}, {'max_effort_per_day': 6}, None, NOW)
        self.assertEqual((len(plan['allowed']), plan['denied'][0]['reason']), (2, 'DAILY_CAP'))

    def test_breaker_opens_then_half_opens_with_single_probe(self):
        state, task = None, self.tasks(1)[0]
        for k in range(3):
            state = limits.record(state, task, False, NOW + timedelta(hours=k))
        self.assertIsNotNone(state['lanes']['ci']['opened_at'])
        later = NOW + timedelta(hours=3)
        plan = limits.bot_plan(self.tasks(2), {}, {}, state, later)
        self.assertEqual({d['reason'] for d in plan['denied']}, {'BREAKER_OPEN'})
        cool = NOW + timedelta(hours=2, days=2)
        state['attempts'] = {}
        plan = limits.bot_plan(self.tasks(2), {}, {}, state, cool)
        self.assertEqual([a['mode'] for a in plan['allowed']], ['PROBE'])
        self.assertEqual(plan['denied'][0]['reason'], 'BREAKER_HALF_OPEN_PROBE_USED')

    def test_success_closes_breaker(self):
        state, task = None, self.tasks(1)[0]
        for _ in range(3):
            state = limits.record(state, task, False, NOW)
        state = limits.record(state, task, True, NOW + timedelta(days=2))
        self.assertEqual(state['lanes']['ci'], {'failures': 0, 'opened_at': None})

    def test_backoff_then_retry_budget_escalates(self):
        task = self.tasks(1)[0]
        state = limits.record(None, task, False, NOW, {'breaker_failures': 99})
        self.assertEqual(limits.bot_plan([task], {}, {}, state, NOW + timedelta(minutes=5))['denied'][0]['reason'], 'BACKOFF')
        self.assertEqual(len(limits.bot_plan([task], {}, {}, state, NOW + timedelta(minutes=20))['allowed']), 1)
        state = limits.record(state, task, False, NOW + timedelta(minutes=20), {'breaker_failures': 99})
        state = limits.record(state, task, False, NOW + timedelta(hours=3), {'breaker_failures': 99})
        plan = limits.bot_plan([task], {'ci': {'breaker_failures': 99}}, {}, state, NOW + timedelta(days=1))
        self.assertEqual(plan['denied'][0]['reason'], 'RETRY_BUDGET_EXHAUSTED')
        self.assertEqual(plan['escalate'], ['t0'])

    def test_lease_held_by_other_denies(self):
        state = limits.new_state()
        state['lease'] = {'holder': 'other', 'expires': (NOW + timedelta(minutes=10)).isoformat()}
        plan = limits.bot_plan(self.tasks(1), {}, {}, state, NOW)
        self.assertEqual(plan['denied'][0]['reason'], 'LEASE_HELD')

    def test_planning_never_mutates_state(self):
        state = limits.record(None, self.tasks(1)[0], False, NOW)
        before = json.dumps(state, sort_keys=True)
        limits.bot_plan(self.tasks(3), {}, {}, state, NOW + timedelta(days=1))
        self.assertEqual(json.dumps(state, sort_keys=True), before)


class SeedAndCliTests(unittest.TestCase):
    def fixture(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, '.github/workflows/book-vacua-freshness-diagnostics.yml'), 'x bridge-readonly-status-fix')
        write(os.path.join(d, '.github/workflows/database-hygiene-ci.yml'), 'secure-ingress-v1')
        write(os.path.join(d, '.github/workflows/hygiene-setup-tests.yml'), 'secure-ingress-v1')
        write(os.path.join(d, 'ecosystem/registry.json'), '{"mode": "report"}')
        return d

    def items(self):
        with open(os.path.join(HERE, 'renewal_items.json')) as fh:
            return json.load(fh)['items']

    def test_seed_file_valid_and_roots_hold_policy(self):
        items = self.items()
        self.assertEqual(core.validate(items), [])
        roots = [i for i in items if i['kind'] == 'root']
        self.assertTrue(roots and all(r.get('policy') for r in roots))

    def test_seed_run_uses_checks_and_keeps_owner_items_out(self):
        rep = cli.run(self.items(), TODAY, root=self.fixture())
        self.assertEqual(rep['checks']['wf-freshness-diagnostics'], 'FAIL')
        self.assertIn('wf-freshness-diagnostics', picked(rep))
        owner = {r['id'] for r in rep['owner_queue']}
        self.assertTrue({'gate-freshness', 'env-github-read-token', 'story-c06-page-cap'} <= owner)
        self.assertTrue(owner.isdisjoint(picked(rep)))
        self.assertEqual(rep['bot_plan']['denied'], [])

    def test_fixed_workflow_turns_item_fresh_by_itself(self):
        d = self.fixture()
        write(os.path.join(d, '.github/workflows/book-vacua-freshness-diagnostics.yml'), 'fixed')
        rep = cli.run(self.items(), TODAY, root=d)
        self.assertNotIn('wf-freshness-diagnostics', picked(rep))
        self.assertEqual(rep['checks']['wf-freshness-diagnostics'], 'PASS')

    def test_cli_writes_only_named_files_and_report_mode_never_fails(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, 'items.json'), json.dumps({'items': [item('a')]}))
        rep, summ = os.path.join(d, 'r.json'), os.path.join(d, 's.md')
        self.assertEqual(cli.main(['--items', os.path.join(d, 'items.json'), '--today', '2026-11-28',
                                   '--report', rep, '--summary', summ]), 0)
        self.assertEqual(sorted(os.listdir(d)), ['items.json', 'r.json', 's.md'])
        with open(summ) as fh:
            self.assertIn('## Renewal sweep', fh.read())

    def test_strict_fails_only_on_invalid_schema(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, 'i.json'), json.dumps({'items': [item('a', risk=0)]}))
        args = ['--items', os.path.join(d, 'i.json'), '--today', '2026-11-28']
        self.assertEqual((cli.main(args), cli.main(args + ['--strict'])), (0, 1))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(['--items', '/nonexistent/x.json', '--today', '2026-11-28'])
        self.assertNotEqual(code, 0)
        self.assertEqual([row for row in (out.getvalue() + err.getvalue()).splitlines() if row.strip()],
                         ['Error: items file missing'])

    def test_kill_switch_env_denies_all(self):
        d = tempfile.mkdtemp()
        write(os.path.join(d, 'i.json'), json.dumps({'items': [item('a')]}))
        rep_path = os.path.join(d, 'r.json')
        os.environ['AUTOMATIONS_ENABLED'] = 'false'
        try:
            cli.main(['--items', os.path.join(d, 'i.json'), '--today', '2026-11-28', '--report', rep_path])
        finally:
            del os.environ['AUTOMATIONS_ENABLED']
        with open(rep_path) as fh:
            plan = json.load(fh)['bot_plan']
        self.assertEqual(plan['allowed'], [])
        self.assertEqual(plan['denied'][0]['reason'], 'KILL_SWITCH')


if __name__ == '__main__':
    unittest.main()
