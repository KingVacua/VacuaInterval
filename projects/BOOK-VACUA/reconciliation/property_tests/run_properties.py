"""Run required properties and write an honest machine-readable receipt."""
import json
import os
import platform
import sys
import unittest
from pathlib import Path
import hypothesis

REQUIRED={"test_valid_append","test_authority_metadata","test_unknown_patch_field","test_index_consistency"}

def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite): yield from flatten(item)
        else: yield item

def main():
    suite=unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent),pattern="test_document_properties.py")
    tests=list(flatten(suite));names={t.id().split(".")[-1] for t in tests}
    receipt={"python":platform.python_version(),"hypothesis":hypothesis.__version__,
             "commit":os.environ.get("GITHUB_SHA"),"profile":os.environ.get("BOOK_PROPERTY_PROFILE","book_ci"),
             "discovered":len(tests),"missing_required":sorted(REQUIRED-names),"scope":"Synthetic Brain/Bible inspect() properties only"}
    if len(tests)<16 or REQUIRED-names:
        receipt["status"]="BLOCKED_TEST_DISCOVERY";ok=False
    else:
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        ok=result.wasSuccessful() and not result.skipped
        receipt.update(status="PASS" if ok else "FAIL",tests_run=result.testsRun,
                       failures=[t.id() for t,message in result.failures],errors=[t.id() for t,message in result.errors],
                       skipped=[t.id() for t,reason in result.skipped])
    Path("property-test-results.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    return 0 if ok else 1

if __name__=="__main__":raise SystemExit(main())
