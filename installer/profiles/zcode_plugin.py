"""zcode channel pack: the publish + verify profile (sync-automation S2).

Publishes the built zcode instance (``installer/zcode_plugin_build.build_dist``,
slice S1, 2026-12-15) to the agent-plugins marketplace remote and verifies
the published bytes back — the mechanics of release-job step 10, exposed as
two idempotent CLI commands:

    python3 -m installer.profiles.zcode_plugin publish --src CANON --tag vX.Y.Z
            [--remote URL] [--state-root DIR] [--dry-run]
    python3 -m installer.profiles.zcode_plugin verify  --src CANON --tag vX.Y.Z
            [--remote URL] [--state-root DIR]

Specs of record, in order:

- ``drafts/sync-wave-protocol-2026-12-15.md`` — the ratified wave core
  (D-S1: publication inside the release contour) and fix slice FC-7;
- ``drafts/sync-wave-gws-ds1-2026-12-15.md`` — the gates P1..P10; this
  module implements P4 (idempotency + derived version), P5 (verify
  verdicts), P6 (atomic bump of own entries only), P7 (fast-forward-only
  push) and P8 (version monotonicity); P1/P2 (ordering + the live switch)
  live in ``scripts/release/release_job.sh``, P9's masking is ``_mask``
  below, P10 is the release report discipline;
- ``drafts/sync-wave-syseng-s2-2026-12-15.md`` — the S2 spec/report.

The model precedent is ``installer/profiles/vscode_plugin.py::_publish``
(:496-593) — the movement GWS executes by hand today (precedent 0.52.0).
Ports (logic copied, never re-derived), each documented at its site:
``_mask`` / ``_git`` / ``_git_tree_digest`` / ``_remote_main_sha`` re-coded
against the ZPL-* refusal classes; byte-equal
= no commit / no push (P4); the mode-normalization ``chmod 0o644`` (the
v0.49.0 100755/100644 lesson); the fast-forward-only push whose failure
refuses instead of retrying (P7); the commit-identity env contract
(``GCW_PLUGIN_COMMIT_NAME`` / ``GCW_PLUGIN_COMMIT_EMAIL``) is SHARED with
the vscode profile on purpose — one contract for both channel publishes;
the commit subject is the precedent message verbatim
(``GCW v<version> marketplace distribution``).

Deliberately different from the vscode surface:

- the zcode pack rides the agent-plugins marketplace, whose shared
  ``marketplace.json`` carries SIX plugin entries: a release merges ONLY
  the gcw entry (P6 — one commit per release, foreign entries
  value-untouched, asserted before the commit; the canonical dump form is
  pinned byte-stable against the live file so a bump touches only the gcw
  lines);
- P8 monotonicity: a release whose version is NOT strictly greater than
  the currently published gcw version refuses the stage — a backport
  release must never downgrade the channel (downgrades of the pack surface
  are a separate GWS decision, handled by hand);
- there is NO consumer stage here: consumers receive the pack through the
  hub marketplace (``plugins marketplace update`` — wave slice S3 owns the
  drift detection). The profile is publish + verify only;
- a reachable remote WITHOUT the ``marketplace.json`` surface refuses
  (this stage publishes onto an EXISTING marketplace; a fresh one is a
  GWS hand-provisioning act), unlike the vscode scratch flow that can
  create a branch from nothing.

Secrets (P9/CR-055): no token in this module — pushes ride the runner's
git credential helper exactly like the manual publish they replace; every
refusal text passes through ``_mask`` before it reaches a report.

SY-10 (pinned): release tags carry ``v`` (``release_job.sh --tag vX.Y.Z``),
marketplace entries do not. ``normalize_version`` is the single bridge;
nothing here improvises the comparison per run.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from installer.errors import (
    InstallerError,
    ZPL_BUILD,
    ZPL_MARKET,
    ZPL_PUBLISH,
    ZPL_VERIFY,
)
from installer.mutex import ProfileMutex
from installer.zcode_plugin_build import (
    MARKETPLACE_ENTRY_SOURCE,
    BuildRefused,
    build_dist,
)

PROFILE_NAME = "zcode-plugin"
DEFAULT_MARKETPLACE_REMOTE = "https://github.com/Korrnals/agent-plugins.git"
MARKET_BRANCH = "main"
# The identity pin of the shared surface (marketplace.json ".name") — a
# file with a different name field is not the surface this stage edits.
MARKET_IDENTITY = "agent-plugins"
# The instance lives here in the marketplace repo — exactly the builder's
# fragment "source" (the pin test asserts the two never drift apart).
INSTANCE_DIR_IN_MARKET = "plugins/gcw/zcode"
MARKETPLACE_JSON_REL = "marketplace.json"
MARKETPLACE_ENTRY_NAME = "gcw"
GIT_TIMEOUT = 90
# Port: vscode_plugin._CREDENTIAL_RE — user[:pass]@ in a remote URL.
_CREDENTIAL_RE = re.compile(r"(?<=//)[^/@\s]+@")
# SY-10: the ONLY accepted version shape after the `v` bridge.
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


# ── small shared helpers (ports from vscode_plugin.py, ZPL-coded) ───────────


def _mask(text: str) -> str:
    """Port of ``vscode_plugin._mask`` (P9): mask credentials in remote
    URLs before anything reaches a report or a job log."""
    return _CREDENTIAL_RE.sub("***@", text)


def _git(args: list[str], *, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """Port of ``vscode_plugin._git``: one git call, non-interactive by
    construction (GIT_TERMINAL_PROMPT=0 — a credential prompt must fail,
    not hang the release job). Failures refuse with ZPL-PUBLISH."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT,
        env=env,
    )
    if check and proc.returncode != 0:
        tail = "\n".join(_mask(proc.stderr.strip()).splitlines()[-3:]) or _mask(proc.stdout.strip())
        raise InstallerError(ZPL_PUBLISH, f"git {' '.join(args)} failed (exit {proc.returncode}): {tail}")
    return proc


def _git_tree_digest(files: dict[str, bytes]) -> str:
    """Port of ``vscode_plugin._git_tree_digest``: the git tree-object hash
    of a file dict — the marketplace-native, mode-aware form to compare
    against a remote HEAD."""
    with tempfile.TemporaryDirectory(prefix="gcw-zpl-tree-") as tmp:
        repo = Path(tmp)
        _git(["init", "--quiet", str(repo)])
        for rel in sorted(files):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[rel])
        _git(["add", "-A", "--", "."], cwd=repo)
        return _git(["write-tree"], cwd=repo).stdout.strip()


def _remote_main_sha(remote: str) -> str | None:
    """Port of ``vscode_plugin._remote_main_sha``: the remote main HEAD
    sha, or None when the remote is reachable but has no main branch.
    Network/permission failures raise ZPL-PUBLISH."""
    proc = _git(["ls-remote", remote, f"refs/heads/{MARKET_BRANCH}"])
    line = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else ""
    if not line:
        return None
    return line.split()[0]


def _walk_bytes(root: Path) -> dict[str, bytes]:
    """{rel-under-root: bytes} of every regular file under ``root``,
    ``.git`` excluded — the byte form of a fetched marketplace subtree."""
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


# ── SY-10: the version normalization (pinned, never improvised per run) ─────


def normalize_version(value: str) -> str:
    """The single ``vX.Y.Z`` ↔ ``X.Y.Z`` bridge (SY-10): release tags
    carry the ``v`` prefix, marketplace entries do not. Both normalize to
    the bare ``X.Y.Z``; anything else REFUSES (fail-closed — a silently
    passed-through malformed version would fake every P5/P8 comparison).
    Refusal class ZPL-VERIFY; the refusal is pinned by tests."""
    v = value[1:] if value.startswith("v") else value
    if not SEMVER_RE.match(v):
        raise InstallerError(
            ZPL_VERIFY,
            f"version normalization refused {value!r} (SY-10): expected "
            "vX.Y.Z or X.Y.Z with numeric X, Y, Z",
        )
    return v


def _version_key(version: str) -> tuple[int, int, int]:
    """The NUMERIC comparison form of a normalized ``X.Y.Z`` (F-1, review
    2026-12-15): P8 must compare numerically — the lexicographic string
    form wrongly PASSED a downgrade (``9.9.1`` over a ``10.0.0`` channel)
    and falsely refused a legitimate upgrade (``0.100.0`` over ``0.52.0``).
    Pre-release suffixes cannot reach here: ``normalize_version`` refused
    them earlier (the gate is fail-closed on anything but ``X.Y.Z``)."""
    try:
        parts = tuple(int(part) for part in version.split("."))
    except ValueError as exc:
        raise InstallerError(
            ZPL_VERIFY, f"version {version!r} is not numeric X.Y.Z (F-1): {exc}"
        ) from None
    if len(parts) != 3:
        raise InstallerError(
            ZPL_VERIFY,
            f"version {version!r} is not a three-part X.Y.Z (F-1)",
        )
    return parts


def check_monotonic(published_version: str | None, release: str) -> None:
    """The P8 gate, NUMERIC (F-1): the release version must be STRICTLY
    GREATER than the published marketplace version. ``None`` (no published
    entry — the first publish) passes. Refusal class ZPL-PUBLISH; the
    message names both versions. Pure, so the boundary cases the
    lexicographic form got wrong are pinned as data assertions."""
    if published_version is None:
        return
    release_norm = normalize_version(release)
    published_norm = normalize_version(published_version)
    if _version_key(release_norm) <= _version_key(published_norm):
        raise InstallerError(
            ZPL_PUBLISH,
            f"P8 monotonicity: release version {release_norm} is NOT strictly greater "
            f"than the published marketplace version {published_norm} — "
            "a backport release must not downgrade the channel (refusing; the "
            "pack surface of a backport is a separate GWS decision)",
        )


# ── the shared marketplace.json surface (P6, fail-closed) ───────────────────


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """Port of ``vscode_plugin._reject_duplicate_keys`` (VSP-REGISTRY →
    ZPL-MARKET): duplicated JSON keys make the file's meaning ambiguous and
    a rewrite would silently collapse them — refuse, never guess."""
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise InstallerError(
                ZPL_MARKET,
                f"marketplace.json: duplicate JSON key {key!r} — the file's meaning "
                "is ambiguous; merge the duplicate by hand (the stage refuses to "
                "rewrite an ambiguous shared surface)",
            )
        result[key] = value
    return result


def _load_marketplace(path: Path) -> tuple[dict, bytes]:
    """Strict load of the shared surface: valid JSON (jsonc comments
    included in the refusal — a rewrite would destroy content the parser
    cannot see), no duplicate keys, an object carrying the pinned identity
    (``.name == agent-plugins``) and a list-shaped ``plugins`` key."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InstallerError(ZPL_MARKET, f"marketplace.json is not UTF-8: {exc}") from None
    try:
        data = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except ValueError as exc:
        raise InstallerError(
            ZPL_MARKET,
            f"marketplace.json is not valid JSON ({exc}) — refusing to merge into "
            "a file the parser cannot fully see",
        ) from None
    if not isinstance(data, dict):
        raise InstallerError(ZPL_MARKET, "marketplace.json must be a JSON object")
    if data.get("name") != MARKET_IDENTITY:
        raise InstallerError(
            ZPL_MARKET,
            f"marketplace.json .name is {data.get('name')!r}, expected "
            f"{MARKET_IDENTITY!r} — this is not the agent-plugins shared surface "
            "the stage is pinned to",
        )
    if not isinstance(data.get("plugins"), list):
        raise InstallerError(ZPL_MARKET, "marketplace.json .plugins must be a list")
    return data, raw


def dump_marketplace(data: dict) -> bytes:
    """The canonical byte form of marketplace.json, pinned against the
    live file (hub clone ``agent-plugins`` @ 46f5495, 2026-12-15):
    ``json.dumps(indent=2, ensure_ascii=False)`` + one trailing newline —
    the round-trip of the live file is BYTE-STABLE in this form (pinned by
    the golden fixture test), so a P6 bump touches only the gcw entry's
    lines. Dict insertion order preserves the file's own key order,
    including any foreign top-level member added after this pin."""
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


@dataclass
class MarketMerge:
    """The P6 merge result: the new data, whether anything changed, the
    version currently on the remote (None when the gcw entry is absent —
    the first-publish case P8 cannot compare against), and the action."""

    data: dict
    changed: bool
    published_version: str | None
    action: str  # "noop" | "replace" | "append"


def merge_marketplace_entry(data: dict, fragment: dict) -> MarketMerge:
    """The surgical VALUE merge of the builder's marketplace fragment into
    the shared surface (P6): entries named ``gcw`` are owned by this
    stage; every other entry is foreign and passes through untouched.

    - no gcw entry → append at the end (first publish);
    - exactly one, deep-equal to the fragment → no change;
    - exactly one, diverged → replace in place;
    - more than one → refuse (an ambiguous surface is never rewritten).
    """
    if not isinstance(fragment, dict) or fragment.get("name") != MARKETPLACE_ENTRY_NAME:
        got = fragment.get("name") if isinstance(fragment, dict) else type(fragment).__name__
        raise InstallerError(
            ZPL_MARKET,
            f"the marketplace fragment must be a JSON object with "
            f".name == {MARKETPLACE_ENTRY_NAME!r} — got {got!r}",
        )
    plugins = data["plugins"]
    indices = [
        i for i, entry in enumerate(plugins)
        if isinstance(entry, dict) and entry.get("name") == MARKETPLACE_ENTRY_NAME
    ]
    if len(indices) > 1:
        raise InstallerError(
            ZPL_MARKET,
            f"marketplace.json carries {len(indices)} '{MARKETPLACE_ENTRY_NAME}' entries — "
            "an ambiguous surface is never rewritten (P6); merge the duplicates by hand",
        )
    if not indices:
        return MarketMerge(
            data={**data, "plugins": [*plugins, fragment]},
            changed=True,
            published_version=None,
            action="append",
        )
    i = indices[0]
    current = plugins[i]
    published_version = current.get("version") if isinstance(current, dict) else None
    if isinstance(published_version, str):
        published_version = normalize_version(published_version)
    else:
        raise InstallerError(
            ZPL_MARKET,
            f"the '{MARKETPLACE_ENTRY_NAME}' entry carries no version string — "
            "P5/P8 comparisons are impossible on such a surface; fix the entry by hand",
        )
    if current == fragment:
        return MarketMerge(data=data, changed=False, published_version=published_version, action="noop")
    new_plugins = list(plugins)
    new_plugins[i] = fragment
    return MarketMerge(
        data={**data, "plugins": new_plugins},
        changed=True,
        published_version=published_version,
        action="replace",
    )


def assert_foreign_untouched(before: dict, after: dict) -> None:
    """P6 defense in depth, asserted BEFORE the commit: every top-level
    member except ``plugins``, and every non-gcw entry of ``plugins``, must
    be deep-equal before/after. A violation is a wiring bug in THIS
    module — refuse rather than publish foreign churn."""
    for key, value in before.items():
        if key != "plugins" and after.get(key) != value:
            raise InstallerError(
                ZPL_MARKET,
                f"P6 violated: foreign top-level member {key!r} would change — "
                "this stage touches ONLY the gcw entry; report the wiring bug",
            )
    foreign_before = [
        e for e in before.get("plugins", [])
        if not (isinstance(e, dict) and e.get("name") == MARKETPLACE_ENTRY_NAME)
    ]
    foreign_after = [
        e for e in after.get("plugins", [])
        if not (isinstance(e, dict) and e.get("name") == MARKETPLACE_ENTRY_NAME)
    ]
    if foreign_before != foreign_after:
        raise InstallerError(
            ZPL_MARKET,
            "P6 violated: a foreign marketplace entry would change — this stage "
            "touches ONLY the gcw entry; report the wiring bug",
        )


# ── the publish surface ──────────────────────────────────────────────────────


class ZcodePackPublish:
    """Build → publish → verify for the zcode channel pack of one canon."""

    def __init__(
        self,
        source_root: Path,
        *,
        remote: str | None = None,
        state_root: Path | None = None,
    ) -> None:
        self.source_root = Path(source_root)
        self.remote = (
            remote
            or os.environ.get("GCW_AGENT_PLUGINS_REMOTE")
            or DEFAULT_MARKETPLACE_REMOTE
        )
        self.state_root = Path(state_root) if state_root else default_state_root()

    # -- build ---------------------------------------------------------------

    def build_validated(self) -> tuple[dict[str, bytes], object]:
        """The fresh dist tree + build result. The S1 builder runs BOTH
        gate layers inside ``build_dist``; a refusal becomes ZPL-BUILD."""
        try:
            result = build_dist(self.source_root)
        except BuildRefused as exc:
            raise InstallerError(ZPL_BUILD, f"zcode pack build refused: {exc}") from exc
        return result.files, result

    def check_lockstep(self, result_version: str, tag: str) -> str:
        """P4: the pack version is DERIVED (CHANGELOG == $TAG) — there is
        no second version input. A mismatch means the tag and the canon
        disagree and the stage refuses before any movement (SY-10 form)."""
        release = normalize_version(tag)
        if result_version != release:
            raise InstallerError(
                ZPL_VERIFY,
                f"pack version {result_version!r} != release {tag!r} (lockstep P4/SY-10): "
                "the CHANGELOG head must equal the release tag — there is no second "
                "version input",
            )
        return release

    # -- publish -------------------------------------------------------------

    def publish(
        self,
        files: dict[str, bytes],
        fragment_bytes: bytes,
        version: str,
        outcome: list[str],
        *,
        dry_run: bool,
    ) -> dict:
        """Publish the dist to the agent-plugins marketplace remote —
        the ``vscode_plugin._publish`` port with the P6/P8 additions.

        Byte-equal → no-op (P4). Otherwise ONE commit (P6: instance +
        marketplace.json together, foreign entries untouched, asserted)
        pushed fast-forward (P7); a release version that is not strictly
        greater than the published one refuses (P8). Returns
        ``{"commit": sha|None, "pushed": bool, "tree": tree-sha, "action": ...}``.
        """
        remote = self.remote
        try:
            fragment = json.loads(fragment_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise InstallerError(
                ZPL_MARKET, f"marketplace fragment does not parse as JSON: {exc}"
            ) from None
        dist_tree = _git_tree_digest(files)
        remote_sha = _remote_main_sha(remote)  # unreachable → ZPL-PUBLISH
        with tempfile.TemporaryDirectory(prefix="gcw-zpl-publish-") as tmp:
            scratch = Path(tmp) / "scratch"
            _git(["init", "--quiet", "--initial-branch", MARKET_BRANCH, str(scratch)])
            _git(["remote", "add", "origin", remote], cwd=scratch)
            if remote_sha is None:
                raise InstallerError(
                    ZPL_PUBLISH,
                    f"marketplace {remote}: no {MARKET_BRANCH} branch — this stage "
                    "publishes onto an EXISTING agent-plugins surface; a fresh "
                    "marketplace is a GWS hand-provisioning act, not an automated one",
                )
            _git(["fetch", "--quiet", "origin", MARKET_BRANCH], cwd=scratch)
            _git(["checkout", "--quiet", "-B", MARKET_BRANCH, f"origin/{MARKET_BRANCH}"], cwd=scratch)

            # Sync ONLY the instance dir (P6): tracked instance files the
            # dist no longer carries must propagate as deletions, then the
            # dist is copied over. Mode-normalized to 0o644 — the dist tree
            # digest is computed from the in-memory dict (write_bytes ⇒
            # 0o644), and an executable bit inherited from the previous
            # tree would survive write_bytes and diverge forever (found
            # publishing v0.49.0, the vscode precedent :525-534).
            instance_prefix = INSTANCE_DIR_IN_MARKET + "/"
            tracked = _git(["ls-files", "--", INSTANCE_DIR_IN_MARKET], cwd=scratch).stdout.splitlines()
            for rel in tracked:
                if not rel.startswith(instance_prefix):
                    continue
                if rel[len(instance_prefix):] not in files:
                    (scratch / rel).unlink(missing_ok=True)
            for rel, data in files.items():
                path = scratch / instance_prefix / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                path.chmod(0o644)

            # The shared surface: strict load → P6 merge → foreign-untouched
            # assert → canonical dump (byte-form pinned against the live
            # file, so the commit's marketplace.json diff is the gcw entry
            # only).
            market_path = scratch / MARKETPLACE_JSON_REL
            if not market_path.is_file():
                raise InstallerError(
                    ZPL_MARKET,
                    f"marketplace.json missing on {remote} — the stage merges into the "
                    "EXISTING shared surface; provision the marketplace by hand first",
                )
            data, _raw = _load_marketplace(market_path)
            merge = merge_marketplace_entry(data, fragment)
            if merge.changed:
                assert_foreign_untouched(data, merge.data)
            # The canonical dump restores the pinned byte form without
            # changing any VALUE (even for a deep-equal fragment under a
            # hand-reformatted file); bytes move only when they differ —
            # a byte-equal merge contributes nothing to the commit.
            new_market_bytes = dump_marketplace(merge.data)
            if new_market_bytes != market_path.read_bytes():
                market_path.write_bytes(new_market_bytes)

            _git(["add", "-A", "--", "."], cwd=scratch)
            dirty = _git(["status", "--porcelain"], cwd=scratch).stdout.strip()
            if not dirty:
                # Byte-equal publish: no commit, no push (P4 no-op doctrine).
                commit = _git(["rev-parse", "HEAD"], cwd=scratch).stdout.strip()
                outcome.append(
                    f"marketplace {remote}: tree already equals the fresh dist "
                    f"(v{version}) — no commit, no push"
                )
                return {"commit": commit, "pushed": False, "tree": dist_tree, "action": "noop"}
            # P8 monotonicity: ANY publish movement requires the release
            # version to be STRICTLY greater than the published one —
            # compared NUMERICALLY (F-1). A backport release (v0.51.1
            # against a 0.53.0 channel) must not downgrade the channel —
            # the pack surface of a backport is a separate GWS decision,
            # handled by hand.
            check_monotonic(merge.published_version, version)
            if dry_run:
                outcome.append(
                    f"marketplace {remote}: fresh dist (v{version}) differs from the remote "
                    f"({merge.action}) — 1 commit + push WOULD happen (dry-run)"
                )
                return {
                    "commit": None,
                    "pushed": False,
                    "tree": dist_tree,
                    "action": merge.action,
                    "would_publish": True,
                }
            # The commit identity: explicit env first (tests, CI), then the
            # source repo's git config, then the global one — the SHARED
            # vscode-profile contract, one env for both channel publishes.
            name = os.environ.get("GCW_PLUGIN_COMMIT_NAME") \
                or _git(["config", "--get", "user.name"], cwd=self.source_root, check=False).stdout.strip() \
                or _git(["config", "--get", "user.name"], check=False).stdout.strip()
            email = os.environ.get("GCW_PLUGIN_COMMIT_EMAIL") \
                or _git(["config", "--get", "user.email"], cwd=self.source_root, check=False).stdout.strip() \
                or _git(["config", "--get", "user.email"], check=False).stdout.strip()
            if not name or not email:
                raise InstallerError(
                    ZPL_PUBLISH,
                    "no git commit identity (user.name / user.email) in the source repo "
                    "or globally — the marketplace commit cannot be authored; configure "
                    "git identity or GCW_PLUGIN_COMMIT_NAME/EMAIL",
                )
            _git(
                [
                    "-c", f"user.name={name}", "-c", f"user.email={email}",
                    "commit", "--quiet", "-m", f"GCW v{version} marketplace distribution",
                ],
                cwd=scratch,
            )
            commit = _git(["rev-parse", "HEAD"], cwd=scratch).stdout.strip()
            # Fast-forward by construction (scratch HEAD = origin/main + one
            # commit). A concurrent upstream move fails the push and REFUSES
            # the run (P7) — the remote moved; re-fetch and re-run. A force
            # push is forbidden here (destructive-actions; protected surface).
            push = _git(["push", "origin", MARKET_BRANCH], cwd=scratch, check=False)
            if push.returncode != 0:
                tail = "\n".join(_mask(push.stderr.strip()).splitlines()[-3:])
                raise InstallerError(
                    ZPL_PUBLISH,
                    f"marketplace push denied or remote moved (exit {push.returncode}): {tail} "
                    "— the channel was NOT touched; re-fetch and re-run (the byte-equal "
                    "no-op makes the repeat safe). Force-push is FORBIDDEN (P7)",
                )
            outcome.append(
                f"marketplace {remote}: published v{version} ({merge.action}; commit "
                f"{commit[:12]}, tree {dist_tree[:12]})"
            )
            return {"commit": commit, "pushed": True, "tree": dist_tree, "action": merge.action}

    # -- verify (P5) ---------------------------------------------------------

    def verify(self, files: dict[str, bytes], fragment_bytes: bytes, version: str) -> int:
        """The P5 verdict for the zcode pack: re-fetch the remote tip into
        a FRESH scratch and compare BYTES — the instance subtree must equal
        the builder output exactly (same file set, byte-equal), and the
        marketplace.json gcw entry must equal the builder fragment with a
        version equal to the release tag (SY-10 normalization). Prints
        ``VERDICT[pack-zcode]: PASS/FAIL``; rc 1 on any failure (fail-loud:
        any non-zero kills the release gate)."""
        release = normalize_version(version)
        try:
            fragment = json.loads(fragment_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            print(f"VERDICT[pack-zcode]: FAIL — fragment unreadable as JSON: {exc}", file=sys.stderr)
            return 1
        failures = 0

        def fail(detail: str) -> None:
            nonlocal failures
            failures += 1
            print(f"VERDICT[pack-zcode]: FAIL — {detail}", file=sys.stderr)

        with tempfile.TemporaryDirectory(prefix="gcw-zpl-verify-") as tmp:
            scratch = Path(tmp) / "r"
            _git(["init", "--quiet", str(scratch)])
            _git(["remote", "add", "origin", self.remote], cwd=scratch)
            _git(["fetch", "--quiet", "--depth", "1", "origin", MARKET_BRANCH], cwd=scratch)
            _git(["checkout", "--quiet", "-B", MARKET_BRANCH, "FETCH_HEAD"], cwd=scratch)

            market_path = scratch / MARKETPLACE_JSON_REL
            if not market_path.is_file():
                fail(f"{MARKETPLACE_JSON_REL} absent on the remote")
            else:
                try:
                    data, _raw = _load_marketplace(market_path)
                    entries = [
                        e for e in data.get("plugins", [])
                        if isinstance(e, dict) and e.get("name") == MARKETPLACE_ENTRY_NAME
                    ]
                    if len(entries) != 1:
                        fail(f"remote marketplace.json carries {len(entries)} gcw entries")
                    else:
                        entry = entries[0]
                        published = entry.get("version")
                        if not isinstance(published, str):
                            fail("remote gcw entry carries no version string")
                        elif normalize_version(published) != release:
                            fail(
                                f"remote gcw entry version {published!r} != release {release!r} "
                                "(SY-10-normalized comparison)"
                            )
                        if entry != fragment:
                            diff_keys = sorted(
                                k for k in set(entry) | set(fragment)
                                if entry.get(k) != fragment.get(k)
                            )
                            fail(f"remote gcw entry != builder fragment (differing keys: {diff_keys})")
                except InstallerError as exc:
                    fail(_mask(exc.message.splitlines()[0]))

            published_files = _walk_bytes(scratch / INSTANCE_DIR_IN_MARKET)
            # Both sides are {rel-under-instance: bytes} — the builder's own
            # key form (the walk above is rooted at the instance dir).
            expected = files
            if published_files == expected:
                print(
                    f"instance bytes: {len(expected)} files byte-equal to the builder output"
                )
            else:
                missing = sorted(set(expected) - set(published_files))[:3]
                extra = sorted(set(published_files) - set(expected))[:3]
                diverged = sorted(
                    rel for rel in set(expected) & set(published_files)
                    if expected[rel] != published_files[rel]
                )[:3]
                fail(
                    "published instance bytes != builder output "
                    f"(missing: {missing}; extra: {extra}; diverged: {diverged})"
                )

        if failures:
            print(f"VERDICT[pack-zcode]: {failures} failed check(s)", file=sys.stderr)
            return 1
        print("VERDICT[pack-zcode]: PASS")
        return 0


def default_state_root() -> Path:
    """The engine's resolution order for the state root (GCW_STATE_ROOT >
    ``~/.gcw``) — the profile mutex lives under it."""
    return Path(os.environ.get("GCW_STATE_ROOT") or (Path.home() / ".gcw"))


# ── CLI (publish / verify) ───────────────────────────────────────────────────

USAGE = (
    "usage: python3 -m installer.profiles.zcode_plugin {publish,verify} "
    "--src CANON --tag vX.Y.Z [--remote URL] [--state-root DIR] "
    "[--dry-run (publish only)]"
)


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python3 -m installer.profiles.zcode_plugin",
        description="zcode channel pack: publish + verify (sync-automation S2; gates P4..P8)",
    )
    sub = ap.add_subparsers(dest="command", required=True)
    for command in ("publish", "verify"):
        p = sub.add_parser(command, help=f"{command} the zcode pack "
                                         + ("to the agent-plugins marketplace" if command == "publish"
                                            else "against the agent-plugins marketplace"))
        p.add_argument("--src", required=True, help="canon repo root (the builder's source)")
        p.add_argument("--tag", required=True, help="release tag vX.Y.Z — the pack version is "
                                                    "derived from it (P4, no second input)")
        p.add_argument("--remote", default=None,
                       help=f"marketplace remote (default: GCW_AGENT_PLUGINS_REMOTE > "
                            f"{DEFAULT_MARKETPLACE_REMOTE})")
        p.add_argument("--state-root", default=None,
                       help="engine state root for the profile mutex (default: GCW_STATE_ROOT > ~/.gcw)")
        if command == "publish":
            p.add_argument("--dry-run", action="store_true",
                           help="plan against the live remote; no commit, no push")
    return ap


def main(argv: list[str] | None = None) -> int:
    """The profile CLI: ``publish`` and ``verify`` subcommands.

    Deliberate (review F-7, TL verdict 2026-12-15): the standalone publish
    is the MANUAL GWS path — the precedent-consistent counterpart of the
    vscode profile's hand publish (N1v: GWS publishes by hand today with
    the same movement class). The release job drives the same mechanics
    through ``scripts/release/publish_channel_packs.py``; this entry adds
    no new publishing surface of its own."""
    args = _build_parser().parse_args(argv)
    surface = ZcodePackPublish(
        args.src,
        remote=args.remote,
        state_root=Path(args.state_root) if args.state_root else None,
    )
    print(f"zcode-plugin: src={surface.source_root} remote={_mask(surface.remote)}")
    files, result = surface.build_validated()
    surface.check_lockstep(result.version, args.tag)
    print(
        f"pack: v{result.version} agents={result.agents} skills={result.skills} "
        f"commands={result.commands}"
    )
    for warning in result.warnings:
        print(f"  warning: {warning}")
    if args.command == "publish":
        outcome: list[str] = []
        mutex = ProfileMutex(surface.state_root / PROFILE_NAME)
        with mutex:
            for warning in mutex.warnings:
                print(f"  warning: {warning}", file=sys.stderr)
            published = surface.publish(
                files, result.marketplace_entry_bytes, result.version, outcome, dry_run=args.dry_run
            )
        for line in outcome:
            print(f"  {line}")
        if published.get("would_publish"):
            print("publish: PLAN ONLY (dry-run) — nothing was published")
            return 0
        print(
            f"publish: {'pushed' if published['pushed'] else 'no-op'} "
            f"(tree {published['tree'][:12]}"
            + (f", commit {published['commit'][:12]}" if published.get("commit") else "")
            + ")"
        )
        return 0
    return surface.verify(files, result.marketplace_entry_bytes, result.version)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except InstallerError as exc:  # fail-closed surface: CODE: message
        print(f"{exc.code}: {_mask(exc.message)}", file=sys.stderr)
        sys.exit(1)
