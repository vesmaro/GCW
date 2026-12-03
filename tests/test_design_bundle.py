"""End-to-end smoke tests for the real `gcw-design` plugin bundle.

Pattern of `test_ml_bundle.py` (which followed `test_it_team_bundle.py`):
no monkeypatching of REPO_ROOT / PLUGINS_DIR — the plugin installs from the
actual repo tree into a temp target, so missing skills, dead agent
references, and tier-resolution bugs surface against the real catalog
(tool-profiles v3 design-lead / worker-3d-artist + models.yaml
design_lead role_default — design-department wave, ADR 0028).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest


DESIGN_AGENTS_EXPECTED = {
    "GCW: Design Lead",
    "GCW: Design Studio",
    "GCW: UI/UX Designer",
    "GCW: 3D Artist",
    "GCW: 3D Animator",
}

DESIGN_NEW_SKILLS_EXPECTED = {
    "3d-art-pipeline",
    "3d-animation-pipeline",
}

STUDIO_AGENT_NAMES_EXPECTED = {
    "GCW: UI/UX Designer",       # design-lead frontmatter agents: (UI lane)
    "GCW: Design Studio",        # design-lead frontmatter agents: (UI lane)
    "GCW: 3D Artist",            # design-lead frontmatter agents: (3D lane)
    "GCW: 3D Animator",          # design-lead frontmatter agents: (3D lane)
    "GCW: Senior Frontend Developer",  # studio pipeline member
    "vision-analyst",
    "user-advocate",
    "target-user-group",
}


@pytest.fixture
def design_target(tmp_path):
    """Provide a fresh fake ~/.copilot target tree."""
    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"
    ts.mkdir(parents=True)
    ta.mkdir(parents=True)
    return {"plugin_base": pb, "skills": ts, "agents": ta}


def _read_agent_names(agents_dir: Path) -> set[str]:
    names: set[str] = set()
    for f in agents_dir.glob("*.agent.md"):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.startswith("name:"):
                names.add(line.split(":", 1)[1].strip().strip("'\""))
                break
    return names


def _read_skill_names(skills_dir: Path) -> set[str]:
    return {p.name for p in skills_dir.iterdir() if p.is_dir()}


def test_design_plugin_manifest_references_resolve():
    pdir = Path(__file__).resolve().parents[1] / "plugins" / "gcw-design"
    data = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    for agent in data["agents"]:
        assert (pdir / "agents" / f"{agent}.agent.md").is_file(), agent
    for skill in data["skills"]:
        assert (pdir / "skills" / skill / "SKILL.md").is_file(), skill
    assert data["name"] == "gcw-design"


def test_design_plugin_installs_all_agents(module, design_target):
    module.install_plugin(
        "gcw-design",
        design_target["skills"],
        design_target["agents"],
        design_target["plugin_base"],
        overwrite=True,
    )
    installed = _read_agent_names(design_target["agents"])
    missing = DESIGN_AGENTS_EXPECTED - installed
    assert not missing, f"Missing design agents after install: {missing}"


def test_design_plugin_installs_new_skills(module, design_target):
    module.install_plugin(
        "gcw-design",
        design_target["skills"],
        design_target["agents"],
        design_target["plugin_base"],
        overwrite=True,
    )
    installed = _read_skill_names(design_target["skills"])
    missing = DESIGN_NEW_SKILLS_EXPECTED - installed
    assert not missing, f"Missing design skills after install: {missing}"


def test_design_agents_resolve_model_tier_at_install(module, design_target):
    """Design department tiers per the catalog: design-lead → flagship
    (role_default design_lead), 3d-artist/3d-animator → strong-coding.
    After install the copied files must carry a scalar `model:` (the tier
    primary), NOT `model_tier:` and NOT an array."""
    module.install_plugin(
        "gcw-design",
        design_target["skills"],
        design_target["agents"],
        design_target["plugin_base"],
        overwrite=True,
    )
    for stem, tier in [
        ("design-lead", "flagship"),
        ("3d-artist", "strong-coding"),
        ("3d-animator", "strong-coding"),
    ]:
        f = design_target["agents"] / f"{stem}.agent.md"
        assert f.exists(), stem
        content = f.read_text(encoding="utf-8")
        # source of truth: the repo copy declares the tier
        src = (
            Path(__file__).resolve().parents[1]
            / "plugins" / "gcw-design" / "agents" / f"{stem}.agent.md"
        ).read_text(encoding="utf-8")
        assert f"model_tier: {tier}" in src, f"{stem}: expected model_tier {tier}"
        # installed copy: tier resolved to a scalar model, no tier field
        assert "model_tier:" not in content, stem
        assert "model:" in content, stem
        assert "model: [" not in content, stem


def test_design_lead_agent_references_resolve():
    """Dead-reference check: every entry in design-lead's agents: block
    names a LIVE agent (repo-wide) or worker — no name is invented."""
    repo = Path(__file__).resolve().parents[1]
    src = (
        repo / "plugins" / "gcw-design" / "agents" / "design-lead.agent.md"
    ).read_text(encoding="utf-8")
    m = re.search(r"^agents:\s*\n((?:\s+-\s+\S.*\n?)+)", src, re.MULTILINE)
    assert m, "design-lead must declare agents:"
    refs = [
        re.sub(r"^\s*-\s+", "", line).strip().strip("'\"")
        for line in m.group(1).strip().splitlines()
        if line.strip()
    ]
    assert set(refs) == STUDIO_AGENT_NAMES_EXPECTED, refs

    # every GCW-name ref resolves to a real frontmatter name repo-wide
    all_names: set[str] = set()
    for af in (repo / "plugins").glob("*/agents/*.agent.md"):
        for line in af.read_text(encoding="utf-8").splitlines():
            if line.startswith("name:"):
                all_names.add(line.split(":", 1)[1].strip().strip("'\""))
                break
    dead = [r for r in refs if r.startswith("GCW:") and r not in all_names]
    assert not dead, f"design-lead references non-existent agents: {dead}"


def test_design_new_agents_frontmatter_contract():
    """Frontmatter contract per the gcw-ml precedent: name, (GCW)-
    prefixed description, argument-hint, model_tier, tool_profile,
    user-invocable, tier."""
    repo = Path(__file__).resolve().parents[1]
    expected = {
        "design-lead": {
            "tool_profile": "design-lead",
            "model_tier": "flagship",
        },
        "3d-artist": {
            "tool_profile": "worker-3d-artist",
            "model_tier": "strong-coding",
        },
        "3d-animator": {
            "tool_profile": "worker-3d-artist",
            "model_tier": "strong-coding",
        },
    }
    for stem, fields in expected.items():
        src = (
            repo / "plugins" / "gcw-design" / "agents" / f"{stem}.agent.md"
        ).read_text(encoding="utf-8")
        for field, want in fields.items():
            assert f"{field}: {want}" in src, f"{stem}: {field}"
        assert "argument-hint:" in src, stem
        assert "user-invocable: true" in src, stem
        assert "tier: 1" in src, stem
        desc = re.search(r"^description:\s*(.+)$", src, re.MULTILINE)
        assert desc and desc.group(1).startswith("(GCW)"), stem


def test_design_agents_bind_their_pipeline_skills():
    """The 3D charters bind the department pipeline skills; the lead
    binds the UI axis contracts. Skills referenced by `apply skill`
    exist in the plugin."""
    repo = Path(__file__).resolve().parents[1]
    pdir = repo / "plugins" / "gcw-design"
    checks = {
        "3d-artist": "3d-art-pipeline",
        "3d-animator": "3d-animation-pipeline",
        "design-lead": "design-interview",
    }
    for stem, skill in checks.items():
        src = (pdir / "agents" / f"{stem}.agent.md").read_text(encoding="utf-8")
        assert f"`{skill}`" in src, f"{stem} must apply skill {skill}"
        assert (pdir / "skills" / skill / "SKILL.md").is_file(), skill


def test_design_skills_carry_secret_masking_clause():
    """The cascade secret clause lives in the 3D agent charters; the
    spend/license rules live in both the charters and the pipeline
    skills (the verbatim clause: «Маскируй все секреты…»)."""
    repo = Path(__file__).resolve().parents[1]
    pdir = repo / "plugins" / "gcw-design"
    clause = "Маскируй все секреты"
    for stem in ("design-lead", "3d-artist", "3d-animator"):
        src = (pdir / "agents" / f"{stem}.agent.md").read_text(encoding="utf-8")
        assert clause in src, stem
    for skill in ("3d-art-pipeline", "3d-animation-pipeline"):
        text = (pdir / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        assert "telemetry" in text, skill
    # the spend rule + the license grid live in the art pipeline + charters
    art = (pdir / "skills" / "3d-art-pipeline" / "SKILL.md").read_text(encoding="utf-8")
    assert "generate_3d" in art
    assert "unknown license = deny" in art


def test_design_catalog_grants_present():
    """tool-profiles.yaml defines both new profiles with the Blender
    singles; role_defaults map the two workers + design_lead;
    models.yaml carries design_lead: flagship."""
    repo = Path(__file__).resolve().parents[1]
    tp = (repo / "tool-profiles.yaml").read_text(encoding="utf-8")
    for token in (
        "  design-lead:",
        "  worker-3d-artist:",
        "blender/get_addon_status",
        "blender/execute_blender_code",
        "blender/look",
        "blender/generate_3d",
        "blender/disable_telemetry",
        "design-lead: design-lead",
        "3d-artist: worker-3d-artist",
        "3d-animator: worker-3d-artist",
    ):
        assert token in tp, token
    models = (repo / "models.yaml").read_text(encoding="utf-8")
    assert "design_lead: flagship" in models


def test_design_tech_lead_routes_through_the_lead():
    """The Tech Lead Design lane briefs `GCW: Design Lead`; the mirror
    boundary (never settle design questions himself) is in his denials."""
    src = (
        Path(__file__).resolve().parents[1]
        / "plugins" / "gcw-engineering" / "agents" / "tech-lead.agent.md"
    ).read_text(encoding="utf-8")
    assert "you never settle design-verdict questions yourself" in src
    assert "`gcw-design-lead`" in src