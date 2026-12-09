"""Lint behavior: detects each violation class and never raises in report mode."""
import json,tempfile,unittest
from pathlib import Path
import lint_workflows as L
GOOD="""name: ok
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
class LintTests(unittest.TestCase):
    def tree(self,files,registry):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        wf=Path(d.name)/'.github'/'workflows';wf.mkdir(parents=True)
        for n,t in files.items():(wf/n).write_text(t,encoding='utf-8')
        reg=Path(d.name)/'registry.json';reg.write_text(json.dumps(registry),encoding='utf-8')
        return d.name,str(reg)
    def test_clean_workflow_reports_ok(self):
        root,_=self.tree({'a.yml':GOOD},{})
        counts,findings,total=L.lint(root,{'workflows':{'a.yml':{}}})
        self.assertEqual(findings,[]);self.assertEqual(L.summary(counts,total),'OK;WORKFLOWS:1')
    def test_each_violation_is_detected(self):
        bad=GOOD.replace('concurrency:\n  group: x\n  cancel-in-progress: true\n','').replace('    timeout-minutes: 5\n','').replace('@11bd71901bbe5b1630ceea73d27597364c9af683','@v4').replace('permissions:\n  contents: read\n','')
        root,_=self.tree({'b.yml':bad},{})
        counts,_,_=L.lint(root,{'workflows':{}})
        for key in ('UNREGISTERED','NO_CONCURRENCY','NO_TIMEOUT','UNPINNED','NO_PERMISSIONS'):self.assertEqual(counts[key],1,key)
    def test_pull_request_target_is_flagged(self):
        root,_=self.tree({'t.yml':GOOD.replace('pull_request:','pull_request_target:')},{})
        counts,_,_=L.lint(root,{'workflows':{'t.yml':{}}})
        self.assertEqual(counts['TARGET_TRIGGER'],1)
    def test_reusable_workflow_is_exempt_from_concurrency(self):
        t=GOOD.replace('pull_request:','workflow_call:').replace('concurrency:\n  group: x\n  cancel-in-progress: true\n','')
        root,_=self.tree({'r.yml':t},{})
        counts,_,_=L.lint(root,{'workflows':{'r.yml':{}}})
        self.assertEqual(counts['NO_CONCURRENCY'],0)
    def test_job_that_calls_reusable_needs_no_timeout(self):
        t=GOOD.replace('    runs-on: ubuntu-latest\n    timeout-minutes: 5\n    steps:\n      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n','    uses: ./.github/workflows/x.yml\n')
        root,_=self.tree({'c.yml':t},{})
        counts,_,_=L.lint(root,{'workflows':{'c.yml':{}}})
        self.assertEqual((counts['NO_TIMEOUT'],counts['UNPINNED']),(0,0))
    def test_stale_registry_entry_is_flagged(self):
        root,_=self.tree({'a.yml':GOOD},{})
        counts,_,_=L.lint(root,{'workflows':{'a.yml':{},'gone.yml':{}}})
        self.assertEqual(counts['STALE_REGISTRY'],1)
    def test_report_mode_never_fails_but_enforce_mode_does(self):
        root,reg=self.tree({'b.yml':'name: x\njobs:\n  a:\n    runs-on: x\n'},{'workflows':{}})
        self.assertEqual(L.main(['--root',root,'--registry',reg]),0)
        Path(reg).write_text(json.dumps({'mode':'enforce','workflows':{}}))
        self.assertEqual(L.main(['--root',root,'--registry',reg]),1)
    def test_outputs_are_safe_and_complete(self):
        out=Path(tempfile.mkdtemp());root,reg=self.tree({'b.yml':'name: x\n'},{'workflows':{}})
        L.main(['--root',root,'--registry',reg,'--github-output',str(out/'o.txt'),'--step-summary',str(out/'s.md'),'--report',str(out/'r.json')])
        self.assertRegex((out/'o.txt').read_text().strip(),r'^summary=[A-Za-z0-9:;_.-]+$')
        self.assertIn('## Ecosystem lint',(out/'s.md').read_text())
        self.assertIn('UNREGISTERED',json.loads((out/'r.json').read_text())['summary'])
if __name__=='__main__':unittest.main()
