"""Stable pending delivery. A pull is not an acknowledgment or canon approval."""
import uuid
from postgres_journal import JournalError
from postgres_sessions import PostgresSessions

class PostgresDelivery(PostgresSessions):
    def pull(self,principal,session_id,limit=25):
        self._identifier(principal)
        if type(limit) is not int or not 1<=limit<=100:raise JournalError('INVALID_PAGE_LIMIT')
        try:
            if type(session_id) is not str:raise ValueError
            sid=uuid.UUID(session_id)
            if str(sid)!=session_id or sid.version!=4:raise ValueError
        except (ValueError,AttributeError):raise JournalError('INVALID_SESSION_ID') from None
        from psycopg.errors import RaiseException
        try:
            with self._connect() as c:page=c.execute('SELECT bv_transport.pull_page(%s,%s,%s)',(principal,sid,limit)).fetchone()[0]
            return page  # Persist pending page before returning it to caller.
        except RaiseException as exc:
            allowed={'INVALID_ID','INVALID_PAGE_LIMIT','SESSION_DENIED','SESSION_AHEAD','DELIVERY_REGISTRY_MISMATCH','DELIVERY_CURSOR_MISMATCH','DELIVERY_INTEGRITY','DELIVERY_HISTORY_GAP','DELIVERY_EVENT_TOO_LARGE'}
            reason=exc.diag.message_primary
            raise JournalError(reason if reason in allowed else 'STORAGE_REJECTED') from None
