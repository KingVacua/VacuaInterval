import unittest
from audit import audit

PIN="11bd71901bbe5b1630ceea73d27597364c9af683"
def workflow(trigger="pull_request",step="run: python3 -m unittest",perms="{contents: read}",job="tests"):
    return f"on: {trigger}\npermissions: {perms}\njobs:\n  {job}:\n    runs-on: ubuntu-24.04\n    timeout-minutes: 10\n    steps:\n      - {step}\n"

class AuditTests(unittest.TestCase):
    def rules(self,text):return {item["rule"] for item in audit(text)}
    def test_safe(self):self.assertEqual(audit(workflow()),[])
    def test_privileged_trigger(self):self.assertIn("TRIGGER",self.rules(workflow("pull_request_target")))
    def test_workflow_run(self):self.assertIn("TRIGGER",self.rules(workflow("workflow_run")))
    def test_artifact(self):self.assertIn("ARTIFACT",self.rules(workflow("workflow_run","uses: actions/download-artifact@"+PIN)))
    def test_write_all(self):self.assertIn("PERMISSIONS",self.rules(workflow(perms="write-all")))
    def test_action_pin(self):self.assertIn("PIN",self.rules(workflow(step="uses: actions/checkout@v4")))
    def test_checkout_credentials(self):self.assertIn("CHECKOUT",self.rules(workflow(step="uses: actions/checkout@"+PIN)))
    def test_untrusted_checkout(self):self.assertIn("CHECKOUT",self.rules(workflow("pull_request_target","uses: actions/checkout@"+PIN+"\n        with: {ref: '${{ github.event.pull_request.head.sha }}', persist-credentials: false}")))
    def test_title_injection(self):self.assertIn("SHELL",self.rules(workflow(step="run: echo '${{ github.event.pull_request.title }}'")))
    def test_input_injection(self):self.assertIn("SHELL",self.rules(workflow("workflow_dispatch","run: echo '${{ inputs.target }}'")))
    def test_deploy_environment(self):self.assertIn("ENVIRONMENT",self.rules(workflow(job="deploy")))
    def test_invalid(self):self.assertIn("PARSE",self.rules("jobs: ["))
    def test_empty(self):self.assertIn("PARSE",self.rules(""))
    def test_duplicate_keys(self):self.assertIn("PARSE",self.rules("on: push\npermissions: {}\npermissions: write-all\njobs: {}"))
    def test_bad_steps(self):self.assertIn("PARSE",self.rules("on: push\njobs: {a: {steps: bad}}"))

if __name__=="__main__":unittest.main(verbosity=2)
