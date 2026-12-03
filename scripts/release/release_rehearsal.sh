#!/usr/bin/env bash
# release_rehearsal.sh — release pipeline step 7, BLOCKING GATE (fail-loud).
# Gate contract (GWS proposal §3): rehearse the digest contour on the OWN
# release zip BEFORE attach — verify clean, then PROVE tamper detection with
# negative tests. The gate is green only when:
#   the frozen verification flow (schema → zip byte gate → sidecar
#   agreement → guarded unpack → §1.3 field-by-field against the unpacked
#   tree, digests computed by the released engine) accepts the clean assets,
#   AND N1 (zip byte flip) is REFUSED,
#   AND N2 (manifest component digest flip) is REFUSED.
# A rehearsal where tampering is NOT caught fails the pipeline — that is the
# point of the negative leg (proves the detector, not just the happy path).
#
# Usage:
#   release_rehearsal.sh --zip <path|url> --assets-dir <dir> --tag <tag>
# In the real run --zip is the draft release download URL; in fixture runs
# it is a local path. Both legs run the SAME verifier
# (validate_digest_manifest.py), which drives the frozen contract checks.
#
# Deep mode (producer-local, the full rehearsal including the payload-flip
# leg N3): run rehearse_digest_contour.py directly with --payload — it
# builds the assets itself and proves every leg of the contour.

set -euo pipefail

usage() { echo "usage: $0 --zip <path|url> --assets-dir <dir> --tag <tag>" >&2; exit 2; }

ZIP_SRC=""; ASSETS_DIR=""; TAG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --zip) ZIP_SRC="${2:-}"; shift 2 ;;
    --assets-dir) ASSETS_DIR="${2:-}"; shift 2 ;;
    --tag) TAG="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$ZIP_SRC" ] && [ -n "$ASSETS_DIR" ] && [ -n "$TAG" ] || usage

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

require_bin python3
ZIP_NAME="${TAG}.zip"
MANIFEST="${ASSETS_DIR}/${TAG}.digest-manifest.json"
SHA_FILE="${ASSETS_DIR}/${ZIP_NAME}.sha256"
[ -f "$MANIFEST" ] || die "digest manifest not found in ${ASSETS_DIR} (want ${TAG}.digest-manifest.json)"
[ -f "$SHA_FILE" ] || die ".sha256 sidecar not found in ${ASSETS_DIR} (want ${ZIP_NAME}.sha256)"

tmpdir_make WORK   # registered in this shell; cleaned by the lib's EXIT trap
ZIP_PATH="${WORK}/${ZIP_NAME}"
VERIFY=(python3 -I "${LIB_DIR}/validate_digest_manifest.py")

gate_start "7/rehearsal" "frozen verification flow + negative tamper tests (source: ${ZIP_SRC})"

# ── obtain the zip (download path is part of the rehearsal) ─────────────────
case "$ZIP_SRC" in
  http://*|https://*)
    curl -fsSL --retry 3 --retry-delay 2 -o "$ZIP_PATH" "$ZIP_SRC" \
      || gate_fail "7/rehearsal" "zip download failed from release URL"
    _log "zip downloaded ($(stat -c%s "$ZIP_PATH") bytes)"
    ;;
  *)
    [ -f "$ZIP_SRC" ] || gate_fail "7/rehearsal" "local zip not found: ${ZIP_SRC}"
    cp -- "$ZIP_SRC" "$ZIP_PATH"
    ;;
esac

# ── clean leg: the frozen contour must verify ────────────────────────────────
if ! "${VERIFY[@]}" --manifest "$MANIFEST" --zip "$ZIP_PATH" --sha-file "$SHA_FILE" \
      --expected-tag "$TAG" >/dev/null; then
  gate_fail "7/rehearsal" "clean contour FAILED verification — release assets are not self-consistent"
fi
_log "clean leg: schema + zip byte gate + sidecar agreement + unpack guards + §1.3 match + canon pins all green"

# ── negative leg N1: flip one zip byte → verifier MUST refuse ───────────────
T1="${WORK}/tampered.zip"
cp -- "$ZIP_PATH" "$T1"
python3 -I - "$T1" <<'PY'
import sys
p = sys.argv[1]
with open(p, "r+b") as f:
    size = f.seek(0, 2)
    f.seek(size // 2)          # mid-file byte flip
    b = f.read(1)
    f.seek(size // 2)
    f.write(bytes([b[0] ^ 0x01]))
PY
set +e
"${VERIFY[@]}" --manifest "$MANIFEST" --zip "$T1" --sha-file "$SHA_FILE" \
  --expected-tag "$TAG" >/dev/null 2>&1
rc_n1=$?
set -e
[ "$rc_n1" -ne 0 ] || gate_fail "7/rehearsal" \
  "NEGATIVE TEST N1 FAILED: tampered zip was ACCEPTED — digest detector is broken"
_log "negative leg N1: zip byte flip REFUSED as expected"

# ── negative leg N2: flip one manifest component digest → MUST refuse ───────
T2_MAN="${WORK}/${TAG}.digest-manifest.json"
python3 -I - "$MANIFEST" "$T2_MAN" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
comps = m.get("components", [])
if not comps:
    sys.exit("no components to tamper")
d = comps[0]["digest"]
comps[0]["digest"] = "sha256:" + ("0" if d[7] != "0" else "1") + d[8:]
with open(sys.argv[2], "w") as f:
    json.dump(m, f, indent=2)
PY
set +e
"${VERIFY[@]}" --manifest "$T2_MAN" --zip "$ZIP_PATH" --sha-file "$SHA_FILE" \
  --expected-tag "$TAG" >/dev/null 2>&1
rc_n2=$?
set -e
[ "$rc_n2" -ne 0 ] || gate_fail "7/rehearsal" \
  "NEGATIVE TEST N2 FAILED: tampered manifest was ACCEPTED — contour detector is broken"
_log "negative leg N2: manifest component digest flip REFUSED as expected"

gate_pass "7/rehearsal"
_log "rehearsal summary: clean OK, N1 caught, N2 caught"
