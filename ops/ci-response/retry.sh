#!/usr/bin/env bash
set -euo pipefail
[[ "${1:-}" == '--' ]] || exit 2
shift
[[ $# -gt 0 ]] || exit 2
dir="${EVIDENCE_DIR:-evidence}"
mkdir -p "$dir"
allowed=",${TRANSIENT_EXIT_CODES:-},"
[[ "$allowed" =~ ^,[0-9,]*,$ ]] || exit 2
for attempt in 1 2; do
  set +e
  "$@" > "$dir/attempt-$attempt.log" 2>&1
  rc=$?
  set -e
  printf '{"attempt":%s,"exit_code":%s}\n' "$attempt" "$rc" >> "$dir/outcomes.jsonl"
  if (( rc == 0 )); then
    if (( attempt == 2 )); then printf 'retry-recovered\n' > "$dir/flake-candidate.txt"; fi
    exit 0
  fi
  if (( attempt == 2 )); then exit "$rc"; fi
  [[ "$allowed" == *",$rc,"* ]] || exit "$rc"
  sleep "${RETRY_DELAY_SECONDS:-10}"
done
