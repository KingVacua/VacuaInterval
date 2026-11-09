-- Additive operator migration after 001-003. No automatic startup migration.
BEGIN;
SELECT pg_advisory_xact_lock(1112953683);
CREATE TABLE bv_transport.acknowledgments(session_id uuid NOT NULL REFERENCES bv_transport.sessions(session_id),batch_id uuid UNIQUE NOT NULL,principal text NOT NULL,registry_id uuid NOT NULL,after_seq bigint NOT NULL,end_seq bigint NOT NULL,page_digest text NOT NULL CHECK(page_digest ~ '^[0-9a-f]{64}$'),end_event_hash text NOT NULL CHECK(end_event_hash ~ '^[0-9a-f]{64}$'),acknowledged_at timestamptz NOT NULL,receipt jsonb NOT NULL CHECK(jsonb_typeof(receipt)='object'),PRIMARY KEY(session_id,batch_id),CHECK(after_seq>=0 AND end_seq>after_seq));
CREATE TRIGGER immutable_acknowledgment BEFORE UPDATE OR DELETE ON bv_transport.acknowledgments FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE FUNCTION bv_transport.acknowledge_page(p_principal text,p_session_id uuid,p_batch_id uuid,p_digest text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,bv_transport,pg_temp AS $$
DECLARE s bv_transport.sessions%ROWTYPE; prior bv_transport.acknowledgments%ROWTYPE; pending bv_transport.pending_pages%ROWTYPE; high bigint; registry uuid; checked jsonb; wire_event jsonb; e record; expected bigint; previous text; stamp timestamptz; result jsonb; removed bigint;
BEGIN
 IF p_principal IS NULL OR p_principal !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_ID'; END IF;
 IF p_session_id IS NULL OR p_batch_id IS NULL THEN RAISE EXCEPTION 'INVALID_ACK_ID'; END IF;
 IF p_digest IS NULL OR p_digest !~ '^[0-9a-f]{64}$' THEN RAISE EXCEPTION 'INVALID_DELIVERY_DIGEST'; END IF;
 -- Same first lock as pull_page: concurrent pulls/acks serialize per session.
 SELECT * INTO s FROM bv_transport.sessions WHERE session_id=p_session_id AND principal=p_principal FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'SESSION_DENIED'; END IF;
 SELECT seq INTO high FROM bv_transport.head WHERE singleton;
 IF high IS NULL OR s.cursor>high THEN RAISE EXCEPTION 'SESSION_AHEAD'; END IF;
 SELECT registry_id INTO registry FROM bv_transport.session_registry WHERE singleton;
 IF registry IS NULL OR s.receipt->>'registry_id' IS DISTINCT FROM registry::text THEN RAISE EXCEPTION 'DELIVERY_REGISTRY_MISMATCH'; END IF;
 SELECT * INTO prior FROM bv_transport.acknowledgments WHERE session_id=p_session_id AND batch_id=p_batch_id;
 IF FOUND THEN
  IF prior.page_digest!=p_digest THEN RAISE EXCEPTION 'ACK_CONFLICT'; END IF;
  IF prior.end_seq>s.cursor OR prior.principal!=p_principal OR prior.registry_id!=registry THEN RAISE EXCEPTION 'ACK_STATE_MISMATCH'; END IF;
  RETURN prior.receipt; -- Never rewind a cursor or clear a newer pending page.
 END IF;
 SELECT * INTO pending FROM bv_transport.pending_pages WHERE session_id=p_session_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'ACK_NOT_PENDING'; END IF;
 IF pending.batch_id!=p_batch_id OR pending.digest!=p_digest THEN RAISE EXCEPTION 'ACK_CONFLICT'; END IF;
 -- Reuse cached-page integrity checks, without creating a page: existence checked above.
 checked:=bv_transport.pull_page(p_principal,p_session_id,1);
 IF jsonb_typeof(checked->'events') IS DISTINCT FROM 'array' THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
 IF pending.end_seq-pending.after_seq NOT BETWEEN 1 AND 100 OR jsonb_array_length(checked->'events')!=pending.end_seq-pending.after_seq OR checked->'event_count' IS DISTINCT FROM to_jsonb(pending.end_seq-pending.after_seq) THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
 previous:=repeat('0',64);
 IF s.cursor>0 THEN
  SELECT event_hash INTO previous FROM bv_transport.events WHERE seq=s.cursor;
  IF NOT FOUND THEN RAISE EXCEPTION 'DELIVERY_HISTORY_GAP'; END IF;
 END IF;
 expected:=s.cursor+1;
 FOR e IN SELECT * FROM bv_transport.events WHERE seq>s.cursor AND seq<=pending.end_seq ORDER BY seq LOOP
  IF e.seq!=expected OR e.previous_hash IS DISTINCT FROM previous OR e.event_hash IS DISTINCT FROM encode(sha256(convert_to(e.envelope::text,'UTF8')),'hex') THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  IF e.envelope->>'project_id' IS DISTINCT FROM 'BOOK-VACUA' OR e.envelope->'seq' IS DISTINCT FROM to_jsonb(e.seq) OR e.envelope->'record' IS DISTINCT FROM e.record OR e.envelope->>'principal' IS DISTINCT FROM e.principal OR e.envelope->>'batch_id' IS DISTINCT FROM e.batch_id OR e.envelope->>'previous_hash' IS DISTINCT FROM e.previous_hash THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  wire_event:=e.envelope||jsonb_build_object('event_hash',e.event_hash,'hash_input',e.envelope::text);
  IF wire_event IS DISTINCT FROM (checked->'events'->((expected-s.cursor-1)::integer)) OR e.record->>'event_id' IS DISTINCT FROM e.event_id THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  previous:=e.event_hash;expected:=expected+1;
 END LOOP;
 IF expected!=pending.end_seq+1 THEN RAISE EXCEPTION 'DELIVERY_HISTORY_GAP'; END IF;
 stamp:=clock_timestamp();
 result:=jsonb_build_object('project_id','BOOK-VACUA','session_id',p_session_id,'batch_id',p_batch_id,'registry_id',registry,'after',s.cursor,'acknowledged_through',pending.end_seq,'page_high_watermark',pending.high_watermark,'event_count',pending.end_seq-s.cursor,'page_digest',p_digest,'end_event_hash',previous,'acknowledged_at',stamp,'acknowledged',true,'meaning','DELIVERY_ONLY_NOT_CANON_APPROVAL');
 INSERT INTO bv_transport.acknowledgments VALUES(p_session_id,p_batch_id,p_principal,registry,s.cursor,pending.end_seq,p_digest,previous,stamp,result);
 UPDATE bv_transport.sessions SET cursor=pending.end_seq WHERE session_id=p_session_id;
 DELETE FROM bv_transport.pending_pages WHERE session_id=p_session_id AND batch_id=p_batch_id;
 GET DIAGNOSTICS removed=ROW_COUNT;
 IF removed!=1 THEN RAISE EXCEPTION 'ACK_STATE_MISMATCH'; END IF;
 -- Journal events and the global outbox are not deleted or marked globally delivered.
 RETURN result;
END $$;
REVOKE ALL ON bv_transport.acknowledgments FROM PUBLIC,bv_transport_app;
REVOKE ALL ON FUNCTION bv_transport.acknowledge_page(text,uuid,uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION bv_transport.acknowledge_page(text,uuid,uuid,text) TO bv_transport_app;
COMMIT;
