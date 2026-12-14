# Gate 5 of hooks/pre-push-audit.sh runs `make test`.
#
# Every tests/ folder runs with unittest, from its parent folder, because the
# tests import modules relative to it. The skip needs pytest and a live
# PostgreSQL database; database-hygiene-ci.yml runs that one.

PYTHON ?= python3
SKIP   := projects/BOOK-VACUA/ci_reporting/system_hygiene

.PHONY: test
test:
	@set -e; \
	for d in $$(find . -type d -name tests -not -path "./.git/*" -not -path "./.venv/*" \
	              -not -path "*/node_modules/*" | sed "s|^\./||; s|/tests$$||"); do \
	  [ -n "$$d" ] || d=.; \
	  case " $(SKIP) " in *" $$d "*) echo "make test: skip $$d (needs pytest and PostgreSQL)"; continue ;; esac; \
	  ( cd "$$d" && $(PYTHON) -m unittest discover -s tests ); \
	done
