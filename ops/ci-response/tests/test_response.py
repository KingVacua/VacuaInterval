import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class RetryTests(unittest.TestCase):
    def invoke(self,command,codes='75'):
        with tempfile.TemporaryDirectory() as d:
            env={**os.environ,'EVIDENCE_DIR':d,'TRANSIENT_EXIT_CODES':codes,'RETRY_DELAY_SECONDS':'0'}
            p=subprocess.run(['bash',str(ROOT/'retry.sh'),'--','bash','-c',command],env=env,capture_output=True)
            evidence=Path(d,'outcomes.jsonl').read_text()
            return p.returncode,len(evidence.splitlines())
    def test_success(self):
        self.assertEqual(self.invoke('exit 0'),(0,1))
    def test_persistent(self):
        self.assertEqual(self.invoke('exit 75'),(75,2))
    def test_no_retry_deterministic(self):
        self.assertEqual(self.invoke('exit 1'),(1,1))
    def test_empty_disables(self):
        self.assertEqual(self.invoke('exit 75',''),(75,1))
    def test_exact_code(self):
        self.assertEqual(self.invoke('exit 5','75'),(5,1))
    def test_recovers(self):
        command='if test -e "$EVIDENCE_DIR/seen"; then exit 0; else touch "$EVIDENCE_DIR/seen"; exit 75; fi'
        self.assertEqual(self.invoke(command),(0,2))
