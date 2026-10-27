"""Secret-free Render/GitHub build gate; reject absent test suites."""
import sys, unittest
from pathlib import Path
here=Path(__file__).resolve().parent
for folder,pattern,minimum in ((here.parent,'test_run_monitor.py',19),(here,'test_render_worker.py',11)):
    sys.path.insert(0,str(folder))
    suite=unittest.TestLoader().discover(str(folder),pattern=pattern)
    if suite.countTestCases()<minimum:raise SystemExit('Required test coverage missing')
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
