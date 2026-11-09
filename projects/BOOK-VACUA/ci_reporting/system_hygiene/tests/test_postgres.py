import os
from dataclasses import replace
from uuid import uuid4
import pytest
from db_hygiene.core import Config, Engine, HygieneError, Busy
pytestmark=pytest.mark.integration

@pytest.fixture
def engine():
    if not os.environ.get('INGRESS_TEST_DATABASE_URL'):
        if os.environ.get('GITHUB_ACTIONS')=='true':
            pytest.fail('CI must provide PostgreSQL; skipping is not acceptance')
        pytest.skip('Dedicated PostgreSQL database not configured')
    e=Engine(Config.environment())
    yield e
    e.verify_session()

@pytest.fixture
def abandoned(engine):
    from psycopg import sql
    rid,name=uuid4(),'ingress_test_'+uuid4().hex
    with engine.locked() as c,c.transaction():
        c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
        actual=engine.actual(c,name)
        c.execute('INSERT INTO hygiene_control.resources '
                  '(id,name,schema_oid,owner_role,run_id,state,created_at) '
                  "VALUES(%s,%s,%s,%s,'crash','ACTIVE',clock_timestamp()-interval '2 days')",
                  (rid,name,actual['oid'],actual['owner']))
    try:
        yield rid,name
    finally:
        with engine.locked(True) as c,c.transaction():
            c.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(name)))
            c.execute('DELETE FROM hygiene_control.resources WHERE id=%s',(rid,))

def test_fixture_teardown(engine):
    with engine.sandbox() as box:
        name=box.schema
        with box.connect() as c:
            c.execute('CREATE TABLE sample(value integer)')
            c.execute('INSERT INTO sample VALUES(42)')
            assert c.execute('SELECT value FROM sample').fetchone()['value']==42
    with engine.connect() as c: assert engine.actual(c,name) is None

def test_exception_teardown(engine):
    with pytest.raises(RuntimeError):
        with engine.sandbox(): raise RuntimeError('simulated failure')
    assert engine.verify_session()['outcome']=='VERIFIED'

def test_test_blocks_cleanup(engine):
    with engine.sandbox() as box,box.connect():
        with pytest.raises(Busy):
            with engine.locked(True): pass

def test_cleanup_blocks_workers(engine):
    with engine.locked(True):
        with pytest.raises(Busy):
            with engine.locked(): pass

def test_wrong_database(engine):
    with pytest.raises(HygieneError):
        Engine(replace(engine.config,database='not_this_database')).connect()

def test_retirement_dry_run(engine,abandoned):
    rid,_=abandoned
    assert engine.retire(str(rid))['outcome']=='DRY_RUN'
    assert all(t['id']!=str(rid) for t in engine.plan()['candidates'])

def test_recovery_and_cleanup(engine,abandoned):
    rid,name=abandoned
    engine.retire(str(rid),True,True)
    plan=engine.plan();plan['candidates']=[t for t in plan['candidates'] if t['id']==str(rid)]
    assert engine.apply(plan,True)['outcome']=='VERIFIED'
    with engine.connect() as c:
        assert engine.actual(c,name) is None
        assert c.execute("SELECT count(*) AS n FROM hygiene_control.events WHERE resource_id=%s AND action='CLEANUP_REMOVED'",(rid,)).fetchone()['n']==1

def test_oid_change_rejected(engine,abandoned):
    from psycopg import sql
    rid,name=abandoned;engine.retire(str(rid),True,True);plan=engine.plan()
    plan['candidates']=[t for t in plan['candidates'] if t['id']==str(rid)]
    with engine.connect() as c:
        c.execute(sql.SQL('DROP SCHEMA {}').format(sql.Identifier(name)))
        c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
    with pytest.raises(HygieneError): engine.apply(plan,True)

def test_expired_plan(engine,abandoned):
    rid,_=abandoned;engine.retire(str(rid),True,True);plan=engine.plan()
    plan.update(created_at='2000-01-01T00:00:00+00:00',expires_at='2000-01-01T01:00:00+00:00')
    with pytest.raises(HygieneError): engine.apply(plan,True)

def test_unregistered_manual_review(engine):
    from psycopg import sql
    name='ingress_test_'+uuid4().hex
    with engine.connect() as c:
        c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
        try:
            assert any(f['schema']==name and f['reason']=='UNREGISTERED_MANUAL_REVIEW' for f in engine.inventory()['findings'])
            assert all(t['name']!=name for t in engine.plan()['candidates'])
        finally: c.execute(sql.SQL('DROP SCHEMA {}').format(sql.Identifier(name)))

def test_mid_batch_failure_rolls_back(engine,abandoned):
    from psycopg import sql
    rid,name=abandoned
    extra_id,extra_name=uuid4(),'ingress_test_'+uuid4().hex
    with engine.locked() as c,c.transaction():
        c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(extra_name)))
        actual=engine.actual(c,extra_name)
        c.execute('INSERT INTO hygiene_control.resources '
                  '(id,name,schema_oid,owner_role,run_id,state,created_at) '
                  "VALUES(%s,%s,%s,%s,'batch-test','ACTIVE',clock_timestamp()-interval '2 days')",
                  (extra_id,extra_name,actual['oid'],actual['owner']))
    try:
        for item in (rid,extra_id): engine.retire(str(item),True,True)
        plan=engine.plan();wanted={str(rid),str(extra_id)}
        plan['candidates']=[t for t in plan['candidates'] if t['id'] in wanted]
        assert len(plan['candidates'])==2
        with engine.connect() as c:
            c.execute('UPDATE hygiene_control.resources SET schema_oid=schema_oid+1 WHERE id=%s',
                      (plan['candidates'][1]['id'],))
        with pytest.raises(HygieneError): engine.apply(plan,True)
        with engine.connect() as c:
            for item,item_name in ((rid,name),(extra_id,extra_name)):
                assert engine.actual(c,item_name) is not None
                assert c.execute("SELECT count(*) AS n FROM hygiene_control.events WHERE resource_id=%s AND action='CLEANUP_REMOVED'",(item,)).fetchone()['n']==0
    finally:
        with engine.locked(True) as c,c.transaction():
            c.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(extra_name)))
            c.execute('DELETE FROM hygiene_control.resources WHERE id=%s',(extra_id,))
