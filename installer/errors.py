"""Fail-closed error types and spec error codes (design §2.4, spec §6.4).

Every refusal of the engine carries a machine-readable code. Codes named
by the component spec (drafts/spec-component-v1.md §6.4) keep their exact
spelling; runtime-only codes (DIGEST-MISMATCH, TARGET-SYMLINK, ...) come
from the installer design §2.4 table. No error class degrades to a
warning without ratification.
"""

from __future__ import annotations

# --- spec §6.4 codes (lane A interface; spelling fixed) ---------------------
DEP_UNKNOWN = "DEP-UNKNOWN"
DEP_CYCLE = "DEP-CYCLE"
DEP_SELF = "DEP-SELF"
DEP_FORMAT = "DEP-FORMAT"
DEP_PLUGIN = "DEP-PLUGIN"
NAME_DUP = "NAME-DUP"
SPEC_FIELD = "SPEC-FIELD"
SPEC_VERSION = "SPEC-VERSION"
APPLIES_INVALID = "APPLIES-INVALID"
PLUGIN_REF = "PLUGIN-REF"
PLUGIN_OVERLAP = "PLUGIN-OVERLAP"
PIN_RANGE = "PIN-RANGE"
PIN_HASH = "PIN-HASH"
LEGACY_NOTE = "LEGACY-NOTE"  # inventory marker, never an error

# --- engine runtime codes (design §2.4 / §4) --------------------------------
DIGEST_MISMATCH = "DIGEST-MISMATCH"  # fetch / restore digest arbitration (R-03)
TARGET_SYMLINK = "TARGET-SYMLINK"  # §4.1 step 3: symlink at the final path (CWE-367)
ANCESTOR_SYMLINK = "ANCESTOR-SYMLINK"  # §4.1 step 3 gate: symlink in the ancestor chain (F-04)
OWNERSHIP_CONFLICT = "OWNERSHIP-CONFLICT"  # Г-1: foreign record + unequal bytes (incident #100)
# D-MH1 G1 root-collision gate (archcom contract 2026-12-16, Phase 1): the
# root-level preflight refusals, deliberately adjacent to OWNERSHIP-CONFLICT
# (Г-1 is the per-path deep backstop, G1 is the fail-closed root preflight —
# both stay machine-distinguishable).
ROOT_COLLISION = "ROOT-COLLISION"  # G1: write-set of this profile hits another profile's root
UNCLAIMED_ROOT = "UNCLAIMED-ROOT"  # G1 ladder (б')/(г): GCW artifacts without records, or foreign non-native content
# Install-claims manifest (board card ffeabe0d): the operator-authored
# EXCLUDE manifest for class (г) foreign top-level dirs. All its verdicts
# are fail-closed: a defective manifest refuses the install (never
# narrows the gate silently), an expired claim refuses, a vanished or
# fingerprint-drifted claim warns. Deliberately NOT UNCLAIMED-ROOT: the
# --adopt-root hint would be the wrong unlock for a manifest defect.
INSTALL_CLAIMS = "INSTALL-CLAIMS"
LOCK_HELD = "LOCK-HELD"  # §4.3: second writer on a busy profile
RELEASE_CHANNEL = "RELEASE-CHANNEL"  # release-channel gate refusal (Ф3 wiring)
# Ф3 (2026-11): the release contour codes (schemas/digest-manifest-v1.md §4).
RELEASE_FETCH = "RELEASE-FETCH"  # release object / asset fetch failed or is incomplete
MANIFEST_FORMAT = "MANIFEST-FORMAT"  # digest manifest unparseable / unknown format MAJOR
MANIFEST_MISMATCH = "MANIFEST-MISMATCH"  # match_manifest field disagreement (§1.3 table)
# Г-4 (archcom 24.11, вариант E): the pi shelf-exclusion source (the
# ownership registry) is unavailable or was not provided — the pi run
# refuses, it never falls back to an empty exclusion set.
SHELF_SOURCE = "SHELF-SOURCE"
# P3-2 (review 2026-11-24): a pi lock consumed-foreign entry no longer
# hashes to the shelf bytes (drifted or vanished) — a bookkeeping drift,
# NOT an ownership violation; it must stay machine-distinguishable from
# the Г-1 OWNERSHIP-CONFLICT class.
CONSUMED_DRIFT = "CONSUMED-DRIFT"
# Cutover finding B (2026-11-24): the zcode ownership-registry record for a
# shared-shelf name diverges from the OBSERVED shelf bytes — the registry
# entry is stale (e.g. a legacy pi redeploy rewrote the shelf outside the
# engine on 18.11 while the registry kept the 17.11 digests). Consumption
# pins the observed bytes; the STALE REGISTRY is the separate loud verdict —
# never silently papered over (post-SY-98: retired-surface residue, pruned
# by the next zcode-profile install; an install is no longer a resync).
SHELF_STALE = "SHELF-STALE"
# Cutover finding A gate-hole (2026-11-24): a deployed pi agent no longer
# matches the render oracle — since the Ф3 decommit that oracle is a FRESH
# legacy bridge render (installer.profiles._legacy.bridge_render); a tree
# without the builder may fall back to a committed integrations/pi/agents/
# snapshot, and neither reference available is itself a finding of this
# class (fail closed, never a silent skip). A render regression
# (plugin-skills attachment class), NOT an ownership violation; distinct
# from CONSUMED-DRIFT (bookkeeping) and OWNERSHIP-CONFLICT (Г-1).
RENDER_DRIFT = "RENDER-DRIFT"
# ── vscode-plugin engine profile (S2a-v1, 2026-12-04) ───────────────────────
# The marketplace surface (build → publish → consume) has its own refusal
# class per stage: the build/validator refusal, the git publish failure
# (unreachable remote, denied push, moved remote), a foreign
# or diverged consumer state (clone origin mismatch, local commits,
# diverged registration entry), and a fail-closed unreadable/unexpected
# shared JSON file (settings.json / installed.json — never rewritten
# blindly).
VSP_BUILD = "VSP-BUILD"
VSP_PUBLISH = "VSP-PUBLISH"
VSP_CONSUMER = "VSP-CONSUMER"
VSP_REGISTRY = "VSP-REGISTRY"
# ── zcode channel pack publish surface (sync-automation S2, 2026-12-15) ─────
# installer/profiles/zcode_plugin.py: the S1 builder refusals (BuildRefused)
# are wrapped as ZPL-BUILD, git publish failures are ZPL-PUBLISH (the
# vscode_plugin._publish precedent), the SHARED agent-plugins
# marketplace.json surface is ZPL-MARKET (fail-closed shared JSON — the
# VSP-REGISTRY precedent), and the post-publish P5 verdicts (version +
# byte re-check, SY-10 normalization) are ZPL-VERIFY.
ZPL_BUILD = "ZPL-BUILD"
ZPL_PUBLISH = "ZPL-PUBLISH"
ZPL_MARKET = "ZPL-MARKET"
ZPL_VERIFY = "ZPL-VERIFY"
# P3-3 (review 2026-11-24): the Г-1 refusal message carries an explicit
# resolution hint — the most common cause is post-self-heal ownership
# (pi owns the name after a zcode uninstall; the re-installing profile
# then collides with the legitimate owner).
G1_RESOLUTION_HINT = (
    "resolution: the owner may legitimately hold the name after self-heal "
    "(e.g. pi owns it after a zcode uninstall) — uninstall pi (or its "
    "component) to reclaim the name, or align the bytes so the run "
    "degrades to the foreign-equal no-op skip"
)
# D-MH1 G1 message format (design doc §6): the refusal names profile, root
# and the conflicting evidence, then exactly one instruction line.
G1_ROOT_HINT = (
    "resolution: point this profile's override (<PROFILE>_... env or --home) "
    "at its own isolated root, or resolve the foreign ownership by the I5 "
    "procedure (records prune / named maintenance) — never write over "
    "another profile's root"
)
G1_UNCLAIMED_HINT = (
    "resolution: re-claim explicitly with install --adopt-root (records "
    "only — files are never touched; I5), or fix the override if the "
    "content belongs to another harness or channel"
)
# Install-claims manifest (board card ffeabe0d): the one resolution hint
# for every INSTALL-CLAIMS refusal — prune/refresh the manifest record, or
# clean the foreign dir; the manifest documents territory, it never widens
# the default.
INSTALL_CLAIMS_HINT = (
    "resolution: fix or prune the claims manifest ('installer claims "
    "remove --path NAME', then re-add with a fresh fingerprint), or clean "
    "up the foreign directory - the manifest documents foreign territory, "
    "it never widens the default"
)
# ── [ORG-v2] install rules (S4, ADR 0040 / archcom contract §3.2) ───────────
# R3: uninstalling a structurally depended-upon plugin while dependents
# live = REFUSED with per-consumer enumeration; the closure counts the
# INSTALLED lock set, never the fresh tree; the full teardown seed 'all'
# stays legal (installer/uninstall.py).
R3_DEPENDENTS = "R3-DEPENDENTS"


class InstallerError(Exception):
    """Fail-closed engine failure with a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class RefusedError(InstallerError):
    """A precondition gate refused the operation before any mutation."""


def code_of(err: BaseException) -> str:
    if isinstance(err, InstallerError):
        return err.code
    return type(err).__name__
