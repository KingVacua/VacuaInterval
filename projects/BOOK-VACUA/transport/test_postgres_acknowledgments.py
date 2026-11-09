"""Real PostgreSQL acknowledgment transactions on guarded disposable databases."""
import unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from postgres_acknowledgments import PostgresAcknowledgments
from test_postgres_delivery import PostgresDeliveryTests
from test_postgres_journal import batch

class PostgresAcknowledgmentTests(unittest.TestCase):
    def setUp(self):
        PostgresDeliveryTests.setUp(self)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute(Path(__file__).with_name('004_acknowledgments.sql').read_text())
        self.acks=PostgresAcknowledgments(self.app)
    def cleanup_database(self):PostgresDeliveryTests.cleanup_database(self)
    def reject(self,reason,call):PostgresDeliveryTests.reject(self,reason,call)
    def page(self,count=3):self.j.append('alice',batch(1,count));return self.delivery.pull('alice',self.sid)
    def ack(self,page):return self.acks.acknowledge('alice',self.sid,page['batch_id'],page['digest'])
    def snapshot(self):
        with psycopg.connect(self.admin) as c:
            return {'cursor':c.execute('SELECT cursor FROM bv_transport.sessions WHERE session_id=%s',(uuid.UUID(self.sid),)).fetchone()[0],
                    'pending':c.execute('SELECT payload FROM bv_transport.pending_pages WHERE session_id=%s',(uuid.UUID(self.sid),)).fetchall(),
                    'receipts':c.execute('SELECT receipt FROM bv_transport.acknowledgments WHERE session_id=%s ORDER BY end_seq',(uuid.UUID(self.sid),)).fetchall(),
                    'events':c.execute('SELECT seq,event_hash FROM bv_transport.events ORDER BY seq').fetchall(),
                    'outbox':c.execute('SELECT seq,consumer,state FROM bv_transport.outbox ORDER BY seq').fetchall()}
    def test_ack_commits_receipt_cursor_and_page_clear(self):
        page=self.page();before=self.snapshot();receipt=self.ack(page);after=self.snapshot()
        self.assertEqual(after['cursor'],3);self.assertEqual(after['pending'],[]);self.assertEqual(after['receipts'],[(receipt,)])
        self.assertEqual(receipt['page_digest'],page['digest']);self.assertEqual(receipt['end_event_hash'],page['events'][-1]['event_hash'])
        self.assertEqual(receipt['meaning'],'DELIVERY_ONLY_NOT_CANON_APPROVAL');self.assertEqual(after['events'],before['events']);self.assertEqual(after['outbox'],before['outbox'])
    def test_retry_after_reconnect_returns_original(self):
        page=self.page();receipt=self.ack(page)
        self.assertEqual(PostgresAcknowledgments(self.app).acknowledge('alice',self.sid,page['batch_id'],page['digest']),receipt)
        self.assertEqual(len(self.snapshot()['receipts']),1)
    def test_concurrent_ack_exactly_one_receipt(self):
        page=self.page()
        with ThreadPoolExecutor(max_workers=8) as p:receipts=list(p.map(lambda _:self.ack(page),range(24)))
        self.assertTrue(all(r==receipts[0] for r in receipts));self.assertEqual(len(self.snapshot()['receipts']),1);self.assertEqual(self.snapshot()['cursor'],3)
    def test_wrong_digest_no_mutations(self):
        page=self.page();before=self.snapshot();wrong=('0' if page['digest'][0]!='0' else '1')+page['digest'][1:]
        self.reject('ACK_CONFLICT',lambda:self.acks.acknowledge('alice',self.sid,page['batch_id'],wrong));self.assertEqual(self.snapshot(),before)
    def test_wrong_batch_no_mutations(self):
        page=self.page();before=self.snapshot()
        self.reject('ACK_CONFLICT',lambda:self.acks.acknowledge('alice',self.sid,str(uuid.uuid4()),page['digest']));self.assertEqual(self.snapshot(),before)
    def test_cross_principal_denied(self):
        page=self.page();before=self.snapshot()
        self.reject('SESSION_DENIED',lambda:self.acks.acknowledge('bob',self.sid,page['batch_id'],page['digest']));self.assertEqual(self.snapshot(),before)
    def test_ack_does_not_create_pending_page(self):
        before=self.snapshot()
        self.reject('ACK_NOT_PENDING',lambda:self.acks.acknowledge('alice',self.sid,str(uuid.uuid4()),'a'*64));self.assertEqual(self.snapshot(),before)
    def test_invalid_ids_and_digest(self):
        page=self.page()
        self.reject('INVALID_ACK_ID',lambda:self.acks.acknowledge('alice',self.sid,None,page['digest']))
        for digest in [None,True,'wrong','A'*64]:self.reject('INVALID_DELIVERY_DIGEST',lambda:self.acks.acknowledge('alice',self.sid,page['batch_id'],digest))
    def test_old_ack_cannot_rewind_or_clear_new_page(self):
        self.j.append('alice',batch(1,4));first=self.delivery.pull('alice',self.sid,2);receipt=self.ack(first)
        second=self.delivery.pull('alice',self.sid,1);self.ack(second);third=self.delivery.pull('alice',self.sid,1)
        self.assertEqual(self.ack(first),receipt);self.assertEqual(self.snapshot()['cursor'],3);self.assertEqual(self.delivery.pull('alice',self.sid),third)
    def test_failure_on_cursor_update_rolls_back_all_changes(self):
        page=self.page();before=self.snapshot()
        with psycopg.connect(self.admin) as c:c.execute("CREATE FUNCTION bv_transport.test_fail_update() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'SYNTHETIC_FAILURE'; END $$; CREATE TRIGGER test_fail_update BEFORE UPDATE ON bv_transport.sessions FOR EACH ROW EXECUTE FUNCTION bv_transport.test_fail_update();")
        self.reject('STORAGE_REJECTED',lambda:self.ack(page));self.assertEqual(self.snapshot(),before)
        with psycopg.connect(self.admin) as c:c.execute('DROP TRIGGER test_fail_update ON bv_transport.sessions')
        self.ack(page);self.assertEqual(self.snapshot()['cursor'],3)
    def test_suppressed_page_delete_rolls_back_receipt_and_cursor(self):
        page=self.page();before=self.snapshot()
        with psycopg.connect(self.admin) as c:c.execute("CREATE FUNCTION bv_transport.test_skip_delete() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END $$; CREATE TRIGGER test_skip_delete BEFORE DELETE ON bv_transport.pending_pages FOR EACH ROW EXECUTE FUNCTION bv_transport.test_skip_delete();")
        self.reject('ACK_STATE_MISMATCH',lambda:self.ack(page));self.assertEqual(self.snapshot(),before)
    def test_explicit_transaction_rollback(self):
        page=self.page();before=self.snapshot()
        with self.acks._connect() as c:
            c.execute('SELECT bv_transport.acknowledge_page(%s,%s,%s,%s)',('alice',uuid.UUID(self.sid),uuid.UUID(page['batch_id']),page['digest'])).fetchone();c.rollback()
        self.assertEqual(self.snapshot(),before);self.ack(page);self.assertEqual(self.snapshot()['cursor'],3)
    def test_committed_but_response_lost_retry_reconciles(self):
        page=self.page()
        with self.acks._connect() as c:first=c.execute('SELECT bv_transport.acknowledge_page(%s,%s,%s,%s)',('alice',uuid.UUID(self.sid),uuid.UUID(page['batch_id']),page['digest'])).fetchone()[0]
        # Client did not receive the first response; a new connection retries exact identity.
        self.assertEqual(PostgresAcknowledgments(self.app).acknowledge('alice',self.sid,page['batch_id'],page['digest']),first)
        self.assertEqual(len(self.snapshot()['receipts']),1);self.assertEqual(self.snapshot()['cursor'],3)
    def test_acknowledgment_table_is_private_and_immutable(self):
        page=self.page();self.ack(page)
        for q in ['SELECT * FROM bv_transport.acknowledgments','DELETE FROM bv_transport.acknowledgments',"UPDATE bv_transport.acknowledgments SET page_digest=repeat('f',64)",'TRUNCATE bv_transport.acknowledgments']:
            with self.subTest(query=q),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.app) as c:c.execute(q)
        for q in ['DELETE FROM bv_transport.acknowledgments',"UPDATE bv_transport.acknowledgments SET receipt='{}'::jsonb"]:
            with self.subTest(query=q),self.assertRaises(psycopg.errors.RaiseException):
                with psycopg.connect(self.admin) as c:c.execute(q)
    def test_independent_sessions_converge_without_global_outbox_ack(self):
        other=self.sessions.register('bob','delivery-b')['session_id'];self.j.append('alice',batch(1,12));histories=[]
        for owner,sid in [('alice',self.sid),('bob',other)]:
            seen=[]
            for _ in range(10):
                page=self.acks.pull(owner,sid,3)
                if not page['events']:break
                seen.extend(e['seq'] for e in page['events']);self.acks.acknowledge(owner,sid,page['batch_id'],page['digest'])
            else:self.fail('bounded replay did not finish')
            histories.append(seen);self.assertEqual(self.sessions.session_status(owner,sid)['cursor'],12)
        self.assertEqual(histories,[list(range(1,13)),list(range(1,13))])
        self.assertTrue(all(row[2]=='PENDING' for row in self.snapshot()['outbox']))
    def test_pending_digest_tampering_refused(self):
        page=self.page()
        # Privileged corruption simulation only inside the isolated test database.
        with psycopg.connect(self.admin) as c:
            c.execute('ALTER TABLE bv_transport.pending_pages DISABLE TRIGGER immutable_pending_page')
            c.execute("UPDATE bv_transport.pending_pages SET payload=jsonb_set(payload,'{event_count}','99'::jsonb)")
        before=self.snapshot();self.reject('DELIVERY_INTEGRITY',lambda:self.ack(page));self.assertEqual(self.snapshot(),before)
    def test_head_truncation_blocks_ack(self):
        self.j.append('alice',batch(1,2));page=self.delivery.pull('alice',self.sid,1)
        with psycopg.connect(self.admin) as c:c.execute('UPDATE bv_transport.head SET seq=1')
        before=self.snapshot();self.reject('DELIVERY_CURSOR_MISMATCH',lambda:self.ack(page));self.assertEqual(self.snapshot(),before)
    def test_pull_and_ack_race_is_serialized(self):
        self.j.append('alice',batch(1,4));old=self.delivery.pull('alice',self.sid,2)
        def operation(i):return ('ack',self.ack(old)) if i%2 else ('pull',self.delivery.pull('alice',self.sid,2))
        with ThreadPoolExecutor(max_workers=8) as p:results=list(p.map(operation,range(16)))
        self.assertEqual(self.snapshot()['cursor'],2);self.assertEqual(len(self.snapshot()['receipts']),1)
        for kind,result in results:
            if kind=='pull':self.assertIn([e['seq'] for e in result['events']],[[1,2],[3,4]])
        self.assertEqual([e['seq'] for e in self.delivery.pull('alice',self.sid)['events']],[3,4])

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PostgresAcknowledgmentTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and not result.skipped and result.testsRun==18 else 1)
