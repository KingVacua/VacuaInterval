#!/bin/sh
# Canon gate. It checks the commits a push sends, not the files on disk.
#
# Called by hooks/pre-push-chain.sh. Run it on its own with:
#   echo | bridge/tools/pre_push_canon.sh        # checks HEAD
#   echo "refs/heads/main $(git rev-parse HEAD) refs/heads/main $(git rev-parse HEAD)" \
#     | bridge/tools/pre_push_canon.sh           # checks one commit
# Break-glass for a whole push: git push --no-verify
set -u

command -v python3 >/dev/null || {
  echo "canon gate: python3 not found." >&2
  exit 1
}

root=$(git rev-parse --show-toplevel) || exit 1
cd "$root" || exit 1

# stdin holds one line per ref: <local ref> <local sha> <remote ref> <remote sha>.
zero=0000000000000000000000000000000000000000
shas=""
if [ ! -t 0 ]; then
  shas=$(while read -r _ local_sha _ _; do
    if [ "$local_sha" != "$zero" ]; then
      echo "$local_sha"
    fi
  done)
fi
[ -n "$shas" ] || shas=$(git rev-parse --verify HEAD)

for sha in $shas; do
  if ! python3 bridge/tools/canon_bridge.py --ledger bridge/tools/ledger.json \
      verify --ref "$sha"; then
    echo "canon gate: push stopped at $sha. Lock a new revision, commit the ledger, then push again." >&2
    exit 1
  fi
done
