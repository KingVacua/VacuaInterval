"""Atomic delivery acknowledgment, not proof of human reading or canon approval."""
import re,uuid
from postgres_journal import JournalError
from postgres_delivery import PostgresDelivery

class PostgresAcknowledgments(PostgresDelivery):
    def acknowledge(self,principal,session_id,batch_id,delivery_digest):
        self._identifier(principal)
        ids=[]
        for text in (session_id,batch_id):
            try:
                if type(text) is not str:raise ValueError
                value=uuid.UUID(text)
                if str(value)!=text or value.version!=4:raise ValueError
            except (ValueError,AttributeError):raise JournalError('INVALID_ACK_ID') from None
            ids.append(value)
        if type(delivery_digest) is not str or not re.fullmatch('[0-9a-f]{64}',delivery_digest):raise JournalError('INVALID_DELIVERY_DIGEST')
        from psycopg.errors import RaiseException
        try:
            with self._connect() as c:receipt=c.execute('SELECT bv_transport.acknowledge_page(%s,%s,%s,%s)',(principal,ids[0],ids[1],delivery_digest)).fetchone()[0]
            return receipt  # Context committed receipt/cursor/page removal before success.
        except RaiseException as exc:
            allowed={'INVALID_ID','INVALID_ACK_ID','INVALID_DELIVERY_DIGEST','SESSION_DENIED','SESSION_AHEAD','DELIVERY_REGISTRY_MISMATCH','DELIVERY_CURSOR_MISMATCH','DELIVERY_INTEGRITY','DELIVERY_HISTORY_GAP','ACK_CONFLICT','ACK_STATE_MISMATCH','ACK_NOT_PENDING'}
            reason=exc.diag.message_primary
            raise JournalError(reason if reason in allowed else 'STORAGE_REJECTED') from None
