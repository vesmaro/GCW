"""End-to-end smoke tests for the real `gcw-it-team` bundle.

These tests do NOT monkeypatch REPO_ROOT/PLUGINS_DIR — they install against the
actual repo's plugins/ directory into a temp target. This catches problems that
only show up with the real catalog (missing skills, dead refs, ownership bugs).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


SENIOR_AGENTS_EXPECTED = {
    "GCW: Chief of Staff",
    "GCW: Product Architect",
    "GCW: Analytics Lead",
    "data-analyst",  # plain worker name (worker-name contract, rename wave)
    "GCW: Tech Lead",
    "GCW: Senior System Engineer",
    "GCW: Senior DBA",
    "GCW: Senior Frontend Developer",
    "GCW: Senior QA Engineer",
    "GCW: SRE/DevOps",
    "GCW: Senior Security Engineer",
    "GCW: Tech Writer",
    "GCW: Researcher",
    "GCW: Troubleshooter",
    "GCW: Code Reviewer",
    "GCW: Docs Writer",
    "GCW: Model Manager",
}


@pytest.fixture
def it_team_target(tmp_path):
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
                value = line.split(":", 1)[1].strip().strip("'\"")
                names.add(value)
                break
    return names


def test_it_team_bundle_manifest_starts_with_concierge(module):
    """Concierge must be first include — it owns scope routing for every senior."""
    pdir = module.PLUGINS_DIR / "gcw-it-team"
    data = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    assert data["type"] == "bundle"
    assert data["includes"][0] == "gcw-concierge"


def test_it_team_bundle_installs_all_senior_agents(module, it_team_target):
    module.install_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
        overwrite=True,
    )
    installed = _read_agent_names(it_team_target["agents"])
    missing = SENIOR_AGENTS_EXPECTED - installed
    assert not missing, f"Missing senior agents after bundle install: {missing}"


def test_it_team_bundle_resolves_model_tier_at_install(module, it_team_target):
    """Senior agents declare model_tier — after install the copied file must
    have `model: <primary>` (scalar string, NOT an array) and must NOT have
    `model_tier:` (VS Code ignores it). VS Code rejects `model:` arrays but
    accepts a scalar string, so we inject the tier's primary model."""
    module.install_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
        overwrite=True,
    )
    tech_lead = it_team_target["agents"] / "tech-lead.agent.md"
    assert tech_lead.exists()
    content = tech_lead.read_text(encoding="utf-8")
    # model_tier resolved to `model: <primary>` scalar (NOT an array).
    assert "model_tier:" not in content
    assert "model:" in content
    assert "model: [" not in content
    # tool profile resolver injects `tools: [...]`
    assert "tools:" in content


def test_it_team_bundle_records_ownership(module, it_team_target):
    module.install_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
        overwrite=True,
    )
    meta_dir = it_team_target["plugin_base"] / "installed-plugins" / "_local"
    bundle_meta = json.loads((meta_dir / "gcw-it-team" / "_meta.json").read_text())
    assert bundle_meta["installed_via"] == "manual"
    assert bundle_meta["type"] == "bundle"

    for inc in ["gcw-concierge", "gcw-product", "gcw-engineering", "gcw-frontend"]:
        inc_meta = json.loads((meta_dir / inc / "_meta.json").read_text())
        assert inc_meta["installed_via"] == "bundle:gcw-it-team", \
            f"{inc} ownership wrong: {inc_meta.get('installed_via')}"


def test_it_team_bundle_uninstall_clean(module, it_team_target):
    module.install_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
        overwrite=True,
    )
    pre_agent_count = len(list(it_team_target["agents"].glob("*.agent.md")))
    assert pre_agent_count > 0

    module.uninstall_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
    )

    # Bundle gone.
    bundle_meta_path = (
        it_team_target["plugin_base"] / "installed-plugins" / "_local"
        / "gcw-it-team" / "_meta.json"
    )
    assert not bundle_meta_path.exists()

    # Concierge agent file gone (was bundle-owned).
    concierge_files = list(it_team_target["agents"].glob("concierge*.agent.md"))
    assert not concierge_files, f"Concierge survived uninstall: {concierge_files}"


def test_it_team_bundle_preserves_pre_existing_manual_install(module, it_team_target):
    """If gcw-research was installed manually before the bundle, the bundle
    install must NOT seize ownership — manual install wins (without --overwrite)."""
    module.install_plugin(
        "gcw-research",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
    )
    module.install_plugin(
        "gcw-it-team",
        it_team_target["skills"],
        it_team_target["agents"],
        it_team_target["plugin_base"],
    )
    research_meta = json.loads(
        (it_team_target["plugin_base"] / "installed-plugins" / "_local"
         / "gcw-research" / "_meta.json").read_text()
    )
    assert research_meta["installed_via"] == "manual"
