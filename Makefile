# Test entry point for gate 5 of hooks/pre-push-audit.sh: the gate runs `make test`.
# The suites live in nested tests/ folders, so each one runs from its own folder,
# because the tests import modules relative to it.
#
# The PostgreSQL suite in projects/BOOK-VACUA/ci_reporting/system_hygiene/tests
# needs pytest and a live database, so database-hygiene-ci.yml runs that one.

PYTHON ?= python3

.PHONY: test
test:
	cd ops/hosted-gate && $(PYTHON) -m unittest discover -s tests -p 'test_*.py'
	$(PYTHON) -m unittest discover -s ops/ci-response/tests -p 'test_*.py'
	$(PYTHON) -m unittest discover -s projects/BOOK-VACUA/reconciliation/tests -p 'test_*.py'
