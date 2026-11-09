-- Operator-only clean-schema initialization; never run on application startup.
BEGIN;
SELECT pg_advisory_xact_lock(1112953683);
CREATE SCHEMA bv_transport;
REVOKE ALL ON SCHEMA bv_transport FROM PUBLIC;
CREATE TABLE bv_transport.head(singleton boolean PRIMARY KEY CHECK(singleton),seq bigint NOT NULL,hash text NOT NULL);
INSERT INTO bv_transport.head VALUES(true,0,repeat('0',64));
CREATE TABLE bv_transport.events(seq bigint PRIMARY KEY,event_id text UNIQUE NOT NULL,principal text NOT NULL,batch_id text NOT NULL,recorded_at timestamptz NOT NULL,record jsonb NOT NULL,envelope jsonb NOT NULL,previous_hash text NOT NULL,event_hash text UNIQUE NOT NULL);
CREATE TABLE bv_transport.batches(principal text,batch_id text,request jsonb NOT NULL,receipt jsonb NOT NULL,PRIMARY KEY(principal,batch_id));
CREATE TABLE bv_transport.outbox(seq bigint REFERENCES bv_transport.events(seq),consumer text,state text NOT NULL DEFAULT 'PENDING',PRIMARY KEY(seq,consumer));
CREATE FUNCTION bv_transport.immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'APPEND_ONLY'; END $$;
CREATE TRIGGER immutable_events BEFORE UPDATE OR DELETE ON bv_transport.events FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE TRIGGER immutable_batches BEFORE UPDATE OR DELETE ON bv_transport.batches FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE FUNCTION bv_transport.capture(p_principal text,p_batch_id text,p_records jsonb,p_expected bigint DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,bv_transport,pg_temp AS $$
DECLARE n bigint; first_n bigint; previous text; h text; r jsonb; req jsonb; old_req jsonb; result jsonb; envelope jsonb; stamp timestamptz:=clock_timestamp();
BEGIN
 IF p_principal IS NULL OR p_principal !~ '^[A-Za-z0-9_-]{1,128}$' OR p_batch_id IS NULL OR p_batch_id !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_ID'; END IF;
 IF p_records IS NULL OR jsonb_typeof(p_records)!='array' THEN RAISE EXCEPTION 'INVALID_RECORDS'; END IF;
 IF jsonb_array_length(p_records)<1 OR jsonb_array_length(p_records)>100 OR octet_length(p_records::text)>65536 OR (p_expected IS NOT NULL AND p_expected<0) THEN RAISE EXCEPTION 'INVALID_RECORDS'; END IF;
 FOR r IN SELECT value FROM jsonb_array_elements(p_records) LOOP
  IF jsonb_typeof(r)!='object' THEN RAISE EXCEPTION 'INVALID_RECORD'; END IF;
  IF (SELECT array_agg(key ORDER BY key) FROM jsonb_object_keys(r) AS x(key)) IS DISTINCT FROM ARRAY['content','event_id','kind','source_ref']::text[] THEN RAISE EXCEPTION 'INVALID_RECORD'; END IF;
  IF jsonb_typeof(r->'event_id')!='string' OR (r->>'event_id') !~ '^[A-Za-z0-9_-]{1,128}$' OR jsonb_typeof(r->'kind')!='string' OR (r->>'kind') NOT IN ('STORY_SEED','USER_DIRECTION','SCENE_CANDIDATE','EDITORIAL_PROPOSAL','AMENDMENT') OR jsonb_typeof(r->'source_ref')!='string' OR length(r->>'source_ref') NOT BETWEEN 1 AND 512 OR jsonb_typeof(r->'content')!='string' OR length(r->>'content') NOT BETWEEN 1 AND 16000 THEN RAISE EXCEPTION 'INVALID_RECORD'; END IF;
 END LOOP;
 req:=jsonb_build_object('project_id','BOOK-VACUA','batch_id',p_batch_id,'records',p_records);
 SELECT seq,hash INTO n,previous FROM bv_transport.head WHERE singleton FOR UPDATE;
 SELECT request,receipt INTO old_req,result FROM bv_transport.batches WHERE principal=p_principal AND batch_id=p_batch_id;
 IF FOUND THEN
  IF old_req!=req THEN RAISE EXCEPTION 'BATCH_CONFLICT'; END IF;
  RETURN result;
 END IF;
 IF p_expected IS NOT NULL AND p_expected!=n THEN RAISE EXCEPTION 'HEAD_CONFLICT'; END IF;
 first_n:=n+1;
 FOR r IN SELECT value FROM jsonb_array_elements(p_records) LOOP
  IF EXISTS(SELECT 1 FROM bv_transport.events WHERE event_id=r->>'event_id') THEN RAISE EXCEPTION 'EVENT_CONFLICT'; END IF;
  n:=n+1;
  envelope:=jsonb_build_object('project_id','BOOK-VACUA','seq',n,'principal',p_principal,'batch_id',p_batch_id,'recorded_at',stamp,'record',r,'previous_hash',previous);
  h:=encode(sha256(convert_to(envelope::text,'UTF8')),'hex');
  INSERT INTO bv_transport.events VALUES(n,r->>'event_id',p_principal,p_batch_id,stamp,r,envelope,previous,h);
  INSERT INTO bv_transport.outbox(seq,consumer) VALUES(n,'transport-delivery');
  previous:=h;
 END LOOP;
 result:=jsonb_build_object('project_id','BOOK-VACUA','principal',p_principal,'batch_id',p_batch_id,'first_sequence',first_n,'last_sequence',n,'event_count',jsonb_array_length(p_records),'head_hash',previous,'capture_status','JOURNAL_COMMITTED','canon_status','NOT_ESTABLISHED','github_status','NOT_EXPORTED','hash_codec','POSTGRESQL17_JSONB_TEXT_V1');
 INSERT INTO bv_transport.batches VALUES(p_principal,p_batch_id,req,result);
 UPDATE bv_transport.head SET seq=n,hash=previous WHERE singleton;
 RETURN result;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA bv_transport FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA bv_transport FROM PUBLIC;
-- Provision this service role separately; it must not own the schema or hold admin privileges.
GRANT USAGE ON SCHEMA bv_transport TO bv_transport_app;
GRANT SELECT ON bv_transport.head,bv_transport.events,bv_transport.batches,bv_transport.outbox TO bv_transport_app;
GRANT EXECUTE ON FUNCTION bv_transport.capture(text,text,jsonb,bigint) TO bv_transport_app;
COMMIT;
