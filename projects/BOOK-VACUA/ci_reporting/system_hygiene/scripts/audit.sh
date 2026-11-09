#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${DB_HYGIENE_PYTHON:=/opt/db-hygiene/venv/bin/python}"
: "${DB_HYGIENE_REPORT_DIR:=/var/lib/db-hygiene/reports/manual}"
mkdir -p "${DB_HYGIENE_REPORT_DIR}"
exec 9>/var/lib/db-hygiene/audit.lock
flock -n 9 || exit 3
unset ALLOW_INGRESS_TEST_DDL
status=0
"${DB_HYGIENE_PYTHON}" -m db_hygiene.core inventory --fail-on-findings \
  --report "${DB_HYGIENE_REPORT_DIR}/inventory.json" || status=$?
if [[ "$status" -eq 0 || "$status" -eq 2 ]]; then
  "${DB_HYGIENE_PYTHON}" -m db_hygiene.core plan \
    --report "${DB_HYGIENE_REPORT_DIR}/plan.json" || exit $?
fi
exit "$status"
