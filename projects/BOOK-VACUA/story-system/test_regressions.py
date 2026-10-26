import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from readiness import evaluate, finite_time
from inherit_sources import read_safe
from test_readiness import fixture

class DefectRegressions(unittest.TestCase):
    def test_malformed_source_identifiers_are_blockers(self):
        for value in ([],{},None,True,42,""):
            with self.subTest(value=value):
                request=fixture()
                request["gates"]["motive"]["evidence"][0]["source_id"]=value
                result=evaluate(request)
                self.assertEqual(result["status"],"NOT_READY")
                self.assertTrue(any(g["area"]=="motive" for g in result["gaps"]))
    def test_large_time_is_a_blocker_not_an_exception(self):
        for value in (10**1000,-10**1000,float("inf"),float("nan"),True):
            with self.subTest(value=repr(value)[:40]):
                request=fixture();request["timeline"][0]["offset_hours"]=value
                self.assertEqual(evaluate(request)["status"],"NOT_READY")
    def test_parent_time_comparison_cannot_overflow(self):
        request=fixture()
        request["timeline"][0]["offset_hours"]=10**1000
        request["timeline"].append({"id":"child","anchor":"test-clock","offset_hours":1,"after":["notice"]})
        self.assertEqual(evaluate(request)["status"],"NOT_READY")
    def test_supported_time_values(self):
        for value in (0,-1,1.5,10**100):self.assertTrue(finite_time(value))
    def test_result_hash_stable_across_processes(self):
        request=fixture()
        request["timeline"][0]["after"]=["missing-a","missing-b","missing-c"]
        script=Path(__file__).resolve().parent/"readiness.py"
        hashes=[]
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"request.json";source.write_text(json.dumps(request))
            for seed in ("1","2","3","4","5"):
                run=subprocess.run([sys.executable,str(script),str(source)],capture_output=True,text=True,env=dict(os.environ,PYTHONHASHSEED=seed),timeout=10)
                self.assertEqual(run.returncode,2,run.stderr)
                hashes.append(json.loads(run.stdout)["evaluation_sha256"])
        self.assertEqual(len(set(hashes)),1)
    def test_diagnostic_order_is_stable(self):
        first=fixture();first["timeline"][0]["after"]=["missing-b","missing-a"]
        second=fixture();second["timeline"][0]["after"]=["missing-a","missing-b"]
        self.assertEqual(evaluate(first),evaluate(second))
    def test_absolute_and_parent_paths_denied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"allowed";root.mkdir()
            outside=Path(d)/"outside.txt";outside.write_bytes(b"SYNTHETIC")
            for name in (str(outside),"../outside.txt","."):
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):read_safe(root,name)
    def test_relative_file_still_reads(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"inside.txt").write_bytes(b"SYNTHETIC")
            self.assertEqual(read_safe(root,"inside.txt"),b"SYNTHETIC")
    def test_symlink_still_denied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"inside.txt").write_bytes(b"SYNTHETIC")
            try:(root/"alias.txt").symlink_to(root/"inside.txt")
            except (OSError,NotImplementedError):self.skipTest("Symlinks unavailable")
            with self.assertRaises(ValueError):read_safe(root,"alias.txt")

if __name__=="__main__":unittest.main()
