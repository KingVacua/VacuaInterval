#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
command -v gh >/dev/null || { echo 'Install GitHub CLI from cli.github.com first.'; exit 1; }
exec python3 setup_tool.py
