import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from free_pipeline import inspect, prepare, payload

ROOT = Path(__file__).parent
class Acceptance(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / 'example.free.json').read_text())
    def kinds(self):
        return [x['type'] for x in inspect(self.data)[1]['errors']]
    def test_valid(self):
        self.assertEqual(inspect(self.data)[1]['status'], 'READY_FOR_PREPARATION')
    def test_missing_transition(self):
        self.data['events'] = []
        self.assertIn('UNSUPPORTED_TRANSITION', self.kinds())
    def test_overlap(self):
        self.data['states'][0]['end'] = '2030-01-01T18:11:00Z'
        self.assertIn('STATE_OVERLAP', self.kinds())
    def test_boundary_crossing(self):
        self.data['scenes'][0]['start'] = '2030-01-01T18:09:00Z'
        self.assertIn('UNRESOLVED_SCENE_STATE', self.kinds())
    def test_bad_reference(self):
        self.data['states'][0]['stage_id'] = []
        self.assertIn('SCHEMA', self.kinds())
    def test_naive_time(self):
        self.data['scenes'][0]['start'] = '2030-01-01T18:12:00'
        self.assertIn('SCHEMA', self.kinds())
    def test_bad_condition(self):
        self.data['states'][0]['outfit'][0]['condition']['wetness'] = 'unlisted'
        self.assertIn('SCHEMA', self.kinds())
    def test_false_delta(self):
        self.data['events'][0]['changes'] = {'knowledge': {'before': [], 'after': []}}
        self.assertIn('EVENT_DELTA', self.kinds())
    def test_no_mutation(self):
        before = copy.deepcopy(self.data)
        prepare(self.data, 'TEST')
        self.assertEqual(before, self.data)
    def test_normalized_order(self):
        a = copy.deepcopy(self.data['states'][0])
        b = copy.deepcopy(a)
        a['knowledge'] = ['one', 'two']
        b['knowledge'] = ['two', 'one']
        self.assertEqual(payload(a), payload(b))
    def test_past_state(self):
        self.data['scenes'][0].update(start='2030-01-01T18:02:00Z', end='2030-01-01T18:04:00Z')
        self.assertEqual(prepare(self.data, 'TEST')[1][0]['cast'][0]['state_id'], 'DRY')
    def test_author_notes_excluded(self):
        self.assertNotIn('PRIVATE_AUTHOR_NOTE', json.dumps(prepare(self.data, 'TEST')[1]))
    def test_zero_inference(self):
        self.assertEqual(prepare(self.data, 'TEST')[0]['provider_calls'], 0)
    def test_revision_required(self):
        with self.assertRaises(ValueError):
            prepare(self.data, '')
    def test_proposal_not_selected(self):
        self.data['scenes'][0]['status'] = 'OPEN'
        report, packets = prepare(self.data, 'TEST')
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(packets, [])
    def test_cli_and_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            command = [sys.executable, str(ROOT / 'free_pipeline.py'), 'prepare', '--input', str(ROOT / 'example.free.json'), '--out', str(Path(temp) / 'run'), '--source-revision', 'TEST']
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
    def test_socket_guard(self):
        code = 'from free_pipeline import enforce_free; enforce_free(); import socket; socket.getaddrinfo("localhost",80)'
        run = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b'FREE_STRICT', run.stderr)
    def test_process_guard(self):
        code = 'from free_pipeline import enforce_free; enforce_free(); import subprocess; subprocess.run(["echo","test"])'
        run = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b'FREE_STRICT', run.stderr)

if __name__ == '__main__':
    unittest.main()
