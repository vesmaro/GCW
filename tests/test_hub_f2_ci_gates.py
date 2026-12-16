"""Ф2 CI-gate glue tests (hub-architecture F2, lane B).

Covers: metrics-tree baseline counters, А-2 perimeter exclusion, VG-11
legacy ratchet fail-closed, А-1 same-kind dup counter (cross-kind is NOT
a duplicate), VG-10 canon pin green/broken, the structural-sweep code
matrix (each spec §6.4 code on its broken fixture + VG attribution), the
machine error-line contract, run_gates verdict composition on a fixture
root, and the real-repo ratchet pins (baselines fixated 2026-11-17).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gcw_ci_gates as gates  # noqa: E402
from installer.index import build_index  # noqa: E402
from installer.plan import Seed, build_plan  # noqa: E402


def _load_support():
    """Load the Ф2 fixture support by path under a unique module name.

    A bare `import support` would collide with tests/fixtures/hub_f1/
    support.py — whichever test module runs first wins sys.modules and the
    other lane gets foreign helpers (observed as AttributeError
    copy_metrics_tree in full-suite runs).
    """
    path = Path(__file__).resolve().parents[0] / "fixtures" / "hub_f2_ci" / "support.py"
    name = "gcw_hub_f2_ci_support"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


support = _load_support()

REPO = Path(__file__).resolve().parents[1]

# The real-repo pins below measure THIS corpus against baselines fixated on
# the private repository (VG-11/VG-12 ratchet, 2026-11-17). A published
# mirror clone carries the filtered public tree — legitimately different
# counts — and the mirror's self-sufficiency gate runs this suite in exactly
# such a clone. The private blocklist file never publishes (public-surface.txt),
# so its absence is the established "running in a published clone" marker
# (same idiom as tests/test_public_readiness_gate.py). In the private
# repository the pins stay fully active.
_PRIVATE_CORPUS = REPO / ".ci" / "public-readiness-blocklist.txt"
private_corpus = pytest.mark.skipif(
    not _PRIVATE_CORPUS.is_file(),
    reason="real-repo pins measure the private corpus against fixated "
           "baselines; a published mirror clone carries a filtered tree")

# Exact expected counters of tests/fixtures/hub_f2_ci/metrics-tree
# (the tree is static and reviewed; support.py documents the technique):
#   8 components: skill alpha(passported) beta gamma delta, agent fixer,
#   agent alpha (cross-kind name match - ОВ-5), instruction one, rule CR-001;
#   legacy = 6 (beta gamma delta fixer alpha-agent one);
#   А-1 dup names = {"skill": 1} (alpha carried by p1 AND p2);
#   skill carriers = 7 over 4 unique skills (alpha x4: hub+flat+p1+p2).
EXPECTED_LEGACY = 6
EXPECTED_LEGACY_BY_KIND = {"skill": 3, "agent": 2, "instruction": 1}
EXPECTED_DUP_NAMES = {"skill": 1}
EXPECTED_SKILL_CARRIERS = 7
EXPECTED_UNIQUE_SKILLS = 4


def counts_of(root: Path) -> gates.Counts:
    return gates.compute_counts(root)


def sweep_codes(root: Path) -> set[str]:
    return {code for code, _ in gates.structural_sweep(root)}


# -- metrics tree: baseline counters + А-2 perimeter --------------------------

def test_metrics_tree_baseline_counters(tmp_path):
    counts = counts_of(support.copy_metrics_tree(tmp_path))
    assert counts.legacy == EXPECTED_LEGACY
    assert counts.legacy_by_kind == EXPECTED_LEGACY_BY_KIND
    assert counts.dup_names == EXPECTED_DUP_NAMES
    assert counts.skill_carriers == EXPECTED_SKILL_CARRIERS
    assert counts.unique_skills == EXPECTED_UNIQUE_SKILLS


def test_perimeter_excludes_deploy_surfaces(tmp_path):
    """А-2: integrations/ (pi mirror) and home-like deploy surfaces are
    outside the metric — removing them must not change any counter, and the
    fixture's surface copies carry DIFFERENT bytes so a byte-blind scan
    could not accidentally match."""
    tree = support.copy_metrics_tree(tmp_path)
    surface = tree / "integrations" / "pi" / "skills" / "alpha" / "SKILL.md"
    home = tree / "home-surface" / ".zcode" / "skills" / "alpha" / "SKILL.md"
    canonical = (tree / "skills" / "alpha" / "SKILL.md").read_bytes()
    assert surface.read_bytes() != canonical
    assert home.read_bytes() != canonical

    before = counts_of(tree)
    import shutil
    shutil.rmtree(tree / "integrations")
    shutil.rmtree(tree / "home-surface")
    after = counts_of(tree)
    assert after == before


# -- VG-11 legacy ratchet ------------------------------------------------------

def test_legacy_ratchet_pass_at_baseline_and_fail_on_growth(tmp_path):
    """The ratchet MECHANISM pinned on a fixture tree: the gate compares the
    counter to the baseline it is given (production runs pass the fixated
    repo baseline implicitly — pinned separately against the real corpus)."""
    tree = support.copy_metrics_tree(tmp_path)
    before = counts_of(tree)
    assert before.legacy == EXPECTED_LEGACY
    verdict = gates.gate_legacy_ratchet(before, baseline=EXPECTED_LEGACY)
    assert verdict.state == gates.PASS

    support.write(tree / "skills" / "newcomer" / "SKILL.md", (
        "---\nname: newcomer\ndescription: one legacy component too many\n---\n\nbody\n"
    ))
    after = counts_of(tree)
    assert after.legacy == EXPECTED_LEGACY + 1
    verdict = gates.gate_legacy_ratchet(after, baseline=EXPECTED_LEGACY)
    assert verdict.state == gates.FAIL
    assert "grew" in verdict.detail


@private_corpus
def test_legacy_ratchet_on_real_repo_uses_fixated_baseline():
    counts = counts_of(REPO)
    verdict = gates.gate_legacy_ratchet(counts)
    assert verdict.state == gates.PASS
    assert gates.BASELINE_LEGACY_COMPONENTS == counts.legacy


# -- VG-12 / А-1: same-kind dup counter ---------------------------------------

def test_dup_counter_growth_fails_same_kind_only(tmp_path):
    tree = support.copy_metrics_tree(tmp_path)
    assert gates.gate_metrics(counts_of(tree), baselines=EXPECTED_DUP_NAMES).state == gates.PASS

    # Legal (byte-identical) same-name copies in a second plugin: the А-1
    # dup-name counter grows -> FAIL. (Byte-DIFFERENT copies would be a
    # NAME-DUP error at the index level — a different gate.)
    dup_body = "---\nname: extra-dup\ndescription: legal legacy copy\n---\n\nA\n"
    support.write(tree / "plugins" / "p1" / "skills" / "extra-dup" / "SKILL.md", dup_body)
    support.write(tree / "plugins" / "p2" / "skills" / "extra-dup" / "SKILL.md", dup_body)
    verdict = gates.gate_metrics(counts_of(tree), baselines=EXPECTED_DUP_NAMES)
    assert verdict.state == gates.FAIL
    assert "skill" in verdict.detail

    # Cross-kind name match (ОВ-5 / А-1): an AGENT named `gamma` — the same
    # name that already exists as a SKILL — contributes nothing to any
    # duplicate counter; per-kind counting keeps the gate green.
    tree2 = support.copy_metrics_tree(tmp_path / "xk")
    support.write(tree2 / "plugins" / "p2" / "agents" / "gamma.agent.md", (
        "---\nname: \"GCW: Gamma Agent\"\ndescription: cross-kind name match with skill gamma\n---\n\nbody\n"
    ))
    counts = counts_of(tree2)
    assert counts.dup_names.get("agent", 0) == 0
    assert gates.gate_metrics(counts, baselines=EXPECTED_DUP_NAMES).state == gates.PASS


# -- VG-10 canon pin -----------------------------------------------------------

def test_canon_pin_green_on_fixture_and_real_repo(tmp_path):
    assert gates.gate_canon_pin(support.copy_metrics_tree(tmp_path)).state == gates.PASS
    assert gates.gate_canon_pin(REPO).state == gates.PASS


def test_canon_pin_fail_closed_on_drift_and_missing_manifest(tmp_path):
    tree = support.copy_metrics_tree(tmp_path)
    manifest = tree / "canon" / "manifest.json"
    data = json.loads(manifest.read_text())
    data["sha256"] = "0" * 64
    support.write(manifest, json.dumps(data, indent=2))
    verdict = gates.gate_canon_pin(tree)
    assert verdict.state == gates.FAIL
    assert "pin" in verdict.detail

    tree2 = support.copy_metrics_tree(tmp_path / "nomani")
    (tree2 / "canon" / "manifest.json").unlink()
    assert gates.gate_canon_pin(tree2).state == gates.FAIL


# -- structural sweep: code matrix (spec §6.4 -> §7 VG attribution) ------------

CODE_MATRIX = [
    ("bad_slug", "SPEC-FIELD", {"VG-01", "VG-02", "VG-03"}),
    ("bad_version", "SPEC-VERSION", {"VG-01"}),
    ("dep_format", "DEP-FORMAT", {"VG-05"}),
    ("dep_plugin", "DEP-PLUGIN", {"VG-05"}),
    ("dep_self", "DEP-SELF", {"VG-06"}),
    ("dep_unknown", "DEP-UNKNOWN", {"VG-05"}),
    ("dep_cycle", "DEP-CYCLE", {"VG-06"}),
    ("name_dup", "NAME-DUP", {"VG-04"}),
    ("applies_missing", "APPLIES-INVALID", {"VG-07"}),
    ("applies_on_skill", "APPLIES-INVALID", {"VG-07"}),
    ("plugin_ref", "PLUGIN-REF", {"VG-08"}),
    ("plugin_overlap", "PLUGIN-OVERLAP", {"VG-08"}),
    ("pin_range", "PIN-RANGE", {"VG-08"}),
    ("pin_hash", "PIN-HASH", {"VG-08"}),
]


@pytest.mark.parametrize(("mutation", "expected_code", "expected_vgs"), CODE_MATRIX)
def test_sweep_fail_closed_code_matrix(tmp_path, mutation, expected_code, expected_vgs):
    root = support.make_broken_tree(tmp_path, mutate=getattr(support, f"mut_{mutation}"))
    codes = sweep_codes(root)
    assert expected_code in codes, f"{mutation}: expected {expected_code}, sweep said {codes}"
    assert expected_vgs & gates.map_codes_to_vgs(codes), (
        f"{mutation}: code {expected_code} must attribute to {sorted(expected_vgs)}"
    )


def test_sweep_clean_baseline_tree(tmp_path):
    root = support.make_broken_tree(tmp_path)
    assert sweep_codes(root) == set()
    idx = build_index(root)
    build_plan(idx, Seed.all())  # full resolve holds


def test_sweep_error_attributed_as_gate_fail(tmp_path):
    """A sweep error flips its VG to FAIL even pre-landing (fail-closed
    beats pending)."""
    root = support.make_broken_tree(tmp_path, mutate=support.mut_pin_range)
    verdicts, _ = gates.run_gates(root)
    vg08 = next(v for v in verdicts if v.vg == "VG-08")
    assert vg08.state == gates.FAIL
    assert vg08.source == "f1-sweep:build_index+plan"


# -- machine error-line contract (spec §6.4) -----------------------------------

def test_error_line_regex_matches_spec_format():
    line = "VG-05 DEP-UNKNOWN: skills/lonely/SKILL.md — unresolvable ref skill:ghost"
    m = gates.ERROR_LINE_RE.match(line)
    assert m is not None
    assert m.group(1) == "05"
    assert m.group(2) == "DEP-UNKNOWN"


@pytest.mark.parametrize("line", [
    "VG-5 DEP-UNKNOWN: path — msg",            # VG number must be 2 digits
    "VG-05 dep-unknown: path — msg",           # code must be upper case
    "VG-05 DEP-UNKNOWN: path - msg",           # hyphen is not the em-dash separator
    "VG-05 DEP-UNKNOWN path — msg",            # missing colon after code
])
def test_error_line_regex_rejects_malformed(line):
    assert gates.ERROR_LINE_RE.match(line) is None


# -- run_gates composition on a fixture root -----------------------------------

def test_run_gates_on_metrics_tree(tmp_path):
    tree = support.copy_metrics_tree(tmp_path)
    verdicts, summary = gates.run_gates(tree)
    by_vg = {v.vg: v for v in verdicts}
    assert len(verdicts) == 14
    # lane A entries not present inside a fixture tree -> PENDING
    for vg in ("VG-01", "VG-02", "VG-03"):
        assert by_vg[vg].state == gates.PENDING
    # structural sweep clean -> interim PASS
    for vg in ("VG-04", "VG-05", "VG-06", "VG-07", "VG-08"):
        assert by_vg[vg].state == gates.PASS
        assert by_vg[vg].source == "f1-sweep:build_index+plan"
    # wrapper gates scoped to the repo -> SKIP on fixture roots
    for vg in ("VG-09", "VG-13"):
        assert by_vg[vg].state == gates.SKIP
    assert by_vg["VG-10"].state == gates.PASS
    assert by_vg["VG-11"].state == gates.PASS
    assert by_vg["VG-12"].state == gates.PASS
    assert by_vg["VG-14"].state == gates.PENDING
    assert summary["counts"]["legacy"] == EXPECTED_LEGACY
    assert summary["counts"]["dup_names"] == EXPECTED_DUP_NAMES
    assert summary["sweep_errors"] == []


# -- real-repo ratchet pins (baselines fixated 2026-11-17 @ d590823) -----------

@private_corpus
def test_real_repo_ratchet_pins():
    """The baselines in the glue must equal the measured corpus. If this
    test goes red, the corpus changed: either shrink it back, or move the
    baseline CONSCIOUSLY in scripts/gcw_ci_gates.py with provenance
    (growth without a ratified baseline move is exactly what VG-11/VG-12
    block)."""
    counts = counts_of(REPO)
    assert gates.BASELINE_LEGACY_COMPONENTS == counts.legacy, (
        f"VG-11 baseline drifted: glue says {gates.BASELINE_LEGACY_COMPONENTS}, "
        f"repo measures {counts.legacy} ({counts.legacy_by_kind})"
    )
    assert gates.BASELINE_DUP_NAMES == counts.dup_names, (
        f"А-1 baseline drifted: glue says {gates.BASELINE_DUP_NAMES}, "
        f"repo measures {counts.dup_names}"
    )


@private_corpus
def test_real_repo_sweep_clean_and_gates_state():
    """Repo-root run must never crash and must never show a false green.
    Verdict expectations are state-aware: with lane A's live entry the
    VG-01..08+13 rows are lane-a PASS; on a tree without the entry they are
    PENDING (VG-01..03) or interim sweep PASS (VG-04..08)."""
    verdicts, summary = gates.run_gates(REPO)
    by_vg = {v.vg: v for v in verdicts}
    assert summary["sweep_errors"] == []
    assert by_vg["VG-09"].state == gates.PASS
    assert by_vg["VG-10"].state == gates.PASS
    assert by_vg["VG-11"].state == gates.PASS
    assert by_vg["VG-12"].state == gates.PASS
    assert by_vg["VG-13"].state == gates.PASS
    lane_live = (REPO / "installer" / "verify.py").is_file()
    if lane_live:
        for vg in ("VG-01", "VG-02", "VG-03", "VG-04", "VG-05", "VG-06",
                   "VG-07", "VG-08"):
            assert by_vg[vg].state == gates.PASS, f"{vg}: {by_vg[vg]}"
            assert by_vg[vg].source == "lane-a:installer.verify"
        # Docked 2026-11-17: lane A's VG-12 moved to the ratified §2.1
        # method (А-1 multi-plugin dup names vs the Ф0 baseline) — its row
        # must AGREE with this glue's verdict now; a future disagreement
        # surfaces in the detail column via the "lane-a disagrees" note.
        assert "lane-a disagrees" not in by_vg["VG-12"].detail
    else:
        for vg in ("VG-01", "VG-02", "VG-03"):
            assert by_vg[vg].state == gates.PENDING, f"{vg}: {by_vg[vg]}"
        for vg in ("VG-04", "VG-05", "VG-06", "VG-07", "VG-08"):
            assert by_vg[vg].state == gates.PASS, f"{vg}: {by_vg[vg]}"
            assert by_vg[vg].source == "f1-sweep:build_index+plan"
    # VG-14: the repo lock is BOOTSTRAPPED (committed 2026-11-17, lane A
    # docking) — the live state must be PASS with "fresh" in the detail.
    # FAIL/PENDING while gcw.lock is committed = the red flag; a green
    # without "fresh" would be the silent one.
    assert (REPO / "gcw.lock").is_file()
    assert by_vg["VG-14"].state == gates.PASS, by_vg["VG-14"]
    assert "fresh" in by_vg["VG-14"].detail


def test_glue_exit_contract_direct(tmp_path):
    """Glue rc contract (pre-make layer): rc must match the verdict rows —
    1 iff any FAIL, else 3 iff any PENDING (and --allow-pending turns a
    pending-only run green), else 0. State-independent: holds both with and
    without lane A's live entry in the tree."""
    import re as _re
    import subprocess

    def glue(*args):
        return subprocess.run(
            [sys.executable, str(REPO / "scripts" / "gcw_ci_gates.py"), *args],
            capture_output=True, text=True, timeout=600,
        )

    def expected_rc(stdout: str) -> int:
        states = set(_re.findall(r"^VG-\d{2}\s+(PASS|FAIL|PENDING|SKIP)\b", stdout, _re.M))
        if gates.FAIL in states:
            return 1
        if gates.PENDING in states:
            return 3
        return 0

    proc = glue("gates")
    assert proc.returncode == expected_rc(proc.stdout), proc.stdout[-800:]

    # pending-only fixture tree: rc 3, downgraded to 0 by --allow-pending
    tree = support.copy_metrics_tree(tmp_path)
    proc = glue("gates", "--root", str(tree))
    assert proc.returncode == 3, proc.stdout[-500:]
    proc = glue("gates", "--root", str(tree), "--allow-pending")
    assert proc.returncode == 0, proc.stdout[-500:]

    # broken tree (unresolvable dep): sweep FAIL -> rc 1 even without lane A rows
    broken = support.make_broken_tree(tmp_path / "brk", mutate=support.mut_dep_unknown)
    proc = glue("gates", "--root", str(broken))
    assert proc.returncode == 1, proc.stdout[-500:]
    assert "VG-05" in proc.stdout
