"""Disposable local GitHub Actions PostgreSQL service ONLY."""
import os
import psycopg
if os.environ.get('GITHUB_ACTIONS')!='true':
    raise SystemExit('This provisioner is restricted to the isolated Actions service')
with psycopg.connect('postgresql://postgres:ci_only@127.0.0.1:5432/postgres',autocommit=True) as c:
    c.execute("CREATE ROLE hygiene_test_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD 'ci_test_only'")
    c.execute('CREATE DATABASE hygiene_test OWNER hygiene_test_owner')
