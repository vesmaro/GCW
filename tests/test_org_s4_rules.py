"""[ORG-v2]/S4 engine rules: R2 degradation report, R3 uninstall REFUSED,
installed_via bundle:<name> enum (survives maintenance.update — Ф-10),
and the matrix-never-hard-deps pin (ADR 0040, archcom contract §3.2/§4).

Fixtures are throwaway trees (CR-016: sequential, hermetic); the live
repo tree is only touched read-only by the matrix drift test.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import importlib.util  # noqa: E402

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"
_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
_hub_f2_support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_hub_f2_support)

from installer.bundle_matrix import BundleMatrix, compute_degradation, load_repo_matrix  # noqa: E402
from installer.errors import R3_DEPENDENTS, RefusedError  # noqa: E402
from installer.index import build_index  # noqa: E402
from installer.maintenance import update  # noqa: E402
from installer.plan import Seed, build_plan  # noqa: E402
from installer.resolver import resolve  # noqa: E402
from installer.uninstall import guard_uninstall, installed_dependents  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
FIXTURES_HUB_F2 = TESTS / "fixtures" / "hub_f2"


# ---------------------------------------------------------------------------
# fixture: core <- alpha <- beta, bundle -> alpha, one skill member
# ---------------------------------------------------------------------------

SKILL_BODY = """---
name: {name}
description: (fixture) {name} skill.
user-invocable: false
kind: skill
version: 1.0.0
---

# {name}
"""


def _manifest(src: Path, name: str, data: dict) -> None:
    pdir = src / "plugins" / name
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "plugin.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _skill(src: Path, plugin: str, name: str) -> None:
    d = src / "plugins" / plugin / "skills" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(SKILL_BODY.format(name=name), encoding="utf-8")


def _agent(src: Path, plugin: str, stem: str) -> None:
    body = (
        "---\n"
        f"name: \"GCW: {stem}\"\n"
        f"description: (fixture) {stem} agent.\n"
        "user-invocable: false\n"
        "model_tier: fast\n"
        "tool_profile: implementer\n"
        "---\n\n"
        f"# {stem}\n\nDelegates to @GCW: Target.\n"
    )
    hub = src / "agents"
    hub.mkdir(parents=True, exist_ok=True)
    (hub / f"{stem}.agent.md").write_text(body, encoding="utf-8")
    leg = src / "plugins" / plugin / "agents"
    leg.mkdir(parents=True, exist_ok=True)
    (leg / f"{stem}.agent.md").write_text(body, encoding="utf-8")


def make_source(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / "plugins").mkdir(parents=True)
    # translation inputs the copilot render oracle reads (same shape as the
    # hub_f2 fixture carries)
    for rel in ("models.yaml", "tool-profiles.yaml"):
        shutil.copy(FIXTURES_HUB_F2 / "sourcetree" / rel, src / rel)
    _manifest(src, "gcw-core", {
        "name": "gcw-core", "description": "base unit", "version": "0.1.0",
        "type": "department", "skills": [], "agents": [], "dependencies": [],
    })
    _manifest(src, "gcw-alpha", {
        "name": "gcw-alpha", "description": "department alpha", "version": "0.1.0",
        "type": "department", "skills": ["alpha-skill"], "agents": ["alpha-agent"],
        "dependencies": ["gcw-core"],
    })
    _skill(src, "gcw-alpha", "alpha-skill")
    _agent(src, "gcw-alpha", "alpha-agent")
    _manifest(src, "gcw-beta", {
        "name": "gcw-beta", "description": "department beta (transitive)", "version": "0.1.0",
        "type": "department", "skills": [], "dependencies": ["gcw-alpha"],
    })
    _manifest(src, "gcw-gamma", {
        "name": "gcw-gamma", "description": "department gamma", "version": "0.1.0",
        "type": "department", "skills": [], "dependencies": ["gcw-core"],
    })
    _manifest(src, "gcw-bundle", {
        "name": "gcw-bundle", "description": "install bundle", "version": "0.1.0",
        "type": "bundle", "skills": [], "includes": ["gcw-alpha"],
    })
    return src


def engine_for(profile: str, tmp_path: Path, src: Path):
    return _hub_f2_support.make_engine(profile, src, tmp_path / "state")


@pytest.fixture()
def installed_copilot(tmp_path):
    """A copilot engine with the whole fixture installed (lock present)."""
    src = make_source(tmp_path)
    engine = engine_for("copilot", tmp_path, src)
    engine.install(Seed.all())
    return engine


# ---------------------------------------------------------------------------
# R3: uninstall REFUSED with enumeration (closure over the LOCK)
# ---------------------------------------------------------------------------

def test_r3_uninstall_core_refused_with_enumeration(installed_copilot):
    engine = installed_copilot
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    with pytest.raises(RefusedError) as err:
        guard_uninstall(index, lock_path, "plugin:gcw-core")
    assert err.value.code == R3_DEPENDENTS
    message = err.value.message
    # the enumeration names every live consumer with its chain
    assert "4 installed plugin(s) still depend on it structurally" in message
    assert "- plugin:gcw-alpha -> plugin:gcw-core" in message
    assert "- plugin:gcw-beta -> plugin:gcw-alpha -> plugin:gcw-core" in message
    assert "- plugin:gcw-bundle -> plugin:gcw-alpha -> plugin:gcw-core" in message
    assert "- plugin:gcw-gamma -> plugin:gcw-core" in message
    # the honest closure provenance + the legal full-teardown escape
    assert "INSTALLED set" in message and "not the fresh tree" in message
    assert "full teardown seed 'all'" in message


def test_r3_closure_counts_the_lock_not_the_fresh_tree(installed_copilot, tmp_path):
    """The false-refusal precedent: a plugin that newly DECLARES a
    dependency in the fresh tree but is NOT installed must not join the
    enumeration."""
    engine = installed_copilot
    # gcw-gamma IS installed; add a brand-new declarer to the SOURCE tree
    _manifest(engine.source_root, "gcw-delta", {
        "name": "gcw-delta", "description": "declares core, never installed",
        "version": "0.1.0", "type": "department", "dependencies": ["gcw-core"],
    })
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    with pytest.raises(RefusedError) as err:
        guard_uninstall(index, lock_path, "plugin:gcw-core")
    assert "gcw-alpha" in err.value.message  # installed: enumerated
    assert "gcw-delta" not in err.value.message  # fresh-tree only: absent


def test_r3_full_teardown_all_passes(installed_copilot):
    """The legal full teardown seed 'all' survives R3 (rule wording)."""
    engine = installed_copilot
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    assert guard_uninstall(index, lock_path, "all") == []


def test_r3_passes_without_live_dependents(installed_copilot):
    """A leaf removal with no consumers: the pre-check is a no-op pass."""
    engine = installed_copilot
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    assert guard_uninstall(index, lock_path, "plugin:gcw-bundle") == []


def test_r3_target_not_installed_passes(installed_copilot):
    engine = installed_copilot
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    assert guard_uninstall(index, lock_path, "plugin:gcw-ghost") == []


def test_r3_no_lock_is_vacuous(tmp_path):
    src = make_source(tmp_path)
    index = build_index(src)
    assert guard_uninstall(index, tmp_path / "state" / "copilot" / "gcw.lock", "plugin:gcw-core") == []


def test_r3_unreadable_lock_refuses_fail_closed(installed_copilot):
    engine = installed_copilot
    index = engine.index()
    lock_path = engine.state_root / "copilot" / "gcw.lock"
    lock_path.write_text("not a lock at all\n", encoding="utf-8")
    from installer.errors import InstallerError

    with pytest.raises(InstallerError) as err:
        guard_uninstall(index, lock_path, "plugin:gcw-core")
    assert err.value.code == "LOCK-UNPARSEABLE"


def test_installed_dependents_chains_are_transitive(installed_copilot):
    engine = installed_copilot
    index = engine.index()
    lock = engine.state_root / "copilot" / "gcw.lock"
    from installer.lock import load as load_lock

    installed = set(load_lock(lock).plugin_map())
    chains = installed_dependents(index, installed, "gcw-core")
    assert set(chains) == {"gcw-alpha", "gcw-beta", "gcw-bundle", "gcw-gamma"}
    assert chains["gcw-beta"] == ["gcw-core", "gcw-alpha", "gcw-beta"]


def test_cli_uninstall_core_refused(installed_copilot, capsys, monkeypatch):
    """The CLI boundary: `python3 -m installer uninstall plugin:gcw-core`
    exits 1 with the R3-DEPENDENTS enumeration on stderr (cli_entry's
    fail-closed CODE: message surface)."""
    from installer.__main__ import cli_entry

    engine = installed_copilot
    monkeypatch.setattr(
        sys, "argv",
        ["installer", "uninstall", "plugin:gcw-core", "--profile", "copilot",
         "--source", str(engine.source_root), "--state-root", str(engine.state_root)],
    )
    assert cli_entry() == 1
    captured = capsys.readouterr()
    assert "R3-DEPENDENTS" in captured.err
    assert "plugin:gcw-alpha -> plugin:gcw-core" in captured.err


def test_cli_uninstall_all_passes_the_pre_check(installed_copilot, monkeypatch):
    """`uninstall all`: the R3 pre-check passes; the honest not-wired
    refusal follows (nothing was removed)."""
    from installer.__main__ import cli_entry

    engine = installed_copilot
    monkeypatch.setattr(
        sys, "argv",
        ["installer", "uninstall", "all", "--profile", "copilot",
         "--source", str(engine.source_root), "--state-root", str(engine.state_root)],
    )
    with pytest.raises(SystemExit) as exc:
        cli_entry()
    assert "R3 pre-check passed" in str(exc.value)
    assert "nothing was removed" in str(exc.value)


# ---------------------------------------------------------------------------
# installed_via: the bundle:<name> enum (Ф-10 survival through update)
# ---------------------------------------------------------------------------

def test_plan_bundle_attribution_spelling(tmp_path):
    """The include-pulled plugin step carries the [ORG-v2]/S4 enum spelling."""
    src = make_source(tmp_path)
    plan = build_plan(build_index(src), Seed.plugin("gcw-bundle"))
    via = {s.node: s.installed_via for s in plan}
    assert via["plugin:gcw-alpha"] == "bundle:gcw-bundle"
    # members keep the F-10 uninstall-cascade spelling
    assert via[("skill", "alpha-skill")] == "plugin:gcw-alpha"


def test_installed_via_bundle_survives_update(tmp_path):
    """Ф-10 (contract §3.2 rule R3): the bundle attribution in the ownership
    registry AND the copilot _meta.json survives maintenance.update verbatim —
    including through a REAL payload churn (the changed member manifest
    forces the registry rewrite; a no-op update would mask the
    preservation path behind the MUST-4 bundle-owned skip)."""
    src = make_source(tmp_path)
    engine = engine_for("copilot", tmp_path, src)
    engine.install(Seed.plugin("gcw-bundle"))
    registry_path = engine.state_root / "ownership.json"
    rec = _plugin_record(registry_path, "copilot", "gcw-alpha")
    meta = _plugin_meta(engine, "gcw-alpha")
    assert rec["installed_via"] == "bundle:gcw-bundle"
    assert meta["installed_via"] == "bundle:gcw-bundle"

    # churn the member's manifest: the update now rewrites the registration
    manifest = engine.source_root / "plugins" / "gcw-alpha" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["version"] = "0.1.1"
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    report = update(engine)
    assert "plugin:gcw-alpha" in report.plugins_changed  # the churn was real
    rec_after = _plugin_record(registry_path, "copilot", "gcw-alpha")
    meta_after = _plugin_meta(engine, "gcw-alpha")
    assert rec_after["installed_via"] == "bundle:gcw-bundle", "ownership provenance clobbered by update"
    assert meta_after["installed_via"] == "bundle:gcw-bundle", "copilot meta provenance clobbered by update"


def test_member_component_via_survives_update(tmp_path):
    """Ф-10 TODO: a member's installed_via (plugin:<name>) is preserved
    verbatim through update (the provenance-preservation pin)."""
    src = make_source(tmp_path)
    engine = engine_for("copilot", tmp_path, src)
    engine.install(Seed.plugin("gcw-bundle"))
    registry_path = engine.state_root / "ownership.json"
    assert _record_via(registry_path, "copilot", "skill", "alpha-skill") == "plugin:gcw-alpha"
    update(engine)
    assert _record_via(registry_path, "copilot", "skill", "alpha-skill") == "plugin:gcw-alpha"


def _plugin_record(registry_path: Path, profile: str, plugin: str) -> dict:
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    for rec in data["records"]:
        if rec["profile"] == profile and rec["kind"] == "plugin" and rec["id"] == plugin:
            return rec
    raise AssertionError(f"no ownership record for plugin {plugin}")


def _record_via(registry_path: Path, profile: str, kind: str, comp_id: str) -> str:
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    for rec in data["records"]:
        if rec["profile"] == profile and rec["kind"] == kind and rec["id"] == comp_id:
            return rec["installed_via"]
    raise AssertionError(f"no ownership record for {kind}:{comp_id}")


def _plugin_meta(engine, plugin: str) -> dict:
    meta_path = engine.targets.plugins_registry / plugin / "_meta.json"
    return json.loads(meta_path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# R2: the degradation report (advisory forever)
# ---------------------------------------------------------------------------

def _synthetic_matrix() -> BundleMatrix:
    """core + alpha; alpha recommends core? no — recommends beta (absent);
    alpha-skill calls a ghost agent and a real absent agent."""
    matrix = BundleMatrix()
    from installer.bundle_matrix import AgentUnit, PluginUnit

    matrix.plugins["gcw-core"] = PluginUnit("gcw-core", "department", "0.1.0", "plugins/gcw-core")
    matrix.plugins["gcw-alpha"] = PluginUnit(
        "gcw-alpha", "department", "0.1.0", "plugins/gcw-alpha",
        dependencies=["gcw-core"], recommends=["gcw-beta", "gcw-ghost"],
        members={"skill": ["alpha-skill"], "agent": ["alpha-agent"]},
    )
    matrix.plugins["gcw-beta"] = PluginUnit("gcw-beta", "department", "0.1.0", "plugins/gcw-beta")
    matrix.agents["alpha-agent"] = AgentUnit("alpha-agent", "GCW: Alpha", "gcw-alpha", "agents/alpha-agent.agent.md", True)
    matrix.agents["target-agent"] = AgentUnit("target-agent", "GCW: Target", "gcw-beta", "agents/target-agent.agent.md", True)
    matrix.agents["ghost-agent"] = AgentUnit("ghost-agent", "GCW: Ghost", "", "agents/ghost-agent.agent.md", True)
    matrix.structural = [{"src": "plugin:gcw-alpha", "via": "dependencies", "dst": "plugin:gcw-core"}]
    matrix.operational = [
        {"src": "plugin:gcw-alpha", "via": "recommends", "dst": "plugin:gcw-beta"},
        {"src": "plugin:gcw-alpha", "via": "recommends", "dst": "plugin:gcw-ghost"},
        {"src": "agent:alpha-agent", "via": "call", "dst": "agent:target-agent"},
        {"src": "agent:alpha-agent", "via": "call", "dst": "agent:ghost-agent"},
    ]
    return matrix


def test_r2_report_names_k1_and_k2_losses(tmp_path):
    src = make_source(tmp_path)
    index = build_index(src)
    result = resolve(index, Seed.plugin("gcw-alpha"), matrix=_synthetic_matrix())
    rep = result.degradation
    assert rep is not None
    # K1: recommends of an installed plugin whose target is absent — the
    # stale edge (gcw-ghost is not a real unit) is bookkeeping, not K1
    assert rep.k1 == ["plugin:gcw-alpha recommends plugin:gcw-beta — not in this install"]
    assert rep.stale_edges == 1  # the gcw-ghost recommend (not a matrix unit)
    # K2: the installed agent's calls to roster agents outside the plan
    # (target-agent and ghost-agent exist in the MATRIX but not in the
    # fixture tree — a real degradation for this install, named)
    assert rep.k2 == [
        "agent:alpha-agent -> agent:target-agent (call target not in this install)",
        "agent:alpha-agent -> agent:ghost-agent (call target not in this install)",
    ]


def test_r2_report_is_empty_when_everything_is_installed(tmp_path):
    """Seed all over a tree-consistent matrix: nothing degrades; edges to
    units the tree never carried are stale-matrix bookkeeping."""
    src = make_source(tmp_path)
    index = build_index(src)
    plan = build_plan(index, Seed.all())
    matrix = _synthetic_matrix()
    # align the roster with the tree: the phantom agents leave the roster,
    # their edges turn into the stale-edge bookkeeping
    matrix.agents.pop("target-agent")
    matrix.agents.pop("ghost-agent")
    rep = compute_degradation(matrix, plan)
    assert rep.k1 == [] and rep.k2 == []
    assert rep.stale_edges == 3  # ghost recommend + the two roster-less call edges


def test_r2_without_matrix_serves_k1_from_the_index(tmp_path):
    """[ORG-v2]/S4.5: matrix absent but index present = K1 from the index,
    plan untouched (fail-open). The "report unavailable" note survives
    only when the index is absent too (see the both-absent pin below)."""
    src = make_source(tmp_path)
    index = build_index(src)
    result = resolve(index, Seed.plugin("gcw-alpha"), matrix=None)
    rep = result.degradation
    assert rep is not None
    assert rep.matrix_note == ""  # the index served the K1 leg
    assert rep.k1 == []  # gcw-alpha carries no recommends in this fixture
    assert rep.k2 == []  # K2 stays matrix-only
    assert load_repo_matrix(src) is None  # the fixture ships no matrix


def test_r2_no_matrix_no_index_note_unchanged():
    """Without the matrix AND without an index the report degrades to the
    named note (fail-open, advisory forever) — S4.5 changed the K1
    source, not the R2 fail-open contract."""
    rep = compute_degradation(None, [], index=None)
    assert "no bundle matrix" in rep.matrix_note


def test_r2_k1_served_from_the_index_when_matrix_absent(tmp_path):
    """[ORG-v2]/S4.5: with the committed matrix absent, K1 renders from
    SourceIndex.Plugin.recommends (index-native fallback) — same line
    format and stale semantics as the matrix path."""
    src = make_source(tmp_path)
    _manifest(src, "gcw-soft", {
        "name": "gcw-soft", "description": "recommends-only", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
        "recommends": ["gcw-beta"],
    })
    index = build_index(src)
    result = resolve(index, Seed.plugin("gcw-soft"), matrix=None)
    rep = result.degradation
    assert rep is not None
    assert rep.k1 == ["plugin:gcw-soft recommends plugin:gcw-beta — not in this install"]
    assert rep.stale_edges == 0  # gcw-beta is a real unit in this tree
    assert rep.matrix_note == ""  # no "report unavailable" — the index served K1
    assert rep.k2 == []  # K2 stays matrix-only (@GCW calls)


def test_r2_index_fallback_marks_unknown_targets_stale(tmp_path):
    """[ORG-v2]/S4.5: in the index fallback a recommend whose target is
    not a unit of this tree is stale bookkeeping (matrix-path parity),
    never a failure — R2 advisory forever."""
    src = make_source(tmp_path)
    _manifest(src, "gcw-soft", {
        "name": "gcw-soft", "description": "ghost recommend", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
        "recommends": ["gcw-ghost"],
    })
    index = build_index(src)
    result = resolve(index, Seed.plugin("gcw-soft"), matrix=None)
    rep = result.degradation
    assert rep is not None
    assert rep.k1 == []
    assert rep.stale_edges == 1  # the ghost target is bookkeeping, not K1
    assert rep.matrix_note == ""  # the index served the K1 leg


def test_r2_never_changes_the_plan(tmp_path):
    """R2 advisory forever: with or without the matrix the plan is the
    same sequence (the matrix is not a dependency source)."""
    src = make_source(tmp_path)
    index = build_index(src)
    without = resolve(index, Seed.plugin("gcw-alpha")).plan
    with_m = resolve(index, Seed.plugin("gcw-alpha"), matrix=_synthetic_matrix()).plan
    assert [(s.node, s.reason, s.installed_via) for s in without] == [
        (s.node, s.reason, s.installed_via) for s in with_m
    ]


def test_r2_renders_at_the_cli_resolve_and_dry_run(tmp_path, capsys, monkeypatch):
    """resolve AND install --dry-run render the report (rule R6): the
    committed matrix file is fed into the resolve boundary ("генерат-подача")."""
    from installer.__main__ import main

    src = make_source(tmp_path)
    matrix = _synthetic_matrix()
    matrix_path = src / "docs" / "en" / "registry"
    matrix_path.mkdir(parents=True)
    (matrix_path / "bundle-matrix.json").write_text(matrix.render_json(), encoding="utf-8")

    monkeypatch.setattr(
        sys, "argv",
        ["installer", "resolve", "plugin:gcw-alpha", "--source", str(src)],
    )
    assert main() == 0
    out = capsys.readouterr().out
    assert "degradation report (R2 advisory" in out
    assert "plugin:gcw-alpha recommends plugin:gcw-beta" in out
    capsys.readouterr()

    monkeypatch.setattr(
        sys, "argv",
        ["installer", "install", "plugin:gcw-alpha", "--dry-run", "--profile", "copilot",
         "--source", str(src), "--state-root", str(tmp_path / "state"),
         "--home", str(tmp_path / "home")],
    )
    assert main() == 0
    out = capsys.readouterr().out
    assert "degradation report (R2 advisory" in out
    assert "dry-run: nothing installed" in out


# ---------------------------------------------------------------------------
# the matrix never becomes hard dependencies (П.5)
# ---------------------------------------------------------------------------

def test_index_ignores_recommends_for_the_dependency_graph(tmp_path):
    """The engine graph reads dependencies/includes only — a manifest full
    of recommends yields an empty dependency list (recommends ride the
    index as the soft R2 class since [ORG-v2]/S4.5, never the graph)."""
    src = make_source(tmp_path)
    _manifest(src, "gcw-soft", {
        "name": "gcw-soft", "description": "recommends-only", "version": "0.1.0",
        "type": "department", "dependencies": ["gcw-core"],
        "recommends": ["gcw-beta", "gcw-alpha"],
    })
    index = build_index(src)
    plugin = index.plugins["gcw-soft"]
    assert plugin.dependencies == ["gcw-core"]  # recommends never enter the graph
    assert plugin.recommends == ["gcw-beta", "gcw-alpha"]  # the index carries recommends (S4.5)
    plan = build_plan(index, Seed.plugin("gcw-soft"))
    pulled = [s.plugin_name for s in plan if s.is_plugin]
    # the structural dep (gcw-core, R1) IS pulled; the recommended plugins are NOT
    assert "gcw-core" in pulled
    assert "gcw-beta" not in pulled and "gcw-alpha" not in pulled


def test_live_matrix_recommends_are_not_dependencies():
    """Live tree: no manifest dependency equals another manifest's recommend
    edge — the operational matrix and the structural graph stay disjoint."""
    matrix = BundleMatrix.inventory(REPO)
    recommends = {(e["src"], e["dst"]) for e in matrix.operational if e["via"] == "recommends"}
    structural = {(e["src"], e["dst"]) for e in matrix.structural}
    assert recommends.isdisjoint(structural)
    for name, unit in matrix.plugins.items():
        assert not (set(unit.dependencies) & set(unit.recommends)), name
