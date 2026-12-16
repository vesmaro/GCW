"""[ORG-v2]/S4 bundle link matrix tests.

The matrix is generated from plugins/*/plugin.json + agents/*.agent.md
(installer/bundle_matrix.py — the shared inventory module) and pinned by:

- live-tree inventory: deterministic output, structural edges == manifest
  deps/includes exactly, department -> gcw-core complete (R1 data), the
  operational/structural classes disjoint (matrix never hard deps, П.5);
- alias normalization of @GCW: mentions (roster names + explicit aliases,
  ambiguity recorded unresolved — never guessed);
- the drift gate (make verify leg): --check green on the fresh repo, red
  on a mutated copy (break scenario);
- JSON round-trip fidelity (the engine's R2 loader contract).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer.bundle_matrix import BundleMatrix  # noqa: E402
from installer.index import build_index  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
GENERATOR = REPO / "scripts" / "generate_bundle_matrix.py"


@pytest.fixture(scope="module")
def live_matrix() -> BundleMatrix:
    return BundleMatrix.inventory(REPO)


# ---------------------------------------------------------------------------
# live-tree inventory
# ---------------------------------------------------------------------------

def test_inventory_counts_match_the_tree(live_matrix):
    manifests = len(list((REPO / "plugins").glob("*/plugin.json")))
    bodies = len(list((REPO / "agents").glob("*.agent.md")))
    assert live_matrix.counts()["plugins"] == manifests
    assert live_matrix.counts()["agents"] == bodies
    assert live_matrix.counts()["plugins"] >= 21  # the org chart floor (21 departments + core)
    assert live_matrix.counts()["structural_edges"] > 0
    assert live_matrix.counts()["operational_edges"] > 0


def test_inventory_is_deterministic(live_matrix):
    again = BundleMatrix.inventory(REPO)
    assert again.render_json() == live_matrix.render_json()
    assert again.render_md() == live_matrix.render_md()


def test_structural_edges_are_exactly_the_manifest_declarations(live_matrix):
    """No invented edges: structural = dependencies + includes, both ways."""
    expected: set[tuple[str, str, str]] = set()
    for unit in live_matrix.plugins.values():
        for dep in unit.dependencies:
            expected.add((unit.ref, "dependencies", f"plugin:{dep}"))
        for inc in unit.includes:
            expected.add((unit.ref, "includes", f"plugin:{inc}"))
    actual = {(e["src"], e["via"], e["dst"]) for e in live_matrix.structural}
    assert actual == expected


def test_every_department_declares_the_base_unit(live_matrix):
    """Rule R1 as data: type=department (except gcw-core itself) -> core dep."""
    for name, unit in live_matrix.plugins.items():
        if unit.type == "department" and name != "gcw-core":
            assert "gcw-core" in unit.dependencies, name


def test_recommends_edges_are_exactly_the_manifest_lists(live_matrix):
    expected: set[tuple[str, str]] = set()
    for unit in live_matrix.plugins.values():
        for rec in unit.recommends:
            expected.add((unit.ref, f"plugin:{rec}"))
    actual = {(e["src"], e["dst"]) for e in live_matrix.operational if e["via"] == "recommends"}
    assert actual == expected


def test_call_edges_resolve_to_roster_stems(live_matrix):
    for edge in live_matrix.operational:
        if edge["via"] != "call":
            continue
        assert edge["src"].startswith("agent:") and edge["dst"].startswith("agent:")
        assert edge["dst"][len("agent:"):] in live_matrix.agents, edge


def test_unresolved_mentions_are_recorded_never_guessed(live_matrix):
    for entry in live_matrix.unresolved:
        assert live_matrix.resolve_mention(entry["mention"]) is None
        assert entry["src"].startswith("agent:")


# ---------------------------------------------------------------------------
# alias normalization
# ---------------------------------------------------------------------------

def test_alias_prefix_resolution(live_matrix):
    assert live_matrix.resolve_mention("Senior Frontend") == "senior-frontend-developer"


def test_alias_explicit_role_map(live_matrix):
    """'Concierge' is the dispatch-hub role; the display name is Chief of Staff."""
    assert live_matrix.resolve_mention("Concierge") == "concierge"


def test_exact_mention_resolution(live_matrix):
    assert live_matrix.resolve_mention("Tech Lead") == "tech-lead"


def test_ambiguous_mention_stays_unresolved(live_matrix):
    """'Product' prefixes two roster names — recorded, never guessed."""
    assert live_matrix.resolve_mention("Product") is None


def test_unknown_mention_stays_unresolved(live_matrix):
    assert live_matrix.resolve_mention("X") is None
    assert live_matrix.resolve_mention("Nobody At All") is None


# ---------------------------------------------------------------------------
# the matrix never becomes hard dependencies (П.5)
# ---------------------------------------------------------------------------

def test_matrix_classes_are_disjoint_and_match_the_graph(live_matrix):
    """Operational edges never appear in the structural set, and the
    structural set equals what the ENGINE's index parsed as deps."""
    recommends = {(e["src"], e["dst"]) for e in live_matrix.operational if e["via"] == "recommends"}
    calls = {(e["src"], e["dst"]) for e in live_matrix.operational if e["via"] == "call"}
    structural = {(e["src"], e["dst"]) for e in live_matrix.structural}
    assert recommends.isdisjoint(structural)
    assert calls.isdisjoint(structural)
    index = build_index(REPO)
    for name, unit in live_matrix.plugins.items():
        plugin = index.plugins[name]
        assert sorted(plugin.dependencies) == sorted(unit.dependencies), name
        assert sorted(plugin.includes) == sorted(unit.includes), name


# ---------------------------------------------------------------------------
# JSON round-trip (the engine's R2 loader contract)
# ---------------------------------------------------------------------------

def test_json_round_trip(live_matrix, tmp_path):
    path = tmp_path / "matrix.json"
    path.write_text(live_matrix.render_json(), encoding="utf-8")
    loaded = BundleMatrix.from_json_file(path)
    assert loaded.render_json() == live_matrix.render_json()
    assert set(loaded.plugins) == set(live_matrix.plugins)
    assert set(loaded.agents) == set(live_matrix.agents)


def test_committed_artifacts_carry_the_schema_marker():
    data = json.loads((REPO / "docs" / "en" / "registry" / "bundle-matrix.json").read_text(encoding="utf-8"))
    assert data["schema"] == "bundle-matrix-v1"
    md = (REPO / "docs" / "en" / "registry" / "bundle-matrix.md").read_text(encoding="utf-8")
    assert "never hand-maintained" in md
    assert "ADVISORY" in md


# ---------------------------------------------------------------------------
# drift gate (make verify leg) + break scenarios
# ---------------------------------------------------------------------------

def _run_generator(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GENERATOR), *args],
        capture_output=True, text=True, cwd=str(cwd or REPO),
    )


def test_drift_check_green_on_the_live_repo():
    proc = _run_generator("--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "VERDICT: FRESH" in proc.stdout


def test_drift_check_red_when_a_manifest_changes(tmp_path):
    """Break scenario: a mutated manifest must turn the committed matrix
    stale (the generator compares against the REAL tree, so a recommend
    added without regenerating is a hard verify failure)."""
    proc = _run_generator("--root", str(tmp_path), "--check")
    assert proc.returncode == 2  # not a checkout: usage error
    # real tree copy with one mutated manifest
    import shutil

    copy = tmp_path / "repo"
    shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", "wt", "__pycache__", ".venv", "*.lock.*"))
    manifest = copy / "plugins" / "gcw-docs" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data.setdefault("recommends", []).append("gcw-ml")
    manifest.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    proc = _run_generator("--root", str(copy), "--check")
    assert proc.returncode == 1
    assert "VERDICT: STALE" in proc.stdout


def test_drift_check_red_when_the_artifact_is_missing(tmp_path):
    import shutil

    copy = tmp_path / "repo"
    shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns(".git", "wt", "__pycache__", ".venv", "*.lock.*"))
    (copy / "docs" / "en" / "registry" / "bundle-matrix.json").unlink()
    proc = _run_generator("--root", str(copy), "--check")
    assert proc.returncode == 1
    assert "missing" in proc.stdout + proc.stderr
