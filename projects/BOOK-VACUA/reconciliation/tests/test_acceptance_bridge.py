import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import acceptance_bridge as b

class AcceptanceTests(unittest.TestCase):
    def summary(self,status='completed',conclusion='success',sha=None):
        head='a'*40
        return b.summarize(head,{'total_count':1,'workflows':[{'id':1,'path':'.github/workflows/test.yml'}]},
            {'total_count':1,'workflow_runs':[{'id':7,'workflow_id':1,'head_sha':sha or head,'head_branch':'main','status':status,'conclusion':conclusion}]})
    def test_pass(self):self.assertEqual(self.summary()['counts']['PASS'],1)
    def test_failure(self):self.assertEqual(self.summary(conclusion='failure')['counts']['FAIL'],1)
    def test_pending_not_pass(self):self.assertEqual(self.summary(status='queued',conclusion=None)['counts']['IN_PROGRESS'],1)
    def test_skipped_not_pass(self):self.assertEqual(self.summary(conclusion='skipped')['counts']['NOT_ACCEPTED'],1)
    def test_old_sha_not_current(self):self.assertEqual(self.summary(sha='b'*40)['counts']['UNOBSERVED_IN_WINDOW'],1)
    def test_empty_not_pass(self):
        result=b.summarize('a'*40,{'workflows':[]},{'workflow_runs':[]})
        self.assertEqual(result['acceptance'],'INCOMPLETE_EVIDENCE')
    def test_history_bound(self):
        result=b.summarize('a'*40,{'workflows':[]},{'total_count':101,'workflow_runs':[]})
        self.assertFalse(result['history_complete'])
    def test_no_coverage_claim(self):self.assertEqual(self.summary()['coverage'],'NOT_INSPECTED')
    def test_existing_issue_only(self):
        api=Mock();api.call.side_effect=[[{'number':9,'title':b.TITLE,'body':b.MARKER,'user':{'login':'github-actions[bot]'}}],{'number':9}]
        b.publish(api,self.summary())
        self.assertEqual(api.call.call_args.args[0],'issues/9')
        self.assertEqual(api.call.call_args.kwargs['method'],'PATCH')
    def test_create_exact_title(self):
        api=Mock();api.call.side_effect=[[],{'number':9}]
        b.publish(api,self.summary())
        self.assertEqual(api.call.call_args.args[1]['title'],b.TITLE)
    def test_wrong_main_after_collection(self):
        api=Mock();api.call.side_effect=[{'object':{'sha':'a'*40}},{'workflows':[]},{'workflow_runs':[]},{'object':{'sha':'b'*40}}]
        self.assertEqual(b.collect(api)['acceptance'],'STALE_DURING_COLLECTION')
    def test_duplicate_issue_rejected(self):
        issue={'number':9,'title':b.TITLE,'body':b.MARKER,'user':{'login':'github-actions[bot]'}}
        api=Mock();api.call.return_value=[issue,dict(issue,number=10)]
        with self.assertRaises(ValueError):b.publish(api,self.summary())

    def test_enrich_metadata_only(self):
        api=Mock();api.call.side_effect=[{'jobs':[{'id':3,'name':'integration','status':'completed','conclusion':'failure','steps':[{'name':'Run tests','conclusion':'failure'}]}]}, {'artifacts':[{'id':8,'name':'coverage','expired':False}]}]
        result=b.enrich(api,self.summary(conclusion='failure'))
        self.assertEqual(result['workflows'][0]['jobs'][0]['failed_steps'],['Run tests'])
        self.assertEqual(result['coverage'],'NOT_INSPECTED')
    def test_enrich_failure_visible(self):
        api=Mock();api.call.side_effect=TimeoutError()
        result=b.enrich(api,self.summary())
        self.assertEqual(result['workflows'][0]['details_error_type'],'TimeoutError')
    def test_unknown_run_not_queried(self):
        api=Mock();b.enrich(api,self.summary(sha='b'*40));api.call.assert_not_called()

if __name__=='__main__':unittest.main()
