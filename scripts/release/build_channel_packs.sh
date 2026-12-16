#!/usr/bin/env bash
# build_channel_packs.sh — release job step 6d (sync-automation S2, gate P1).
#
# Builds + validates BOTH channel packs (zcode, vscode) from the PINNED
# release commit. Deterministic, offline, publishes NOTHING — the publish
# half of the stage is step 10, strictly after the step 9 verdicts (P1:
# the marketplace must never see a pack of a release whose object is not
# complete per CR-020).
#
# Why a second archive: the release payload (release-content.txt KEEP
# slice) strips plugins/*/skills and integrations/ — two of the trees the
# packs are built from (the FC-7 finding). The pack source is therefore
# cut straight from `git archive $COMMIT` with its own allowlist below;
# a dirty worktree cannot leak (the same discipline as step 0), and the
# archive of a fixed commit is content-fixed (byte-stable input).
#
# Same-commit rule (spec §9, the digest-contour discipline): the packs are
# built BY THE ENGINE IN THE ARCHIVE — PYTHONPATH points at the cut tree
# and both --int-dir template dirs live inside it, so the pack bytes are
# reproducible from the commit itself, never from whatever checkout runs
# the job. The builders run with -B (no bytecode in the cut tree — the
# staging-stays-pristine doctrine).
#
# Usage:
#   build_channel_packs.sh --commit <sha> --out <dir>
# Outputs (under --out):
#   src/                      the pack-source archive cut
#   dist-zcode/               the zcode instance (builder output)
#   marketplace-fragment.json the zcode fragment for the S2 marketplace merge
#   dist-vscode/              the vscode marketplace dist

set -euo pipefail

usage() { echo "usage: $0 --commit <sha> --out <dir>" >&2; exit 2; }

COMMIT=""; OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --commit) COMMIT="${2:-}"; shift 2 ;;
    --out) OUT="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$COMMIT" ] && [ -n "$OUT" ] || usage

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

REPO_ROOT="$(cd "${LIB_DIR}/../.." && pwd)"
SRC="${OUT}/src"
mkdir -p "$SRC"

gate_start "6d/pack-build" \
  "channel packs: archive cut @ ${COMMIT:0:12} + build + validate (offline)"

# ── the pack-source allowlist ────────────────────────────────────────────────
# A superset of both builders' preflights (zcode: agents/plugins/
# tool-profiles.yaml/CHANGELOG/LICENSE + integrations/zcode-plugin; vscode:
# the same plus models.yaml, docs/en/third-party-credits.md and
# integrations/vscode-plugin) PLUS installer/ — the engine that builds the
# packs comes from the same commit (same-commit rule). `git archive` never
# carries .git; anything outside the list is not cut.
git -C "$REPO_ROOT" archive "$COMMIT" -- \
  agents plugins docs integrations installer models.yaml tool-profiles.yaml \
  CHANGELOG.md LICENSE | tar -x -C "$SRC"

[ -d "${SRC}/installer" ] \
  || die "pack source lacks installer/ — the packs must be built by the commit's own engine (same-commit rule)"
[ -d "${SRC}/integrations/zcode-plugin/templates" ] \
  || die "pack source lacks integrations/zcode-plugin/templates — the zcode dist cannot render"
[ -f "${SRC}/integrations/vscode-plugin/templates/marketplace-README.md" ] \
  || die "pack source lacks integrations/vscode-plugin/templates — the vscode dist cannot render"

# The builders import PyYAML and refuse fail-closed without it (divergence
# #2 — a pre-publish gate must not degrade); everything else is stdlib.
# -B: no bytecode writes into the cut tree.
export PYTHONPATH="$SRC${PYTHONPATH:+:$PYTHONPATH}"
python3 -B -m installer.zcode_plugin_build build \
  --src "$SRC" --out "${OUT}/dist-zcode" \
  --int-dir "${SRC}/integrations/zcode-plugin" \
  --fragment-out "${OUT}/marketplace-fragment.json"
python3 -B -m installer.zcode_plugin_build validate \
  --dist "${OUT}/dist-zcode" --src "$SRC" \
  --fragment "${OUT}/marketplace-fragment.json"
python3 -B -m installer.vscode_plugin_build build \
  --src "$SRC" --out "${OUT}/dist-vscode" \
  --int-dir "${SRC}/integrations/vscode-plugin"
python3 -B "${SRC}/integrations/vscode-plugin/validate.py" \
  "${OUT}/dist-vscode" --src "$SRC"

gate_pass "6d/pack-build"
_log "channel packs ready: dist-zcode + dist-vscode + marketplace-fragment.json under ${OUT}"
