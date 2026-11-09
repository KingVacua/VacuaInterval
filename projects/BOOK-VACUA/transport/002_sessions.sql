-- Additive operator migration after 001_journal.sql; never initialize on startup.
BEGIN;
SELECT pg_advisory_xact_lock(1112953683);
CREATE TABLE bv_transport.session_registry(singleton boolean PRIMARY KEY CHECK(singleton),registry_id uuid UNIQUE NOT NULL);
INSERT INTO bv_transport.session_registry VALUES(true,gen_random_uuid());
CREATE TRIGGER immutable_session_registry BEFORE UPDATE OR DELETE ON bv_transport.session_registry FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE TABLE bv_transport.sessions(session_id uuid PRIMARY KEY,principal text NOT NULL,registration_id text NOT NULL,created_at timestamptz NOT NULL,cursor bigint NOT NULL DEFAULT 0 CHECK(cursor>=0),receipt jsonb NOT NULL CHECK(jsonb_typeof(receipt)='object'),UNIQUE(principal,registration_id));
CREATE FUNCTION bv_transport.guard_session() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,bv_transport,pg_temp AS $$
BEGIN
 IF NEW.session_id IS DISTINCT FROM OLD.session_id OR NEW.principal IS DISTINCT FROM OLD.principal OR NEW.registration_id IS DISTINCT FROM OLD.registration_id OR NEW.created_at IS DISTINCT FROM OLD.created_at OR NEW.receipt IS DISTINCT FROM OLD.receipt OR NEW.cursor<OLD.cursor THEN RAISE EXCEPTION 'SESSION_IMMUTABLE'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_session_update BEFORE UPDATE ON bv_transport.sessions FOR EACH ROW EXECUTE FUNCTION bv_transport.guard_session();
CREATE TRIGGER retain_session BEFORE DELETE ON bv_transport.sessions FOR EACH ROW EXECUTE FUNCTION bv_transport.immutable();
CREATE FUNCTION bv_transport.register_session(p_principal text,p_registration_id text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,bv_transport,pg_temp AS $$
DECLARE sid uuid; registry uuid; stamp timestamptz; result jsonb;
BEGIN
 IF p_principal IS NULL OR p_principal !~ '^[A-Za-z0-9_-]{1,128}$' OR p_registration_id IS NULL OR p_registration_id !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_ID'; END IF;
 -- Principal-scoped lock makes quota enforcement and same-ID retry atomic.
 -- Hash collisions only serialize unrelated registrations; they do not mix ownership.
 PERFORM pg_advisory_xact_lock(1112953684,hashtext(p_principal));
 SELECT receipt INTO result FROM bv_transport.sessions WHERE principal=p_principal AND registration_id=p_registration_id;
 IF FOUND THEN RETURN result; END IF;
 IF (SELECT count(*) FROM bv_transport.sessions WHERE principal=p_principal)>=1000 THEN RAISE EXCEPTION 'SESSION_QUOTA'; END IF;
 SELECT registry_id INTO registry FROM bv_transport.session_registry WHERE singleton;
 IF registry IS NULL THEN RAISE EXCEPTION 'SESSION_REGISTRY_UNAVAILABLE'; END IF;
 sid:=gen_random_uuid();stamp:=clock_timestamp();
 result:=jsonb_build_object('project_id','BOOK-VACUA','session_id',sid,'principal',p_principal,'registration_id',p_registration_id,'registry_id',registry,'created_at',stamp,'initial_cursor',0,'status','SESSION_REGISTERED','authority','DELIVERY_ONLY');
 INSERT INTO bv_transport.sessions VALUES(sid,p_principal,p_registration_id,stamp,0,result);
 RETURN result;
END $$;
CREATE FUNCTION bv_transport.session_status(p_principal text,p_session_id uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,bv_transport,pg_temp AS $$
DECLARE row_session bv_transport.sessions%ROWTYPE; high bigint;
BEGIN
 IF p_principal IS NULL OR p_principal !~ '^[A-Za-z0-9_-]{1,128}$' THEN RAISE EXCEPTION 'INVALID_ID'; END IF;
 SELECT * INTO row_session FROM bv_transport.sessions WHERE session_id=p_session_id AND principal=p_principal;
 IF NOT FOUND THEN RAISE EXCEPTION 'SESSION_DENIED'; END IF;
 SELECT seq INTO high FROM bv_transport.head WHERE singleton;
 IF high IS NULL OR row_session.cursor>high THEN RAISE EXCEPTION 'SESSION_AHEAD'; END IF;
 RETURN jsonb_build_object('project_id','BOOK-VACUA','session_id',p_session_id,'cursor',row_session.cursor,'high_watermark',high,'registration_receipt',row_session.receipt);
END $$;
REVOKE ALL ON bv_transport.session_registry,bv_transport.sessions FROM PUBLIC,bv_transport_app;
REVOKE ALL ON FUNCTION bv_transport.guard_session(),bv_transport.register_session(text,text),bv_transport.session_status(text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION bv_transport.register_session(text,text),bv_transport.session_status(text,uuid) TO bv_transport_app;
COMMIT;
