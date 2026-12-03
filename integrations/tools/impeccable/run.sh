#!/usr/bin/env bash
# Advisory pre-pass wrapper around the pbakaus/impeccable design detector.
# Standalone owner command AND the mechanical step of the frontend visual
# acceptance loop (see README.md here; wiring recorded in TRIAL.md).
#
# Contract (per TRIAL.md, 2026-09-30):
#   - NEVER trust the exit code: rc 0 can coexist with a needs-work page
#     (trial run B: 0 findings on a catastrophic layout) and rc 2 can fire
#     on a ship-grade page (run C). Findings JSON is the only signal.
#   - The 3 style-noise rules (overused-font / icon-tile-stack /
#     kicker-above-heading) are suppressed via this dir's
#     .impeccable/config.json (config discovery is cwd-based — verified
#     empirically, so the wrapper cds here and passes absolute paths).
#
# Usage:
#   run.sh <file-or-dir-or-url> [--viewport WxH] [more targets...]
# Env:
#   CHROME_PATH — browser binary for URL scans only (file scans are offline);
#     on this host: ~/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome
# Output: compact findings table (severity, rule, snippet) on stdout; the
#   full JSON is preserved in .last-findings.json next to this script for
#   downstream parsing. Scan failure / missing binary reports honestly
#   and exits nonzero (3 = unprovisioned, 4 = unparseable JSON).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HERE/impeccable"

if [ ! -x "$BIN" ]; then
    echo "advisory pre-pass unavailable: binary not provisioned — run $HERE/provision.sh" >&2
    exit 3
fi

if [ $# -lt 1 ]; then
    echo "usage: run.sh <file|dir|url> [--viewport WxH] [more targets...]" >&2
    exit 3
fi

# Rebuild args: absolutize existing filesystem targets (config discovery is
# cwd-based, so we cd below), pass options/URLs through unchanged.
TARGETS=()
needs_value=0
for arg in "$@"; do
    if [ "$needs_value" = 1 ]; then
        TARGETS+=("$arg")
        needs_value=0
        continue
    fi
    case "$arg" in
        --viewport|--scope)
            TARGETS+=("$arg"); needs_value=1 ;;
        --*)
            TARGETS+=("$arg") ;;
        *)
            if [ -e "$arg" ]; then
                TARGETS+=("$(readlink -f "$arg")")
            else
                TARGETS+=("$arg")  # URLs and unreachable paths pass through
            fi ;;
    esac
done

cd "$HERE"
# rc: 0 = no primary findings, 1 = target unscanable, 2 = primary findings.
# Deliberately NOT branched on: findings JSON is the only trusted signal.
set +e
"$BIN" detect "${TARGETS[@]}" --json >"$HERE/.last-findings.json" 2>"$HERE/.last-report.txt"
RC=$?
set -e

RC="$RC" python3 - <<'PYEOF'
import json, os, sys
rc = os.environ.get("RC", "?")
try:
    with open(".last-findings.json") as fh:
        data = json.load(fh)
except Exception as e:
    print(f"SCAN ERROR (rc={rc}): findings JSON unparseable: {e}", file=sys.stderr)
    print(f"detector stderr preserved in .last-report.txt", file=sys.stderr)
    sys.exit(4)
findings = data.get("findings", data) if isinstance(data, dict) else data
if not isinstance(findings, list):
    print(f"SCAN ERROR (rc={rc}): unexpected JSON shape", file=sys.stderr)
    sys.exit(4)
print(f"impeccable advisory pre-pass — rc={rc} (informational, never trusted), {len(findings)} findings")
print(f"{'severity':<10} {'rule':<24} element/snippet")
for f in findings:
    sev = f.get("severity", "?")
    rule = f.get("antipattern", f.get("name", "?"))
    snip = " ".join(str(f.get("snippet", "")).split())[:100]
    print(f"{sev:<10} {rule:<24} {snip}")
if not findings:
    print("no mechanical findings — NOT a quality verdict (trial: tool is blind to layout geometry/composition)")
PYEOF