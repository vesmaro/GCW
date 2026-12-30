"""Tests for scripts/release_preflight.py (ADR 0026 release-train lock).

Unit tests cover the pure logic (version parsing, open-train
classification, SemVer proposal). Functional tests run the script
end-to-end against a LOCAL bare repository used as the remote — no
network is touched anywhere.

Hermeticity contract (preflight-triage wave, 2026-12-01): no test in
this file may depend on the state of the checkout it runs from. The
script's freshness gates (lint-docs, pi-mirror) consult REPO_ROOT —
the live tree — which on a working desk carries untracked drafts and
sibling worktrees and turns any gate red. Train-mechanics tests
therefore run through the stub-twin harness (lint stub green,
--skip-pi-mirror), the gate mechanics have their own dedicated tests
below, and the render-parity green path runs against a snapshot of
the COMMITTED tree. A dirty working tree can no longer decide any
verdict here.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile

import release_preflight as rp


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "release_preflight.py"
REAL_LINTER = REPO_ROOT / "scripts" / "lint-markdown.py"

# Deterministic MD034 violation (bare URL) — a one-line file the real
# linter always flags, for fixture trees that must RED a gate.
_MD_VIOLATION = "x http://desk-noise.example.com y\n"


# ── Unit: version parsing ────────────────────────────────────────────────────


def test_parse_version_accepts_v_prefix_and_suffixes():
    assert rp.parse_version("v1.2.3") == (1, 2, 3)
    assert rp.parse_version("1.2.3") == (1, 2, 3)
    assert rp.parse_version("v0.28.0-rc.1") == (0, 28, 0)


def test_parse_version_rejects_non_versions():
    assert rp.parse_version("release/v1.2.3") is None
    assert rp.parse_version("main") is None
    assert rp.parse_version("v1.2") is None


def test_is_train_branch_exact_versions_only():
    assert rp.is_train_branch("release/v1.2.3") is True
    assert rp.is_train_branch("release/v1.2") is False
    assert rp.is_train_branch("release/v1.2.x") is False
    assert rp.is_train_branch("feat/some-branch") is False


# ── Unit: open-train classification (ADR 0026 invariant) ────────────────────


def test_classify_refs_branch_without_tag_is_open_train():
    open_trains, stale = rp.classify_refs(
        ["main", "release/v0.29.0"], ["v0.28.0"]
    )
    assert open_trains == ["release/v0.29.0"]
    assert stale == []


def test_classify_refs_branch_with_tag_is_stale_not_open():
    open_trains, stale = rp.classify_refs(
        ["release/v0.28.0", "release/v0.29.0"], ["v0.28.0"]
    )
    assert open_trains == ["release/v0.29.0"]
    assert stale == ["release/v0.28.0"]


def test_classify_refs_no_trains():
    assert rp.classify_refs(["main", "feat/x"], ["v1.0.0"]) == ([], [])


def test_version_taken_by_branch_and_tag():
    heads = ["release/v0.29.0"]
    tags = ["v0.30.0"]
    assert rp.version_taken("v0.29.0", heads, tags) == "branch release/v0.29.0"
    assert rp.version_taken("v0.30.0", heads, tags) == "tag v0.30.0"
    assert rp.version_taken("v0.31.0", heads, tags) is None


# ── Unit: commit scanning and SemVer proposal (canon bump table) ────────────


def test_scan_commits_counts_kinds_and_breaking():
    counts = rp.scan_commits(
        [
            "feat(agents): add handoffs\n",
            "fix(core): patch leak\n",
            "feat(api)!: drop v1 endpoint\n",
            "chore: bump\n\nBREAKING CHANGE: config renamed\n",
            "random subject without type\n",
        ]
    )
    assert counts == {"feat": 2, "fix": 1, "other": 2, "breaking": 2}


def test_next_version_breaking_post_1_is_major():
    proposed, reason = rp.next_version((1, 4, 2), {"feat": 0, "fix": 1, "other": 0, "breaking": 1})
    assert proposed == (2, 0, 0)
    assert "major" in reason


def test_next_version_breaking_during_0x_is_minor():
    proposed, reason = rp.next_version((0, 28, 0), {"feat": 0, "fix": 0, "other": 3, "breaking": 1})
    assert proposed == (0, 29, 0)
    assert "0.x" in reason


def test_next_version_feat_is_minor_and_resets_patch():
    proposed, _ = rp.next_version((1, 4, 7), {"feat": 1, "fix": 3, "other": 0, "breaking": 0})
    assert proposed == (1, 5, 0)


def test_next_version_fix_only_is_patch():
    proposed, _ = rp.next_version((0, 28, 0), {"feat": 0, "fix": 2, "other": 5, "breaking": 0})
    assert proposed == (0, 28, 1)


# ── Functional: end-to-end against a LOCAL bare remote (no network) ─────────


def _git(*args, cwd):
    subprocess.run(
        ["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True
    )


def _commit(cwd, message):
    _git(
        "-c", "user.name=test",
        "-c", "user.email=test@example.com",
        "commit", "--allow-empty", "-m", message,
        cwd=cwd,
    )


def _make_clone(tmp_path):
    bare = tmp_path / "remote.git"
    _git("init", "--bare", "--initial-branch", "main", str(bare), cwd=tmp_path)
    clone = tmp_path / "clone"
    _git("clone", str(bare), str(clone), cwd=tmp_path)
    _commit(clone, "chore: baseline")
    _git("push", "-u", "origin", "main", cwd=clone)
    return bare, clone


def _tag_and_push(clone, version):
    _git(
        "-c", "user.name=test",
        "-c", "user.email=test@example.com",
        "tag", "-a", version, "-m", f"Release {version}",
        cwd=clone,
    )
    _git("push", "origin", version, cwd=clone)


def _run_preflight(clone, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(clone),
        capture_output=True,
        text=True,
    )


def test_preflight_free_train_proposes_version(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "feat(core): new capability")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight_hermetic(tmp_path, clone)

    assert result.returncode == rp.EXIT_OK, result.stderr
    assert "latest tag: v0.28.0" in result.stdout
    assert "proposed next version: v0.29.0" in result.stdout
    assert "open trains: none" in result.stdout


def test_preflight_open_train_blocks_with_exit_2(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    # The OTHER session claimed a train and has not closed it yet.
    _git("switch", "-c", "release/v0.29.0", cwd=clone)
    _commit(clone, "chore(release): v0.29.0")
    _git("push", "-u", "origin", "release/v0.29.0", cwd=clone)
    _git("switch", "main", cwd=clone)

    result = _run_preflight(clone)

    assert result.returncode == rp.EXIT_OPEN_TRAIN
    assert "release/v0.29.0" in result.stdout
    assert "already running" in result.stdout


def test_preflight_stale_branch_warns_but_does_not_block(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    # Closed release whose remote branch was never deleted (broken invariant).
    _git("switch", "-c", "release/v0.28.0", cwd=clone)
    _git("push", "-u", "origin", "release/v0.28.0", cwd=clone)
    _git("switch", "main", cwd=clone)

    result = _run_preflight_hermetic(tmp_path, clone)

    assert result.returncode == rp.EXIT_OK, result.stderr
    assert "stale branch release/v0.28.0" in result.stdout
    assert "escalate to the owner" in result.stdout


def test_preflight_version_taken_by_tag_exit_3(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _tag_and_push(clone, "v0.29.0")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight(clone, "--version", "v0.29.0")

    assert result.returncode == rp.EXIT_VERSION_TAKEN
    assert "tag v0.29.0" in result.stdout


def test_preflight_version_taken_by_open_branch_exit_2_wins(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    _git("switch", "-c", "release/v0.29.0", cwd=clone)
    _git("push", "-u", "origin", "release/v0.29.0", cwd=clone)
    _git("switch", "main", cwd=clone)

    result = _run_preflight(clone, "--version", "v0.29.0")

    # Open train takes precedence over the per-version check (ADR 0026).
    assert result.returncode == rp.EXIT_OPEN_TRAIN


def test_preflight_free_version_gives_claim_recipe(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight_hermetic(tmp_path, clone, "--version", "v0.29.0")

    assert result.returncode == rp.EXIT_OK, result.stderr
    assert "v0.29.0 is free" in result.stdout
    assert "git push -u origin release/v0.29.0" in result.stdout


def test_preflight_bad_version_is_environment_error(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight(clone, "--version", "not-a-version")

    assert result.returncode == rp.EXIT_ERROR


# ── Unit: canonical --version gate (rc/build suffixes rejected) ──────────────


def test_parse_canonical_version_accepts_only_canonical():
    assert rp.parse_canonical_version("v1.2.3") == (1, 2, 3)
    assert rp.parse_canonical_version("1.2.3") == (1, 2, 3)
    assert rp.parse_canonical_version("v0.28.0-rc.1") is None
    assert rp.parse_canonical_version("v1.2.3.4") is None
    assert rp.parse_canonical_version("v1.2") is None
    assert rp.parse_canonical_version("main") is None


def test_parse_version_stays_tolerant_for_existing_tags():
    # parse_version classifies already-pushed tags (rc-suffixed ones exist);
    # only the --version gate is strict.
    assert rp.parse_version("v0.28.0-rc.1") == (0, 28, 0)


def test_preflight_rejects_suffixed_version_with_clean_error(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight(clone, "--version", "v0.29.0-rc.1")

    assert result.returncode == rp.EXIT_ERROR
    assert "Traceback" not in result.stderr
    assert "canonical" in result.stderr


# ── Functional: reporting and error-surface hardening ────────────────────────


def test_preflight_reports_every_open_train(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    for version in ("v0.29.0", "v0.30.0"):
        _git("switch", "-c", f"release/{version}", cwd=clone)
        _commit(clone, f"chore(release): {version}")
        _git("push", "-u", "origin", f"release/{version}", cwd=clone)
        _git("switch", "main", cwd=clone)

    result = _run_preflight(clone)

    assert result.returncode == rp.EXIT_OPEN_TRAIN
    assert "open train: release/v0.29.0" in result.stdout
    assert "open train: release/v0.30.0" in result.stdout


def test_preflight_bad_branch_is_clean_environment_error(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)

    result = _run_preflight_hermetic(tmp_path, clone, "--branch", "no-such-branch")

    assert result.returncode == rp.EXIT_ERROR
    assert "Traceback" not in result.stderr
    assert "no-such-branch" in result.stderr


# ── Functional: P1 regression — local tags survive the fetch ─────────────────


def test_preflight_keeps_local_tags_missing_on_origin(tmp_path):
    # ADR-0026 window: the tag is created LOCALLY before the push. The old
    # `fetch --prune-tags` deleted exactly those local-only tags.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    _git(
        "-c", "user.name=test",
        "-c", "user.email=test@example.com",
        "tag", "-a", "v0.29.0", "-m", "local claim (not pushed yet)",
        cwd=clone,
    )

    result = _run_preflight_hermetic(tmp_path, clone)

    assert result.returncode == rp.EXIT_OK, result.stderr
    local_tags = subprocess.run(
        ["git", "tag", "--list", "--format=%(refname:short)"],
        cwd=str(clone), capture_output=True, text=True, check=True,
    ).stdout.split()
    assert "v0.29.0" in local_tags


# ── Unit: lint-docs freshness gate (issue #95) ───────────────────────────────


def test_lint_docs_gate_fails_closed_on_missing_linter(tmp_path):
    # Absence of the checker is never evidence of green: a checkout
    # without scripts/lint-markdown.py must RED the gate, not skip it.
    rc, output = rp.lint_docs_gate(tmp_path)
    assert rc != 0
    assert "fail closed" in output


def test_lint_docs_gate_runs_linter_and_returns_its_rc(tmp_path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    stub = scripts / "lint-markdown.py"
    stub.write_text(
        "import os, sys\n"
        "sys.stderr.write('stub linter output\\n')\n"
        "sys.exit(int(os.environ.get('GCW_TEST_LINT_RC', '0')))\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GCW_TEST_LINT_RC", "0")
    rc, output = rp.lint_docs_gate(tmp_path)
    assert rc == 0
    assert "stub linter output" in output

    # red linter propagates its rc through the gate
    monkeypatch.setenv("GCW_TEST_LINT_RC", "1")
    rc, output = rp.lint_docs_gate(tmp_path)
    assert rc == 1
    assert "stub linter output" in output


def _make_git_repo_tree(tmp_path, name="lintrepo") -> Path:
    """A git-repo twin carrying the REAL lint-markdown.py as tracked content.

    The gate under test (rp.lint_docs_gate) needs <tree>/scripts/lint-
    markdown.py; committing the twin's baseline gives the linter's
    untracked-noise filter a real tracked/untracked distinction to work
    with (see scripts/lint-markdown.py _untracked_noise).
    """
    tree = tmp_path / name
    (tree / "scripts").mkdir(parents=True)
    (tree / "scripts" / "lint-markdown.py").write_bytes(REAL_LINTER.read_bytes())
    (tree / "docs").mkdir()
    (tree / "docs" / "ok.md").write_text("# Clean doc\n\nplain text\n", encoding="utf-8")
    _git("init", "--initial-branch", "main", str(tree), cwd=tmp_path)
    _git("add", ".", cwd=tree)
    _commit(tree, "chore: lint twin baseline")
    return tree


def test_lint_docs_gate_ignores_untracked_desk_noise(tmp_path):
    # Preflight-triage wave: a working desk carries UNTRACKED scratch
    # markdown (the owner's drafts/, sibling git worktrees under wt/)
    # that is part of no release. The freshness gate must judge tracked
    # content, not desk noise: untracked violating files are skipped and
    # the gate stays green over an otherwise clean tree.
    tree = _make_git_repo_tree(tmp_path)
    for rel in ("drafts/scratch.md", "wt/sibling-wt/docs/sibling.md"):
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_MD_VIOLATION, encoding="utf-8")

    rc, output = rp.lint_docs_gate(tree)

    assert rc == 0, output
    assert "PASS" in output


def test_lint_docs_gate_red_on_tracked_violation_even_under_drafts(tmp_path):
    # Fail-closed for COMMITTED content: a tracked file under the
    # desk-noise directory NAME is still part of a release and must red
    # the gate — top-level drafts/ carries tracked canon drafts in the
    # real repo (drafts/canon-unification/), so skipping by name would
    # be a coverage hole.
    tree = _make_git_repo_tree(tmp_path)
    tracked = tree / "drafts" / "canon-like" / "tracked.md"
    tracked.parent.mkdir(parents=True)
    tracked.write_text(_MD_VIOLATION, encoding="utf-8")
    _git("add", ".", cwd=tree)
    _commit(tree, "chore: tracked violation under drafts/")

    rc, output = rp.lint_docs_gate(tree)

    assert rc != 0
    assert "tracked.md" in output


def test_lint_docs_gate_full_scan_outside_a_git_repo(tmp_path):
    # Without git there is no tracked/untracked distinction: the noise
    # filter must degrade to a full scan (the pre-2026-12 behavior,
    # fail closed) — a plain directory with violations still reds.
    tree = tmp_path / "plainrepo"
    (tree / "scripts").mkdir(parents=True)
    (tree / "scripts" / "lint-markdown.py").write_bytes(REAL_LINTER.read_bytes())
    (tree / "docs").mkdir()
    (tree / "docs" / "bad.md").write_text(_MD_VIOLATION, encoding="utf-8")

    rc, output = rp.lint_docs_gate(tree)

    assert rc != 0
    assert "bad.md" in output


# ── Functional: red gate blocks the cut (issue #95) ──────────────────────────


def _make_lint_stub_repo(tmp_path) -> Path:
    """A checkout twin whose lint-markdown.py is a controllable stub.

    The real script is copied next to the stubs so its REPO_ROOT (and thus
    the gates' script paths) resolve inside the twin, while git state still
    comes from the cwd (the clone) — offline, deterministic, independent of
    the real tree's state. The pi render-parity gate is SKIPPED in these
    runs (--skip-pi-mirror, the documented exploratory flag): a twin that
    could render both pipelines green would be a full GCW source tree, and
    these tests' subject is the train/lint mechanics. The gate itself is
    covered directly by the pi-mirror unit tests below.
    """
    twin = tmp_path / "lintrepo"
    (twin / "scripts").mkdir(parents=True)
    (twin / "scripts" / "release_preflight.py").write_bytes(SCRIPT.read_bytes())
    (twin / "scripts" / "lint-markdown.py").write_text(
        "import os, sys\n"
        "print('stub lint rc=' + os.environ.get('GCW_TEST_LINT_RC', '?'))\n"
        "sys.exit(int(os.environ.get('GCW_TEST_LINT_RC', '0')))\n",
        encoding="utf-8",
    )
    return twin


def _run_preflight_from(script_repo: Path, clone, *args, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(script_repo / "scripts" / "release_preflight.py"), *args],
        cwd=str(clone),
        capture_output=True,
        text=True,
        env=env,
    )


def _run_preflight_hermetic(tmp_path, clone, *args):
    """Train-mechanics runs: the real script, hermetic gates.

    The subject of these tests is the train state machine (tags, trains,
    classification, claim recipes, error surfaces) — the freshness gates
    are out of scope and must not read the operator's live tree (a desk
    with untracked drafts or sibling worktrees lints red and would flip
    every EXIT_OK expectation into exit 4). The lint stub runs green by
    EXPLICIT env (deterministic even if some ambient GCW_TEST_LINT_RC
    leaked into the pytest process), the pi gate uses its documented
    exploratory skip, and the full-suite battery (exit 5, owner directive
    2026-12-30) is skipped too — the twin checkout carries no suite, and
    a train-mechanics test must never spawn the live one. Gate behavior
    itself is covered by the dedicated gate tests below.
    """
    twin = _make_lint_stub_repo(tmp_path)
    return _run_preflight_from(
        twin, clone, "--skip-pi-mirror", "--skip-tests", *args,
        env_extra={"GCW_TEST_LINT_RC": "0"},
    )


def test_preflight_red_lint_gate_blocks_free_train(tmp_path, monkeypatch):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "feat(core): new capability")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_lint_stub_repo(tmp_path)
    monkeypatch.setenv("GCW_TEST_LINT_RC", "1")

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror")

    assert result.returncode == rp.EXIT_RED_GATE, result.stdout
    assert "lint-docs gate: FAIL" in result.stdout
    assert "STOP" in result.stdout
    # A red gate must never coexist with a claim recommendation.
    assert "claim it NOW" not in result.stdout


def test_preflight_green_lint_gate_passes_free_train(tmp_path, monkeypatch):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_lint_stub_repo(tmp_path)
    monkeypatch.setenv("GCW_TEST_LINT_RC", "0")

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror", "--skip-tests")

    assert result.returncode == rp.EXIT_OK, result.stderr
    assert "lint-docs gate: PASS" in result.stdout
    assert "proposed next version" in result.stdout


def test_preflight_skip_lint_docs_flag_bypasses_red_gate(tmp_path, monkeypatch):
    # The documented escape hatch for exploratory/status runs: explicit
    # flag, and the output carries no gate line at all.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_lint_stub_repo(tmp_path)
    monkeypatch.setenv("GCW_TEST_LINT_RC", "1")

    result = _run_preflight_from(twin, clone, "--skip-lint-docs", "--skip-pi-mirror",
                                 "--skip-tests")

    assert result.returncode == rp.EXIT_OK, result.stderr
    assert "lint-docs gate" not in result.stdout
    assert "pi-mirror gate" not in result.stdout


def test_preflight_open_train_short_circuits_before_lint_gate(tmp_path, monkeypatch):
    # Train diagnostics keep priority: an open train exits 2 without
    # spending the lint pass.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    _git("switch", "-c", "release/v0.29.0", cwd=clone)
    _commit(clone, "chore(release): v0.29.0")
    _git("push", "-u", "origin", "release/v0.29.0", cwd=clone)
    _git("switch", "main", cwd=clone)
    twin = _make_lint_stub_repo(tmp_path)
    monkeypatch.setenv("GCW_TEST_LINT_RC", "1")

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror")

    assert result.returncode == rp.EXIT_OPEN_TRAIN
    assert "lint-docs gate" not in result.stdout


def test_preflight_red_pi_gate_blocks_free_train(tmp_path):
    # The pi gate inside the preflight: a twin with NO renderable pi
    # pipeline (no builder at all) must RED the train (exit 4) — a missing
    # render reference is fail-closed, never a silent pass (issue #95
    # lineage: gate evidence must be collected fresh, at preflight time).
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_lint_stub_repo(tmp_path)  # lint stub pinned green below

    result = _run_preflight_from(twin, clone, env_extra={"GCW_TEST_LINT_RC": "0"})

    assert result.returncode == rp.EXIT_RED_GATE, result.stdout
    assert "pi-mirror gate: FAIL" in result.stdout
    assert "STOP" in result.stdout


def test_preflight_lint_gate_ignores_untracked_desk_noise(tmp_path):
    # End-to-end acceptance of the desk-noise exclusion (preflight-triage
    # wave): the preflight gates a checkout twin that carries untracked
    # scratch markdown (drafts/, sibling worktrees under wt/) — the train
    # must stay free with the lint gate PASSING on tracked content.
    # Before the exclusion this exact state exited 4 (RED_GATE): the
    # operator's desk decided the verdict.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)
    twin = tmp_path / "deskrepo"
    (twin / "scripts").mkdir(parents=True)
    (twin / "scripts" / "release_preflight.py").write_bytes(SCRIPT.read_bytes())
    (twin / "scripts" / "lint-markdown.py").write_bytes(REAL_LINTER.read_bytes())
    _git("init", "--initial-branch", "main", str(twin), cwd=tmp_path)
    _git("add", ".", cwd=twin)
    _commit(twin, "chore: gate scripts (tracked baseline)")
    (twin / "drafts" / "scratch.md").parent.mkdir(parents=True)
    (twin / "drafts" / "scratch.md").write_text(_MD_VIOLATION, encoding="utf-8")
    sibling = twin / "wt" / "sibling" / "docs"
    sibling.mkdir(parents=True)
    (sibling / "sibling.md").write_text(_MD_VIOLATION, encoding="utf-8")

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror", "--skip-tests")

    assert result.returncode == rp.EXIT_OK, result.stdout
    assert "lint-docs gate: PASS" in result.stdout
    assert "proposed next version" in result.stdout


# ── Unit: pi render-parity gate (issue #95 lineage, the Ф3 decommit form) ───


def _snapshot_head(tmp_path) -> Path:
    """Extract the COMMITTED tree (git archive HEAD) into tmp_path/snap.

    The snapshot, not the operator's working checkout, is the source of
    BOTH the rendered corpus and the code that renders it — untracked
    drafts, sibling worktrees and mid-wave uncommitted installer edits
    cannot decide the verdict (see the module hermeticity contract).
    """
    proc = subprocess.run(
        ["git", "archive", "--format=tar", "HEAD"],
        cwd=str(REPO_ROOT),
        check=True,
        capture_output=True,
    )
    snap = tmp_path / "snap"
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tf:
        tf.extractall(snap, filter="data")  # noqa: S202 — trusted local git output
    return snap


def test_pi_mirror_gate_green_on_fresh_tree(tmp_path):
    # The bridge and engine renders must agree byte-for-byte over a
    # CONSISTENT tree — since the Ф3 decommit this IS the pi freshness
    # contract (there are no committed mirrors left to go stale); the
    # same check is `make pi-render-check`. Hermetic form: the oracle
    # runs in a subprocess rooted at the committed-tree snapshot, so
    # code and corpus both come from HEAD (a dirty working tree on the
    # operator's desk — or an uncommitted mid-wave installer edit —
    # must not produce a false red; the LIVE-tree freshness contract
    # stays with `make pi-render-check` and real preflight runs, and
    # committed drift still reds this test deterministically — split
    # TL-RATIFIED 2026-12-01).
    snap = _snapshot_head(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(snap / "scripts" / "pi_render_check.py"), "--root", str(snap)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "0 diffs" in proc.stdout


def test_pi_mirror_gate_red_on_failing_builder(tmp_path):
    # A bridge builder that fails loudly must RED the gate — a broken
    # render pipeline is never evidence of green (the stale-committed-
    # copy red case retired with its subject: no committed mirrors).
    twin = tmp_path / "twinrepo"
    pi = twin / "integrations" / "pi"
    pi.mkdir(parents=True)
    (pi / "build-bridge.py").write_text(
        "def main() -> int:\n"
        "    raise RuntimeError('boom — broken build')\n",
        encoding="utf-8",
    )

    rc, output = rp.pi_mirror_gate(twin)
    assert rc != 0
    assert "bridge build crashed" in output
    assert "RuntimeError" in output


def test_pi_mirror_gate_fails_closed_without_builder(tmp_path):
    # A checkout without the builder is not evidence of a fresh mirror.
    rc, output = rp.pi_mirror_gate(tmp_path)
    assert rc != 0
    assert "fail closed" in output


# ── Unit: full-suite battery (owner directive 2026-12-30, CR-016) ───────────


def test_suite_gate_invokes_the_full_sequential_suite(tmp_path, monkeypatch):
    """The battery is the WHOLE suite (`pytest tests/ -q`), sequential — no
    xdist/-n/-x, no -k selection (one green branch is never evidence for
    the tree) — pinned to the checkout's root with a wall-clock timeout,
    PYTEST_CURRENT_TEST scrubbed from the child env."""
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = list(cmd)
        seen["kw"] = kw
        return subprocess.CompletedProcess(cmd, 0, "2603 passed in 5.02s\n", "")

    monkeypatch.setattr(rp.subprocess, "run", fake_run)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "outer::node (call)")
    rc, output = rp.test_suite_gate(tmp_path, timeout_s=77)
    assert rc == 0
    assert "2603 passed" in output
    assert seen["cmd"][-2:] == ["tests/", "-q"]
    assert "-m" in seen["cmd"] and "pytest" in seen["cmd"]
    for parallel in ("-n", "-x", "--exitfirst"):
        assert parallel not in seen["cmd"]
        assert not any(a.startswith(f"{parallel}=") for a in seen["cmd"])
    assert not any(a.startswith("-k") for a in seen["cmd"])
    assert seen["kw"]["cwd"] == str(tmp_path)
    assert seen["kw"]["timeout"] == 77
    assert "PYTEST_CURRENT_TEST" not in seen["kw"]["env"]


def test_suite_gate_timeout_is_red(tmp_path, monkeypatch):
    def hang(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))

    monkeypatch.setattr(rp.subprocess, "run", hang)
    rc, output = rp.test_suite_gate(tmp_path, timeout_s=5)
    assert rc != 0
    assert "TIMEOUT" in output


def test_suite_gate_missing_runner_fails_closed(tmp_path, monkeypatch):
    def boom(cmd, **kw):
        raise OSError("no interpreter")

    monkeypatch.setattr(rp.subprocess, "run", boom)
    rc, output = rp.test_suite_gate(tmp_path, timeout_s=60)
    assert rc != 0
    assert "fail closed" in output


def test_suite_gate_propagates_red_and_no_tests(tmp_path, monkeypatch):
    # A red suite propagates; pytest's "no tests ran" (rc 5) is RED too —
    # absence of a checker is never evidence of green (issue #95 doctrine).
    for rc_want, out in ((1, "1 failed in 2.01s"), (5, "no tests ran in 0.01s")):
        monkeypatch.setattr(
            rp.subprocess, "run",
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, rc_want, out + "\n", ""))
        rc, output = rp.test_suite_gate(tmp_path)
        assert rc == rc_want
        assert out in output


# ── Functional: the battery blocks / passes / is escapable ──────────────────


def _make_battery_twin(tmp_path, ok: bool) -> Path:
    twin = _make_lint_stub_repo(tmp_path)
    tests = twin / "tests"
    tests.mkdir()
    body = "def test_ok():\n    assert True\n" if ok else "def test_bad():\n    assert False\n"
    (tests / "test_battery.py").write_text(body, encoding="utf-8")
    return twin


def test_preflight_red_battery_blocks_free_train(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_battery_twin(tmp_path, ok=False)

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror", "--tests-timeout", "120",
                                 env_extra={"GCW_TEST_LINT_RC": "0"})

    assert result.returncode == rp.EXIT_TESTS_RED, result.stdout
    assert "test-suite gate: FAIL" in result.stdout
    assert "STOP" in result.stdout and "CR-016" in result.stdout
    # a red battery never coexists with a claim recommendation
    assert "claim it NOW" not in result.stdout


def test_preflight_green_battery_passes_free_train(tmp_path):
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _commit(clone, "fix(core): patch")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_battery_twin(tmp_path, ok=True)

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror", "--tests-timeout", "120",
                                 env_extra={"GCW_TEST_LINT_RC": "0"})

    assert result.returncode == rp.EXIT_OK, result.stdout
    assert "test-suite gate: PASS (full pytest battery, sequential:" in result.stdout


def test_preflight_skip_tests_flag_bypasses_battery(tmp_path):
    # Documented exploratory escape: the gate line never prints at all.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_battery_twin(tmp_path, ok=False)

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror", "--skip-tests",
                                 env_extra={"GCW_TEST_LINT_RC": "0"})

    assert result.returncode == rp.EXIT_OK, result.stdout
    assert "test-suite gate" not in result.stdout


def test_preflight_battery_runs_last_cheapest_refutation_first(tmp_path):
    # CR-079 ordering: a red lint gate short-circuits BEFORE the battery is
    # spent, and the battery red (exit 5) only appears past the cheap gates.
    _, clone = _make_clone(tmp_path)
    _tag_and_push(clone, "v0.28.0")
    _git("push", "origin", "main", cwd=clone)
    twin = _make_battery_twin(tmp_path, ok=False)

    result = _run_preflight_from(twin, clone, "--skip-pi-mirror",
                                 env_extra={"GCW_TEST_LINT_RC": "1"})

    assert result.returncode == rp.EXIT_RED_GATE, result.stdout
    assert "test-suite gate" not in result.stdout
