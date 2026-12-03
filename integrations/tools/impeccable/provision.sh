#!/usr/bin/env bash
# Provision the pbakaus/impeccable detector binary (engine v0.1.8) into this
# directory. The binary is NOT committed to VCS (18.4 MB single file; repo
# convention carries ~280 KB max payloads — see README.md rationale).
#
# Recipe from docs/references/impeccable-cli-trial-2026-10-01/TRIAL.md:
# GitHub releases, static linux-x64 binary, checksummed. Offline for file
# scans; network only needed once during provisioning.
#
# Usage: integrations/tools/impeccable/provision.sh [fallback-path]
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HERE/impeccable"
EXPECTED_SHA="7853508983e8ece3aa8e76f077406e18860aef1773370d57a61f554cd8039102"
DL_URL="https://github.com/pbakaus/impeccable/releases/download/engine-v0.1.8/impeccable-linux-x64"

if [ -x "$BIN" ] && sha256sum "$BIN" | grep -q "$EXPECTED_SHA"; then
    echo "impeccable already provisioned and checksum-OK: $BIN"
    "$BIN" --version 2>&1 | head -1 || true
    exit 0
fi

# Fallback: copy from a known prior location (e.g. the trial workspace)
# before hitting the network.
FALLBACK="${1:-/tmp/impeccable-trial/bin/impeccable}"
if [ -f "$FALLBACK" ] && sha256sum "$FALLBACK" | grep -q "$EXPECTED_SHA"; then
    install -m 0755 "$FALLBACK" "$BIN"
    echo "provisioned from fallback $FALLBACK (sha256 OK)"
    exit 0
fi

curl -fL --retry 2 -o "$BIN" "$DL_URL"
chmod 0755 "$BIN"
if ! sha256sum "$BIN" | grep -q "$EXPECTED_SHA"; then
    rm -f "$BIN"
    echo "FATAL: downloaded binary checksum mismatch (expected $EXPECTED_SHA)" >&2
    exit 1
fi
echo "provisioned from $DL_URL (sha256 OK)"