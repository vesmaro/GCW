#!/usr/bin/env python3
"""Pre-flight gate for release trains (ADR 0026, origin-ref lock).

Two parallel sessions can start a release at the same time; without a
shared signal the train goes out with whichever session merges last.
This script is the mandatory pre-flight: it fetches origin and answers
one question — is the train free?

Detection rule (ADR 0026): a CLOSED release always ends with
merge --no-ff into main + tag + deletion of the remote train branch,
therefore "release/vX.Y.Z exists on origin without a tag vX.Y.Z" means
the train is OPEN and owned by another session. A branch WITH its tag
is a STALE closed release — report and escalate to the owner, never
auto-clean.

Exit codes:
    0 — train free; prints the latest tag and the proposed next version
    1 — environment error (not a git repo, fetch failed, bad --version)
    2 — open train on origin; prints which — STOP, cut the next version
    3 — requested --version is already taken by a branch or a tag
    4 — freshness gate RED (lint-docs or pi-mirror) — STOP, remediate
    5 — full test suite RED (the CR-016 battery) — STOP, fix the tree

Freshness gates (issue #95): before the train is declared free, the
preflight re-runs the repo markdown lint (scripts/lint-markdown.py —
the `make lint-docs` check) against THIS checkout and proves the pi
render pipeline's coherence: the LEGACY bridge render and the ENGINE
pi-profile render must stay byte-identical over the current source tree
(scripts/pi_render_check.py — since the Ф3 decommit there are no
committed pi mirrors left to go stale; the historical v0.37.x incidents
were stale mirrors, the modern failure class is the two render
pipelines drifting apart, as in the 2026-11-24 cutover finding A where
46 agents drifted while the skill gates stayed green). Both renders
land in temp dirs — the repo tree is never mutated; a missing or
failing renderer is RED, never a skip. The gates run on every
invocation; --skip-lint-docs / --skip-pi-mirror exist for
exploratory/status runs only — a release cut must never pass them.

Test battery (owner directive 2026-12-30, closing the pre-cut tail): the
full pytest suite runs HERE, as a blocking preflight gate, in this single
home — before the cut the tree only saw the light slice gates (targeted
selections, `make verify`), while the full suite lived only in the cluster
job's step 3, i.e. AFTER a draft already existed. The battery is the whole
suite (`pytest tests/ -q`), run sequentially per CR-016 (no xdist, no -n,
no -x — one selection branch is never evidence for the tree) under a
wall-clock timeout (--tests-timeout, default DEFAULT_TESTS_TIMEOUT); a
timeout or an unrunnable runner is RED, never a skip. A red battery names
the CR-016 follow-up (re-run each failed node alone before triage).
--skip-tests is the same exploratory-only escape as the freshness skips —
a release cut must never pass it. CR-036 reconciliation: measured ~8 min
for this tree's suite (2026-12-30, under the ~10-minute synchronous band),
hermetic and offline; the cluster job runs the same gate inside its own
container at step 1 and `make test` as the contract-mapped step 3, so the
authoritative train path stays on the cluster — heavier or growing
batteries belong to `scripts/ci/run_test_cluster.sh`, never the dev box,
and a manual dev-box preflight is the one sanctioned exception this
directive establishes (the pre-cut check must be runnable without a
cluster round-trip; TL/GWS may re-arbitrate the mode split later).

Ordering per CR-079 (cheap gates first): the battery runs AFTER the ref
short-circuits and the two freshness gates — a doomed train must die at
its cheapest refutation, and the suite is the most expensive leg here.

The script stays thin on purpose: git commands for state, pure functions
for classification and version proposal (unit-tested offline). No
network is touched beyond the single `git fetch` of the configured
remote (the test battery itself is an offline subprocess); point --remote
at a local path for fully offline runs.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_OPEN_TRAIN = 2
EXIT_VERSION_TAKEN = 3
EXIT_RED_GATE = 4
EXIT_TESTS_RED = 5

# Wall-clock cap for the full-suite battery (seconds). Measured 2026-12-30:
# the suite runs ~2600 tests in ~8 min on a warm desk — the cap is the hang
# net with ~4x margin; a timeout is a RED gate, never a pass. Runs that grow
# past ~10 min move to the cluster (CR-036: scripts/ci/run_test_cluster.sh,
# detached + watcher).
DEFAULT_TESTS_TIMEOUT = 1800

# Repo whose docs tree the freshness gate lints — the checkout the cut
# would be executed from (the script lives in <repo>/scripts).
REPO_ROOT = Path(__file__).resolve().parents[1]

VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)")
CANONICAL_VERSION_RE = re.compile(r"^v?\d+\.\d+\.\d+$")
TRAIN_BRANCH_RE = re.compile(r"^release/v(\d+)\.(\d+)\.(\d+)$")
# Conventional Commit subject: type(scope)!: or type(scope):
CONVENTIONAL_RE = re.compile(r"^(\w+)(?:\([^)]*\))?(!)?:")
BREAKING_FOOTER = "BREAKING CHANGE:"


def parse_version(text: str) -> tuple[int, int, int] | None:
    """Parse 'vX.Y.Z' (optional v-prefix, ignored suffix) into a tuple.

    Tolerant by design: it also classifies existing tags like
    'v0.28.0-rc.1' for latest-tag detection. Gating a requested
    --version is stricter — see parse_canonical_version.
    """
    match = VERSION_RE.match(text.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def parse_canonical_version(text: str) -> tuple[int, int, int] | None:
    """Parse strictly canonical 'vX.Y.Z' — no rc/build suffixes allowed."""
    if not CANONICAL_VERSION_RE.fullmatch(text.strip()):
        return None
    return parse_version(text)


def format_version(version: tuple[int, int, int]) -> str:
    return "v{}.{}.{}".format(*version)


def is_train_branch(ref: str) -> bool:
    """True for exact-version train branches: release/vX.Y.Z."""
    return TRAIN_BRANCH_RE.match(ref) is not None


def classify_refs(
    remote_heads: list[str], remote_tags: list[str]
) -> tuple[list[str], list[str]]:
    """Split remote train branches into (open_trains, stale_trains).

    Open = branch without its version tag (train running, ADR 0026).
    Stale = branch with its tag (closed release, branch not deleted —
    broken invariant, escalate to owner).
    """
    tags = set(remote_tags)
    open_trains: list[str] = []
    stale_trains: list[str] = []
    for head in remote_heads:
        if not is_train_branch(head):
            continue
        version = head[len("release/") :]
        (stale_trains if version in tags else open_trains).append(head)
    return sorted(open_trains), sorted(stale_trains)


def version_taken(
    version: str, remote_heads: list[str], remote_tags: list[str]
) -> str | None:
    """Return what occupies the version ('branch'/'tag') or None if free."""
    if f"release/{version}" in remote_heads:
        return "branch release/{}".format(version)
    if version in remote_tags:
        return "tag {}".format(version)
    return None


def scan_commits(messages: list[str]) -> dict[str, int]:
    """Count conventional commit kinds in commit bodies (%B blobs)."""
    counts = {"feat": 0, "fix": 0, "other": 0, "breaking": 0}
    for body in messages:
        subject = body.strip().splitlines()[0] if body.strip() else ""
        match = CONVENTIONAL_RE.match(subject)
        if match and match.group(1) in ("feat", "fix"):
            counts[match.group(1)] += 1
        else:
            counts["other"] += 1
        subject_breaking = bool(match and match.group(2))
        if subject_breaking or BREAKING_FOOTER in body:
            counts["breaking"] += 1
    return counts


def next_version(
    current: tuple[int, int, int], counts: dict[str, int]
) -> tuple[tuple[int, int, int], str]:
    """Propose the SemVer bump from commit counts (canon bump table).

    breaking -> MAJOR (MINOR during 0.x per git-workflow canon),
    feat -> MINOR, otherwise PATCH.
    """
    major, minor, patch = current
    if counts["breaking"]:
        if major == 0:
            return (0, minor + 1, 0), "minor (BREAKING CHANGE during 0.x bumps MINOR)"
        return (major + 1, 0, 0), "major (BREAKING CHANGE)"
    if counts["feat"]:
        return (major, minor + 1, 0), "minor (feat commits present)"
    return (
        (major, minor, patch + 1),
        "patch (no feat/breaking commits since last tag)",
    )


def _run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, capture_output=True, text=True, check=check  # noqa: S603
    )


def git_refs(remote: str) -> tuple[list[str], list[str]] | None:
    """Collect remote branch/tag names after fetch; None on git failure."""
    # NOTE: no --prune-tags. In the ADR-0026 window the release tag is
    # created LOCALLY before the push; pruning local tags against the
    # remote would destroy the claim the preflight is supposed to gate.
    # Pruning remote-tracking refs (--prune) is still needed for
    # open-train detection.
    fetch = _run(
        ["git", "fetch", "--prune", "--tags", remote],
        check=False,
    )
    if fetch.returncode != 0:
        print("preflight: ERROR — git fetch failed:", file=sys.stderr)
        print(fetch.stderr.strip(), file=sys.stderr)
        return None
    try:
        heads_raw = _run(
            ["git", "for-each-ref", "--format=%(refname:short)", f"refs/remotes/{remote}/"]
        ).stdout.split()
        prefix = f"{remote}/"
        heads = [h[len(prefix) :] for h in heads_raw if h.startswith(prefix)]
        tags = _run(["git", "tag", "--list", "--format=%(refname:short)"]).stdout.split()
    except subprocess.CalledProcessError as exc:
        print("preflight: ERROR — git ref inspection failed:", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return None
    return heads, tags


def commit_messages(base: str | None, ref: str) -> list[str]:
    """Commit bodies since `base` (exclusive) up to `ref`; all if base None."""
    rev_range = f"{base}..{ref}" if base else ref
    out = _run(["git", "log", "--format=%B%x1e", rev_range]).stdout
    return [m for m in out.split("\x1e") if m.strip()]


def lint_docs_gate(repo_root: Path) -> tuple[int, str]:
    """Fresh markdown-lint run over the checkout (issue #95 freshness gate).

    This is the `make lint-docs` check invoked directly (same interpreter,
    explicit root argument — cwd-independent, no make/python resolution
    variance). A gate is EVIDENCE only when it is fresh: stale green from
    an earlier wave is exactly how v0.37.0 shipped red. A missing linter
    script fails closed — absence of a checker is never evidence of green.
    Returns (returncode, combined stdout+stderr).
    """
    lint_script = repo_root / "scripts" / "lint-markdown.py"
    if not lint_script.exists():
        return 1, (
            f"lint-docs gate: linter not found at {lint_script} — "
            "fail closed (not evidence of green)"
        )
    proc = subprocess.run(
        [sys.executable, str(lint_script), str(repo_root)],  # noqa: S603
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def pi_mirror_gate(repo_root: Path) -> tuple[int, str]:
    """Pi render-parity gate (issue #95 lineage, the Ф3 decommit form).

    Until the Ф3 decommit this gate byte-compared a fresh bridge
    regeneration against the committed integrations/pi mirrors (the
    v0.37.x stale-mirror incidents). With the mirrors out of git there is
    nothing left to go stale, and the gate proves the modern invariant
    instead: the LEGACY bridge render and the ENGINE pi-profile render
    must stay byte-identical over the current source tree
    (scripts/pi_render_check.compare — the cutover finding-A class net:
    the 24.11 plugin-skills attachment loss drifted 46 agents while the
    skill gates stayed green). Both renders land in temp dirs — the repo
    tree is never mutated. A missing renderer, an empty render or a
    builder failure is RED — fail closed, never a silent skip.
    """
    try:
        import pi_render_check  # scripts/ is sys.path[0] for this script
    except ImportError as exc:
        return 1, f"pi render check module not importable — fail closed: {exc}"
    try:
        return pi_render_check.compare(repo_root)
    except Exception as exc:  # a crashed gate is RED, never a pass
        return 1, f"pi render parity gate crashed: {type(exc).__name__}: {exc}"


def test_suite_gate(repo_root: Path,
                    timeout_s: int = DEFAULT_TESTS_TIMEOUT) -> tuple[int, str]:
    """Full pytest battery — the pre-cut test gate (owner directive 2026-12-30).

    The WHOLE suite, not a `-k` selection: one green branch is never
    evidence for the tree (the handoff tail this closes is exactly a
    single-branch battery reaching the cut). Sequential per CR-016 — plain
    `pytest tests/ -q` with no xdist/-n/-x flags (the tree ships no
    addopts ini; passing no parallelism keeps that true even if one ever
    appears: a green parallel run is not a CR-016 run). The suite runs
    with `cwd` pinned to the checkout the cut would be executed from,
    PYTEST_CURRENT_TEST scrubbed so a nested pytest never inherits the
    outer harness marker. A timeout is RED (the cap is a hang net, not a
    budget); an unimportable runner or "no tests ran" (rc 5) is RED —
    absence of a checker is never evidence of green (issue #95 doctrine).
    Returns (returncode, combined stdout+stderr).
    """
    cmd = [sys.executable, "-m", "pytest", "tests/", "-q"]
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    try:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_s,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return 1, (f"test-suite gate: TIMEOUT after {timeout_s}s — a hung suite "
                   "is RED; runs this long belong to the cluster (CR-036)")
    except OSError as exc:  # interpreter/runner missing — fail closed
        return 1, f"test-suite gate: runner not executable ({exc}) — fail closed"
    return proc.returncode, proc.stdout + proc.stderr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--version",
        metavar="vX.Y.Z",
        default=None,
        help="gate a specific release version (default: status only)",
    )
    parser.add_argument(
        "--remote", default="origin", help="remote to fetch and inspect"
    )
    parser.add_argument(
        "--branch", default="main", help="base branch for commit history"
    )
    parser.add_argument(
        "--skip-lint-docs",
        action="store_true",
        help=(
            "skip the lint-docs freshness gate (exploratory/status runs "
            "only — a release cut must NOT skip it; issue #95)"
        ),
    )
    parser.add_argument(
        "--skip-pi-mirror",
        action="store_true",
        help=(
            "skip the pi render-parity gate (exploratory/status runs "
            "only — a release cut must NOT skip it; issue #95 lineage)"
        ),
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help=(
            "skip the full pytest battery (exploratory/status runs "
            "only — a release cut must NOT skip it; owner directive "
            "2026-12-30)"
        ),
    )
    parser.add_argument(
        "--tests-timeout",
        type=int,
        default=DEFAULT_TESTS_TIMEOUT,
        metavar="SECONDS",
        help=f"wall-clock cap for the test battery; a timeout is RED (default {DEFAULT_TESTS_TIMEOUT})",
    )
    args = parser.parse_args(argv)

    inside = _run(["git", "rev-parse", "--git-dir"], check=False)
    if inside.returncode != 0:
        print("preflight: ERROR — not a git repository", file=sys.stderr)
        return EXIT_ERROR

    refs = git_refs(args.remote)
    if refs is None:
        return EXIT_ERROR
    heads, tags = refs

    version_tags = sorted(
        (v for t in tags if (v := parse_version(t))), key=lambda v: v or (0, 0, 0)
    )
    latest = format_version(version_tags[-1]) if version_tags else None

    open_trains, stale_trains = classify_refs(heads, tags)

    if open_trains:
        # Report EVERY open train — multiple parallel sessions can each
        # hold one, and hiding all but the first misleads the operator.
        for train in open_trains:
            print(f"open train: {train} (no matching tag on origin)")
        train = open_trains[0]
        print(
            f"STOP: train {train[len('release/') :]} is already running "
            "(another session owns it) — cut the NEXT version instead"
        )
        print("preflight: BLOCKED (exit 2)")
        return EXIT_OPEN_TRAIN

    for stale in stale_trains:
        print(
            f"WARNING: stale branch {stale} — its tag exists, so the train "
            "is closed but the branch was never deleted; escalate to the "
            "owner (no auto-cleanup, ADR 0026)"
        )

    requested: str | None = None
    if args.version:
        if parse_canonical_version(args.version) is None:
            print(
                f"preflight: ERROR — bad version {args.version!r} "
                "(canonical vX.Y.Z only; rc/build suffixes are rejected)",
                file=sys.stderr,
            )
            return EXIT_ERROR
        requested = args.version if args.version.startswith("v") else f"v{args.version}"
        occupant = version_taken(requested, heads, tags)
        if occupant:
            print(f"version {requested} is already taken by {occupant}")
            print("preflight: BLOCKED (exit 3)")
            return EXIT_VERSION_TAKEN

    current = version_tags[-1] if version_tags else (0, 0, 0)

    # Freshness gate (issue #95): a red lint-docs can no longer slip past
    # the cut. Runs AFTER the train-state short-circuits (2/3) so train
    # diagnostics still print first, and BEFORE the version proposal —
    # a red gate never coexists with a "claim it NOW" recommendation.
    if not args.skip_lint_docs:
        rc, output = lint_docs_gate(REPO_ROOT)
        if rc != 0:
            print("lint-docs gate: FAIL (fresh run at preflight time)")
            tail = "\n".join(output.strip().splitlines()[-12:])
            if tail:
                print(tail)
            print(
                "STOP: lint-docs gate is red — remediate the tree before "
                "cutting (issue #95); this preflight cannot hand a red "
                "gate to the release train."
            )
            print("preflight: BLOCKED (exit 4)")
            return EXIT_RED_GATE
        print("lint-docs gate: PASS (fresh run)")

    if not args.skip_pi_mirror:
        rc, output = pi_mirror_gate(REPO_ROOT)
        if rc != 0:
            print("pi-mirror gate: FAIL (fresh bridge render vs engine render)")
            print(output)
            print(
                "STOP: the pi render pipelines disagree — fix the engine "
                "profile or the bridge assembly before cutting (issue #95 "
                "lineage); this preflight cannot hand a drifting render "
                "pipeline to the release train."
            )
            print("preflight: BLOCKED (exit 4)")
            return EXIT_RED_GATE
        print("pi-mirror gate: PASS (bridge and engine renders byte-identical)")

    # Full-suite battery (owner directive 2026-12-30): the pre-cut check
    # runs the WHOLE pytest suite in this single home — the light slice
    # gates and the cluster-job step 3 never guaranteed a green tree AT
    # the cut decision. Last in the chain per CR-079 (the most expensive
    # refutation dies after the cheap ones).
    if not args.skip_tests:
        rc, output = test_suite_gate(REPO_ROOT, args.tests_timeout)
        if rc != 0:
            print(f"test-suite gate: FAIL (full pytest battery, "
                  f"sequential, rc {rc}, timeout {args.tests_timeout}s)")
            tail = "\n".join(output.strip().splitlines()[-20:])
            if tail:
                print(tail)
            print(
                "STOP: the full test suite is red at preflight time — "
                "re-run each failed node alone before triage (CR-016); "
                "this preflight cannot hand a red tree to the release "
                "train."
            )
            print("preflight: BLOCKED (exit 5)")
            return EXIT_TESTS_RED
        summary = next((ln for ln in reversed(output.strip().splitlines())
                        if " passed" in ln or "failed" in ln), f"rc {rc}")
        print(f"test-suite gate: PASS (full pytest battery, sequential: {summary})")

    try:
        messages = commit_messages(latest, f"{args.remote}/{args.branch}")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or str(exc)
        print(
            "preflight: ERROR — cannot read commit history for "
            f"{args.remote}/{args.branch}: {detail}",
            file=sys.stderr,
        )
        return EXIT_ERROR
    counts = scan_commits(messages)
    proposed, reason = next_version(current, counts)
    print(f"latest tag: {latest or 'none'}")
    print(f"open trains: {', '.join(open_trains) if open_trains else 'none'}")
    print(
        f"proposed next version: {format_version(proposed)} — {reason} "
        f"({counts['feat']} feat, {counts['fix']} fix, {counts['other']} other)"
    )
    if requested:
        print(
            f"version {requested} is free — claim it NOW (ADR 0026): "
            f"git switch -c release/{requested} && git push -u origin "
            f"release/{requested}, then verify: git ls-remote --heads "
            f"{args.remote} refs/heads/release/{requested} must equal local HEAD"
        )
    else:
        print(
            "preflight: OK — train free; re-run with "
            "--version vX.Y.Z to gate a specific cut"
        )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
