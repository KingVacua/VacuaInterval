from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('ci_response_poll', ROOT / 'poll.py')
poll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(poll)

class PollTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        self.run = {'id': 1, 'run_attempt': 1, 'path': '.github/workflows/ci-response-check.yml', 'status': 'completed', 'conclusion': 'failure', 'head_branch': 'main', 'event': 'push', 'head_repository': {'full_name': 'KingVacua/VacuaInterval'}, 'updated_at': datetime.now(timezone.utc).isoformat()}
    def valid(self):
        return poll.eligible(self.run, 'KingVacua/VacuaInterval', self.cutoff)
    def test_main_failure(self):
        self.assertTrue(self.valid())
    def test_reject_pr(self):
        self.run['event'] = 'pull_request'
        self.assertFalse(self.valid())
    def test_reject_branch(self):
        self.run['head_branch'] = 'untrusted'
        self.assertFalse(self.valid())
    def test_reject_fork(self):
        self.run['head_repository']['full_name'] = 'other/repo'
        self.assertFalse(self.valid())
    def test_reject_unwatched(self):
        self.run['path'] = '.github/workflows/arbitrary.yml'
        self.assertFalse(self.valid())
    def test_reject_success(self):
        self.run['conclusion'] = 'success'
        self.assertFalse(self.valid())
    def test_reject_old(self):
        self.run['updated_at'] = (self.cutoff - timedelta(seconds=1)).isoformat()
        self.assertFalse(self.valid())
    def test_delivery_requires_bot(self):
        self.assertFalse(poll.delivered([{'user': {'login': 'other'}, 'body': 'marker'}], 'marker'))
        self.assertTrue(poll.delivered([{'user': {'login': poll.BOT}, 'body': 'marker'}], 'marker'))
    def test_attempt_specific_marker(self):
        first = poll.delivery_marker(self.run)
        self.run['run_attempt'] = 2
        self.assertNotEqual(first, poll.delivery_marker(self.run))
