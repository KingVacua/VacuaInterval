"""Durable owner-scoped sessions. Principal must come from authenticated server identity."""
import re,uuid
from postgres_journal import PostgresJournal,JournalError

class PostgresSessions(PostgresJournal):
    @staticmethod
    def _identifier(value):
        if type(value) is not str or not re.fullmatch('[A-Za-z0-9_-]{1,128}',value):raise JournalError('INVALID_ID')
    def _session_call(self,query,args):
        from psycopg.errors import RaiseException
        try:
            with self._connect() as c:result=c.execute(query,args).fetchone()[0]
            return result  # Receipt is returned only after transaction commit.
        except RaiseException as exc:
            allowed={'INVALID_ID','SESSION_DENIED','SESSION_QUOTA','SESSION_AHEAD','SESSION_REGISTRY_UNAVAILABLE'}
            reason=exc.diag.message_primary
            raise JournalError(reason if reason in allowed else 'STORAGE_REJECTED') from None
    def register(self,principal,registration_id):
        self._identifier(principal);self._identifier(registration_id)
        return self._session_call('SELECT bv_transport.register_session(%s,%s)',(principal,registration_id))
    def session_status(self,principal,session_id):
        self._identifier(principal)
        try:
            if type(session_id) is not str:raise ValueError
            value=uuid.UUID(session_id)
            if str(value)!=session_id or value.version!=4:raise ValueError
        except (ValueError,AttributeError):raise JournalError('INVALID_SESSION_ID') from None
        return self._session_call('SELECT bv_transport.session_status(%s,%s)',(principal,value))
