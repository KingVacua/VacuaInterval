"""Live-head check: fail-closed behavior, no token leakage, no write path."""
import json,os,unittest,urllib.error
from unittest import mock
import live_head
SNAP='a'*40
OTHER='b'*40
class Resp:
    def __init__(self,body):self.body=body
    def read(self,n=-1):return self.body
    def __enter__(self):return self
    def __exit__(self,*args):return False
def ok(sha):
    return lambda request,timeout:Resp(json.dumps({'sha':sha}).encode())
def boom(request,timeout):
    raise OSError('network down')
def http_403(request,timeout):
    raise urllib.error.HTTPError(request.full_url,403,'Forbidden',{},None)
class LiveHeadTests(unittest.TestCase):
    def run_check(self,opener,token='ghp_secret_value'):
        env={'GITHUB_READ_TOKEN':token} if token else {}
        with mock.patch.dict(os.environ,env,clear=True):
            return live_head.check(SNAP,'KingVacua/VacuaInterval',opener)
    def test_no_token_is_unverified_and_makes_no_request(self):
        opener=mock.Mock()
        result=self.run_check(opener,token='')
        opener.assert_not_called()
        self.assertEqual((result['status'],result['reason'],result['live_head_verified']),('UNVERIFIED','NO_TOKEN',False))
    def test_matching_head_is_current(self):
        result=self.run_check(ok(SNAP))
        self.assertEqual((result['status'],result['live_head_verified'],result['live_head']),('CURRENT',True,SNAP))
    def test_different_head_is_reported_as_differs(self):
        result=self.run_check(ok(OTHER))
        self.assertEqual((result['status'],result['live_head_verified'],result['live_head']),('DIFFERS',True,OTHER))
    def test_network_failure_fails_closed(self):
        result=self.run_check(boom)
        self.assertEqual((result['status'],result['reason'],result['live_head_verified']),('UNVERIFIED','REQUEST_FAILED',False))
    def test_http_error_reports_only_the_code(self):
        result=self.run_check(http_403)
        self.assertEqual((result['status'],result['reason']),('UNVERIFIED','HTTP_403'))
    def test_malformed_sha_is_rejected(self):
        result=self.run_check(ok('not-a-sha'))
        self.assertEqual((result['status'],result['reason'],result['live_head']),('UNVERIFIED','UNEXPECTED_RESPONSE',None))
    def test_invalid_repository_is_rejected_without_a_request(self):
        opener=mock.Mock()
        with mock.patch.dict(os.environ,{'GITHUB_READ_TOKEN':'x'},clear=True):
            result=live_head.check(SNAP,'bad repo/../x',opener)
        opener.assert_not_called()
        self.assertEqual(result['reason'],'INVALID_REPOSITORY')
    def test_token_never_appears_in_result_and_header_is_not_redirectable(self):
        seen=[]
        def spy(request,timeout):
            seen.append(request)
            return Resp(json.dumps({'sha':SNAP}).encode())
        result=self.run_check(spy)
        self.assertNotIn('ghp_secret_value',json.dumps(result))
        request=seen[0]
        self.assertNotIn('Authorization',request.headers)
        self.assertIn('Authorization',request.unredirected_hdrs)
        self.assertEqual(request.get_method(),'GET')
        self.assertTrue(request.full_url.startswith('https://api.github.com/repos/KingVacua/VacuaInterval/commits/main'))
if __name__=='__main__':
    unittest.main()
