"""Real PostgreSQL tests: refuse missing/disallowed fixture; never silently skip."""
import os,sys,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict,make_conninfo
from postgres_journal import PostgresJournal,JournalError

ADMIN=os.environ.get('TRANSPORT_TEST_ADMIN_DSN','')
APP=os.environ.get('TRANSPORT_TEST_APP_DSN','')
if os.environ.get('TRANSPORT_TEST_DISPOSABLE')!='1':raise RuntimeError('Disposable database acceptance flag required')
for value in (ADMIN,APP):
    parsed=conninfo_to_dict(value)
    if parsed.get('host')!='127.0.0.1' or parsed.get('dbname')!='transport_ci':raise RuntimeError('Only isolated loopback CI cluster allowed')

def batch(tag,count=1):return {'project_id':'BOOK-VACUA','batch_id':'batch-'+str(tag),'records':[{'event_id':'event-'+str(tag)+'-'+str(i),'kind':'STORY_SEED','source_ref':'synthetic:ci','content':'synthetic probe'} for i in range(count)]}
class PostgresJournalTests(unittest.TestCase):
    def setUp(self):
        self.database='tj_test_'+uuid.uuid4().hex
        with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(self.database)))
        self.addCleanup(self.cleanup_database)
        self.admin=make_conninfo(ADMIN,dbname=self.database);self.app=make_conninfo(APP,dbname=self.database)
        with psycopg.connect(self.admin,autocommit=True) as c:c.execute(Path(__file__).with_name('001_journal.sql').read_text())
        self.j=PostgresJournal(self.app)
    def cleanup_database(self):
        # Deletes only the unique test database created by this exact fixture.
        with psycopg.connect(ADMIN,autocommit=True) as c:c.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(self.database)))
    def test_capture_retry(self):
        a=self.j.append('alice',batch(1),0);self.assertEqual(a,self.j.append('alice',batch(1),0));self.assertEqual(len(self.j.read()['events']),1)
    def test_concurrent_global_sequence(self):
        with ThreadPoolExecutor(max_workers=6) as p:r=list(p.map(lambda i:self.j.append('alice' if i%2 else 'bob',batch(i)),range(24)))
        self.assertEqual({x['last_sequence'] for x in r},set(range(1,25)))
    def test_atomic_collision_rollback(self):
        self.j.append('alice',batch(1));b=batch(2);b['records']+=batch(1)['records']
        with self.assertRaises(JournalError):self.j.append('bob',b)
        self.assertEqual(self.j.read()['high_watermark'],1);self.assertEqual(self.j.append('bob',batch(3))['first_sequence'],2)
    def test_expected_head_conflict_and_rebase(self):
        self.j.append('alice',batch(1),0)
        with self.assertRaises(JournalError):self.j.append('bob',batch(2),0)
        self.assertEqual(self.j.append('bob',batch(2),1)['last_sequence'],2)
    def test_changed_retry_conflicts(self):
        self.j.append('alice',batch(1));b=batch(1);b['records'][0]['content']='changed'
        with self.assertRaises(JournalError):self.j.append('alice',b)
    def test_app_has_no_direct_mutation_authority(self):
        self.j.append('alice',batch(1))
        for statement in ["DELETE FROM bv_transport.events","UPDATE bv_transport.events SET event_hash='x'","INSERT INTO bv_transport.head VALUES(false,9,'x')","UPDATE bv_transport.head SET seq=9","TRUNCATE bv_transport.events"]:
            with self.subTest(statement=statement),self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with psycopg.connect(self.app) as c:c.execute(statement)
    def test_event_outbox_commit_together(self):
        self.j.append('alice',batch(1,3))
        with psycopg.connect(self.app) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM bv_transport.outbox').fetchone()[0],3)
            self.assertEqual(c.execute('SELECT count(*) FROM bv_transport.events').fetchone()[0],3)
    def test_hash_chain_and_stored_envelope(self):
        self.j.append('alice',batch(1,3))
        with psycopg.connect(self.app) as c:
            rows=c.execute("SELECT seq,previous_hash,event_hash,event_hash=encode(sha256(convert_to(envelope::text,'UTF8')),'hex') FROM bv_transport.events ORDER BY seq").fetchall()
        previous='0'*64
        for sequence,row in enumerate(rows,1):self.assertEqual(row[0],sequence);self.assertEqual(row[1],previous);self.assertTrue(row[3]);previous=row[2]
    def test_invalid_scope_and_client_sequence(self):
        b=batch(1);b['project_id']='OTHER'
        with self.assertRaises(JournalError):self.j.append('alice',b)
        b=batch(2);b['records'][0]['seq']=999
        with self.assertRaises(JournalError):self.j.append('alice',b)
    def test_retry_after_connection_reopen(self):
        first=self.j.append('alice',batch(1));self.assertEqual(PostgresJournal(self.app).append('alice',batch(1)),first)
if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PostgresJournalTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and not result.skipped and result.testsRun==10 else 1)
