#!/usr/bin/env bash
# Deploy the bridge for real. Write mode is the default: the script adds --broadcast.
# Pass --dry-run to simulate, and no transaction is sent.
set -euo pipefail

cd "$(dirname "$0")"

UINT48_MAX=281474976710655
MIN_ADMIN_DELAY=172800   # 2 days

usage() {
    echo "usage: ./deploy.sh source|destination [--dry-run] [--yes]" >&2
    exit 2
}

[ $# -ge 1 ] || usage
leg=$1
shift

dry=0
skip_prompt=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) dry=1 ;;
        --yes) skip_prompt=1 ;;
        *) usage ;;
    esac
done

case "$leg" in
    source)
        rpc_var=ETH_RPC
        func=deploySource
        chain_id=1
        extra=(CANONICAL_TOKEN)
        ;;
    destination)
        rpc_var=ARB_RPC
        func=deployDestination
        chain_id=42161
        extra=(WRAPPED_NAME WRAPPED_SYMBOL WRAPPED_DECIMALS)
        ;;
    *) usage ;;
esac

required=(VALIDATORS THRESHOLD ADMIN_MULTISIG ADMIN_DELAY PAUSER REMOTE_CHAIN_ID
          RATE_CAPACITY RATE_WINDOW "$rpc_var" "${extra[@]}")
missing=()
for name in "${required[@]}"; do
    [ -n "${!name:-}" ] || missing+=("$name")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "missing env: ${missing[*]}" >&2
    exit 1
fi

# ADMIN_DELAY must survive the uint48 cast in Deploy.s.sol and must give an
# admin hand-over time to be seen.
case "$ADMIN_DELAY" in
    *[!0-9]*)
        echo "ADMIN_DELAY must be a whole number of seconds" >&2
        exit 1
        ;;
esac
if [ "${#ADMIN_DELAY}" -gt 15 ]; then
    echo "ADMIN_DELAY must fit uint48 (max $UINT48_MAX)" >&2
    exit 1
fi
delay=$((10#$ADMIN_DELAY))
if [ "$delay" -lt "$MIN_ADMIN_DELAY" ]; then
    echo "ADMIN_DELAY must be at least $MIN_ADMIN_DELAY seconds (2 days)" >&2
    exit 1
fi
if [ "$delay" -gt "$UINT48_MAX" ]; then
    echo "ADMIN_DELAY must fit uint48 (max $UINT48_MAX)" >&2
    exit 1
fi

# The RPC must be the chain this leg belongs to, or the deployment lands on the
# wrong network and the one-time remote binding cannot be undone.
if ! command -v cast >/dev/null 2>&1; then
    echo "cast not found; install Foundry to check the chain id" >&2
    exit 1
fi
if ! actual=$(cast chain-id --rpc-url "${!rpc_var}"); then
    echo "cannot read the chain id from $rpc_var" >&2
    exit 1
fi
if [ "$actual" != "$chain_id" ]; then
    echo "$rpc_var points at chain $actual; $leg must run on chain $chain_id" >&2
    exit 1
fi

cmd=(forge script script/Deploy.s.sol --sig "$func()" --rpc-url "${!rpc_var}"
     --account "${DEPLOY_ACCOUNT:-deployer}")
if [ "$dry" -eq 1 ]; then
    cmd+=(--dry-run)
else
    cmd+=(--broadcast)
fi

echo "+ ${cmd[*]}"

# Real transactions need a human at the keyboard, unless --yes is given.
if [ "$dry" -eq 0 ] && [ "$skip_prompt" -eq 0 ]; then
    if [ ! -t 0 ]; then
        echo "no terminal to confirm on; pass --yes to broadcast" >&2
        exit 1
    fi
    printf "Type 'broadcast' to send these transactions on chain %s: " "$chain_id" >&2
    read -r answer
    if [ "$answer" != "broadcast" ]; then
        echo "not confirmed; nothing sent" >&2
        exit 1
    fi
fi

exec "${cmd[@]}"
