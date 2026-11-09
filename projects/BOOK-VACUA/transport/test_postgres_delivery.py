"""Real PostgreSQL stable-page checks; disposable fixture only, never silently skip."""
import hashlib,json,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from postgres_journal import JournalError
from postgres_delivery import PostgresDelivery
from test_postgres_sessions import PostgresSessionTests
from test_postgres_journal import batch

class PostgresDeliveryTests(unittest.TestCase):
    def setUp(self):
        PostgresSessionTests.setUp(self)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute(Path(__file__).with_name('003_delivery_pages.sql').read_text())
        self.delivery=PostgresDelivery(self.app)
        self.sid=self.sessions.register('alice','delivery-a')['session_id']
    def cleanup_database(self):PostgresSessionTests.cleanup_database(self)
    def reject(self,reason,call):PostgresSessionTests.reject(self,reason,call)
    def pull(self,limit=25):return self.delivery.pull('alice',self.sid,limit)
    def pending_count(self):
        with psycopg.connect(self.admin) as c:return c.execute('SELECT count(*) FROM bv_transport.pending_pages').fetchone()[0]
    def test_same_page_despite_appends_and_new_limit(self):
        self.j.append('alice',batch(1,3));page=self.pull(2);self.j.append('bob',batch(2))
        self.assertEqual(page,self.pull(100));self.assertEqual(page['high_watermark'],3);self.assertEqual(self.pending_count(),1)
    def test_concurrent_pull_one_page(self):
        self.j.append('alice',batch(1,3))
        with ThreadPoolExecutor(max_workers=8) as p:pages=list(p.map(lambda _:self.pull(),range(24)))
        self.assertTrue(all(page==pages[0] for page in pages));self.assertEqual(self.pending_count(),1)
    def test_reconnect_replays_committed_page(self):
        self.j.append('alice',batch(1));page=self.pull()
        self.assertEqual(PostgresDelivery(self.app).pull('alice',self.sid),page)
    def test_wrong_principal_denied(self):
        self.j.append('alice',batch(1));self.pull()
        self.reject('SESSION_DENIED',lambda:self.delivery.pull('bob',self.sid))
    def test_empty_poll_not_persisted(self):
        page=self.pull();self.assertEqual(page['events'],[]);self.assertIsNone(page['batch_id']);self.assertEqual(self.pending_count(),0)
        self.j.append('alice',batch(1));self.assertEqual(len(self.pull()['events']),1)
    def test_independent_sessions_same_principal(self):
        second=self.sessions.register('alice','delivery-b')['session_id'];self.j.append('alice',batch(1))
        a=self.pull();b=self.delivery.pull('alice',second)
        self.assertNotEqual(a['batch_id'],b['batch_id']);self.assertEqual(a['events'],b['events']);self.assertEqual(self.pending_count(),2)
    def test_count_watermark_and_cursor_unchanged(self):
        self.j.append('alice',batch(1,8));page=self.pull(3)
        self.assertEqual([e['seq'] for e in page['events']],[1,2,3]);self.assertEqual(page['end_sequence'],3)
        self.assertEqual(page['high_watermark'],8);self.assertTrue(page['has_more']);self.assertFalse(page['acknowledged'])
        self.assertEqual(self.sessions.session_status('alice',self.sid)['cursor'],0)
    def test_payload_budget_with_escaping_and_unicode(self):
        for i in range(8):
            b=batch(i);b['records'][0]['content']=('"' if i%2==0 else chr(0x1f30c))*16000;self.j.append('alice',b)
        page=self.pull(100);self.assertTrue(page['events']);self.assertLess(len(page['events']),8);self.assertTrue(page['has_more'])
        with psycopg.connect(self.admin) as c:size=c.execute('SELECT octet_length(payload::text) FROM bv_transport.pending_pages').fetchone()[0]
        self.assertLessEqual(size,524288)
    def test_page_and_event_preimages_verifiable(self):
        self.j.append('alice',batch(1,3));page=self.pull()
        unsigned={k:v for k,v in page.items() if k not in {'digest','digest_input'}}
        self.assertEqual(json.loads(page['digest_input']),unsigned)
        self.assertEqual(hashlib.sha256(page['digest_input'].encode()).hexdigest(),page['digest'])
        for event in page['events']:
            self.assertEqual(hashlib.sha256(event['hash_input'].encode()).hexdigest(),event['event_hash'])
            self.assertEqual(json.loads(event['hash_input']),{k:v for k,v in event.items() if k not in {'event_hash','hash_input'}})
    def test_pending_page_access_and_updates_denied(self):
        self.j.append('alice',batch(1));self.pull()
        for q in ['SELECT * FROM bv_transport.pending_pages',"UPDATE bv_transport.pending_pages SET payload='{}'::jsonb",'DELETE FROM bv_transport.pending_pages','TRUNCATE bv_transport.pending_pages']:
            with self.subTest(query=q),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.app) as c:c.execute(q)
        with self.assertRaises(psycopg.errors.RaiseException):
            with psycopg.connect(self.admin) as c:c.execute("UPDATE bv_transport.pending_pages SET digest=repeat('f',64)")
    def test_invalid_limits_and_missing_session(self):
        for limit in [True,0,101,-1]:self.reject('INVALID_PAGE_LIMIT',lambda:self.pull(limit))
        self.reject('SESSION_DENIED',lambda:self.delivery.pull('alice',str(uuid.uuid4())))
    def test_transaction_rollback_leaves_no_pending_page(self):
        self.j.append('alice',batch(1))
        with self.delivery._connect() as c:
            c.execute('SELECT bv_transport.pull_page(%s,%s,%s)',('alice',uuid.UUID(self.sid),25)).fetchone();c.rollback()
        self.assertEqual(self.pending_count(),0);self.pull();self.assertEqual(self.pending_count(),1)
    def test_ahead_cursor_and_history_gap_stop_delivery(self):
        self.j.append('alice',batch(1))
        with psycopg.connect(self.admin) as c:c.execute('UPDATE bv_transport.sessions SET cursor=2 WHERE session_id=%s',(uuid.UUID(self.sid),))
        self.reject('SESSION_AHEAD',self.pull)
        other=self.sessions.register('alice','gap')['session_id']
        with psycopg.connect(self.admin) as c:
            c.execute('UPDATE bv_transport.head SET seq=3')
            c.execute('UPDATE bv_transport.sessions SET cursor=1 WHERE session_id=%s',(uuid.UUID(other),))
        self.reject('DELIVERY_HISTORY_GAP',lambda:self.delivery.pull('alice',other))
    def test_corrupted_event_refused_before_page_commit(self):
        self.j.append('alice',batch(1))
        # Deliberate corruption by privileged operator in disposable test DB only.
        with psycopg.connect(self.admin) as c:
            c.execute('ALTER TABLE bv_transport.events DISABLE TRIGGER immutable_events')
            c.execute("UPDATE bv_transport.events SET event_hash=repeat('f',64)")
        self.reject('DELIVERY_INTEGRITY',self.pull);self.assertEqual(self.pending_count(),0)
    def test_pending_watermark_detects_truncated_head(self):
        self.j.append('alice',batch(1,2));self.pull(1)
        with psycopg.connect(self.admin) as c:c.execute('UPDATE bv_transport.head SET seq=1')
        self.reject('DELIVERY_CURSOR_MISMATCH',self.pull)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PostgresDeliveryTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and not result.skipped and result.testsRun==15 else 1)
