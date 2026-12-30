#!/usr/bin/env bash
# build_release_assets.sh — release pipeline step 6: build the three release
# assets (<tag>.zip + <tag>.zip.sha256 + <tag>.digest-manifest.json) from the
# prepared payload, per the frozen contract gcw.digest-manifest/1
# (schemas/digest-manifest-v1.md §1).
#
#   step 6a: build_release_zip.py        — deterministic zip (sorted entries,
#            fixed mtime = commit time, or GCW_SOURCE_DATE_EPOCH override for
#            fixture runs whose commit is not resolvable in git);
#   step 6b: generate_digest_manifest.py — the digest manifest + sidecar
#            (engine-of-the-payload digests, canon pins, generator stamp
#            from the released installer.lock.GENERATOR).
#
# Ordering contract: runs strictly AFTER step 4 (secret-scan) — the marker
# written by the orchestrator is mandatory.
#
# Usage:
#   build_release_assets.sh --payload <dir> --out <dir> --tag <tag> --commit <40-hex-sha>
#                          [--chain-from <previous-manifest>]
#                          [--chain-previous-tag <tag>] [--chain-repo <OWNER/NAME>]
#
# Chain provenance is forwarded verbatim to generate_digest_manifest.py:
#   --chain-from <file>         local copy of the PREVIOUS release manifest
#                               (previous tag derived from the file unless
#                               --chain-previous-tag labels it);
#   --chain-previous-tag <tag>  alone: REST fetch of the previous manifest
#                               (needs a release token; see README);
#   --chain-repo <OWNER/NAME>   repo for that fetch (default GCW_RELEASE_REPO).
# Without chain arguments the manifest carries chain = nulls (first asset
# release). The wrapper used to reject these arguments, so a chained
# manifest could only be built by bypassing it.
#
# Fail-loud: refuses to overwrite existing artifacts; non-zero on any error.

set -euo pipefail

usage() {
  echo "usage: $0 --payload <dir> --out <dir> --tag <tag> --commit <sha>" \
       "[--chain-from <file>] [--chain-previous-tag <tag>] [--chain-repo <OWNER/NAME>]" >&2
  exit 2
}

PAYLOAD=""; OUT=""; TAG=""; COMMIT=""
CHAIN_FROM=""; CHAIN_PREVIOUS_TAG=""; CHAIN_REPO=""
while [ $# -gt 0 ]; do
  case "$1" in
    --payload) PAYLOAD="${2:-}"; shift 2 ;;
    --out) OUT="${2:-}"; shift 2 ;;
    --tag) TAG="${2:-}"; shift 2 ;;
    --commit) COMMIT="${2:-}"; shift 2 ;;
    --chain-from) CHAIN_FROM="${2:-}"; shift 2 ;;
    --chain-previous-tag) CHAIN_PREVIOUS_TAG="${2:-}"; shift 2 ;;
    --chain-repo) CHAIN_REPO="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$PAYLOAD" ] && [ -n "$OUT" ] && [ -n "$TAG" ] && [ -n "$COMMIT" ] || usage

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

[ -d "$PAYLOAD" ] || die "payload dir missing: ${PAYLOAD}"

# Chain arguments are validated BEFORE anything is built: the zip (6a) is
# written first and a later refusal would leave it behind in --out, where
# it blocks the re-run ("refusing to overwrite existing artifact").
CHAIN_ARGS=()
if [ -n "$CHAIN_FROM" ]; then
  [ -f "$CHAIN_FROM" ] || die "--chain-from: previous manifest not found: ${CHAIN_FROM}"
  CHAIN_ARGS+=(--chain-from "$CHAIN_FROM")
fi
if [ -n "$CHAIN_PREVIOUS_TAG" ]; then
  # same shape the manifest's own tag must have (release_assets.TAG_RE)
  [[ "$CHAIN_PREVIOUS_TAG" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] \
    || die "--chain-previous-tag: malformed tag: ${CHAIN_PREVIOUS_TAG}"
  CHAIN_ARGS+=(--chain-previous-tag "$CHAIN_PREVIOUS_TAG")
fi
if [ -n "$CHAIN_REPO" ]; then
  [[ "$CHAIN_REPO" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] \
    || die "--chain-repo: expected OWNER/NAME, got: ${CHAIN_REPO}"
  CHAIN_ARGS+=(--chain-repo "$CHAIN_REPO")
fi

# Ordering guard: step 4 must have left its marker in the payload staging
# area (written by release_job.sh). Standalone runs may bypass with
# GCW_ALLOW_UNSCANNED=1 — that is a DEV escape hatch, never used by the job.
if [ "${GCW_ALLOW_UNSCANNED:-0}" != "1" ] && [ ! -f "${PAYLOAD}/.release-scan-done" ]; then
  die "ordering violation: no secret-scan marker in payload (gate 4 must run BEFORE zip build)"
fi

gate_start "6/build-assets" "deterministic zip + frozen digest manifest for ${TAG}"
rm -f "${PAYLOAD}/.release-scan-done"  # marker never enters artifacts

require_bin python3

EPOCH_ARGS=()
if [ -n "${GCW_SOURCE_DATE_EPOCH:-}" ]; then
  EPOCH_ARGS=(--source-date-epoch "${GCW_SOURCE_DATE_EPOCH}")
fi

python3 -I "${LIB_DIR}/build_release_zip.py" \
  --payload "$PAYLOAD" \
  --out "$OUT" \
  --tag "$TAG" \
  --commit "$COMMIT" \
  "${EPOCH_ARGS[@]}"

# the epoch override rides to the manifest too (defect #8): created_at is
# pinned to the SAME epoch as the zip's fixed mtime — one payload+commit
# rebuilds both artifacts byte-identically, retry attaches read SKIP.
python3 -I "${LIB_DIR}/generate_digest_manifest.py" \
  --payload "$PAYLOAD" \
  --zip "${OUT}/${TAG}.zip" \
  --out-dir "$OUT" \
  --tag "$TAG" \
  --commit "$COMMIT" \
  "${EPOCH_ARGS[@]}" \
  "${CHAIN_ARGS[@]}"

for f in "${OUT}/${TAG}.zip" "${OUT}/${TAG}.zip.sha256" "${OUT}/${TAG}.digest-manifest.json"; do
  [ -s "$f" ] || die "artifact missing/empty after build: ${f}"
done
gate_pass "6/build-assets"
