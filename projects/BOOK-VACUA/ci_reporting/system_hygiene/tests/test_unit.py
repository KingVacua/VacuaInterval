from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
from db_hygiene.core import Config, HygieneError, Busy, fingerprint, schema_name, main, write_report

class PolicyTests(unittest.TestCase):
    def test_good_schema(self):
        self.assertEqual(schema_name('ingress_test_'+'a'*32),'ingress_test_'+'a'*32)
    def test_bad_schema(self):
        for value in ('public','hygiene_control','ingress_test_a','ingress_test_'+'A'*32,None):
            with self.subTest(value=value),self.assertRaises(HygieneError): schema_name(value)
    def test_no_mutation_default(self):
        with self.assertRaises(HygieneError): Config('secret','test').require_writes()
    def test_mutation_explicit(self):
        Config('secret','test',True).require_writes()
    def test_no_dsn_in_repr(self):
        self.assertNotIn('TOPSECRET',repr(Config('TOPSECRET','test')))
    def test_missing_database(self):
        with self.assertRaises(HygieneError): Config('secret','')
    def test_minimum_age(self):
        for value in (0,-1,59,float('nan'),True):
            with self.subTest(value=value),self.assertRaises(HygieneError): Config('secret','test',age_seconds=value)
    def test_batch_bounds(self):
        for value in (0,101,True):
            with self.subTest(value=value),self.assertRaises(HygieneError): Config('secret','test',batch_limit=value)
    def test_fingerprint_order(self):
        self.assertEqual(fingerprint({'a':1,'b':2}),fingerprint({'b':2,'a':1}))
    def test_fingerprint_target(self):
        self.assertNotEqual(fingerprint({'oid':1}),fingerprint({'oid':2}))
    def test_report_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'result.json';write_report(p,{'outcome':'PASS'})
            self.assertEqual(json.loads(p.read_text())['outcome'],'PASS')
            self.assertEqual(len(list(Path(d).iterdir())),1)

class CLITests(unittest.TestCase):
    def invoke(self,args):
        out,err=StringIO(),StringIO()
        with redirect_stdout(out),redirect_stderr(err): code=main(args)
        return code,json.loads(out.getvalue()),err.getvalue()
    def test_missing_environment(self):
        with patch.dict('os.environ',{},clear=True):
            code,r,_=self.invoke(['inventory'])
        self.assertEqual((code,r['outcome']),(1,'FAILED'))
    @patch('db_hygiene.core.Config.environment',return_value=Config('secret','test'))
    @patch('db_hygiene.core.Engine')
    def test_error_redaction(self,engine,config):
        engine.return_value.inventory.side_effect=RuntimeError('TOPSECRET')
        code,r,log=self.invoke(['inventory'])
        self.assertEqual(code,1);self.assertNotIn('TOPSECRET',json.dumps(r)+log)
    @patch('db_hygiene.core.Config.environment',return_value=Config('secret','test'))
    @patch('db_hygiene.core.Engine')
    def test_busy(self,engine,config):
        engine.return_value.inventory.side_effect=Busy('busy')
        code,r,_=self.invoke(['inventory'])
        self.assertEqual((code,r['outcome']),(3,'SKIPPED_BUSY'))
    @patch('db_hygiene.core.Config.environment',return_value=Config('secret','test'))
    @patch('db_hygiene.core.Engine')
    def test_findings_exit(self,engine,config):
        engine.return_value.inventory.return_value={'outcome':'FINDING','findings':[{}]}
        self.assertEqual(self.invoke(['inventory','--fail-on-findings'])[0],2)
    @patch('db_hygiene.core.Config.environment',return_value=Config('secret','test',True))
    @patch('db_hygiene.core.Engine')
    def test_wrong_confirmation(self,engine,config):
        self.assertEqual(self.invoke(['init','--confirm-database','other'])[0],1)
        engine.return_value.init.assert_not_called()
if __name__=='__main__': unittest.main()
