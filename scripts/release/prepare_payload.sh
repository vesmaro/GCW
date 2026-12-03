#!/usr/bin/env bash
# prepare_payload.sh — release pipeline step 0: export the release payload
# from the PINNED commit (git archive — dirty worktree never leaks into a
# release) and cut it to the RATIFIED composition (scripts/release/
# release-content.txt allowlist; TL verdict 2026-11-24).
#
# Composition guards (fail-loud, after the cut):
#   - canon/registry.md + canon/manifest.json MUST be present (a release
#     without its canon epoch is not shippable — spec §1);
#   - installer/__init__.py MUST be present (the manifest's digest
#     authority ships in the release itself);
#   - NO skills-canonical/, NO plugins/*/skills, NO plugins/*/agents
#     (legacy duplicate carriers are excluded by the TL verdict).
#
# Usage: prepare_payload.sh --commit <sha> --out <dir>
#        [--content-file <allowlist>] (default scripts/release/release-content.txt)
#        [--repo <path>] (default: this checkout; tests pin fixture repos)

set -euo pipefail

usage() { echo "usage: $0 --commit <sha> --out <dir> [--content-file <file>] [--repo <path>]" >&2; exit 2; }

COMMIT=""; OUT=""; CONTENT_FILE=""; REPO_ARG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --commit) COMMIT="${2:-}"; shift 2 ;;
    --out) OUT="${2:-}"; shift 2 ;;
    --content-file) CONTENT_FILE="${2:-}"; shift 2 ;;
    --repo) REPO_ARG="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$COMMIT" ] && [ -n "$OUT" ] || usage

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

REPO_ROOT="${REPO_ARG:-$(cd "${LIB_DIR}/../.." && pwd)}"
[ -d "$REPO_ROOT" ] || die "repo dir missing: ${REPO_ROOT}"
CONTENT_FILE="${CONTENT_FILE:-${LIB_DIR}/release-content.txt}"
[ -f "$CONTENT_FILE" ] || die "composition allowlist missing: ${CONTENT_FILE}"

git -C "$REPO_ROOT" cat-file -e "${COMMIT}^{commit}" 2>/dev/null \
  || die "commit not found in repo: ${COMMIT}"
mkdir -p "$OUT"

# Extract the pinned tree, then cut to the ratified composition
# (no dirty-worktree leakage; the allowlist is the single knob).
_log "step 0: extracting pinned tree ${COMMIT}"
git -C "$REPO_ROOT" archive --format=tar "$COMMIT" | tar -xf - -C "$OUT"

KEEP=()
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  KEEP+=("$line")
done < "$CONTENT_FILE"
[ "${#KEEP[@]}" -gt 0 ] || die "composition allowlist is empty: ${CONTENT_FILE}"

_log "step 0: cutting to the ratified composition (${#KEEP[@]} top-level keeps)"
for entry in "$OUT"/* "$OUT"/.[!.]*; do
  [ -e "$entry" ] || continue
  base="$(basename "$entry")"
  keep=no
  for k in "${KEEP[@]}"; do
    [ "$base" = "$k" ] && { keep=yes; break; }
  done
  [ "$keep" = yes ] || rm -rf -- "${entry}"
done

# Legacy duplicate carriers inside a kept prefix (TL verdict: excluded).
rm -rf -- "$OUT"/plugins/*/skills "$OUT"/plugins/*/agents "$OUT"/skills-canonical

# Composition guards — fail loud before any downstream gate runs.
[ -f "$OUT/canon/registry.md" ] || die "composition violation: canon/registry.md missing from payload"
[ -f "$OUT/canon/manifest.json" ] || die "composition violation: canon/manifest.json missing from payload"
[ -f "$OUT/installer/__init__.py" ] || die "composition violation: installer/ package missing from payload"
if compgen -G "$OUT/skills-canonical*" > /dev/null; then
  die "composition violation: skills-canonical/ present (excluded by the TL verdict)"
fi
for legacy in "$OUT"/plugins/*/skills "$OUT"/plugins/*/agents; do
  [ -e "$legacy" ] && die "composition violation: legacy carrier present: ${legacy}"
done

n_files="$(find "$OUT" -type f | wc -l)"
echo "[release-job] step 0: payload prepared from ${COMMIT} into ${OUT} (${n_files} files)" >&2  # log → stderr
