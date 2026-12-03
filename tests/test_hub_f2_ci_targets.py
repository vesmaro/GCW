"""Ф2 Makefile target tests (hub-architecture F2, lane B).

Contract under test: the three Ф2 targets are ADDITIVE (no existing
target/recipe touched), help-labelled as standalone Ф2 gates (wiring into
the CI pipeline is a separate ratification decision, CR-033), never
referenced from `make verify` / `make test` recipes, and behave per their
documented exit-code contract (0 green / 1 FAIL / 3 PENDING / 2 usage).
diff-gate must render a plan and refuse an --out path inside the repo.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MAKEFILE = REPO / "Makefile"

LEGACY_TARGETS = (
    "help", "list", "list-installed", "install-all", "uninstall-all",
    "install-skills", "install-agents", "install-instructions",
    "install-skill", "uninstall-skill", "install-agent", "uninstall-agent",
    "install-plugin", "uninstall-plugin", "interactive", "lint", "lint-docs",
    "audit-markdown", "health-check", "agent-test", "update", "test",
    "install-deps", "artifacts-dir", "verify-log", "test-log", "sync-check",
    "cleanup-extensions", "release-preflight", "model-manager",
    "sync-shared-skills", "registry", "docs-regen", "docs-check",
    "install-zcode", "uninstall-zcode", "list-zcode", "verify-zcode",
    "pi-build", "pi-install", "pi-link", "pi-uninstall", "pi-list",
    "pi-verify", "pi-clean", "hermes-status", "pi-connect-project",
    "verify",
)
F2_TARGETS = ("verify-gates", "lock-fresh", "diff-gate")

F2_ENV = {
    "PATH": "/usr/bin:/bin",
    "PYTHONDONTWRITEBYTECODE": "1",
}


def run_make(*args: str, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(F2_ENV)
    env.pop("ZCODE_HOME", None)  # Ф2 targets deploy nothing; keep the run hermetic
    if env_extra:
        env.update(env_extra)
    make = "/usr/bin/make" if os.path.exists("/usr/bin/make") else "make"
    return subprocess.run(
        [make, "-C", str(REPO), *args],
        env=env, capture_output=True, text=True, timeout=600,
    )


def recipe_block(makefile_text: str, target: str) -> str:
    """The recipe block of a top-level target (up to the next target line)."""
    lines = makefile_text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith(f"{target}:") and not line.startswith("\t"):
            start = i
            break
    assert start is not None, f"target {target} not found"
    block = [lines[start]]
    for line in lines[start + 1:]:
        if line and not line.startswith(("\t", "#")) and ":" in line:
            break
        block.append(line)
    return "\n".join(block)


# -- additivity ----------------------------------------------------------------

def test_f2_targets_present_and_legacy_targets_intact():
    text = MAKEFILE.read_text(encoding="utf-8")
    phony = next(line for line in text.splitlines() if line.startswith(".PHONY:"))
    for target in LEGACY_TARGETS:
        assert f"{target} " in phony or phony.rstrip().endswith(target), f"legacy target lost: {target}"
    for target in F2_TARGETS:
        assert f"{target}" in phony, f"Ф2 target missing from .PHONY: {target}"
    # spot-check legacy recipes are byte-stable in their command lines
    assert "scripts/manage_customizations.py verify" in recipe_block(text, "verify")
    assert "-m pytest tests/" in recipe_block(text, "test")
    assert "scripts/manage_customizations.py install-all" in recipe_block(text, "install-all")


def test_f2_targets_not_wired_into_verify_or_test():
    text = MAKEFILE.read_text(encoding="utf-8")
    for chain in ("verify", "test"):
        block = recipe_block(text, chain)
        assert "gcw_ci_gates" not in block, (
            f"Ф2 glue must stay OUT of the make {chain} chain until ratification (CR-033)"
        )
        for target in F2_TARGETS:
            assert f"make {target}" not in block and f"$(MAKE) {target}" not in block


def test_help_marks_f2_targets_standalone():
    proc = run_make("help")
    assert proc.returncode == 0
    out = proc.stdout
    assert "STANDALONE" in out and "CR-033" in out
    for target in F2_TARGETS:
        assert f"make {target}" in out
    assert "[Ф2]" in out
    assert "never committed" in out  # diff-gate output contract in help


# -- exit-code contracts on the real repo ---------------------------------------
# GNU make wraps a failed recipe into its own rc=2 (the glue's original
# code shows as `make: *** Error N`). The glue-level contract (0/1/3) is
# asserted directly against scripts/gcw_ci_gates.py in
# tests/test_hub_f2_ci_gates.py::test_glue_exit_contract_direct.

def test_verify_gates_target_full_vg_table_and_rc_contract():
    proc = run_make("verify-gates")
    assert proc.returncode in (0, 2), f"unexpected make rc={proc.returncode}: {proc.stdout[-800:]}"
    for i in range(1, 15):
        assert f"VG-{i:02d}" in proc.stdout, f"gate table row VG-{i:02d} missing"
    assert "generated " in proc.stdout
    assert "baseline" in proc.stdout  # metrics footer


def test_lock_fresh_target_rc_contract():
    proc = run_make("lock-fresh")
    assert proc.returncode in (0, 2), f"unexpected make rc={proc.returncode}: {proc.stdout[-800:]}"
    assert "VG-14" in proc.stdout


def test_verify_gates_allow_pending_downgrade():
    """ALLOW_PENDING=1 must not change FAIL semantics. At the make layer:
    a run with FAIL rows stays red with the flag; a pending-only run goes
    green (glue rc 3 -> 0). Derive the expectation from the plain run's
    rows — the worktree may or may not carry lane A's live entry."""
    plain = run_make("verify-gates")
    allowed = run_make("verify-gates", "ALLOW_PENDING=1")
    assert plain.returncode in (0, 2)
    assert allowed.returncode in (0, 2)
    has_fail_row = " FAIL " in plain.stdout
    if has_fail_row:
        assert allowed.returncode != 0, "FAIL rows must survive ALLOW_PENDING=1"
    else:
        assert allowed.returncode == 0, (
            f"pending-only run must downgrade to green: {allowed.stdout[-500:]}"
        )


# -- diff-gate -------------------------------------------------------------------

def test_diff_gate_renders_plan_for_plugin_seed(tmp_path):
    out_file = tmp_path / "diff-report.md"
    proc = run_make("diff-gate", f"SEED=plugin:gcw-docs", f"PROFILE=zcode", f"DIFF_OUT={out_file}")
    assert proc.returncode == 0, proc.stdout[-800:]
    assert "seed: plugin:gcw-docs" in proc.stdout
    assert "profile: zcode" in proc.stdout
    assert "what would actually install" in proc.stdout
    assert "skill:" in proc.stdout and "agent:" in proc.stdout
    assert "topo order" in proc.stdout
    assert out_file.is_file() and "plugin:gcw-docs" in out_file.read_text(encoding="utf-8")


def test_diff_gate_seed_all_and_component_seed():
    proc = run_make("diff-gate", "SEED=all")
    assert proc.returncode == 0
    assert "seed: all" in proc.stdout
    assert "plugin:" in proc.stdout
    proc = run_make("diff-gate", "SEED=skill:shadow-sync", "PROFILE=copilot")
    assert proc.returncode == 0
    assert "skill:shadow-sync" in proc.stdout


@pytest.mark.parametrize("seed", ["bogus", "plugin:", "unknownkind:x"])
def test_diff_gate_usage_errors_fail_closed(seed):
    proc = run_make("diff-gate", f"SEED={seed}")
    assert proc.returncode == 2


def test_diff_gate_refuses_out_inside_repo(tmp_path):
    """The report must never be committable: an --out inside the repo is
    refused (exit 2) and nothing is written."""
    inside = REPO / "artifacts" / "f2-diff-report-should-not-exist.md"
    proc = run_make("diff-gate", "SEED=all", f"DIFF_OUT={inside}")
    assert proc.returncode == 2
    assert not inside.exists()
