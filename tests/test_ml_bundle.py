"""End-to-end smoke tests for the real `gcw-ml` plugin bundle.

Pattern of `test_it_team_bundle.py`: no monkeypatching of REPO_ROOT /
PLUGINS_DIR — the plugin installs from the actual repo tree into a temp
target, so missing skills, dead agent references, and tier-resolution
bugs surface against the real catalog (models.yaml v5 role_defaults for
dataset_engineer / ml_engineer / neural_architect — ArchCom verdict
2026-10-04, ADR 0027).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


ML_AGENTS_EXPECTED = {
    "GCW: Dataset Engineer",
    "GCW: ML Engineer",
    "GCW: Neural Architect",
}

ML_SKILLS_EXPECTED = {
    "dataset-engineering",
    "fine-tuning-playbook",
    "ml-evaluation",
    "neural-from-scratch",
}


@pytest.fixture
def ml_target(tmp_path):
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


def test_ml_plugin_manifest_references_resolve():
    pdir = Path(__file__).resolve().parents[1] / "plugins" / "gcw-ml"
    data = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    for agent in data["agents"]:
        assert (pdir / "agents" / f"{agent}.agent.md").is_file(), agent
    for skill in data["skills"]:
        assert (pdir / "skills" / skill / "SKILL.md").is_file(), skill
    assert data["name"] == "gcw-ml"


def test_ml_plugin_installs_all_agents(module, ml_target):
    module.install_plugin(
        "gcw-ml",
        ml_target["skills"],
        ml_target["agents"],
        ml_target["plugin_base"],
        overwrite=True,
    )
    installed = _read_agent_names(ml_target["agents"])
    missing = ML_AGENTS_EXPECTED - installed
    assert not missing, f"Missing ML agents after install: {missing}"


def test_ml_plugin_installs_own_skills(module, ml_target):
    module.install_plugin(
        "gcw-ml",
        ml_target["skills"],
        ml_target["agents"],
        ml_target["plugin_base"],
        overwrite=True,
    )
    installed = _read_skill_names(ml_target["skills"])
    missing = ML_SKILLS_EXPECTED - installed
    assert not missing, f"Missing ML skills after install: {missing}"


def test_ml_agents_resolve_model_tier_at_install(module, ml_target):
    """The three ML seniors declare model_tier per models.yaml v5
    role_defaults (dataset_engineer/ml_engineer → strong-coding,
    neural_architect → flagship-reasoning). After install the copied
    files must carry a scalar `model:` (the tier primary), NOT
    `model_tier:` and NOT an array."""
    module.install_plugin(
        "gcw-ml",
        ml_target["skills"],
        ml_target["agents"],
        ml_target["plugin_base"],
        overwrite=True,
    )
    for stem, tier in [
        ("dataset-engineer", "strong-coding"),
        ("ml-engineer", "strong-coding"),
        ("neural-architect", "flagship-reasoning"),
    ]:
        f = ml_target["agents"] / f"{stem}.agent.md"
        assert f.exists(), stem
        content = f.read_text(encoding="utf-8")
        # source of truth: the repo copy declares the role-defaults tier
        src = (
            Path(__file__).resolve().parents[1]
            / "plugins" / "gcw-ml" / "agents" / f"{stem}.agent.md"
        ).read_text(encoding="utf-8")
        assert f"model_tier: {tier}" in src, f"{stem}: expected model_tier {tier}"
        # installed copy: tier resolved to a scalar model, no tier field
        assert "model_tier:" not in content, stem
        assert "model:" in content, stem
        assert "model: [" not in content, stem


def test_ml_agents_bodies_meet_role_contract(module):
    """Contract gates from ArchCom 2026-10-04: bodies ≤120 lines, Role
    obligations with 5 obligations / 3 denials / 2 boundary cases, an
    argument-hint, and the serving-ready invariant in the ML Engineer
    body (not in a skill)."""
    repo = Path(__file__).resolve().parents[1]
    for stem in ("dataset-engineer", "ml-engineer", "neural-architect"):
        src = repo / "plugins" / "gcw-ml" / "agents" / f"{stem}.agent.md"
        content = src.read_text(encoding="utf-8")
        lines = content.splitlines()
        assert len(lines) <= 120, f"{stem}: {len(lines)} lines > 120"
        assert "argument-hint:" in content, stem
        assert "## Role obligations" in content, stem
        # 5 / 3 / 2 shape
        body = content.split("## Role obligations", 1)[1]
        obligations = body.split("### Hard denials", 1)[0]
        denials_and_rest = body.split("### Hard denials", 1)[1]
        denials = denials_and_rest.split("### Boundary cases", 1)[0]
        boundary_rest = denials_and_rest.split("### Boundary cases", 1)[1]
        boundary = boundary_rest.split("\n## ", 1)[0]
        n_obl = sum(1 for l in obligations.splitlines() if l.startswith("- "))
        n_den = sum(1 for l in denials.splitlines() if l.startswith("- "))
        n_bnd = sum(1 for l in boundary.splitlines() if l.startswith("- "))
        assert n_obl == 5, f"{stem}: {n_obl} obligations (want 5)"
        assert n_den == 3, f"{stem}: {n_den} denials (want 3)"
        assert n_bnd == 2, f"{stem}: {n_bnd} boundary cases (want 2)"
    ml_body = (repo / "plugins" / "gcw-ml" / "agents" / "ml-engineer.agent.md").read_text()
    assert "serving-ready" in ml_body


def test_ml_instruction_is_path_scoped():
    """ml-engineering must be path-scoped — zero applyTo '**' and the
    three artifact roots present (the anti-context-tax rule of the
    ArchCom contract)."""
    repo = Path(__file__).resolve().parents[1]
    f = repo / ".github" / "instructions" / "ml-engineering.instructions.md"
    content = f.read_text(encoding="utf-8")
    assert len(content.splitlines()) <= 60, "instruction body over 60 lines"
    m = [l for l in content.splitlines() if l.startswith("applyTo:")]
    assert len(m) == 1
    apply = m[0].split(":", 1)[1].strip()
    assert apply != "'**'" and apply != "**"
    for root in ("**/datasets/**", "**/training/**", "**/evals/**"):
        assert root in apply, root
    assert "**/models/**" not in apply  # ORM collision — dropped by design
