"""Tests for the zcode installer manifest lifecycle (integrations/zcode/install_zcode.py)."""
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "integrations" / "zcode" / "install_zcode.py"

sys.path.insert(0, str(REPO_ROOT))

from installer import translations as zc_engine  # noqa: E402
from installer.zcode_plugin_build import MCP_CARRIER_REGISTRY  # noqa: E402

# Synthetic machine home for pure-function path-shape tests, assembled via
# os.sep join so no /home/<user> literal lives in this source (public-
# readiness blocklist class a); the value stays deterministic across runs.
_SYN_HOME = os.path.join(os.sep, "var", "home", "x")


@pytest.fixture
def izc():
    spec = importlib.util.spec_from_file_location("install_zcode_for_test", INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_prune_manifest_drops_phantoms_keeps_live(izc, tmp_path):
    live_skill = tmp_path / "skills" / "real-skill"
    live_skill.mkdir(parents=True)
    (live_skill / "SKILL.md").write_text("# live\n", encoding="utf-8")
    (tmp_path / "agents").mkdir(parents=True)
    (tmp_path / "agents" / "gcw-demo.md").write_text("body\n", encoding="utf-8")

    manifest = {
        "version": 1,
        "skills": ["skills/real-skill", "skills/phantom-skill"],
        "agents": ["agents/gcw-demo.md", "agents/gcw-gone.md"],
        "commands": ["commands/phantom.md"],
        "instructions": ["gcw/instructions/phantom.md"],
    }

    pruned = izc.prune_manifest(tmp_path, manifest, dry_run=False)

    assert pruned == 4
    assert manifest["skills"] == ["skills/real-skill"]
    assert manifest["agents"] == ["agents/gcw-demo.md"]
    assert manifest["commands"] == []
    assert manifest["instructions"] == []


def test_install_all_prunes_phantom_and_handoff_entries(izc, tmp_path, monkeypatch):
    zhome = tmp_path / "zcode-home"
    manifest_file = zhome / "gcw" / "manifest.json"
    manifest_file.parent.mkdir(parents=True)

    # A live skill already deployed and owned by a previous install.
    live = zhome / "skills" / "real-skill"
    live.mkdir(parents=True)
    (live / "SKILL.md").write_text("# live\n", encoding="utf-8")

    # Stale manifest from an older deployment: a phantom entry whose file is
    # gone plus a handoff (skip-set) skill the old manifest still listed.
    old = {
        "version": 1,
        "skills": ["skills/real-skill", "skills/phantom-skill", "skills/vesma-core"],
        "agents": [],
        "commands": [],
        "instructions": [],
    }
    manifest_file.write_text(json.dumps(old), encoding="utf-8")

    # Minimal repo surface for install_skills: one deployable skill and one
    # skip-set name (its source is never resolved — install skips it first).
    src = tmp_path / "repo-src" / "real-skill"
    src.mkdir(parents=True)
    (src / "SKILL.md").write_text("# live\n", encoding="utf-8")
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["real-skill", "vesma-core"])
    monkeypatch.setattr(
        izc.mc, "_find_skill_source", lambda name: src if name == "real-skill" else None
    )

    izc.install_all(zhome, dry_run=False, force=False)

    data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert "skills/phantom-skill" not in data["skills"]
    assert "skills/vesma-core" not in data["skills"]  # pruned, not resurrected
    assert "skills/real-skill" in data["skills"]
    # The live skill was redeployed, not dropped.
    assert (zhome / "skills" / "real-skill" / "SKILL.md").exists()


def test_uninstall_all_dry_run_removes_nothing(izc, tmp_path, capsys):
    # P2 (deep-review v029): uninstall-all used to ignore --dry-run and
    # delete everything even in preview mode.
    zhome = tmp_path / "zcode-home"
    skill = zhome / "skills" / "demo-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    agents_dir = zhome / "agents"
    agents_dir.mkdir()
    (agents_dir / "gcw-demo.md").write_text("body\n", encoding="utf-8")
    manifest_file = zhome / "gcw" / "manifest.json"
    manifest_file.parent.mkdir(parents=True)
    manifest_file.write_text(
        json.dumps(
            {
                "version": 1,
                "skills": ["skills/demo-skill"],
                "agents": ["agents/gcw-demo.md"],
                "commands": [],
                "instructions": [],
            }
        ),
        encoding="utf-8",
    )

    izc.uninstall_all(zhome, dry_run=True)

    assert (skill / "SKILL.md").exists()
    assert (agents_dir / "gcw-demo.md").exists()
    assert manifest_file.exists()
    assert "[dry-run] would remove" in capsys.readouterr().out

    izc.uninstall_all(zhome)

    assert not skill.exists()
    assert not (agents_dir / "gcw-demo.md").exists()
    assert not manifest_file.parent.exists()


# ---------------------------------------------------------------------------
# Removal cycle — entities that leave the repo set are removed by the next
# install run (manifest-driven, mirroring prune_manifest and the Copilot
# installer's manifest-driven orphan purge)
# ---------------------------------------------------------------------------

def _orphan_fixtures(izc, tmp_path, monkeypatch):
    """Deployed home + repo-set monkeypatches shared by the removal tests."""
    zhome = tmp_path / "zcode-home"
    (zhome / "skills" / "real-skill").mkdir(parents=True)
    (zhome / "skills" / "real-skill" / "SKILL.md").write_text("# live\n", encoding="utf-8")
    (zhome / "skills" / "vesma-core").mkdir(parents=True)
    (zhome / "skills" / "vesma-core" / "SKILL.md").write_text("# handoff\n", encoding="utf-8")
    (zhome / "skills" / "dead-skill").mkdir()
    (zhome / "skills" / "dead-skill" / "SKILL.md").write_text("# dead\n", encoding="utf-8")
    (zhome / "agents").mkdir()
    (zhome / "agents" / "gcw-dead.md").write_text("body\n", encoding="utf-8")
    (zhome / "commands").mkdir()
    (zhome / "commands" / "gcw-live.md").write_text("cmd\n", encoding="utf-8")
    (zhome / "commands" / "gcw-dead.md").write_text("cmd\n", encoding="utf-8")
    instr_src = tmp_path / "instructions-src"
    instr_src.mkdir()
    (instr_src / "real.instructions.md").write_text("canon\n", encoding="utf-8")
    (zhome / "gcw" / "instructions").mkdir(parents=True)
    (zhome / "gcw" / "instructions" / "real.md").write_text("canon\n", encoding="utf-8")
    (zhome / "gcw" / "instructions" / "gone.md").write_text("canon\n", encoding="utf-8")

    prompts = tmp_path / "plugins" / "p1" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "gcw-live.prompt.md").write_text("# /gcw-live\nbody\n", encoding="utf-8")

    # Repo set: real-skill still ships, vesma-core is a pack-owned skip-set
    # name (its source is never resolved — install skips it first),
    # the gcw-dead agent / gcw-dead command / gone instruction left the set.
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["real-skill", "vesma-core"])
    monkeypatch.setattr(izc.mc, "_iter_plugin_agent_files", lambda: iter([]))
    monkeypatch.setattr(izc.mc, "PLUGINS_DIR", tmp_path / "plugins")
    monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr_src)

    return zhome


def _orphan_manifest() -> dict:
    return {
        "version": 1,
        "skills": ["skills/real-skill", "skills/vesma-core", "skills/dead-skill"],
        "agents": ["agents/gcw-dead.md"],
        "commands": ["commands/gcw-live.md", "commands/gcw-dead.md"],
        "instructions": ["gcw/instructions/real.md", "gcw/instructions/gone.md"],
    }


def test_remove_orphans_deletes_left_set_keeps_live_foreign_and_handoff(
    izc, tmp_path, monkeypatch, capsys
):
    zhome = _orphan_fixtures(izc, tmp_path, monkeypatch)
    # Foreign file next to the dead agent — no manifest record, never touched.
    (zhome / "agents" / "jtm-foreign.md").write_text("foreign\n", encoding="utf-8")

    manifest = _orphan_manifest()
    removed = izc.remove_orphans(zhome, manifest, dry_run=False)

    assert removed == 4  # dead-skill, gcw-dead agent, gcw-dead command, gone instruction
    assert not (zhome / "skills" / "dead-skill").exists()
    assert not (zhome / "agents" / "gcw-dead.md").exists()
    assert not (zhome / "commands" / "gcw-dead.md").exists()
    assert not (zhome / "gcw" / "instructions" / "gone.md").exists()
    # Handoff (skip-set) skill: record AND file stay — not a set removal.
    assert manifest["skills"] == ["skills/real-skill", "skills/vesma-core"]
    assert (zhome / "skills" / "vesma-core" / "SKILL.md").exists()
    assert manifest["agents"] == []
    assert manifest["commands"] == ["commands/gcw-live.md"]
    assert manifest["instructions"] == ["gcw/instructions/real.md"]
    assert (zhome / "agents" / "jtm-foreign.md").exists()
    out = capsys.readouterr().out
    assert "Remove orphan agent gcw-dead (no longer in the GCW set)" in out
    assert "jtm-foreign" not in out


def test_remove_orphans_dry_run_reports_without_mutating(izc, tmp_path, monkeypatch, capsys):
    zhome = _orphan_fixtures(izc, tmp_path, monkeypatch)
    manifest = _orphan_manifest()

    removed = izc.remove_orphans(zhome, manifest, dry_run=True)

    assert removed == 4
    assert (zhome / "skills" / "dead-skill").exists()
    assert (zhome / "agents" / "gcw-dead.md").exists()
    assert manifest["agents"] == ["agents/gcw-dead.md"]
    assert "[dry-run] would remove orphan" in capsys.readouterr().out


def test_install_all_removal_cycle_agent_leaves_set(izc, tmp_path, monkeypatch):
    """The role-removal regression: install with agent X → X leaves the repo
    set → one more install run removes X's deployed file and manifest record,
    while the still-shipped skill and a foreign file survive."""
    zhome = tmp_path / "zcode-home"
    instr_src = tmp_path / "instructions-src"
    instr_src.mkdir()
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    skill_src = tmp_path / "skill-src" / "skill-s"
    skill_src.mkdir(parents=True)
    (skill_src / "SKILL.md").write_text("# s\n", encoding="utf-8")
    # Under the (patched) repo root: convert_agent records provenance via
    # src.relative_to(REPO_ROOT).
    agent_x = plugins / "set1" / "agents" / "x.agent.md"
    agent_x.parent.mkdir(parents=True)
    agent_x.write_text(
        "---\nname: X\ndescription: doomed agent\n---\nbody\n", encoding="utf-8"
    )
    monkeypatch.setattr(izc, "REPO_ROOT", tmp_path)

    def repo_set_generation_1():
        monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["skill-s"])
        monkeypatch.setattr(izc.mc, "_find_skill_source", lambda name: skill_src)
        monkeypatch.setattr(izc.mc, "_iter_plugin_agent_files", lambda: iter([agent_x]))
        monkeypatch.setattr(izc.mc, "PLUGINS_DIR", plugins)
        monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr_src)

    def repo_set_generation_2():
        # Agent X removed from the set; the skill stays.
        monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["skill-s"])
        monkeypatch.setattr(izc.mc, "_find_skill_source", lambda name: skill_src)
        monkeypatch.setattr(izc.mc, "_iter_plugin_agent_files", lambda: iter([]))
        monkeypatch.setattr(izc.mc, "PLUGINS_DIR", plugins)
        monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr_src)

    repo_set_generation_1()
    izc.install_all(zhome, dry_run=False, force=False)
    assert (zhome / "agents" / "gcw-x.md").exists()

    # Foreign agent appears between the two installs — no record, untouched.
    (zhome / "agents" / "jtm-foreign.md").write_text("foreign\n", encoding="utf-8")

    repo_set_generation_2()
    izc.install_all(zhome, dry_run=False, force=False)

    assert not (zhome / "agents" / "gcw-x.md").exists()
    assert (zhome / "agents" / "jtm-foreign.md").exists()
    assert (zhome / "skills" / "skill-s" / "SKILL.md").exists()
    data = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert data["agents"] == []
    assert "skills/skill-s" in data["skills"]


def test_install_all_handoff_skill_with_file_present_is_not_deleted(izc, tmp_path, monkeypatch):
    """HANDOFF_SKILLS semantics: a skip-set skill still on disk with a record
    (installed by a pre-handoff GCW) is not a set removal — file and record
    survive the install; cleanup stays prune_manifest's business."""
    zhome = tmp_path / "zcode-home"
    manifest_file = zhome / "gcw" / "manifest.json"
    manifest_file.parent.mkdir(parents=True)
    handoff = zhome / "skills" / "vesma-core"
    handoff.mkdir(parents=True)
    (handoff / "SKILL.md").write_text("# old deploy\n", encoding="utf-8")
    manifest_file.write_text(
        json.dumps(
            {
                "version": 1,
                "skills": ["skills/vesma-core"],
                "agents": [],
                "commands": [],
                "instructions": [],
            }
        ),
        encoding="utf-8",
    )

    instr_src = tmp_path / "instructions-src"
    instr_src.mkdir()
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["vesma-core"])
    monkeypatch.setattr(izc.mc, "_iter_plugin_agent_files", lambda: iter([]))
    monkeypatch.setattr(izc.mc, "PLUGINS_DIR", plugins)
    monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr_src)

    izc.install_all(zhome, dry_run=False, force=False)

    assert (handoff / "SKILL.md").exists()
    data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert "skills/vesma-core" in data["skills"]


# ---------------------------------------------------------------------------
# MCP single-tool bridge (prefix map — vesma/ + blender/, ADR 0028)
# ---------------------------------------------------------------------------

def test_translate_profile_tool_mcp_singles_and_wildcards(izc):
    """Singles materialize to concrete plugin-namespaced MCP tools; wildcards
    are never concretized (adapter-note-covered)."""
    assert izc._translate_profile_tool("blender/look") == (
        "mcp__plugin_blender_blender__look",
    )
    assert izc._translate_profile_tool("vesma/vesma_search_graph") == (
        "mcp__plugin_vesma_vesma__vesma_search_graph",
    )
    assert izc._translate_profile_tool("vesma/*") == ()
    assert izc._translate_profile_tool("blender/*") == ()


def test_resolve_profile_tools_mixed_list_no_dupes_stable_order(izc):
    """A mixed profile resolves without duplicates, drops wildcards, and
    keeps a stable order (mapped base tools first, then MCP singles)."""
    tools = izc.resolve_profile_tools(
        None,
        ["read", "blender/look", "vesma/*", "blender/get_addon_status"],
    )
    assert tools == [
        "Read",
        "mcp__plugin_blender_blender__look",
        "mcp__plugin_blender_blender__get_addon_status",
    ]
    # stable across calls
    assert tools == izc.resolve_profile_tools(
        None,
        ["read", "blender/look", "vesma/*", "blender/get_addon_status"],
    )


def test_convert_agent_emits_plugin_namespaced_mcp_tools(izc, tmp_path, monkeypatch):
    """Regression (card gcw-converter-namespace-fix): a converted agent's
    tools: frontmatter must carry plugin-namespaced MCP names — zcode binds
    MCP session tools ONLY as mcp__plugin_<pluginId>_<serverName>__<tool>,
    so bare mcp__vesma__* names failed subagent spawn validation."""
    agent_src = tmp_path / "agents" / "vesma-tooled.agent.md"
    agent_src.parent.mkdir(parents=True)
    agent_src.write_text(
        "---\nname: Vesma Tooled\ndescription: fixture with MCP single grants\n"
        "tools:\n"
        "  - read\n"
        "  - vesma/vesma_search_graph\n"
        "  - vesma/vesma_recall_context\n"
        "  - blender/look\n"
        "---\nbody\n",
        encoding="utf-8",
    )
    # convert_agent records provenance via src.relative_to(REPO_ROOT).
    monkeypatch.setattr(izc, "REPO_ROOT", tmp_path)
    instr = tmp_path / "instr"
    instr.mkdir()

    _, converted = izc.convert_agent(agent_src, instr, {})

    fm = converted.split("---", 2)[1]
    tools_line = re.search(r"^tools: \[(.*)\]$", fm, re.MULTILINE)
    assert tools_line, converted[:400]
    names = [t.strip() for t in tools_line.group(1).split(",")]
    assert "mcp__plugin_vesma_vesma__vesma_search_graph" in names
    assert "mcp__plugin_vesma_vesma__vesma_recall_context" in names
    assert "mcp__plugin_blender_blender__look" in names
    # hub defect class 2: no bare mcp__<server>__ name anywhere in the output
    assert not re.search(r"mcp__(?!plugin_)[A-Za-z0-9_-]+__", converted)


def test_mcp_single_prefixes_pinned_to_carrier_registry(izc):
    """Both bridge tables (standalone installer + engine port) must derive
    from the pinned MCP-carrier registry — one general rule per plugin, so
    a new or renamed carrier cannot silently re-introduce bare names."""
    assert izc._MCP_SINGLE_PREFIXES == zc_engine._MCP_SINGLE_PREFIXES
    for prefix, surface in zc_engine._MCP_SINGLE_PREFIXES.items():
        assert surface.startswith("mcp__plugin_"), surface
        pair = surface[len("mcp__plugin_"):-2]  # strip the trailing "__"
        entry = MCP_CARRIER_REGISTRY[pair]
        assert entry["plugin"] + "_" + entry["server"] == pair
        assert prefix == entry["server"] + "/"


# ---------------------------------------------------------------------------
# Provenance normalization — issue #96: a deploy run through make (python
# resolving the repo via the container /run/host mount view) used to leave
# /run/host-prefixed provenance in generated files, and verify flagged 47
# DRIFT on otherwise byte-identical content.
# ---------------------------------------------------------------------------


def test_strip_run_host_prefix_maps_only_leading_prefix(izc):
    assert izc.strip_run_host_prefix(f"/run/host{_SYN_HOME}") == _SYN_HOME
    assert izc.strip_run_host_prefix(_SYN_HOME) == _SYN_HOME
    # a path merely STARTING with the text "/run/host" is not the mount view
    assert izc.strip_run_host_prefix("/run/hostx/y") == "/run/hostx/y"


def test_repo_display_maps_run_host_repo_root(izc, monkeypatch):
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", None)
    monkeypatch.delenv("GCW_REPO_CANONICAL", raising=False)
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", f"/run/host{_SYN_HOME}/GCW")
    assert izc.repo_display() == f"{_SYN_HOME}/GCW"
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", f"{_SYN_HOME}/GCW")
    assert izc.repo_display() == f"{_SYN_HOME}/GCW"


def test_repo_display_maps_run_host_in_env_and_override(izc, monkeypatch):
    # The Makefile exports GCW_REPO_CANONICAL=$(abspath ...)/.. — make's
    # abspath resolves against the kernel getcwd, i.e. the /run/host view.
    # Every override source must pass through the same map (issue #96).
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", f"{_SYN_HOME}/GCW")
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", None)
    monkeypatch.setenv("GCW_REPO_CANONICAL", f"/run/host{_SYN_HOME}/GCW")
    assert izc.repo_display() == f"{_SYN_HOME}/GCW"
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", f"/run/host{_SYN_HOME}/GCW")
    assert izc.repo_display() == f"{_SYN_HOME}/GCW"
    # explicit canonical override stays untouched
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", "/mnt/other/GCW")
    assert izc.repo_display() == "/mnt/other/GCW"


def test_provenance_matches_accepts_host_form_rejects_real_drift(izc, monkeypatch):
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", None)
    monkeypatch.delenv("GCW_REPO_CANONICAL", raising=False)
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", f"{_SYN_HOME}/GCW")
    expected = (
        "<!-- Generated by GCW integrations/zcode/install_zcode.py\n"
        f" Canonical repo: {_SYN_HOME}/GCW -->\n\nbody\n"
    )
    host_form = expected.replace(
        f"Canonical repo: {_SYN_HOME}/GCW",
        f"Canonical repo: /run/host{_SYN_HOME}/GCW",
    )
    assert host_form != expected
    assert izc.provenance_matches(expected, expected)
    assert izc.provenance_matches(expected, host_form)
    # genuine content drift is never masked by the path mapping
    assert not izc.provenance_matches(expected, expected.replace("body\n", "CHANGED\n"))
    # a non-GCW path prefix (canonical empty-ish edge) cannot "map"
    assert not izc.provenance_matches(expected, host_form.replace(f"{_SYN_HOME}/GCW", ""))


def _single_agent_repo(izc, tmp_path, monkeypatch):
    """Minimal repo surface: one agent, no skills/instructions/prompts."""
    repo = tmp_path / "repo"
    agents_dir = repo / "plugins" / "p" / "agents"
    agents_dir.mkdir(parents=True)
    agent_src = agents_dir / "demo.agent.md"
    agent_src.write_text(
        "---\n"
        'name: "GCW: Demo"\n'
        'description: "demo agent for provenance tests"\n'
        "---\n\n"
        "# GCW: Demo\n\nBody text.\n",
        encoding="utf-8",
    )
    instr = tmp_path / "instructions"
    instr.mkdir()
    monkeypatch.setattr(izc, "REPO_ROOT", repo)
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", str(repo))
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", None)
    monkeypatch.delenv("GCW_REPO_CANONICAL", raising=False)
    monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr)
    monkeypatch.setattr(izc.mc, "_iter_plugin_agent_files", lambda: [agent_src])
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: [])
    monkeypatch.setattr(izc.mc, "PLUGINS_DIR", repo / "plugins")
    return agent_src


def test_verify_accepts_run_host_provenance_from_make_deploy(
    izc, tmp_path, monkeypatch, capsys
):
    # Issue #96 reproduction: the deployed files carry the /run/host form
    # of the canonical repo path (as the v0.38.0 make deploy left them).
    # verify must accept the mapped form as equal and report 0 problems,
    # while real content drift stays detected.
    agent_src = _single_agent_repo(izc, tmp_path, monkeypatch)
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    izc.install_all(zhome, dry_run=False, force=False)

    canonical = izc.repo_display()
    assert str(agent_src)
    agent_dep = zhome / "agents" / "gcw-demo.md"
    agents_md = zhome / "AGENTS.md"
    for f in (agent_dep, agents_md):
        text = f.read_text(encoding="utf-8")
        assert f"Canonical repo: {canonical}" in text or str(canonical) in text
        f.write_text(text.replace(str(canonical), f"/run/host{canonical}"), encoding="utf-8")
    assert f"/run/host{canonical}" in agent_dep.read_text(encoding="utf-8")

    problems = izc.verify(zhome)
    assert problems == 0, capsys.readouterr().out

    # genuine drift (different body) is still caught
    agent_dep.write_text(
        agent_dep.read_text(encoding="utf-8").replace("Body text.", "Drifted body."),
        encoding="utf-8",
    )
    problems = izc.verify(zhome)
    assert problems >= 1
    assert "DRIFT   agents/gcw-demo.md" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Retired mirror surface — ~/.agents/skills (issue #98, ArchCom D-MH1).
# The legacy installer no longer WRITES the mirror: no deploys, no
# refreshes, manifest["mirror"] stops accumulating new records. The
# manifest-driven CLEANUP half stays — recorded leftovers converge DOWN
# (orphan removal when a name leaves the GCW set, record prune when the
# dir vanished, uninstall of recorded leftovers), foreign entries are
# never touched.
# ---------------------------------------------------------------------------

def _skills_repo(izc, tmp_path, monkeypatch, names, *, with_reference=False):
    """Minimal repo surface exposing exactly `names` as deployable skills."""
    repo = tmp_path / "repo"
    instr = tmp_path / "instructions"
    instr.mkdir()
    sources = {}
    for name in names:
        skill_dir = repo / "plugins" / "p" / "skills" / name
        skill_dir.mkdir(parents=True)
        body = f"# {name}\n\nfresh rules content\n"
        if with_reference:
            body += "See `.github/instructions/response-style.instructions.md`.\n"
        (skill_dir / "SKILL.md").write_text(body, encoding="utf-8")
        (skill_dir / "reference.md").write_text("ref\n", encoding="utf-8")
        sources[name] = skill_dir
    monkeypatch.setattr(izc, "REPO_ROOT", repo)
    monkeypatch.setattr(izc, "_DEFAULT_REPO_DISPLAY", str(repo))
    monkeypatch.setattr(izc, "_REPO_CANONICAL_OVERRIDE", None)
    monkeypatch.delenv("GCW_REPO_CANONICAL", raising=False)
    monkeypatch.setattr(izc, "INSTRUCTIONS_SRC", instr)
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: list(names))
    monkeypatch.setattr(
        izc.mc, "_find_skill_source", lambda name: sources.get(name)
    )
    plugins = repo / "plugins"
    monkeypatch.setattr(izc.mc, "PLUGINS_DIR", plugins)
    return sources


def _foreign_mirror_fixture(mirror_root):
    """Non-GCW content a retired mirror root can carry; the cleanup half
    must never touch it (the ownership guard)."""
    foreign_skill = mirror_root / "vesma-core"
    foreign_skill.mkdir(parents=True)
    (foreign_skill / "SKILL.md").write_text("vesma owned\n", encoding="utf-8")
    native_skill = mirror_root / "operator-native"
    native_skill.mkdir(parents=True)
    (native_skill / "SKILL.md").write_text("native pi skill\n", encoding="utf-8")
    (mirror_root / "keepme.txt").write_text("stray operator note\n", encoding="utf-8")


def _seed_mirror_manifest(zhome, names):
    """Persist a manifest carrying mirror records — the pre-retirement
    state an older install could have left behind (the cleanup input)."""
    manifest_file = zhome / "gcw" / "manifest.json"
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.write_text(
        json.dumps(
            {
                "version": 1,
                "skills": [],
                "agents": [],
                "commands": [],
                "instructions": [],
                "mirror": list(names),
            }
        ),
        encoding="utf-8",
    )
    return manifest_file


def _mirror_skill_dir(mirror_root, name):
    """A leftover GCW-named mirror dir with stale (pre-retirement) bytes."""
    d = mirror_root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"# {name}\nstale bytes\n", encoding="utf-8")
    return d


def test_deploy_writes_no_mirror_surface(izc, tmp_path, monkeypatch, capsys):
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()

    izc.install_all(zhome, dry_run=False, force=False)
    izc.install_all(zhome, dry_run=False, force=False)  # idempotent re-run

    # the retired surface is never created — no deploys, no refreshes
    assert not (tmp_path / ".agents").exists()
    manifest = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["mirror"] == []  # no new records accumulate
    # no mirror action lines in the report (refresh/remove mirror skill ...)
    assert "mirror skill" not in capsys.readouterr().out
    # the .zcode deployment itself is intact
    assert (zhome / "skills" / "demo-skill" / "SKILL.md").exists()
    assert izc.verify(zhome) == 0


def test_dry_run_reports_no_mirror_actions(izc, tmp_path, monkeypatch, capsys):
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()

    izc.install_all(zhome, dry_run=True, force=False)

    assert not (tmp_path / ".agents").exists()  # dry run stays write-free
    assert "mirror skill" not in capsys.readouterr().out
    assert not (zhome / "gcw" / "manifest.json").exists()


def test_deploy_never_touches_existing_mirror_content(
    izc, tmp_path, monkeypatch, capsys
):
    # GUARD: install neither writes into an existing mirror root nor
    # adopts its content into the manifest; foreign dirs and stray files
    # survive byte-for-byte and verify ignores the retired surface.
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    mirror_root = tmp_path / ".agents" / "skills"
    mirror_root.mkdir(parents=True)
    _foreign_mirror_fixture(mirror_root)
    before = {
        p: p.read_bytes() for p in mirror_root.rglob("*") if p.is_file()
    }

    izc.install_all(zhome, dry_run=False, force=False)

    after = {
        p: p.read_bytes() for p in mirror_root.rglob("*") if p.is_file()
    }
    assert after == before, "the mirror root must stay byte-identical"
    manifest = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["mirror"] == []  # no adoption
    assert izc.verify(zhome) == 0
    # no mirror action lines (refresh/remove mirror skill ...; the retired
    # verify label "mirror skills/<name>" contains this substring too)
    assert "mirror skill" not in capsys.readouterr().out


def test_verify_ignores_retired_mirror_leftovers(izc, tmp_path, monkeypatch, capsys):
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    izc.install_all(zhome, dry_run=False, force=False)

    # a pre-retirement leftover: stale GCW-named bytes in the mirror,
    # unrecorded in the manifest (cleanup only ever follows records)
    mirror_root = tmp_path / ".agents" / "skills"
    mirror_root.mkdir(parents=True)
    stale = _mirror_skill_dir(mirror_root, "demo-skill")

    assert izc.verify(zhome) == 0
    assert "mirror skill" not in capsys.readouterr().out  # no demand, no heal report

    # an install does not heal the stale copy either — the write path is
    # gone; only manifest-recorded cleanup may remove mirror content
    izc.install_all(zhome, dry_run=False, force=False)
    assert (stale / "SKILL.md").read_text(encoding="utf-8").startswith("# demo-skill")


def test_uninstall_removes_recorded_mirror_leftovers_spares_foreign(
    izc, tmp_path, monkeypatch, capsys
):
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    mirror_root = tmp_path / ".agents" / "skills"
    mirror_root.mkdir(parents=True)
    _foreign_mirror_fixture(mirror_root)
    owned = _mirror_skill_dir(mirror_root, "demo-skill")
    _seed_mirror_manifest(zhome, ["demo-skill"])

    # dry-run preview removes nothing
    izc.uninstall_all(zhome, dry_run=True)
    assert owned.exists()
    assert "[dry-run] would remove mirror skill demo-skill" in capsys.readouterr().out

    izc.uninstall_all(zhome)

    assert not owned.exists()
    # foreign entries survive byte-for-byte
    assert (mirror_root / "vesma-core" / "SKILL.md").read_text(
        encoding="utf-8"
    ) == "vesma owned\n"
    assert (mirror_root / "operator-native").exists()
    assert (mirror_root / "keepme.txt").exists()


def test_mirror_orphan_removed_when_name_leaves_repo_set(
    izc, tmp_path, monkeypatch
):
    sources = _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill", "doomed"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    mirror_root = tmp_path / ".agents" / "skills"
    mirror_root.mkdir(parents=True)
    _foreign_mirror_fixture(mirror_root)
    _seed_mirror_manifest(zhome, ["demo-skill", "doomed"])
    doomed = _mirror_skill_dir(mirror_root, "doomed")
    kept = _mirror_skill_dir(mirror_root, "demo-skill")

    # the entity leaves the GCW set; the next install run converges
    monkeypatch.setattr(izc.mc, "list_repo_skills", lambda: ["demo-skill"])
    sources.pop("doomed")
    izc.install_all(zhome, dry_run=False, force=False)

    assert not doomed.exists()
    # a name still in the GCW set keeps its recorded leftover — the
    # retirement removed the write path, it did NOT expand cleanup
    assert kept.exists()
    assert (mirror_root / "vesma-core" / "SKILL.md").read_text(
        encoding="utf-8"
    ) == "vesma owned\n"
    manifest = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["mirror"] == ["demo-skill"]


def test_prune_mirror_drops_records_for_vanished_dirs(
    izc, tmp_path, monkeypatch, capsys
):
    _skills_repo(izc, tmp_path, monkeypatch, ["demo-skill"])
    zhome = tmp_path / "zcode-home"
    zhome.mkdir()
    # records without deployed dirs (a fresh profile, no mirror writes)
    _seed_mirror_manifest(zhome, ["demo-skill", "ghost"])

    izc.install_all(zhome, dry_run=False, force=False)

    manifest = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["mirror"] == []  # records for absent dirs are pruned
    assert "stale mirror record: ghost" in capsys.readouterr().out

    # dry-run reports the same prune without mutating the manifest
    _seed_mirror_manifest(zhome, ["demo-skill", "ghost"])
    izc.install_all(zhome, dry_run=True, force=False)
    manifest = json.loads((zhome / "gcw" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["mirror"] == ["demo-skill", "ghost"]


# ---------------------------------------------------------------------------
# installer-home-hardening wave (2026-11-10): ambiguous-HOME guard +
# explicit-path resolution. v0.40.1 deviation 2: tool shells flip between
# host and distrobox homes, and one untargeted install landed in a
# foreign profile. The guard refuses default-resolution write commands
# when several zcode profiles exist; explicit paths keep the old behavior.
# ---------------------------------------------------------------------------

import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402


def _box_topology(tmp_path: Path, zcode_in: set[str]) -> Path:
    """Build a synthetic distrobox home topology under tmp.

    topo/ = host home; topo/.distrobox/{boxA,boxB}/home = container homes.
    Names in zcode_in get a .zcode dir (paths relative to topo). Returns
    the boxA home — a typical tool-shell HOME inside the topology.
    """
    topo = tmp_path / "topo"
    for rel in ("", os.path.join(".distrobox", "boxA", "home"),
                os.path.join(".distrobox", "boxB", "home")):
        (topo / rel).mkdir(parents=True, exist_ok=True)
    for rel in zcode_in:
        (topo / rel / ".zcode").mkdir(parents=True, exist_ok=True)
    return topo / ".distrobox" / "boxA" / "home"


def _run_installer(argv: list[str], home: Path) -> subprocess.CompletedProcess:
    # HOME steers Path.home() inside the subprocess; ZCODE_HOME must not
    # leak from the runner's environment or it would count as explicit.
    env = {k: v for k, v in os.environ.items() if k != "ZCODE_HOME"}
    env["HOME"] = str(home)
    return subprocess.run(
        [sys.executable, str(INSTALLER), *argv],
        capture_output=True, text=True, cwd=REPO_ROOT, env=env,
    )


def test_distrobox_homes_discovers_host_and_sibling_boxes(izc, tmp_path):
    home = _box_topology(tmp_path, zcode_in=set())
    homes = izc.distrobox_homes(home)
    host = tmp_path / "topo"
    box_b = tmp_path / "topo" / ".distrobox" / "boxB" / "home"
    assert homes[0] == home
    assert host in homes
    assert box_b in homes
    # Plain single-home machines: no extra candidates, guard never fires.
    plain = tmp_path / "plain"
    plain.mkdir()
    assert izc.distrobox_homes(plain) == [plain]


def test_zcode_profile_candidates_lists_existing_roots_only(izc, tmp_path):
    home = _box_topology(
        tmp_path, zcode_in={".distrobox/boxA/home", ""}
    )
    cands = izc.zcode_profile_candidates(home)
    box_b_z = tmp_path / "topo" / ".distrobox" / "boxB" / "home" / ".zcode"
    assert (home / ".zcode") in cands
    assert (tmp_path / "topo" / ".zcode") in cands
    assert box_b_z not in cands  # no .zcode there — never a candidate
    assert len(cands) == 2


def test_resolve_zcode_home_order_arg_env_default(izc, tmp_path, monkeypatch):
    arg_root = tmp_path / "arg" / ".zcode"
    arg_root.mkdir(parents=True)
    env_root = tmp_path / "env" / ".zcode"
    env_root.mkdir(parents=True)
    default_home = tmp_path / "home"
    default_root = default_home / ".zcode"
    default_root.mkdir(parents=True)
    monkeypatch.setenv("ZCODE_HOME", str(env_root))
    monkeypatch.setenv("HOME", str(default_home))
    assert izc.resolve_zcode_home(str(arg_root)) == arg_root
    assert izc.resolve_zcode_home(None) == env_root
    monkeypatch.delenv("ZCODE_HOME")
    assert izc.resolve_zcode_home(None) == default_root


def test_cli_write_refused_on_ambiguous_home_without_explicit_path(izc, tmp_path):
    home = _box_topology(
        tmp_path, zcode_in={".distrobox/boxA/home", ""}
    )
    proc = _run_installer(["install-all"], home)
    combined = proc.stdout + proc.stderr
    assert proc.returncode != 0, combined
    assert "REFUSED" in combined
    # The error names the flag and shows where it WOULD have installed.
    assert "--zcode-home" in combined
    assert str(home / ".zcode") in combined
    # Zero writes: both candidate roots are still empty.
    assert list((home / ".zcode").iterdir()) == []
    assert list((tmp_path / "topo" / ".zcode").iterdir()) == []


def test_cli_uninstall_refused_on_ambiguous_home_without_explicit_path(izc, tmp_path):
    home = _box_topology(
        tmp_path, zcode_in={".distrobox/boxA/home", ""}
    )
    proc = _run_installer(["uninstall-all"], home)
    combined = proc.stdout + proc.stderr
    assert proc.returncode != 0, combined
    assert "REFUSED" in combined
    assert list((home / ".zcode").iterdir()) == []


def test_cli_readonly_and_dry_run_bypass_the_guard(izc, tmp_path):
    home = _box_topology(
        tmp_path, zcode_in={".distrobox/boxA/home", ""}
    )
    # Read-only diagnostics write nothing and name the profile in output.
    proc = _run_installer(["list-installed"], home)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert str(home / ".zcode") in proc.stdout
    # A dry-run preview is likewise never gated.
    proc = _run_installer(["install-all", "--dry-run"], home)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_cli_explicit_path_bypasses_the_guard(izc, tmp_path):
    home = _box_topology(
        tmp_path, zcode_in={".distrobox/boxA/home", ""}
    )
    # Flag form.
    proc = _run_installer(
        ["install-all", "--zcode-home", str(home / ".zcode"), "--dry-run"], home
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert str(home / ".zcode") in proc.stdout
    # Env form ($ZCODE_HOME) counts as explicit too.
    env = {k: v for k, v in os.environ.items() if k != "ZCODE_HOME"}
    env["HOME"] = str(home)
    env["ZCODE_HOME"] = str(home / ".zcode")
    proc = subprocess.run(
        [sys.executable, str(INSTALLER), "install-all", "--dry-run"],
        capture_output=True, text=True, cwd=REPO_ROOT, env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert str(home / ".zcode") in proc.stdout


def test_cli_single_profile_machine_keeps_default_behavior(izc, tmp_path):
    # Exactly one existing profile → the guard stays silent (pre-wave
    # behavior: default resolution proceeds, idempotent install).
    home = _box_topology(tmp_path, zcode_in={".distrobox/boxA/home"})
    proc = _run_installer(["install-all", "--dry-run"], home)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert "REFUSED" not in combined
