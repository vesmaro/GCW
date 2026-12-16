#!/usr/bin/env python3
"""publish_channel_packs.py — release job step 10: publish + verify BOTH
channel packs (sync-automation S2; gates P1..P10 of the GWS position,
drafts/sync-wave-gws-ds1-2026-12-15.md).

Contract:
  - Runs ONLY with --attach-live on the job level (P2: one live switch with
    attach; DRY-REGISTERED otherwise) and STRICTLY after the step 9
    verdicts (P1 — release_job.sh owns that ordering, as it does for
    attach).
  - FC-7 BEFORE any push: pinned gitleaks over the EXACT byte sets to be
    published (the release payload strips plugins/*/skills and
    integrations/, so step 4 never saw these bytes).
  - The bytes published are re-derived from the pinned archive first and
    byte-compared with the step-6d artifacts — the stage refuses to
    publish bytes that moved outside the pipeline.
  - VERDICT[pack-zcode] / VERDICT[pack-vscode] are fail-loud: any failure
    exits non-zero and kills the gate.
  - Publish order: zcode first, then vscode. A failure between the two
    legs leaves an "published release with a red distribution leg" — the
    SY-08 runbook semantics; the repeat is safe (P4 byte-equal no-op).

Modes:
  --live        rebuild → compare → FC-7 → publish → verify, both channels.
  --plan-only   rebuild → compare → lockstep → a printed plan. OFFLINE:
                no scan, no network, publishes nothing (the dry half of P2).

Same-commit rule: the packs are rebuilt BY THE ENGINE IN THE ARCHIVE
(packs/src, cut by build_channel_packs.sh from the pinned commit) —
sys.path points there first, so every installer import in this script
resolves to the commit's own code.

Usage:
  publish_channel_packs.py --tag vX.Y.Z --commit <sha> --packs DIR
                           (--live | --plan-only)
                           [--remote-zcode URL] [--remote-vscode URL]

Secrets (P9/CR-055): pushes ride the runner's git credential helper; no
token is read here; remote URLs are masked in every printed line.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

# The fixed leg order (pinned by tests/test_zcode_plugin_profile.py): the
# FC-7 scans precede EVERY publish leg; plan-only carries neither scan nor
# publish.
LIVE_PLAN = [
    "rebuild-and-compare",
    "lockstep",
    "fc7-pack-zcode",
    "fc7-pack-vscode",
    "publish-pack-zcode",
    "verify-pack-zcode",
    "publish-pack-vscode",
    "verify-pack-vscode",
]
PLAN_ONLY_PLAN = ["rebuild-and-compare", "lockstep", "plan-report"]


def step_plan(live: bool) -> list[str]:
    """The leg order of a step-10 run — pure, so the FC-7-before-publish
    pin is a data assertion, not a source parse."""
    return list(LIVE_PLAN if live else PLAN_ONLY_PLAN)


def _walk_bytes(root: Path) -> dict[str, bytes]:
    """{rel-under-root: bytes} of every regular file under root."""
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def _byte_differs(a: dict[str, bytes], b: dict[str, bytes]) -> list[str]:
    """The first few human-readable differences between two file dicts."""
    out = []
    missing = sorted(set(a) - set(b))[:2]
    extra = sorted(set(b) - set(a))[:2]
    if missing:
        out.append(f"missing: {missing}")
    if extra:
        out.append(f"extra: {extra}")
    diverged = sorted(k for k in set(a) & set(b) if a[k] != b[k])[:2]
    if diverged:
        out.append(f"diverged: {diverged}")
    return out or ["(identical)"]


def _mask(text: str) -> str:
    """P9: user[:pass]@ in URLs never reaches the job log (port of the
    vscode/zcode profile _mask)."""
    import re

    return re.sub(r"(?<=//)[^/@\s]+@", "***@", text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", required=True, help="release tag vX.Y.Z")
    ap.add_argument("--commit", required=True, help="the pinned release commit sha")
    ap.add_argument("--packs", required=True, help="the step-6d output dir (src/ + dist-*/ + fragment)")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="scan + publish + verify (network writes!)")
    mode.add_argument("--plan-only", action="store_true", help="offline plan; publishes nothing")
    ap.add_argument("--remote-zcode", default=None,
                    help="agent-plugins remote (default: GCW_AGENT_PLUGINS_REMOTE > profile default)")
    ap.add_argument("--remote-vscode", default=None,
                    help="vscode-plugins remote (default: GCW_PLUGIN_MARKETPLACE_REMOTE > profile default)")
    args = ap.parse_args(argv)

    packs = Path(args.packs)
    src = packs / "src"
    dist_zcode = packs / "dist-zcode"
    dist_vscode = packs / "dist-vscode"
    fragment_path = packs / "marketplace-fragment.json"

    print(f"step-10 plan ({'LIVE' if args.live else 'PLAN-ONLY'}): {' -> '.join(step_plan(args.live))}")
    for needed in (src, dist_zcode, dist_vscode, fragment_path):
        if not needed.exists():
            print(
                f"publish-channel-packs: FATAL: step-6d artifact missing: {needed} — "
                "run build_channel_packs.sh first",
                file=sys.stderr,
            )
            return 1
    if not (src / "installer").is_dir():
        print(
            "publish-channel-packs: FATAL: packs/src lacks installer/ — the packs must be "
            "rebuilt by the commit's own engine (same-commit rule)",
            file=sys.stderr,
        )
        return 1

    # Same-commit rule: the ARCHIVE engine builds (and publishes) — its
    # path goes first, before any repo checkout can answer `installer`.
    sys.path.insert(0, str(src))
    from installer.zcode_plugin_build import build_dist as zcode_build_dist
    from installer.vscode_plugin_build import build_dist as vscode_build_dist
    from installer.profiles.zcode_plugin import (
        ZcodePackPublish,
        INSTANCE_DIR_IN_MARKET,
        normalize_version,
    )

    release = normalize_version(args.tag)

    # ── rebuild + compare: the pipeline bytes, re-derived ────────────────────
    zc = zcode_build_dist(src, int_dir=src / "integrations" / "zcode-plugin")
    vc = vscode_build_dist(src, int_dir=src / "integrations" / "vscode-plugin")
    fragment_bytes = fragment_path.read_bytes()
    problems: list[str] = []
    if _walk_bytes(dist_zcode) != zc.files:
        problems.append(
            "dist-zcode drifted from a fresh build of the pinned archive: "
            + "; ".join(_byte_differs(_walk_bytes(dist_zcode), zc.files))
        )
    if _walk_bytes(dist_vscode) != vc.files:
        problems.append(
            "dist-vscode drifted from a fresh build of the pinned archive: "
            + "; ".join(_byte_differs(_walk_bytes(dist_vscode), vc.files))
        )
    if fragment_bytes != zc.marketplace_entry_bytes:
        problems.append("marketplace-fragment.json drifted from the fresh zcode build")
    for name, result in (("zcode", zc), ("vscode", vc)):
        if result.version != release:
            problems.append(f"{name} pack version {result.version!r} != release {release!r} (lockstep P4/SY-10)")
    if problems:
        for problem in problems:
            print(f"publish-channel-packs: FATAL: {problem}", file=sys.stderr)
        return 1
    print(
        f"rebuild: zcode v{zc.version} (agents={zc.agents}, skills={zc.skills}, commands={zc.commands}); "
        f"vscode v{vc.version} (agents={vc.agents}, skills={vc.skills}) — byte-equal to step-6d, "
        "lockstep with the release tag OK"
    )

    if not args.live:
        print(
            f"PLAN: FC-7 scans over the two dist trees, then 1 commit + ff-push per channel "
            f"(P6/P7); verify re-fetches and byte-compares (P5). Remotes: "
            f"zcode={_mask(args.remote_zcode or os.environ.get('GCW_AGENT_PLUGINS_REMOTE') or '(profile default)')} "
            f"vscode={_mask(args.remote_vscode or os.environ.get('GCW_PLUGIN_MARKETPLACE_REMOTE') or '(profile default)')}"
        )
        print("PLAN-ONLY: nothing was scanned, published or verified (P2 dry half)")
        return 0

    # ── FC-7: the exact published byte sets, before any push ─────────────────
    for channel, dist in (("zcode", dist_zcode), ("vscode", dist_vscode)):
        proc = subprocess.run(
            [
                "bash", str(SCRIPT_DIR / "secret_scan.sh"),
                "--path", str(dist),
                "--gate-id", f"10/fc7-pack-{channel}",
            ],
            check=False,
        )
        if proc.returncode != 0:
            print(
                f"publish-channel-packs: FATAL: FC-7 secret scan FAILED for the {channel} pack "
                f"(rc={proc.returncode}) — nothing is published (fail-closed)",
                file=sys.stderr,
            )
            return proc.returncode or 1

    # ── leg 1: the zcode pack (P6 merge + P8 monotonicity + P7 ff-push) ──────
    rc = _zcode_leg(src, zc, release, args.remote_zcode, packs)
    if rc:
        return rc

    # ── leg 2: the vscode pack (the _publish precedent) ──────────────────────
    rc = _vscode_leg(src, vc, release, args.remote_vscode, packs)
    if rc:
        return rc
    print("step 10 complete: both channel packs published and verified")
    return 0


def _zcode_leg(src: Path, zc, release: str, remote_zcode: str | None, packs: Path) -> int:
    """The zcode leg: publish (P6 merge + P8 + P7) under the profile mutex,
    then the P5 verify verdict. Returns 0 green / 1 red."""
    from installer.mutex import ProfileMutex
    from installer.profiles.zcode_plugin import ZcodePackPublish, default_state_root

    surface = ZcodePackPublish(src, remote=remote_zcode, state_root=packs / "state")
    print(f"leg zcode: remote={_mask(surface.remote)}")
    outcome: list[str] = []
    # §4.3: every mutating run holds the profile mutex (review F-2) —
    # scoped to the machine-default engine state root, so the stage
    # serializes with any parallel profile run of this machine; the REMOTE
    # race stays P7's (defense in depth, TL verdict).
    mutex = ProfileMutex(default_state_root() / "zcode-plugin")
    with mutex:
        for warning in mutex.warnings:
            print(f"  warning: {warning}", file=sys.stderr)
        surface.publish(zc.files, zc.marketplace_entry_bytes, zc.version, outcome, dry_run=False)
    for line in outcome:
        print(f"  {line}")
    if surface.verify(zc.files, zc.marketplace_entry_bytes, zc.version) != 0:
        print(
            "publish-channel-packs: FATAL: VERDICT[pack-zcode] red — the release stays "
            "published with a red distribution leg (SY-08 runbook); re-run after the fix",
            file=sys.stderr,
        )
        return 1
    return 0


def _vscode_published_version(remote: str) -> str:
    """The CURRENTLY published vscode channel version, from a fresh fetch
    of the remote tip (review F-3): the P8 source of truth for the vscode
    leg, read BEFORE any publish. A missing/unparseable manifest refuses
    fail-closed (P8/P5 are impossible on such a channel) — never a silent
    skip, never a traceback."""
    from installer.errors import InstallerError, ZPL_VERIFY
    from installer.profiles.vscode_plugin import MARKET_BRANCH, _git

    manifest_rel = "plugins/gcw/plugin.json"
    with tempfile.TemporaryDirectory(prefix="gcw-vsc-p8-") as tmp:
        scratch = Path(tmp) / "r"
        _git(["init", "--quiet", str(scratch)])
        _git(["remote", "add", "origin", remote], cwd=scratch)
        _git(["fetch", "--quiet", "--depth", "1", "origin", MARKET_BRANCH], cwd=scratch)
        _git(["checkout", "--quiet", "-B", MARKET_BRANCH, "FETCH_HEAD"], cwd=scratch)
        manifest_path = scratch / manifest_rel
        if not manifest_path.is_file():
            raise InstallerError(
                ZPL_VERIFY,
                f"{manifest_rel} missing on {remote} — the P8/P5 comparisons are impossible "
                "on such a channel; provision or repair the channel by hand",
            )
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InstallerError(
                ZPL_VERIFY,
                f"{manifest_rel} on {remote} is not readable JSON: {exc} — the P8/P5 "
                "comparisons are impossible; repair the channel by hand",
            ) from None
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(version, str):
        raise InstallerError(
            ZPL_VERIFY,
            f"{manifest_rel} on {remote} carries no version string — the P8/P5 "
            "comparisons are impossible; repair the channel by hand",
        )
    return version


def _vscode_verify_fetch(remote: str, files: dict[str, bytes], release: str) -> int:
    """The P5 verdict for the vscode channel: a FRESH fetch of the remote
    tip must carry exactly the builder's tree, and the published manifest
    version must equal the release (SY-10-normalized). Prints
    ``VERDICT[pack-vscode]: PASS/FAIL``; rc 1 on any failure — a manifest
    that cannot be read is a FAIL LINE, never a traceback (review F-5)."""
    from installer.profiles.vscode_plugin import MARKET_BRANCH, _git, _git_tree_digest

    dist_tree = _git_tree_digest(files)
    with tempfile.TemporaryDirectory(prefix="gcw-vsc-verify-") as tmp:
        scratch = Path(tmp) / "r"
        _git(["init", "--quiet", str(scratch)])
        _git(["remote", "add", "origin", remote], cwd=scratch)
        _git(["fetch", "--quiet", "--depth", "1", "origin", MARKET_BRANCH], cwd=scratch)
        _git(["checkout", "--quiet", "-B", MARKET_BRANCH, "FETCH_HEAD"], cwd=scratch)
        head_tree = _git(["rev-parse", "HEAD^{tree}"], cwd=scratch).stdout.strip()
        manifest_path = scratch / "plugins/gcw/plugin.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(
                "VERDICT[pack-vscode]: FAIL — plugins/gcw/plugin.json unreadable on the "
                f"remote: {exc}",
                file=sys.stderr,
            )
            return 1
    published = manifest.get("version") if isinstance(manifest, dict) else None
    ok = head_tree == dist_tree and published == release
    if not ok:
        if head_tree != dist_tree:
            print(
                f"VERDICT[pack-vscode]: FAIL — remote tree {head_tree[:12]} != fresh dist "
                f"{dist_tree[:12]}",
                file=sys.stderr,
            )
        if published != release:
            print(
                f"VERDICT[pack-vscode]: FAIL — published plugin.json version "
                f"{published!r} != release {release!r}",
                file=sys.stderr,
            )
        return 1
    print(f"VERDICT[pack-vscode]: PASS (tree {head_tree[:12]}, plugin.json v{published})")
    return 0


def _vscode_leg(src: Path, vc, release: str, remote_vscode: str | None, packs: Path) -> int:
    """The vscode leg: P8 against the currently published channel version
    (review F-3 — the SAME gate as the zcode leg), publish under the
    profile mutex (§4.3, review F-2), then the P5 verdict. Returns 0/1."""
    from installer.mutex import ProfileMutex
    from installer.profiles.zcode_plugin import check_monotonic, default_state_root
    from installer.profiles.vscode_plugin import (
        MarketplaceSurface,
        SurfaceOutcome,
        resolve_targets,
    )

    vscode_targets = resolve_targets(remote=remote_vscode)
    current = _vscode_published_version(vscode_targets.remote)
    check_monotonic(current, release)
    print(
        f"leg vscode: remote={_mask(vscode_targets.remote)} "
        f"(channel at {current}, release {release} — P8 ok)"
    )
    vscode_surface = MarketplaceSurface(
        vscode_targets,
        source_root=src,
        state_root=packs / "state",
    )
    voutcome = SurfaceOutcome()
    # §4.3: every mutating run holds the profile mutex (review F-2).
    mutex = ProfileMutex(default_state_root() / "vscode-plugin")
    with mutex:
        for warning in mutex.warnings:
            print(f"  warning: {warning}", file=sys.stderr)
        vscode_surface._publish(vc.files, vc.version, voutcome, dry_run=False)
    for line in voutcome.lines:
        print(f"  {line}")
    for warning in voutcome.warnings:
        print(f"  warning: {warning}")
    if _vscode_verify_fetch(vscode_targets.remote, vc.files, release) != 0:
        print(
            "publish-channel-packs: FATAL: VERDICT[pack-vscode] red — the release stays "
            "published with a red distribution leg (SY-08 runbook); re-run after the fix",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # fail-closed surface: CODE: message when typed
        try:
            from installer.errors import InstallerError
        except ImportError:
            raise  # failed before the archive bootstrap — nothing typed to print
        if isinstance(exc, InstallerError):
            print(f"{exc.code}: {_mask(exc.message)}", file=sys.stderr)
            sys.exit(1)
        raise
