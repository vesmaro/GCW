#!/usr/bin/env bash
# secret_scan.sh — release pipeline step 4, BLOCKING GATE (fail-loud).
# Gate contract: secret-scan runs BEFORE the zip build (GWS proposal §3) —
# no secret-bearing byte may ever enter a release artifact.
#
# Scope: the PAYLOAD directory (the bytes that go into the release zip),
# NOT the whole dev tree — tests/fixtures in the repo legitimately carry
# fake keys; the release payload must not.
#
# Scanner: gitleaks pinned by version + sha256 (scripts/release/pins.env);
# bootstrap is checksum-verified; findings are ALWAYS --redact'ed so no
# secret value can leak into job logs (sensitive-data canon).
#
# Usage: secret_scan.sh --path <payload-dir> [--gate-id <id>]
# Exit:  0 = no leaks found; 1 = gate FAIL (leaks or scanner error).
# --gate-id renames the gate in the job log (default "4/secret-scan") —
# the step-10 FC-7 legs (sync-automation S2) scan the channel-pack byte
# sets with their own gate ids and share this pinned bootstrap unchanged.

set -euo pipefail

usage() { echo "usage: $0 --path <payload-dir> [--gate-id <id>]" >&2; exit 2; }

PAYLOAD_DIR=""
GATE_ID="4/secret-scan"
while [ $# -gt 0 ]; do
  case "$1" in
    --path) PAYLOAD_DIR="${2:-}"; shift 2 ;;
    --gate-id) GATE_ID="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$PAYLOAD_DIR" ] && [ -d "$PAYLOAD_DIR" ] || usage
[ -n "$GATE_ID" ] || usage

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

REPO_ROOT="$(cd "${LIB_DIR}/../.." && pwd)"
# The scanner config lives in the SRE-owned .ci/ of the job workspace;
# GCW_GITLEAKS_CONFIG overrides for local fixture runs against a config
# from another checkout (read-only use — the file is never modified).
GITLEAKS_CONFIG="${GCW_GITLEAKS_CONFIG:-${REPO_ROOT}/.ci/gitleaks.toml}"
[ -f "$GITLEAKS_CONFIG" ] || die "scanner config missing: ${GITLEAKS_CONFIG} (set GCW_GITLEAKS_CONFIG for local runs)"

gate_start "${GATE_ID}" \
  "gitleaks v${GITLEAKS_VERSION} (pinned) over ${PAYLOAD_DIR}"

# Staging is trap-cleaned on exit (registered in THIS shell — the
# `X="$(tmpdir_make)"` form loses the registration in the subshell).
tmpdir_make STAGING
GITLEAKS_BIN="$(bootstrap_gitleaks "$STAGING")"

REPORT="${STAGING}/gitleaks-report.json"
set +e
"$GITLEAKS_BIN" dir \
  --config "$GITLEAKS_CONFIG" \
  --redact \
  --report-path "$REPORT" \
  --no-banner \
  "$PAYLOAD_DIR"
rc=$?
set -e

case "$rc" in
  0)
    gate_pass "${GATE_ID}"
    exit 0
    ;;
  1)
    # Findings exist. The staging dir (and with it the report file) is
    # cleaned on exit, so the diagnostic must reach the job log HERE.
    # The report is --redact'ed by gitleaks (no secret values by scanner
    # contract); only rule id, file and line are printed — never a match.
    set +e
    n="$(python3 -I - "$REPORT" <<'PY'
import json, sys
try:
    with open(sys.argv[1]) as f:
        data = json.load(f)
except Exception as e:  # noqa: BLE001 — count is best-effort, the verdict is not
    print("?")
    print(f"secret-scan: report unreadable ({type(e).__name__})", file=sys.stderr)
else:
    findings = data if isinstance(data, list) else []
    print(len(findings) if isinstance(data, list) else "?")
    print(f"secret-scan: {len(findings)} finding(s), redacted (rule / file:line):", file=sys.stderr)
    for item in findings:
        print(f"  - {item.get('RuleID', '?')}  {item.get('File', '?')}:{item.get('StartLine', '?')}",
              file=sys.stderr)
PY
)"
    set -e
    gate_fail "${GATE_ID}" \
      "leaks detected: ${n} finding(s); redacted rule/file/line list above — fix before any publish"
    ;;
  *)
    gate_fail "${GATE_ID}" "scanner error rc=${rc} — fail-loud, no artifacts produced"
    ;;
esac
