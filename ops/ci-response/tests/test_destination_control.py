"""Actual-module tests; all providers are fake and no live delivery is allowed."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
spec=importlib.util.spec_from_file_location('destination_report',ROOT/'report.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)

class Fixture:
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.p=self.root/'policy.json'
        self.config={'version':1,'enabled':True,'repository':r.REPO,'issue_number':123,'repository_id':321,'owner_id':654,'mode':'github-issue-comments-only','supporting_sinks':r.SUPPORT}
        self.save()
        env={'GH_REPO':r.REPO,'GITHUB_REPOSITORY':r.REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'schedule','GITHUB_SHA':'a'*40,'GH_TOKEN':'synthetic'}
        for target,value in [(r,'POLICY')]:
            p=patch.object(target,value,self.p);p.start();self.addCleanup(p.stop)
        p=patch.object(r,'ROOT',self.root);p.start();self.addCleanup(p.stop)
        p=patch.dict(os.environ,env,clear=True);p.start();self.addCleanup(p.stop)
        self.connection_patch=patch.object(r,'Connection');self.connection=self.connection_patch.start();self.addCleanup(self.connection_patch.stop)
        self.response=self.connection.return_value.getresponse.return_value
        self.response.status=200;self.response.read.return_value=b'{}'
        self.endpoint=r.PREFIX+'issues/123/comments'
    def save(self):
        self.p.write_text(json.dumps(self.config))
class BoundaryTests(Fixture,unittest.TestCase):
    def test_checked_in_policy_disabled(self):
        self.assertIs(json.loads((ROOT/'destination-policy.json').read_text())['enabled'],False)
    def test_valid_read_fixed_host_bounded(self):
        r.api(r.PREFIX+'issues/123')
        self.connection.assert_called_once_with('api.github.com',timeout=20)
        args=self.connection.return_value.request.call_args.args
        self.assertEqual(args[:2],('GET','/'+r.PREFIX+'issues/123'))
    def test_block_bad_routes_before_connection(self):
        for path,method in [('repos/other/repo/issues','GET'),(self.endpoint,'DELETE'),(r.PREFIX+'issues','POST'),(r.PREFIX+'issues/124/comments','POST'),(r.PREFIX+'issues/123/../124','GET'),(r.PREFIX+'issues/%31','GET'),('https://api.github.com/'+self.endpoint,'GET'),(r.PREFIX+'issues/123#fragment','GET'),(r.PREFIX+'issues/123?branch=other','GET'),(r.PREFIX+'issues/123?page=1&page=2','GET')]:
            with self.subTest(path=path,method=method),self.assertRaises(ValueError):r.api(path,method,{'body':'x'} if method=='POST' else None)
        self.connection.assert_not_called()
    def test_no_post_without_permit(self):
        with self.assertRaises(r.Denied):r.api(self.endpoint,'POST',{'body':'x'})
        self.connection.assert_not_called()
    def test_valid_post_bound_to_payload(self):
        body={'body':'authorized'};auth=r.permit(self.endpoint,body)
        identity=Mock(status=200);identity.read.return_value=json.dumps({'id':321,'owner':{'id':654},'full_name':r.REPO}).encode()
        self.response.status=201
        self.connection.return_value.getresponse.side_effect=[identity,self.response]
        r.api(self.endpoint,'POST',body,auth)
        self.assertEqual(self.connection.call_count,2)
    def test_changed_payload_denied(self):
        auth=r.permit(self.endpoint,{'body':'a'})
        with self.assertRaises(r.Denied):r.api(self.endpoint,'POST',{'body':'b'},auth)
        self.connection.assert_not_called()
    def test_changed_revision_denied(self):
        body={'body':'a'};auth=r.permit(self.endpoint,body);os.environ['GITHUB_SHA']='b'*40
        with self.assertRaises(r.Denied):r.api(self.endpoint,'POST',body,auth)
        self.connection.assert_not_called()
    def test_policy_change_denied(self):
        body={'body':'a'};auth=r.permit(self.endpoint,body);self.config['issue_number']=124;self.save()
        with self.assertRaises(r.Denied):r.api(self.endpoint,'POST',body,auth)
        self.connection.assert_not_called()
    def test_disabled_missing_and_invalid_policy(self):
        for value in [False,None,'true']:
            self.config['enabled']=value;self.save()
            with self.assertRaises(r.Denied):r.api(r.PREFIX+'issues/123')
        self.p.unlink()
        with self.assertRaises(FileNotFoundError):r.api(r.PREFIX+'issues/123')
        self.connection.assert_not_called()
    def test_boolean_issue_denied(self):
        self.config['issue_number']=True;self.save()
        with self.assertRaises(r.Denied):r.policy()
    def test_context_and_fanout_denied(self):
        for key,value in [('GH_REPO','other/repo'),('GITHUB_REPOSITORY','other/repo'),('GITHUB_REF','refs/heads/topic'),('GITHUB_EVENT_NAME','pull_request'),('GH_HOST','other.invalid'),('SLACK_CHANNEL','C123'),('WEBHOOK_URL','https://other.invalid'),('INCIDENT_ASSIGNEE','someone')]:
            with self.subTest(key=key),patch.dict(os.environ,{key:value}),self.assertRaises(r.Denied):r.api(r.PREFIX+'issues/123')
        self.connection.assert_not_called()
    def test_external_all_denied(self):
        for url in ['http://example.invalid','https://example.invalid','https://127.0.0.1','https://user:pass@example.invalid','https://slack.com/api/chat.postMessage']:
            with self.subTest(url=url),self.assertRaises(r.Denied):r.external(url,b'{}')
        self.connection.assert_not_called()
    def test_redirect_not_followed(self):
        self.response.status=302
        with self.assertRaises(RuntimeError):r.api(r.PREFIX+'issues/123')
        self.assertEqual(self.connection.return_value.request.call_count,1)
    def test_post_timeout_is_unknown_not_retried(self):
        body={'body':'a'}
        self.response.read.return_value=json.dumps({'id':321,'owner':{'id':654},'full_name':r.REPO}).encode()
        self.connection.return_value.request.side_effect=[None,TimeoutError]
        with self.assertRaises(r.Unknown):r.api(self.endpoint,'POST',body,r.permit(self.endpoint,body))
        self.assertEqual(self.connection.return_value.request.call_count,2)
    def test_repository_identity_mismatch_blocks_post(self):
        body={'body':'a'}
        self.response.read.return_value=json.dumps({'id':999,'owner':{'id':654},'full_name':r.REPO}).encode()
        with self.assertRaises(r.Denied):r.api(self.endpoint,'POST',body,r.permit(self.endpoint,body))
        self.assertEqual(self.connection.return_value.request.call_args.args[0],'GET')
        self.assertEqual(self.connection.return_value.request.call_count,1)
    def test_evidence_path_and_symlink_guard(self):
        with self.assertRaises(r.Denied):r.evidence('../escape.json',{})
        elsewhere=self.root/'elsewhere';elsewhere.mkdir();(self.root/'response-output').symlink_to(elsewhere,target_is_directory=True)
        with self.assertRaises(OSError):r.evidence('test.json',{})
        self.assertEqual(list(elsewhere.iterdir()),[])
    def test_evidence_receipt(self):
        r.evidence('test.json',{'state':'VERIFIED'})
        self.assertEqual(json.loads((self.root/'response-output/test.json').read_text())['state'],'VERIFIED')
    def test_policy_symlink_guard(self):
        other=self.root/'other.json';self.p.rename(other);self.p.symlink_to(other)
        with self.assertRaises(r.Denied):r.policy()
    def test_receipt_wrong_destination_denied(self):
        c={'id':1,'body':'x','issue_url':'https://api.github.com/repos/other/repo/issues/123','user':{'login':r.BOT}}
        with self.assertRaises(r.Unknown):r.verify_comment(c,'x',123)

class ProcessTests(Fixture,unittest.TestCase):
    def setup_provider(self):
        self.run={'id':1,'run_attempt':1,'head_sha':'c'*40,'conclusion':'failure','path':'.github/workflows/ci-response-check.yml','head_branch':'main','event':'push','status':'completed','head_repository':{'full_name':r.REPO}}
        self.comments=[];self.posts=[];self.fail_result=False;self.lose_result_receipt=False;self.wrong_receipt=False
        def provider(path,method='GET',body=None,authorization=None):
            p=r.policy();r.route(path,method,p)
            if method=='POST':
                self.assertEqual(authorization,r.permit(path,body));self.posts.append(body['body'])
                is_result='vacua-result:' in body['body']
                if is_result and self.fail_result:raise r.Unknown('synthetic timeout')
                c={'id':len(self.comments)+1,'body':body['body'],'issue_url':f'https://api.github.com/{r.PREFIX}issues/123','user':{'login':r.BOT}}
                self.comments.append(copy.deepcopy(c))
                if is_result and self.lose_result_receipt:raise r.Unknown('synthetic lost response')
                if self.wrong_receipt:c['issue_url']='https://api.github.com/repos/other/repo/issues/123'
                return c
            if path==r.PREFIX[:-1]:return {'id':321,'owner':{'id':654},'full_name':r.REPO}
            if '/actions/runs/' in path:return copy.deepcopy(self.run)
            if '/issues/comments/' in path:return copy.deepcopy(next(c for c in self.comments if c['id']==int(path.rsplit('/',1)[-1])))
            if '/comments?' in path:return copy.deepcopy(self.comments)
            return {'number':123,'state':'open','url':f'https://api.github.com/{r.PREFIX}issues/123'}
        p=patch.object(r,'api',side_effect=provider);self.provider=p.start();self.addCleanup(p.stop)
    def test_verified_then_reconcile_without_repost(self):
        self.setup_provider();self.assertEqual(r.process(self.run),'VERIFIED');self.assertEqual(len(self.posts),2)
        self.assertEqual(r.process(self.run),'VERIFIED');self.assertEqual(len(self.posts),2)
    def test_ambiguous_intent_holds_next_attempt(self):
        self.setup_provider();self.fail_result=True
        with self.assertRaises(r.Unknown):r.process(self.run)
        count=len(self.posts);self.fail_result=False
        with self.assertRaises(r.Unknown):r.process(self.run)
        self.assertEqual(len(self.posts),count)
    def test_lost_result_receipt_reconciles_without_resend(self):
        self.setup_provider();self.lose_result_receipt=True
        with self.assertRaises(r.Unknown):r.process(self.run)
        count=len(self.posts);self.lose_result_receipt=False
        self.assertEqual(r.process(self.run),'VERIFIED');self.assertEqual(len(self.posts),count)
    def test_receipt_mismatch_stops_before_business_result(self):
        self.setup_provider();self.wrong_receipt=True
        with self.assertRaises(r.Unknown):r.process(self.run)
        self.assertEqual(len(self.posts),1)
    def test_changed_source_rejected_before_posts(self):
        self.setup_provider();bad=copy.deepcopy(self.run);bad['head_sha']='d'*40
        with self.assertRaises(r.Denied):r.process(bad)
        self.assertEqual(self.posts,[])

class NetworkTests(unittest.TestCase):
    def test_private_or_mixed_dns_rejected_before_connect(self):
        for addresses in [['127.0.0.1'],['10.0.0.1'],['::1'],['8.8.8.8','127.0.0.1']]:
            resolved=[(socket.AF_INET,socket.SOCK_STREAM,6,'',(a,443)) for a in addresses]
            with self.subTest(addresses=addresses),patch.object(r.socket,'getaddrinfo',return_value=resolved),patch.object(r.socket,'create_connection') as connect:
                with self.assertRaises(r.Denied):r.Connection(r.HOST,timeout=20).connect()
                connect.assert_not_called()
    def test_public_ip_pinned_and_tls_hostname_verified(self):
        with patch.object(r.socket,'getaddrinfo',return_value=[(2,1,6,'',('8.8.8.8',443))]),patch.object(r.socket,'create_connection') as connect,patch.object(r.ssl,'create_default_context') as context:
            conn=r.Connection(r.HOST,timeout=20);conn.connect()
            connect.assert_called_once_with(('8.8.8.8',443),timeout=20)
            context.return_value.wrap_socket.assert_called_once_with(connect.return_value,server_hostname='api.github.com')

if __name__=='__main__':unittest.main()
