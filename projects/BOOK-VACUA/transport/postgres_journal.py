"""PostgreSQL capture boundary. Caller must supply a server-authenticated principal."""
import json,re
class JournalError(ValueError):pass
class PostgresJournal:
    def __init__(self,dsn):self.dsn=dsn
    def _connect(self):
        import psycopg
        return psycopg.connect(self.dsn,connect_timeout=5,options='-c statement_timeout=5000 -c lock_timeout=3000 -c timezone=UTC')
    def append(self,principal,batch,expected_head=None):
        if type(principal) is not str or not re.fullmatch('[A-Za-z0-9_-]{1,128}',principal):raise JournalError('INVALID_ID')
        if type(batch) is not dict or set(batch)!={'project_id','batch_id','records'} or batch['project_id']!='BOOK-VACUA':raise JournalError('INVALID_BATCH_SCOPE')
        if type(batch['batch_id']) is not str or type(batch['records']) is not list:raise JournalError('INVALID_BATCH')
        if expected_head is not None and (type(expected_head) is not int or not 0<=expected_head<=9223372036854775807):raise JournalError('INVALID_EXPECTED_HEAD')
        from psycopg.types.json import Jsonb
        from psycopg.errors import RaiseException
        try:
            with self._connect() as c:
                row=c.execute('SELECT bv_transport.capture(%s,%s,%s,%s)',(principal,batch['batch_id'],Jsonb(batch['records']),expected_head)).fetchone()
                result=row[0]
            # Connection context commits before the receipt is returned.
            return result
        except RaiseException as exc:
            allowed={'INVALID_ID','INVALID_RECORDS','INVALID_RECORD','BATCH_CONFLICT','HEAD_CONFLICT','EVENT_CONFLICT'}
            message=exc.diag.message_primary
            raise JournalError(message if message in allowed else 'STORAGE_REJECTED') from None
    def read(self,after=0,limit=50):
        if type(after) is not int or not 0<=after<=9223372036854775807 or type(limit) is not int or not 1<=limit<=100:raise JournalError('INVALID_CURSOR')
        from psycopg import IsolationLevel
        with self._connect() as c:
            c.isolation_level=IsolationLevel.REPEATABLE_READ
            c.read_only=True
            with c.cursor() as cursor:
                high=c.execute('SELECT seq FROM bv_transport.head WHERE singleton').fetchone()[0]
                if after>high:raise JournalError('CURSOR_AHEAD')
                rows=c.execute('SELECT seq,event_id,record,previous_hash,event_hash FROM bv_transport.events WHERE seq>%s AND seq<=%s ORDER BY seq LIMIT %s',(after,high,limit)).fetchall()
        return {'project_id':'BOOK-VACUA','high_watermark':high,'events':[{'seq':r[0],'event_id':r[1],'record':r[2],'previous_hash':r[3],'event_hash':r[4]} for r in rows]}
