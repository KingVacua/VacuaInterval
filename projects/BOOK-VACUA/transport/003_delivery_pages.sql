-- Additive operator migration after 001 and 002; no startup initialization.
BEGIN;
SELECT pg_advisory_xact_lock(1112953683);
CREATE TABLE bv_transport.pending_pages(session_id uuid PRIMARY KEY REFERENCES bv_transport.sessions(session_id),batch_id uuid UNIQUE NOT NULL,after_seq bigint NOT NULL,end_seq bigint NOT NULL,high_watermark bigint NOT NULL,digest text NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),created_at timestamptz NOT NULL DEFAULT clock_timestamp(),CHECK(after_seq>=0 AND end_seq>after_seq AND high_watermark>=end_seq));
CREATE TRIGGER immutable_pending_page BEFORE UPDATE ON bv_transport.pending_pages FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE FUNCTION bv_transport.page_packet(p jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $$
 SELECT p||jsonb_build_object('digest_input',p::text,'digest',encode(sha256(convert_to(p::text,'UTF8')),'hex'))
$$;
CREATE FUNCTION bv_transport.pull_page(p_principal text,p_session_id uuid,p_limit integer DEFAULT 25) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,bv_transport,pg_temp AS $$
DECLARE s bv_transport.sessions%ROWTYPE; saved bv_transport.pending_pages%ROWTYPE; e record; registry uuid; high bigint; previous text; event_payload jsonb; items jsonb:='[]'::jsonb; candidate jsonb; page jsonb; packet jsonb; tail bigint; page_id uuid:=gen_random_uuid();
BEGIN
 IF p_principal IS NULL OR p_principal !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_ID'; END IF;
 IF p_limit IS NULL OR p_limit<1 OR p_limit>100 THEN RAISE EXCEPTION 'INVALID_PAGE_LIMIT'; END IF;
 SELECT * INTO s FROM bv_transport.sessions WHERE session_id=p_session_id AND principal=p_principal FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'SESSION_DENIED'; END IF;
 SELECT seq INTO high FROM bv_transport.head WHERE singleton;
 IF high IS NULL OR s.cursor>high THEN RAISE EXCEPTION 'SESSION_AHEAD'; END IF;
 SELECT registry_id INTO registry FROM bv_transport.session_registry WHERE singleton;
 IF registry IS NULL OR s.receipt->>'registry_id' IS DISTINCT FROM registry::text THEN RAISE EXCEPTION 'DELIVERY_REGISTRY_MISMATCH'; END IF;
 SELECT * INTO saved FROM bv_transport.pending_pages WHERE session_id=p_session_id;
 IF FOUND THEN
  IF saved.after_seq!=s.cursor OR saved.high_watermark>high THEN RAISE EXCEPTION 'DELIVERY_CURSOR_MISMATCH'; END IF;
  IF jsonb_typeof(saved.payload->'digest_input') IS DISTINCT FROM 'string' THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  IF (saved.payload->>'digest_input')::jsonb IS DISTINCT FROM (saved.payload-ARRAY['digest_input','digest']) OR saved.payload->>'digest' IS DISTINCT FROM saved.digest OR saved.digest IS DISTINCT FROM encode(sha256(convert_to(saved.payload->>'digest_input','UTF8')),'hex') THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  IF saved.payload->>'session_id' IS DISTINCT FROM p_session_id::text OR saved.payload->>'registry_id' IS DISTINCT FROM registry::text OR saved.payload->>'batch_id' IS DISTINCT FROM saved.batch_id::text OR saved.payload->'after' IS DISTINCT FROM to_jsonb(saved.after_seq) OR saved.payload->'end_sequence' IS DISTINCT FROM to_jsonb(saved.end_seq) OR saved.payload->'high_watermark' IS DISTINCT FROM to_jsonb(saved.high_watermark) THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  RETURN saved.payload;
 END IF;
 previous:=repeat('0',64);
 IF s.cursor>0 THEN
  SELECT event_hash INTO previous FROM bv_transport.events WHERE seq=s.cursor;
  IF NOT FOUND THEN RAISE EXCEPTION 'DELIVERY_HISTORY_GAP'; END IF;
 END IF;
 tail:=s.cursor;
 page:=jsonb_build_object('project_id','BOOK-VACUA','session_id',p_session_id,'registry_id',registry,'batch_id',page_id,'after',s.cursor,'end_sequence',tail,'high_watermark',high,'has_more',tail<high,'events',items,'event_count',0,'acknowledged',false,'delivery_status','PENDING_ACK','hash_codec','POSTGRESQL17_JSONB_TEXT_V1');
 FOR e IN SELECT * FROM bv_transport.events WHERE seq>s.cursor AND seq<=high ORDER BY seq LIMIT p_limit LOOP
  IF e.seq!=tail+1 THEN RAISE EXCEPTION 'DELIVERY_HISTORY_GAP'; END IF;
  IF e.previous_hash IS DISTINCT FROM previous OR e.event_hash IS DISTINCT FROM encode(sha256(convert_to(e.envelope::text,'UTF8')),'hex') THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  IF e.envelope->>'project_id' IS DISTINCT FROM 'BOOK-VACUA' OR e.envelope->'seq' IS DISTINCT FROM to_jsonb(e.seq) OR e.envelope->'record' IS DISTINCT FROM e.record OR e.record->>'event_id' IS DISTINCT FROM e.event_id OR e.envelope->>'principal' IS DISTINCT FROM e.principal OR e.envelope->>'batch_id' IS DISTINCT FROM e.batch_id OR e.envelope->>'previous_hash' IS DISTINCT FROM e.previous_hash THEN RAISE EXCEPTION 'DELIVERY_INTEGRITY'; END IF;
  event_payload:=e.envelope||jsonb_build_object('event_hash',e.event_hash,'hash_input',e.envelope::text);
  candidate:=page||jsonb_build_object('events',items||jsonb_build_array(event_payload),'end_sequence',e.seq,'has_more',e.seq<high,'event_count',jsonb_array_length(items)+1);
  packet:=bv_transport.page_packet(candidate);
  -- Bound the full PostgreSQL JSON representation; outer MCP envelope has a separate budget.
  IF octet_length(packet::text)>524288 THEN
   IF jsonb_array_length(items)=0 THEN RAISE EXCEPTION 'DELIVERY_EVENT_TOO_LARGE'; END IF;
   EXIT;
  END IF;
  items:=candidate->'events';tail:=e.seq;previous:=e.event_hash;page:=candidate;
 END LOOP;
 IF jsonb_array_length(items)=0 THEN
  IF s.cursor<high THEN RAISE EXCEPTION 'DELIVERY_HISTORY_GAP'; END IF;
  page:=page||jsonb_build_object('batch_id',NULL,'delivery_status','EMPTY');
 END IF;
 packet:=bv_transport.page_packet(page);
 IF jsonb_array_length(items)>0 THEN
  INSERT INTO bv_transport.pending_pages(session_id,batch_id,after_seq,end_seq,high_watermark,digest,payload) VALUES(p_session_id,page_id,s.cursor,tail,high,packet->>'digest',packet);
 END IF;
 RETURN packet;
END $$;
REVOKE ALL ON bv_transport.pending_pages FROM PUBLIC,bv_transport_app;
REVOKE ALL ON FUNCTION bv_transport.page_packet(jsonb),bv_transport.pull_page(text,uuid,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION bv_transport.pull_page(text,uuid,integer) TO bv_transport_app;
COMMIT;
