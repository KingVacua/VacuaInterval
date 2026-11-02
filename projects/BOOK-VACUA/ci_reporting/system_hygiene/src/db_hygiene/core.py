"""Governed test isolation, teardown, inventory and stale-resource cleanup."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from uuid import UUID, uuid4

VERSION = '0.2.0'
POLICY = 1
LOCK = (74621, 1)
NAME = re.compile(r'ingress_test_[0-9a-f]{32}\Z')

class HygieneError(Exception):
    """Only static, credential-free messages belong here."""

class Busy(HygieneError):
    pass

@dataclass(frozen=True)
class Config:
    dsn: str = field(repr=False)
    database: str
    writes: bool = False
    age_seconds: int = 86400
    batch_limit: int = 20

    def __post_init__(self):
        if not self.dsn or not self.database:
            raise HygieneError('Explicit test DSN and database allowlist are required')
        if type(self.age_seconds) is not int or self.age_seconds < 60:
            raise HygieneError('Minimum age must be an integer of at least 60 seconds')
        if type(self.batch_limit) is not int or not 1 <= self.batch_limit <= 100:
            raise HygieneError('Batch limit must be between 1 and 100')

    @classmethod
    def environment(cls):
        if os.environ.get('DB_HYGIENE_ENV') != 'test':
            raise HygieneError('DB_HYGIENE_ENV=test is required')
        return cls(os.environ.get('INGRESS_TEST_DATABASE_URL', ''),
                   os.environ.get('DB_HYGIENE_DATABASE', ''),
                   os.environ.get('ALLOW_INGRESS_TEST_DDL') == '1')

    def require_writes(self):
        if not self.writes:
            raise HygieneError('Writes disabled; explicit mutation opt-in required')

def schema_name(value):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise HygieneError('Schema is outside managed scope')
    return value

def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()

DDL = """
CREATE SCHEMA hygiene_control;
CREATE TABLE hygiene_control.installation (
 singleton boolean PRIMARY KEY CHECK(singleton), identity uuid NOT NULL,
 policy integer NOT NULL
);
CREATE TABLE hygiene_control.resources (
 id uuid PRIMARY KEY, name text UNIQUE NOT NULL, schema_oid bigint NOT NULL,
 owner_role text NOT NULL, run_id text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 state text NOT NULL CHECK(state IN ('ACTIVE','RELEASED','REMOVED')),
 removed_at timestamptz
);
CREATE TABLE hygiene_control.events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 resource_id uuid, action text NOT NULL,
 actor text NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
"""

class Engine:
    def __init__(self, config):
        self.config, self.created = config, set()

    def connect(self):
        import psycopg
        from psycopg.rows import dict_row
        c = psycopg.connect(self.config.dsn, autocommit=True, connect_timeout=5,
                            row_factory=dict_row, application_name='vacua-db-hygiene')
        try:
            c.execute("SET statement_timeout='15s'")
            c.execute("SET lock_timeout='3s'")
            c.execute('SET search_path=pg_catalog,public')
            info = c.execute('SELECT current_database() AS db,rolsuper FROM pg_roles WHERE rolname=current_user').fetchone()
            if info['db'] != self.config.database or info['rolsuper']:
                raise HygieneError('Database mismatch or forbidden superuser connection')
            return c
        except BaseException:
            c.close()
            raise

    @contextmanager
    def locked(self, exclusive=False):
        with self.connect() as c:
            function = 'pg_try_advisory_lock' if exclusive else 'pg_try_advisory_lock_shared'
            if not c.execute(f'SELECT {function}(%s,%s) AS ok', LOCK).fetchone()['ok']:
                raise Busy('Cooperating clients are active')
            yield c
            # Closing the session releases locks even after rollback/errors.

    def installation(self, c):
        r = c.execute('SELECT * FROM hygiene_control.installation').fetchone()
        if not r or r['policy'] != POLICY:
            raise HygieneError('Installation missing or incompatible')
        return str(r['identity'])

    def actual(self, c, name):
        return c.execute('SELECT n.oid::bigint AS oid,r.rolname AS owner FROM pg_namespace n '
                         'JOIN pg_roles r ON r.oid=n.nspowner WHERE n.nspname=%s', (name,)).fetchone()

    def resource(self, c, rid):
        return c.execute('SELECT *,EXTRACT(EPOCH FROM clock_timestamp()-created_at)::float8 AS age '
                         'FROM hygiene_control.resources WHERE id=%s FOR UPDATE', (UUID(str(rid)),)).fetchone()

    def validate(self, c, r, state, owner=True):
        if not r:
            raise HygieneError('Resource is unregistered')
        schema_name(r['name'])
        actual = self.actual(c, r['name'])
        role = c.execute('SELECT current_user AS role').fetchone()['role']
        if (r['state'] != state or not actual or actual['oid'] != r['schema_oid']
                or actual['owner'] != r['owner_role'] or (owner and role != actual['owner'])):
            raise HygieneError('Resource state, identity or ownership mismatch')

    def event(self, c, rid, action):
        c.execute('INSERT INTO hygiene_control.events(resource_id,action) VALUES(%s,%s)', (rid, action))

    def init(self):
        self.config.require_writes()
        with self.locked(True) as c, c.transaction():
            if c.execute("SELECT to_regnamespace('hygiene_control') AS n").fetchone()['n']:
                raise HygieneError('Registry already exists; do not overwrite')
            c.execute(DDL)
            identity = uuid4()
            c.execute('INSERT INTO hygiene_control.installation VALUES(true,%s,%s)', (identity, POLICY))
            self.event(c, None, 'INITIALIZED')
        return {'outcome':'APPLIED', 'installation_id':str(identity)}

    @contextmanager
    def sandbox(self, run_id='local'):
        from psycopg import sql
        self.config.require_writes()
        rid, name = uuid4(), 'ingress_test_'+uuid4().hex
        with self.locked() as holder:
            self.installation(holder)
            with holder.transaction():
                holder.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
                actual = self.actual(holder, name)
                holder.execute('INSERT INTO hygiene_control.resources '
                               "(id,name,schema_oid,owner_role,run_id,state) VALUES(%s,%s,%s,%s,%s,'ACTIVE')",
                               (rid,name,actual['oid'],actual['owner'],str(run_id)[:200]))
                self.event(holder, rid, 'CREATED')
            self.created.add(str(rid))
            box = Sandbox(self, rid, name, holder)
            try:
                yield box
            finally:
                box.closed = True
                for worker in list(box.workers):
                    worker.close()
                # Holder loss fails teardown rather than reconnecting silently.
                with holder.transaction():
                    r = self.resource(holder, rid)
                    self.validate(holder, r, 'ACTIVE')
                    holder.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(name)))
                    holder.execute("UPDATE hygiene_control.resources SET state='REMOVED',removed_at=clock_timestamp() WHERE id=%s", (rid,))
                    self.event(holder, rid, 'TEARDOWN_REMOVED')
                if self.actual(holder, name):
                    raise HygieneError('Teardown verification failed')

    def verify_session(self):
        with self.locked() as c:
            self.installation(c)
            for rid in self.created:
                r = c.execute('SELECT * FROM hygiene_control.resources WHERE id=%s', (UUID(rid),)).fetchone()
                if not r or r['state'] != 'REMOVED' or self.actual(c,r['name']):
                    raise HygieneError('Dangling resource from this pytest session')
        return {'outcome':'VERIFIED','checked':len(self.created)}

    def inventory(self):
        with self.locked() as c:
            identity = self.installation(c)
            rows = c.execute('SELECT *,EXTRACT(EPOCH FROM clock_timestamp()-created_at)::float8 AS age '
                             'FROM hygiene_control.resources ORDER BY created_at').fetchall()
            findings = []
            known = {r['name'] for r in rows}
            for r in rows:
                actual = self.actual(c,r['name'])
                mismatch = bool(actual) if r['state']=='REMOVED' else (
                    not actual or actual['oid'] != r['schema_oid'] or actual['owner'] != r['owner_role'])
                reason = 'IDENTITY_MISMATCH' if mismatch else (
                    'AGED_RESOURCE_REVIEW' if r['state']!='REMOVED' and r['age']>=self.config.age_seconds else None)
                if reason:
                    findings.append({'schema':r['name'],'resource_id':str(r['id']),'reason':reason})
            for r in c.execute("SELECT nspname FROM pg_namespace WHERE nspname ~ '^ingress_test_[0-9a-f]{32}$'").fetchall():
                if r['nspname'] not in known:
                    findings.append({'schema':r['nspname'],'reason':'UNREGISTERED_MANUAL_REVIEW'})
            safe_rows = [{**r,'id':str(r['id']),'created_at':r['created_at'].isoformat(),
                          'removed_at':r['removed_at'].isoformat() if r['removed_at'] else None} for r in rows]
            return {'outcome':'FINDING' if findings else 'PASS','installation_id':identity,
                    'findings':findings,'resources':safe_rows}

    def retire(self, rid, apply=False, tests_stopped=False):
        if apply:
            self.config.require_writes()
            if not tests_stopped:
                raise HygieneError('Operator stopped-worker confirmation required')
        with self.locked(True) as c, c.transaction():
            self.installation(c)
            r = self.resource(c,rid)
            self.validate(c,r,'ACTIVE')
            if r['age'] < self.config.age_seconds:
                raise HygieneError('Resource is too young for abandonment recovery')
            if apply:
                c.execute("UPDATE hygiene_control.resources SET state='RELEASED' WHERE id=%s", (r['id'],))
                self.event(c,r['id'],'OPERATOR_RELEASED')
        return {'outcome':'APPLIED' if apply else 'DRY_RUN','resource_id':str(rid)}

    def plan(self):
        with self.locked() as c:
            identity = self.installation(c)
            clock = c.execute('SELECT clock_timestamp() AS t').fetchone()['t']
            rows = c.execute("SELECT * FROM hygiene_control.resources WHERE state='RELEASED' "
                             "AND created_at<=clock_timestamp()-(%s*interval '1 second') ORDER BY id",
                             (self.config.age_seconds,)).fetchall()
            if len(rows)>self.config.batch_limit:
                raise HygieneError('Eligible resources exceed batch limit; review required')
            candidates=[]
            for r in rows:
                self.validate(c,r,'RELEASED',owner=False)
                candidates.append({'id':str(r['id']),'name':r['name'],'schema_oid':r['schema_oid'],'owner_role':r['owner_role']})
            return {'policy':POLICY,'installation_id':identity,'database':self.config.database,
                    'created_at':clock.isoformat(),'expires_at':(clock+timedelta(hours=1)).isoformat(),
                    'age_seconds':self.config.age_seconds,'candidates':candidates}

    def apply(self, plan, allow_cascade=False):
        from psycopg import sql
        self.config.require_writes()
        if not allow_cascade:
            raise HygieneError('CASCADE acknowledgement required')
        with self.locked(True) as c:
            if (plan['policy']!=POLICY or plan['database']!=self.config.database
                    or plan['installation_id']!=self.installation(c) or plan['age_seconds']!=self.config.age_seconds):
                raise HygieneError('Plan installation or policy mismatch')
            clock=c.execute('SELECT clock_timestamp() AS t').fetchone()['t']
            start,end=(datetime.fromisoformat(plan[k]) for k in ('created_at','expires_at'))
            if start.tzinfo is None or end.tzinfo is None or not start<=clock<end or end-start>timedelta(hours=1):
                raise HygieneError('Plan expired, future-dated or invalid')
            targets=plan['candidates']
            if not 1<=len(targets)<=self.config.batch_limit or len({x['id'] for x in targets})!=len(targets):
                raise HygieneError('Plan batch is empty, duplicated or oversized')
            with c.transaction():
                for target in targets:
                    r=self.resource(c,target['id'])
                    self.validate(c,r,'RELEASED')
                    if any(r[k]!=target[k] for k in ('name','schema_oid','owner_role')) or r['age']<self.config.age_seconds:
                        raise HygieneError('Plan target changed')
                    c.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(r['name'])))
                    c.execute("UPDATE hygiene_control.resources SET state='REMOVED',removed_at=clock_timestamp() WHERE id=%s", (r['id'],))
                    self.event(c,r['id'],'CLEANUP_REMOVED')
            for target in targets:
                if self.actual(c,target['name']):
                    raise HygieneError('Post-commit verification failed; inspect before retrying')
        return {'outcome':'VERIFIED','removed':[x['id'] for x in targets]}

@dataclass
class Sandbox:
    engine: Engine
    resource_id: UUID
    schema: str
    holder: object=field(repr=False)
    workers: list=field(default_factory=list,repr=False)
    closed: bool=False

    @contextmanager
    def connect(self):
        from psycopg import sql
        if self.closed:
            raise HygieneError('Sandbox is closed')
        self.holder.execute('SELECT 1')
        with self.engine.locked() as c:
            r=c.execute('SELECT * FROM hygiene_control.resources WHERE id=%s',(self.resource_id,)).fetchone()
            self.engine.validate(c,r,'ACTIVE')
            c.execute(sql.SQL('SET search_path TO {},pg_catalog,public').format(sql.Identifier(self.schema)))
            self.workers.append(c)
            try:
                yield c
            finally:
                self.workers.remove(c)

def write_report(path, report):
    body=json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+'\n'
    if not path:
        sys.stdout.write(body)
        return
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temporary=tempfile.mkstemp(prefix='.hygiene-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            stream.write(body)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def main(argv=None):
    parser=argparse.ArgumentParser(description='Dedicated-test database hygiene')
    parser.add_argument('command',choices=['init','inventory','plan','retire','apply'])
    for flag in ('report','plan-file','confirm-plan','confirm-database','resource-id'):
        parser.add_argument('--'+flag)
    for flag in ('apply','tests-stopped','allow-cascade','fail-on-findings'):
        parser.add_argument('--'+flag,action='store_true')
    a=parser.parse_args(argv)
    status=0
    try:
        config=Config.environment()
        engine=Engine(config)
        mutates=a.command in {'init','apply'} or (a.command=='retire' and a.apply)
        if mutates and a.confirm_database!=config.database:
            raise HygieneError('Exact database confirmation required')
        if a.command=='init':
            report=engine.init()
        elif a.command=='inventory':
            report=engine.inventory()
            status=2 if a.fail_on_findings and report['findings'] else 0
        elif a.command=='plan':
            plan=engine.plan()
            report={'outcome':'DRY_RUN','plan':plan,'plan_sha256':fingerprint(plan)}
        elif a.command=='retire':
            if not a.resource_id:
                raise HygieneError('Resource UUID required')
            report=engine.retire(a.resource_id,a.apply,a.tests_stopped)
        else:
            if not a.plan_file or not a.confirm_plan:
                raise HygieneError('Plan file and reviewed fingerprint required')
            plan=json.loads(Path(a.plan_file).read_text())['plan']
            if fingerprint(plan)!=a.confirm_plan:
                raise HygieneError('Reviewed plan fingerprint mismatch')
            report=engine.apply(plan,a.allow_cascade)
    except Busy:
        report,status={'outcome':'SKIPPED_BUSY','error':'Cooperating clients are active'},3
    except HygieneError as exc:
        report,status={'outcome':'FAILED','error':str(exc)},1
    except Exception as exc:
        report,status={'outcome':'UNKNOWN','error_type':type(exc).__name__,
                       'sqlstate':getattr(exc,'sqlstate',None),'error':'Inspect state before retrying'},1
    report.update(tool_version=VERSION,recorded_at=datetime.now(timezone.utc).isoformat(),
                  run_id=os.environ.get('GITHUB_RUN_ID','local'))
    print(json.dumps({'event':'hygiene_completed','outcome':report['outcome'],'exit_code':status}),file=sys.stderr)
    try:
        write_report(a.report,report)
    except OSError:
        print('{"outcome":"UNKNOWN","error":"Report persistence failed"}',file=sys.stderr)
        return 1
    return status

if __name__=='__main__':
    raise SystemExit(main())
