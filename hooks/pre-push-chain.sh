#!/usr/bin/env bash
#
# One pre-push hook for this repository: the audit gates, then the canon gate.
#
# Install it in a clone:
#   cp hooks/pre-push-chain.sh .git/hooks/pre-push && chmod +x .git/hooks/pre-push
# Run the same gates now, with no push:
#   bash hooks/pre-push-chain.sh --check
# Break-glass for one push: git push --no-verify
set -uo pipefail

root="$(git rev-parse --show-toplevel)" || exit 1
cd "$root" || exit 1

tmp="$(mktemp "${TMPDIR:-/tmp}/pre-push.XXXXXX")" || exit 1
trap 'rm -f "$tmp"' EXIT

status=0
if [ "${1:-}" = "--check" ]; then
  : > "$tmp"
  bash hooks/pre-push-audit.sh --check || status=1
  bash bridge/tools/pre_push_canon.sh < /dev/null || status=1
else
  cat > "$tmp"
  bash hooks/pre-push-audit.sh < "$tmp" || status=1
  bash bridge/tools/pre_push_canon.sh < "$tmp" || status=1
fi
exit "$status"
