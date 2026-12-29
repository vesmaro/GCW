from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import manage_customizations as mc  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_xdg_config_home(monkeypatch, tmp_path):
    """Belt-and-braces env isolation (install-claims slice, 2026-12-20):
    the engine loads the install-claims manifest from XDG_CONFIG_HOME at
    run time — without this every engine-level test would read the
    OPERATOR'S real manifest once it is filled (W1 warning noise at
    first, a TTL-expiry REFUSE of the whole suite after 90 days). Tests
    exercising the claims manifest override further with their own
    monkeypatch.setenv (a per-test override wins over this fixture)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config-home"))


@pytest.fixture
def module():
    return mc


@pytest.fixture
def temp_repo(tmp_path, monkeypatch, module):
    import json

    repo_root = tmp_path / "repo"
    instructions = repo_root / ".github" / "instructions"
    plugins = repo_root / "plugins"

    instructions.mkdir(parents=True, exist_ok=True)
    plugins.mkdir(parents=True, exist_ok=True)

    # Default scratch plugin — its nested skills/agents dirs are exposed via
    # temp_repo["skills"] / temp_repo["agents"]. plugin.json declares no
    # skills/agents so cross-validation doesn't fail when tests add files.
    scratch = plugins / "scratch"
    skills = scratch / "skills"
    agents = scratch / "agents"
    skills.mkdir(parents=True, exist_ok=True)
    agents.mkdir(parents=True, exist_ok=True)
    (scratch / "plugin.json").write_text(
        json.dumps(
            {
                "name": "scratch",
                "description": "Test scratch plugin",
                "version": "0.0.1",
                "skills": [],
                "agents": [],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(module, "REPO_ROOT", repo_root)
    monkeypatch.setattr(module, "INSTRUCTIONS_SRC", instructions)
    monkeypatch.setattr(module, "PLUGINS_DIR", plugins)

    return {
        "repo_root": repo_root,
        "skills": skills,
        "agents": agents,
        "instructions": instructions,
        "plugins": plugins,
        "scratch": scratch,
    }
