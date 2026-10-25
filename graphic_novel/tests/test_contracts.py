import importlib.util
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parents[1]
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, BASE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class Contracts(unittest.TestCase):
    def test_placeholders_fail_closed(self):
        runtime = load('novel_runtime','runtime.py')
        for fn in (runtime.accept_input,runtime.run_worker,runtime.run_engines,runtime.commit_authorized_change):
            with self.assertRaises(runtime.MissingCapability):
                fn()

    def test_known_gaps_remain_visible(self):
        checker = load('novel_checks','check_gaps.py')
        findings = checker.inspect()
        self.assertEqual({item['id'] for item in findings}, checker.REQUIRED)
        self.assertTrue(all(item['severity']=='warning' for item in findings))

    def test_schema_has_project_scoped_constraints(self):
        sql = (BASE / 'db/001_events_jobs.sql').read_text()
        for token in ('UNIQUE(project_id,source,source_event_id)', 'UNIQUE(project_id,dedupe_key)', 'FOREIGN KEY(project_id,event_id)', 'CREATE TRIGGER events_append_only'):
            self.assertIn(token,sql)

if __name__ == '__main__':
    unittest.main()
