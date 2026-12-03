"""Lane A docking pin tests (hub-architecture Ф2, lane B).

These tests pin the AGREED lane A interface while lane A is still in
flight; every test that needs the missing entry skips with an explicit
reason so the suite stays green and honest:

  - agreed entries (spec §7): `python3 -m installer.verify` (VG-01…08)
    and `python3 -m installer.lock --check` (VG-14);
  - machine error-line contract (spec §6.4):
    `VG-xx <CODE>: <path> — <message>`, exit 0 only when no error;
  - per-defect fixture matrix (spec §7 table): each broken fixture makes
    the verifier report the expected VG + code.

When lane A lands, these activate WITHOUT further edits (they probe the
entries dynamically). If lane A's surface deviates from the spec table,
these tests are the docking negotiation instrument — fix the code or the
spec, not the test's expectations.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import gcw_ci_gates as gates  # noqa: E402


def _load_support():
    """Unique-name load — see test_hub_f2_ci_gates._load_support (the bare
    `import support` collides with the hub_f1 fixture module in
    full-suite runs)."""
    import importlib.util
    path = REPO / "tests" / "fixtures" / "hub_f2_ci" / "support.py"
    name = "gcw_hub_f2_ci_support"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


support = _load_support()

VERIFY_PRESENT = (REPO / "installer" / "verify.py").is_file()
LOCK_CLI_PRESENT = "__main__" in (REPO / "installer" / "lock.py").read_text(
    encoding="utf-8", errors="replace")

NEEDS_VERIFY = pytest.mark.skipif(
    not VERIFY_PRESENT, reason="лейн A не досдал: installer/verify.py отсутствует (Ф2 в полёте)")
NEEDS_LOCK_CLI = pytest.mark.skipif(
    not LOCK_CLI_PRESENT, reason="лейн A не досдал: installer.lock не несёт CLI --check")

# The full code alphabet of spec §6.4 (LEGACY-NOTE is never an error).
ALLOWED_CODES = {
    "SPEC-FIELD", "SPEC-VERSION", "DEP-FORMAT", "DEP-UNKNOWN", "DEP-CYCLE",
    "DEP-SELF", "DEP-PLUGIN", "NAME-DUP", "APPLIES-INVALID", "PLUGIN-REF",
    "PLUGIN-OVERLAP", "PIN-RANGE", "PIN-HASH",
}

# Defect -> (expected VG, expected code) over support mutators; the F1 sweep
# covers the structural subset, installer.verify must cover ALL of them.
LANE_A_MATRIX = [
    ("bad_slug", "VG-01", "SPEC-FIELD"),
    ("bad_version", "VG-01", "SPEC-VERSION"),
    ("dep_format", "VG-05", "DEP-FORMAT"),
    ("dep_plugin", "VG-05", "DEP-PLUGIN"),
    ("dep_self", "VG-06", "DEP-SELF"),
    ("dep_unknown", "VG-05", "DEP-UNKNOWN"),
    ("dep_cycle", "VG-06", "DEP-CYCLE"),
    ("name_dup", "VG-04", "NAME-DUP"),
    ("applies_missing", "VG-07", "APPLIES-INVALID"),
    ("applies_on_skill", "VG-07", "APPLIES-INVALID"),
    ("plugin_ref", "VG-08", "PLUGIN-REF"),
    ("plugin_overlap", "VG-08", "PLUGIN-OVERLAP"),
    ("pin_range", "VG-08", "PIN-RANGE"),
    ("pin_hash", "VG-08", "PIN-HASH"),
    ("skill_name_mismatch", "VG-02", "SPEC-FIELD"),  # lane-A-scope (verify_repo narrowing)
]


def run_module(root: Path, module: str, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = "/usr/bin:/bin"
    env["PYTHONPATH"] = str(REPO)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=str(root), env=env, capture_output=True, text=True, timeout=300,
    )


def vg_lines(proc: subprocess.CompletedProcess) -> list[str]:
    return [ln.strip() for ln in (proc.stdout + proc.stderr).splitlines()
            if gates.ERROR_LINE_RE.match(ln.strip())]


# -- lane A is the sole source of the VG-01…03 verdicts -------------------------

def test_lane_pending_semantics_without_verify_module(tmp_path):
    """While installer.verify is absent from a tree, the glue gets no rows
    and falls back honestly: no lane rows, sweep/wrappers carry the table,
    VG-01…03 stay PENDING (never a false green)."""
    tree = support.copy_metrics_tree(tmp_path)
    rows, note = gates.run_lane_a_verify(tree)
    assert rows == {}
    assert "entry absent" in note


# -- installer.verify entry contract ---------------------------------------------

@NEEDS_VERIFY
def test_verify_entry_clean_repo_rc_and_format():
    """Docked 2026-11-17 (was xfail: FAIL rows used the pre-docking
    `FAIL VG-xx [CODE]: …` shape): installer.verify now writes §6.4
    machine rows; this pins the contract."""
    proc = run_module(REPO, "installer.verify")
    lines = vg_lines(proc)
    for line in lines:
        m = gates.ERROR_LINE_RE.match(line)
        assert m.group(2) in ALLOWED_CODES, f"code outside spec §6.4: {line}"
    if proc.returncode == 0:
        assert lines == [], "rc=0 must mean no error lines (spec §6.4)"
    else:
        assert lines, "non-zero rc without parseable VG lines breaks the machine contract"


@NEEDS_VERIFY
@pytest.mark.parametrize(("mutation", "expected_vg", "expected_code"), LANE_A_MATRIX)
def test_verify_entry_fail_closed_per_defect(tmp_path, mutation, expected_vg, expected_code):
    """Docked 2026-11-17 (was xfail: _safe_index crashed with a traceback
    on broken trees): every gate renders the §6.4 FAIL row of its §7 code."""
    root = support.make_broken_tree(tmp_path, mutate=getattr(support, f"mut_{mutation}"))
    proc = run_module(root, "installer.verify")
    assert proc.returncode != 0, f"{mutation}: verifier must fail closed"
    lines = vg_lines(proc)
    hits = [ln for ln in lines
            if f"VG-{expected_vg[-2:]}" in ln and expected_code in ln]
    assert hits, (
        f"{mutation}: expected {expected_vg} {expected_code} in verifier output, got {lines}"
    )


@NEEDS_VERIFY
def test_verify_entry_passes_metrics_tree(tmp_path):
    """Docked 2026-11-17 (was xfail: VG-12 read the repo root instead of
    the tree under test and gated the multi-carrier ratio): --root/cwd is
    respected and VG-12 uses the ratified §2.1 А-1 method — a clean
    fixture tree comes out all-PASS besides VG-14 (no committed lock on a
    fixture)."""
    root = support.copy_metrics_tree(tmp_path)
    proc = run_module(root, "installer.verify")
    rows = gates.parse_lane_a_rows(proc.stdout + proc.stderr)
    assert rows, f"no verdict rows on a clean fixture: {proc.stdout[-500:]}"
    non_14 = {vg: r for vg, r in rows.items() if vg != "VG-14"}
    assert non_14, "no rows besides VG-14"
    bad = {vg: (r.state, r.detail) for vg, r in non_14.items() if r.state != gates.PASS}
    assert not bad, f"clean fixture produced non-PASS rows: {bad}"


# -- installer.lock --check entry contract ----------------------------------------

@NEEDS_LOCK_CLI
def test_lock_check_fails_closed_without_lock(tmp_path):
    """No committed lock at the root -> non-zero (fail-closed). The lock
    FORMAT itself and the fresh-lock happy path belong to lane A's suite;
    this pins only the CI-facing freshness semantics."""
    tree = support.copy_metrics_tree(tmp_path)
    proc = run_module(tree, "installer.lock", "--check")
    assert proc.returncode != 0, "missing lock must not pass the freshness gate"


@NEEDS_LOCK_CLI
def test_lock_check_reports_vg14_code(tmp_path):
    tree = support.copy_metrics_tree(tmp_path)
    proc = run_module(tree, "installer.lock", "--check")
    out = proc.stdout + proc.stderr
    assert "VG-14" in out or "STALE" in out.upper(), (
        f"freshness failure must identify itself (VG-14/STALE), got: {out[-300:]}"
    )


# -- glue wiring of the lock entry -------------------------------------------------

def test_glue_lock_gate_matches_entry_state():
    """The glue VG-14 verdict must reflect the live entry: absent CLI ->
    PENDING; present CLI -> the live rc decides (currently the repo has no
    committed gcw.lock — lane A lands it, the gate must then show FAIL/
    PASS accordingly, never a false green)."""
    verdict = gates.gate_lock_fresh(REPO)
    if not LOCK_CLI_PRESENT:
        assert verdict.state == gates.PENDING
    else:
        proc = run_module(REPO, "installer.lock", "--check")
        assert verdict.state == (gates.PASS if proc.returncode == 0 else gates.FAIL)
