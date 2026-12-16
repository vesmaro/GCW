"""Tests for the plugin manifest schema gate ([ORG-v2]/S3).

schemas/plugin-json.schema.json + scripts/validate_plugin_manifests.py.
Contract §4 ORG-S3: the schema formalizes `type` (enum department/bundle),
`includes` (bundle-only) and `dependencies`; the gate adds the cross-file
rules JSON Schema cannot express (dangling deps, includes ∩ dependencies,
self-reference). Per rule: a positive and a negative case on a throwaway
tree; plus the live repo tree itself — the cascade manifest (dependencies
-> gcw-code-review + gcw-security) is the contract's first live case, and
the 20 department declarations are pinned. Exit contract: 0 green, 1 at
least one manifest red, 2 usage or configuration error. No repo file is
touched (CR-016: tests are sequential and hermetic).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import validate_plugin_manifests as vm

REPO_SCHEMA = vm.REPO / vm.SCHEMA

CORE = {
    "name": "gcw-core",
    "description": "base unit",
    "version": "0.1.0",
    "type": "department",
}


def _write_manifest(root: Path, plugin: str, data: dict) -> Path:
    pdir = root / "plugins" / plugin
    pdir.mkdir(parents=True, exist_ok=True)
    mpath = pdir / "plugin.json"
    mpath.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return mpath


def _tree(tmp_path) -> Path:
    """Throwaway tree with the REAL shipped schema and gcw-core present."""
    root = tmp_path / "repo"
    (root / "schemas").mkdir(parents=True)
    shutil.copy(REPO_SCHEMA, root / vm.SCHEMA)
    _write_manifest(root, "gcw-core", CORE)
    return root


def _rows(root: Path) -> dict[str, vm.Row]:
    return {row.manifest: row for row in vm.run_gate(root)}


def _assert_red(root: Path, manifest: str, *needles: str) -> dict[str, vm.Row]:
    rows = _rows(root)
    assert rows[manifest].state == vm.FAIL, rows[manifest]
    for needle in needles:
        assert any(needle in f for f in rows[manifest].findings), (needle, rows[manifest].findings)
    return rows


def _assert_green(root: Path, manifest: str) -> vm.Row:
    rows = _rows(root)
    assert rows[manifest].state == vm.PASS, rows[manifest].findings
    return rows[manifest]


# ---------- rule 1: type enum (department | bundle) ----------

def test_type_department_is_valid(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
    })
    row = _assert_green(root, "plugins/gcw-alpha")
    assert "1 dependency(ies)" in row.detail


def test_type_bundle_is_valid(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {"name": "gcw-alpha", "description": "d", "version": "0.1.0", "type": "bundle"})
    _assert_green(root, "plugins/gcw-alpha")


def test_type_outside_enum_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {"name": "gcw-alpha", "description": "d", "version": "0.1.0", "type": "tribe"})
    _assert_red(root, "plugins/gcw-alpha", "schema violation at type", "is not one of")


# ---------- rule 2: includes only for the bundle ----------

def test_bundle_with_includes_passes(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "bundle", "includes": ["gcw-core"],
    })
    row = _assert_green(root, "plugins/gcw-alpha")
    assert "1 include(s)" in row.detail


def test_department_with_empty_includes_passes(tmp_path):
    """The gcw-core shape: a department may carry `includes: []`."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department", "includes": [], "dependencies": ["gcw-core"],
    })
    _assert_green(root, "plugins/gcw-alpha")


def test_department_with_nonempty_includes_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department", "includes": ["gcw-core"],
    })
    _assert_red(root, "plugins/gcw-alpha", "schema violation at includes", "expected to be empty")


def test_untyped_manifest_with_nonempty_includes_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "includes": ["gcw-core"],
    })
    _assert_red(root, "plugins/gcw-alpha", "schema violation at includes", "expected to be empty")


# ---------- rule 3: dependencies resolve (dangling = fail) ----------

def test_dependency_on_existing_plugin_passes(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
    })
    row = _assert_green(root, "plugins/gcw-alpha")
    assert "1 dependency(ies)" in row.detail


def test_dependency_record_with_exact_pin_passes(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": [{"name": "gcw-core", "version": "1.2.3"}],
    })
    _assert_green(root, "plugins/gcw-alpha")


def test_dangling_dependency_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": ["gcw-ghost"],
    })
    _assert_red(root, "plugins/gcw-alpha", "dangling dependency 'gcw-ghost'")


def test_dependency_pin_range_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": [{"name": "gcw-core", "version": ">=1"}],
    })
    _assert_red(root, "plugins/gcw-alpha", "schema violation at dependencies/0", "not valid under any")


# ---------- rule 4: includes ∩ dependencies ≠ ∅ ----------

def test_disjoint_includes_and_dependencies_pass(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "bundle", "includes": ["gcw-core"],
        "dependencies": ["gcw-beta"],
    })
    _write_manifest(root, "gcw-beta", {"name": "gcw-beta", "description": "d", "version": "0.1.0"})
    _assert_green(root, "plugins/gcw-alpha")


def test_includes_and_dependencies_overlap_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "bundle", "includes": ["gcw-core"], "dependencies": ["gcw-core"],
    })
    _assert_red(root, "plugins/gcw-alpha", "includes ∩ dependencies ≠ ∅ (gcw-core)")


# ---------- extra cross-file rules (engine mirrors) ----------

def test_self_reference_in_dependencies_fails(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": ["gcw-alpha"],
    })
    _assert_red(root, "plugins/gcw-alpha", "references itself in dependencies")


def test_duplicate_plugin_name_fails(tmp_path):
    """NAME_DUP mirror: the finding lands on the second copy in sort order."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", CORE)
    _assert_red(root, "plugins/gcw-core", "plugin name 'gcw-core' declared twice")


def test_missing_manifest_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "plugins" / "gcw-alpha").mkdir()
    _assert_red(root, "plugins/gcw-alpha", "plugin directory without plugin.json")


# ---------- live tree: the contract's first live case ----------

def test_live_repo_passes_the_gate():
    assert vm.main([]) == vm.EXIT_OK


def test_live_cascade_manifest_validates_with_its_two_dependencies():
    rows = _rows(vm.REPO)
    row = rows["plugins/gcw-cascade"]
    assert row.state == vm.PASS, row.findings
    assert "2 dependency(ies)" in row.detail


def test_live_departments_declare_gcw_core():
    """ORG-S3 item 2: the 20 department manifests carry type=department and
    dependencies=[gcw-core]; bundles keep members in includes; the cascade
    keeps its two structural deps. The schema gate accepts nothing less."""
    manifests = {
        p.parent.name: json.loads(p.read_text(encoding="utf-8"))
        for p in (vm.REPO / "plugins").glob("*/plugin.json")
    }
    departments = {n: d for n, d in manifests.items() if d.get("type") == "department"}
    # 20 chart departments + gcw-cascade (typed as department #22 at the
    # ORG-S6 absorption, PR #122 merged) + the base unit gcw-core itself
    # (type=department, the only one with no self-dependency).
    assert len(departments) == 21
    for plugin, data in departments.items():
        if plugin == "gcw-core":
            continue  # the base unit cannot declare itself (R1 closure source)
        assert data.get("dependencies") == ["gcw-core"], plugin
    bundles = {n: d for n, d in manifests.items() if d.get("type") == "bundle"}
    assert set(bundles) == {
        "gcw-it-team", "gcw-delivery", "gcw-product-office", "gcw-security-pack",
    }, sorted(bundles)
    for name, data in bundles.items():
        assert data.get("includes"), name
    bundle = json.loads((vm.REPO / "plugins" / "gcw-it-team" / "plugin.json").read_text(encoding="utf-8"))
    assert bundle["type"] == "bundle"
    # Bundle-side core membership (it-team's `includes`) is the ORG-S5/R1
    # scope, not S3: here we pin only that the bundle avoids the
    # declaration form the departments use.
    assert "gcw-core" not in bundle.get("dependencies", [])
    cascade = json.loads((vm.REPO / "plugins" / "gcw-cascade" / "plugin.json").read_text(encoding="utf-8"))
    assert cascade["dependencies"] == ["gcw-code-review", "gcw-security"]


# ---------- rule 5 (ORG-S4): type=department ⇒ gcw-core in dependencies ----------

def test_department_without_core_dependency_fails(tmp_path):
    """Rule R1 enforcing (TL decision from the ORG-S3 tail): until this gate
    the dept->core edge was data without a check."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department",  # no dependencies key at all
    })
    _assert_red(root, "plugins/gcw-alpha", "department without the base unit dependency", "rule R1")


def test_department_with_core_dependency_passes(tmp_path):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
    })
    _assert_green(root, "plugins/gcw-alpha")


def test_department_with_pinned_core_record_passes(tmp_path):
    """The {name, version} dependency record form counts as a declaration."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "department",
        "dependencies": [{"name": "gcw-core", "version": "0.1.0"}],
    })
    _assert_green(root, "plugins/gcw-alpha")


def test_base_unit_itself_is_exempt(tmp_path):
    """gcw-core does not declare itself; the rule names departments only."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-core", CORE)  # already in _tree, but re-write is a no-op
    _assert_green(root, "plugins/gcw-core")


def test_bundle_is_exempt_from_core_dependency(tmp_path):
    """Bundles hold members in includes; the core arrives through them."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "type": "bundle", "includes": ["gcw-core"],
    })
    _assert_green(root, "plugins/gcw-alpha")


def test_untyped_console_is_exempt_until_org_s6(tmp_path):
    """The cascade stays untyped until ORG-S6 — exempt from the R1 gate."""
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": ["gcw-core"],
    })
    _assert_green(root, "plugins/gcw-alpha")


# ---------- exit contract ----------

def test_exit_1_when_a_manifest_is_red(tmp_path, capsys):
    root = _tree(tmp_path)
    _write_manifest(root, "gcw-alpha", {
        "name": "gcw-alpha", "description": "d", "version": "0.1.0",
        "dependencies": ["gcw-ghost"],
    })
    assert vm.main(["--root", str(root)]) == vm.EXIT_FAIL
    assert "VERDICT: FAIL - 1 manifest(s) red: plugins/gcw-alpha" in capsys.readouterr().out


def test_exit_2_on_a_tree_without_plugins(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert vm.main(["--root", str(empty)]) == vm.EXIT_USAGE
    assert "not a GCW checkout" in capsys.readouterr().err


def test_exit_2_when_the_schema_is_missing(tmp_path, capsys):
    root = _tree(tmp_path)
    (root / vm.SCHEMA).unlink()
    assert vm.main(["--root", str(root)]) == vm.EXIT_USAGE
    assert "schema missing" in capsys.readouterr().err


def test_exit_2_on_an_unknown_argument(tmp_path):
    with pytest.raises(SystemExit) as stop:
        vm.main(["--root", str(_tree(tmp_path)), "--nonsense"])
    assert stop.value.code == 2


def test_default_root_is_the_repository_of_the_script():
    assert vm.REPO == Path(__file__).resolve().parents[1]
