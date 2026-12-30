#!/usr/bin/env bash
# release_job.sh — Ф3 release pipeline orchestrator (gate contract: GWS
# proposal §3 as relayed in the TL brief; 8 contract steps mapped to
# steps 0-8 here, step 9 closes with post-attach verification).
#
# BLOCKING GATES (fail-loud — any non-zero kills the job, nothing attaches):
#   step 4  secret-scan (BEFORE zip — pinned gitleaks)
#   step 6c the engine FROM the built zip must plan an install (a zip that
#          passes the digest contour is not thereby installable)
#   step 7  digest-contour rehearsal with mandatory negative tamper tests
# Every other step is blocking too (release pipeline, not advisory lint).
# Step 9 (post-attach) repeats the contour on the re-downloaded assets AND
# the engine check: "attached" must mean "installable", not just "intact".
#
# Channel packs (sync-automation S2, gates P1..P10 of the GWS position):
#   step 6d build + validate BOTH channel packs from the pinned commit
#          (offline, right after the digest manifest); step 10 — publish +
#          verify, ONLY with --attach-live and STRICTLY after the step 9
#          verdicts (P1/P2); FC-7 secret scan over the exact pack byte
#          sets immediately before any push. Fixture mode has NO step 10
#          BY DESIGN (a fixture publishes nothing).
#
# DRY-REGISTRATION (TL directive 2026-11-24): the job is NOT wired to any
# trigger; attach defaults to --dry-run; enabling = after TL E2E verdict.
#
# Usage (real):
#   release_job.sh --tag <vX.Y.Z> --commit <sha> --repo <OWNER/NAME>
#                  [--attach-live]        # default attach is dry-run; the
#                                         # channel-packs step 10 shares
#                                         # this one live switch (P2)
#                  [--chain-from <previous-manifest>]
#                  [--chain-previous-tag <tag>] [--chain-repo <OWNER/NAME>]
# Chain arguments build the manifest's chain provenance (forwarded to
# build_release_assets.sh → generate_digest_manifest.py); without them the
# manifest carries chain = nulls. A bare --chain-previous-tag performs a
# REST read of the previous release (needs a release token, see README).
#
# Usage (fixture mini-release, /tmp, publishes NOTHING):
#   release_job.sh --fixture <payload-dir> --tag <tag> --commit <sha>
#                  [--chain-from <file> [--chain-previous-tag <tag>]]
# Usage (sanity, no network):
#   release_job.sh --self-test

set -euo pipefail

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_release.sh
source "${LIB_DIR}/lib_release.sh"

REPO_ROOT="$(cd "${LIB_DIR}/../.." && pwd)"

usage() {
  # The header comment IS the usage text: from line 2 up to (not including)
  # the `set -euo pipefail` line — a fixed line range went stale and printed
  # source lines instead of the usage.
  sed -n '2,/^set -euo pipefail/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//' >&2
  exit 2
}

TAG=""; COMMIT=""; REPO=""; FIXTURE=""; ATTACH_LIVE=0; SELF_TEST=0
CHAIN_FROM=""; CHAIN_PREVIOUS_TAG=""; CHAIN_REPO=""
while [ $# -gt 0 ]; do
  case "$1" in
    --tag) TAG="${2:-}"; shift 2 ;;
    --commit) COMMIT="${2:-}"; shift 2 ;;
    --repo) REPO="${2:-}"; shift 2 ;;
    --fixture) FIXTURE="${2:-}"; shift 2 ;;
    --attach-live) ATTACH_LIVE=1; shift ;;
    --self-test) SELF_TEST=1; shift ;;
    --chain-from) CHAIN_FROM="${2:-}"; shift 2 ;;
    --chain-previous-tag) CHAIN_PREVIOUS_TAG="${2:-}"; shift 2 ;;
    --chain-repo) CHAIN_REPO="${2:-}"; shift 2 ;;
    *) usage ;;
  esac
done

# Chain provenance, validated up-front (step 0 must not run on arguments
# step 6 would refuse) and forwarded verbatim to the build wrapper.
CHAIN_ARGS=()
if [ -n "$CHAIN_FROM" ]; then
  [ -f "$CHAIN_FROM" ] || die "--chain-from: previous manifest not found: ${CHAIN_FROM}"
  CHAIN_ARGS+=(--chain-from "$CHAIN_FROM")
fi
if [ -n "$CHAIN_PREVIOUS_TAG" ]; then
  [[ "$CHAIN_PREVIOUS_TAG" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] \
    || die "--chain-previous-tag: malformed tag: ${CHAIN_PREVIOUS_TAG}"
  CHAIN_ARGS+=(--chain-previous-tag "$CHAIN_PREVIOUS_TAG")
fi
if [ -n "$CHAIN_REPO" ]; then
  [[ "$CHAIN_REPO" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] \
    || die "--chain-repo: expected OWNER/NAME, got: ${CHAIN_REPO}"
  CHAIN_ARGS+=(--chain-repo "$CHAIN_REPO")
fi

if [ "$SELF_TEST" = 1 ]; then
  # Pins sanity + composition allowlist sanity + attach planner self-test.
  [ -n "$GITLEAKS_SHA256" ] || die "pins.env: GITLEAKS_SHA256 empty"
  [[ "$GITLEAKS_SHA256" =~ ^[0-9a-f]{64}$ ]] || die "pins.env: GITLEAKS_SHA256 not a sha256"
  grep -q '^installer$' "${LIB_DIR}/release-content.txt" \
    || die "release-content.txt: installer/ not in the composition allowlist"
  grep -q '^canon$' "${LIB_DIR}/release-content.txt" \
    || die "release-content.txt: canon/ not in the composition allowlist"
  python3 "${LIB_DIR}/attach_release_assets.py" --self-test
  _log "self-test: pins + composition allowlist + attach planner OK"
  exit 0
fi

[ -n "$TAG" ] && [ -n "$COMMIT" ] || usage

# Temp workdir: registered in THIS shell (never `WORK="$(tmpdir_make)"` —
# the registration would die with the subshell and nothing would be cleaned).
tmpdir_make WORK
ASSETS_DIR="${WORK}/assets"
mkdir -p "$ASSETS_DIR"

run_gate() { # run_gate <gate-id> <title> <cmd...>
  local id="$1" title="$2"; shift 2
  gate_start "$id" "$title"
  if ! "$@"; then
    gate_fail "$id" "command failed: $*"
  fi
  # Every step logs both lines at the orchestrator level: the PASS lines of
  # the sub-scripts aside, steps without one (payload, preflight, verify,
  # test, freeze, post-verify) used to leave no trace that they had passed.
  gate_pass "$id"
}

if [ -n "$FIXTURE" ]; then
  # ── fixture mode: steps 4,6,7,8(dry),9 against a local payload ───────────
  # Skips repo-level steps 0-3,5 EXPLICITLY (fixture proves the artifact
  # contour, not the repo gates). Publishes NOTHING.
  [ -d "$FIXTURE" ] || die "fixture payload dir missing: ${FIXTURE}"
  [ -f "${FIXTURE}/canon/registry.md" ] || die "fixture payload lacks canon/registry.md — a release without its canon epoch is not shippable (spec §1)"
  [ -f "${FIXTURE}/canon/manifest.json" ] || die "fixture payload lacks canon/manifest.json"
  # Fixture commits are not real git objects: pin the zip mtime epoch.
  export GCW_SOURCE_DATE_EPOCH="${GCW_SOURCE_DATE_EPOCH:-315532800}"
  _log "FIXTURE MODE: repo gates 0-3,5 skipped BY DESIGN; no network writes; epoch=${GCW_SOURCE_DATE_EPOCH}"
  _log "FIXTURE MODE: step 6c (payload engine) skipped BY DESIGN — a fixture payload carries no engine package"
  run_gate "4F/secret-scan" "fixture secret scan" \
    bash "${LIB_DIR}/secret_scan.sh" --path "$FIXTURE"
  touch "${FIXTURE}/.release-scan-done"
  run_gate "6F/build-assets" "fixture deterministic build" \
    bash "${LIB_DIR}/build_release_assets.sh" --payload "$FIXTURE" --out "$ASSETS_DIR" \
      --tag "$TAG" --commit "$COMMIT" "${CHAIN_ARGS[@]}"
  run_gate "7F/rehearsal" "fixture digest contour + negative tests" \
    bash "${LIB_DIR}/release_rehearsal.sh" --zip "${ASSETS_DIR}/${TAG}.zip" \
      --assets-dir "$ASSETS_DIR" --tag "$TAG"
  run_gate "8F/attach-plan" "fixture attach PLAN ONLY (hard no-network)" \
    python3 "${LIB_DIR}/attach_release_assets.py" \
      --repo "${REPO:-Korrnals/GCW}" --tag "$TAG" --assets-dir "$ASSETS_DIR" --plan-only
  _log "FIXTURE MODE: step 10 (channel packs publish) ABSENT BY DESIGN — a fixture publishes NOTHING (P2)"
  _log "fixture pipeline green: scan → build → rehearsal(negatives caught) → attach plan"
  exit 0
fi

# ── real mode: steps 0-9 ─────────────────────────────────────────────────────
[ -n "$REPO" ] || usage
# Step 1 (release_preflight) requires the vX.Y.Z shape.
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "--tag must look like vX.Y.Z"

# Step 0: payload from the pinned commit (dirty worktree cannot leak).
run_gate "0/payload" "git archive payload from ${COMMIT}" \
  bash "${LIB_DIR}/prepare_payload.sh" --commit "$COMMIT" --out "${WORK}/payload"
PAYLOAD="${WORK}/payload"

# Step 1: release train preflight (ADR 0026; 0 free / 2 open train / 3 taken /
# 4 freshness red / 5 suite red). The step now also runs the FULL pytest
# battery inside the script — the single home of the pre-cut test gate
# (owner directive 2026-12-30; sequential per CR-016, capped by
# --tests-timeout). In this job the battery executes inside the cluster
# container, so CR-036 holds; step 3 stays as the contract-mapped re-run.
run_gate "1/preflight" "release train preflight for ${TAG} (incl. full suite battery)" \
  python3 "${REPO_ROOT}/scripts/release_preflight.py" --version "$TAG"

# Step 2: repo integrity gates (make verify).
run_gate "2/verify" "make verify (repo integrity)" \
  make -C "$REPO_ROOT" verify

# Step 3: full test suite (make test).
run_gate "3/test" "make test (full pytest suite)" \
  make -C "$REPO_ROOT" test

# Step 4: BLOCKING GATE — secret-scan BEFORE zip (pinned gitleaks, redacted).
run_gate "4/secret-scan" "pinned gitleaks v${GITLEAKS_VERSION} over payload" \
  bash "${LIB_DIR}/secret_scan.sh" --path "$PAYLOAD"
touch "${PAYLOAD}/.release-scan-done"

# Step 5: freeze — lock freshness (VG-14) + provenance stamps.
# (subshell cd: the persistent shell never moves; installer pkg lives at repo root)
run_gate "5/freeze" "gcw.lock freshness (--check, VG-14)" \
  bash -c "cd '$REPO_ROOT' && python3 -m installer lock --check"

# Step 6: build the three assets (ratified asset contract: <tag>.zip trio).
run_gate "6/build-assets" "deterministic zip + ratified digest manifest" \
  bash "${LIB_DIR}/build_release_assets.sh" --payload "$PAYLOAD" --out "$ASSETS_DIR" \
    --tag "$TAG" --commit "$COMMIT" "${CHAIN_ARGS[@]}"

# Step 6d (sync-automation P1): channel packs build + validate — offline and
# deterministic, right after the digest manifest. The publish half of the
# stage is step 10, strictly after the step 9 verdicts: the marketplace must
# never see a pack of a release whose object is not complete (CR-020).
run_gate "6d/pack-build" "channel packs: build + validate from the pinned commit" \
  bash "${LIB_DIR}/build_channel_packs.sh" --commit "$COMMIT" --out "${WORK}/packs"

# Step 6c: BLOCKING GATE — the engine that ships IN the zip must be able to
# plan an install from its own tree (install --dry-run for every profile,
# lock --check and verify). The digest contour proves bytes, never that the
# zip is usable; this runs BEFORE anything is attached, so a zip nobody can
# install from is never published.
run_gate "6c/payload-engine" "engine FROM the payload: install --dry-run x3 + lock/verify" \
  python3 -I "${LIB_DIR}/payload_engine_check.py" --zip "${ASSETS_DIR}/${TAG}.zip"

# Step 7: BLOCKING GATE — rehearsal with negative tamper tests.
run_gate "7/rehearsal" "digest contour rehearsal + negative tests" \
  bash "${LIB_DIR}/release_rehearsal.sh" --zip "${ASSETS_DIR}/${TAG}.zip" \
    --assets-dir "$ASSETS_DIR" --tag "$TAG"

# Step 8: attach (dry-run by default — dry-registration; --attach-live flips).
if [ "$ATTACH_LIVE" = 1 ]; then
  run_gate "8/attach" "idempotent asset attach (LIVE)" \
    python3 "${LIB_DIR}/attach_release_assets.py" \
      --repo "$REPO" --tag "$TAG" --assets-dir "$ASSETS_DIR"
  # Step 9: the CR-020 post-tag probe with byte-verify MERGED IN and three
  # SEPARATE verdicts (З4 conditional item 1; GWS sign-off by the owner's
  # directive 2026-12-15, CR-009; canon CR-076): tag / publication / bytes.
  # One script, fail-loud on the first failed verdict; the online steps are
  # stubbed by name in the producer-hardening fixtures (same seam as the
  # preflight/attach stubs).
  run_gate "9/post-tag-verdicts" "VERDICTS[tag|publication|bytes]: CR-076 probe" \
    python3 "${LIB_DIR}/post_tag_verdicts.py" --repo "$REPO" --tag "$TAG" \
      --commit "$COMMIT" --assets-dir "$ASSETS_DIR"
  run_gate "9/post-verify" "re-download + verify contour from release" \
    python3 "${LIB_DIR}/attach_release_assets.py" \
      --repo "$REPO" --tag "$TAG" --assets-dir "$ASSETS_DIR" --verify-only
  run_gate "9/post-verify-engine" "attached zip is installable by its own engine" \
    python3 -I "${LIB_DIR}/payload_engine_check.py" --zip "${ASSETS_DIR}/${TAG}.zip"

  # Step 10 (sync-automation S2): channel packs publish + verify — STRICTLY
  # after the step 9 verdicts (P1: CR-020 complete first). FC-7 before any
  # push: the release payload strips plugins/*/skills + integrations/, so
  # step 4 never scanned the pack bytes — step 10 scans the EXACT published
  # byte sets (pinned gitleaks, redacted). One commit per channel, own
  # entries only (P6); ff-push or refuse (P7); version monotonicity (P8);
  # fail-loud VERDICT[pack-zcode]/[pack-vscode] (P5). A red leg after a
  # green release object is the SY-08 runbook playbook, not a rollback.
  run_gate "10/fc7-pack-zcode" "FC-7 secret scan over the exact zcode pack bytes" \
    bash "${LIB_DIR}/secret_scan.sh" --path "${WORK}/packs/dist-zcode" \
      --gate-id "10/fc7-pack-zcode"
  run_gate "10/fc7-pack-vscode" "FC-7 secret scan over the exact vscode pack bytes" \
    bash "${LIB_DIR}/secret_scan.sh" --path "${WORK}/packs/dist-vscode" \
      --gate-id "10/fc7-pack-vscode"
  run_gate "10/pack-publish" "publish channel packs + VERDICTS[pack-zcode|pack-vscode] (LIVE)" \
    python3 "${LIB_DIR}/publish_channel_packs.py" \
      --tag "$TAG" --commit "$COMMIT" --packs "${WORK}/packs" --live
else
  run_gate "8/attach-dry" "attach PLAN ONLY (dry-registration)" \
    python3 "${LIB_DIR}/attach_release_assets.py" \
      --repo "$REPO" --tag "$TAG" --assets-dir "$ASSETS_DIR" --dry-run
  _log "step 9 skipped: nothing attached (dry-registration); run with --attach-live after TL E2E"
  # Step 10 dry half (P2): the packs stage runs PLAN-ONLY — offline
  # rebuild + byte-compare + lockstep + a printed plan; no scan, no network,
  # nothing published.
  run_gate "10/pack-plan" "channel packs PLAN ONLY (offline; publishes nothing)" \
    python3 "${LIB_DIR}/publish_channel_packs.py" \
      --tag "$TAG" --commit "$COMMIT" --packs "${WORK}/packs" --plan-only
fi

_log "pipeline complete: tag=${TAG} commit=${COMMIT} assets=${ASSETS_DIR} (workdir ${WORK} is temp and self-cleans)"
