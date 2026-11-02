#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
set -a
source /etc/db-hygiene/audit.env
set +a
export DB_HYGIENE_REPORT_DIR="/var/lib/db-hygiene/reports/$(date -u +%Y%m%dT%H%M%SZ)-$$"
exec /bin/bash /opt/db-hygiene/scripts/audit.sh
