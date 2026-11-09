"""Real PostgreSQL registration tests; reuse only the isolated foundation fixture."""
import unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from postgres_journal import JournalError
from postgres_sessions import PostgresSessions
from test_postgres_journal import PostgresJournalTests,batch

class PostgresSessionTests(unittest.TestCase):
    def setUp(self):
        PostgresJournalTests.setUp(self)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute(Path(__file__).with_name('002_sessions.sql').read_text())
        self.sessions=PostgresSessions(self.app)
    def cleanup_database(self):PostgresJournalTests.cleanup_database(self)
    def reject(self,reason,call):
        with self.assertRaises(JournalError) as cm:call()
        self.assertEqual(str(cm.exception),reason)
    def test_retry_after_reconnect(self):
        first=self.sessions.register('alice','conversation-a')
        self.assertEqual(PostgresSessions(self.app).register('alice','conversation-a'),first)
        self.assertEqual(self.sessions.session_status('alice',first['session_id'])['cursor'],0)
    def test_concurrent_same_registration(self):
        with ThreadPoolExecutor(max_workers=8) as p:receipts=list(p.map(lambda _:self.sessions.register('alice','same'),range(24)))
        self.assertTrue(all(r==receipts[0] for r in receipts))
        with psycopg.connect(self.admin) as c:self.assertEqual(c.execute('SELECT count(*) FROM bv_transport.sessions').fetchone()[0],1)
    def test_distinct_conversations(self):
        a=self.sessions.register('alice','a');b=self.sessions.register('alice','b');self.assertNotEqual(a['session_id'],b['session_id']);self.assertEqual(a['registry_id'],b['registry_id'])
    def test_same_registration_different_principals(self):
        a=self.sessions.register('alice','same');b=self.sessions.register('bob','same');self.assertNotEqual(a['session_id'],b['session_id'])
    def test_owner_checked_status(self):
        a=self.sessions.register('alice','a');self.reject('SESSION_DENIED',lambda:self.sessions.session_status('bob',a['session_id']))
    def test_unknown_session_same_denial(self):self.reject('SESSION_DENIED',lambda:self.sessions.session_status('alice',str(uuid.uuid4())))
    def test_no_direct_session_access(self):
        self.sessions.register('alice','a')
        for q in ['SELECT * FROM bv_transport.sessions',"INSERT INTO bv_transport.session_registry VALUES(false,gen_random_uuid())",'UPDATE bv_transport.sessions SET cursor=9','DELETE FROM bv_transport.sessions','TRUNCATE bv_transport.sessions','UPDATE bv_transport.session_registry SET registry_id=gen_random_uuid()']:
            with self.subTest(query=q),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.app) as c:c.execute(q)
    def test_invalid_identifiers_and_uuid(self):
        for principal,registration in [('','a'),('alice',''),('alice','../other'),(True,'a')]:self.reject('INVALID_ID',lambda:self.sessions.register(principal,registration))
        self.reject('INVALID_SESSION_ID',lambda:self.sessions.session_status('alice','not-a-uuid'))
    def test_metadata_and_owner_immutable(self):
        a=self.sessions.register('alice','a')
        for q in ["UPDATE bv_transport.sessions SET principal='bob'","UPDATE bv_transport.sessions SET registration_id='other'","UPDATE bv_transport.sessions SET receipt='{}'::jsonb",'DELETE FROM bv_transport.sessions','DELETE FROM bv_transport.session_registry']:
            with self.subTest(query=q),self.assertRaises(psycopg.errors.RaiseException):
                with psycopg.connect(self.admin) as c:c.execute(q)
        self.assertEqual(self.sessions.register('alice','a'),a)
    def test_quota_preserves_existing_retry(self):
        first=self.sessions.register('alice','seed')
        # Privileged, disposable fixture rows fill quota without 999 network calls.
        with psycopg.connect(self.admin) as c:c.execute("INSERT INTO bv_transport.sessions SELECT gen_random_uuid(),'alice','fixture-'||n,clock_timestamp(),0,'{}'::jsonb FROM generate_series(1,999) AS g(n)")
        self.assertEqual(self.sessions.register('alice','seed'),first)
        self.reject('SESSION_QUOTA',lambda:self.sessions.register('alice','over-quota'))
        self.assertEqual(self.sessions.register('bob','allowed')['principal'],'bob')
    def test_retry_does_not_reset_cursor(self):
        first=self.sessions.register('alice','a');self.j.append('alice',batch('progress',5))
        # Simulates a future ack's stored cursor, not an implementation of ack.
        with psycopg.connect(self.admin) as c:c.execute('UPDATE bv_transport.sessions SET cursor=5 WHERE session_id=%s',(uuid.UUID(first['session_id']),))
        self.assertEqual(self.sessions.register('alice','a'),first)
        self.assertEqual(self.sessions.session_status('alice',first['session_id'])['cursor'],5)
        with self.assertRaises(psycopg.errors.RaiseException):
            with psycopg.connect(self.admin) as c:c.execute('UPDATE bv_transport.sessions SET cursor=0')
    def test_registration_does_not_append_story_events(self):
        receipt=self.sessions.register('alice','a')
        self.assertEqual(receipt['project_id'],'BOOK-VACUA');self.assertEqual(receipt['authority'],'DELIVERY_ONLY');self.assertEqual(self.j.read()['high_watermark'],0)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PostgresSessionTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and not result.skipped and result.testsRun==12 else 1)
