from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import manage_customizations as mc  # noqa: E402


_GUARDED_REF_MODULES = {"test_mirror_reconcile.py", "test_public_mirror.py"}


@pytest.fixture(autouse=True)
def _mirror_ref_snapshot_guard(request):
    """CR-090 mirror forensic v2 (2026-12-29): the mirror fixtures may write
    refs ONLY into their tmp repositories. Two stray snapshot-shaped tags
    (v2.0.0, then v3.0.0 after its deletion) landed in the developer's shared
    refs store — git worktrees of one repository share it, so a fixture leak
    is visible from every checkout. Around every test of the mirror modules
    this guard snapshots the refs of the repo the suite runs in and FAILS
    loudly, naming each ref the test added; it also deletes the leak so a red
    test never simultaneously poisons the store (fixes for this class:
    explicit cwd everywhere + --no-tags on every mirror-leg fetch)."""
    node_file = str(getattr(request.node, "path", None) or request.node.fspath)
    if Path(node_file).name not in _GUARDED_REF_MODULES:
        yield  # a generator fixture must yield once even when it skips
        return
    import subprocess

    def _refs(repo: str) -> set:
        out = subprocess.run(["git", "-C", repo, "for-each-ref", "--format=%(refname)"],
                             capture_output=True, text=True).stdout
        return set(out.split())

    top = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    repo = top.stdout.strip() if top.returncode == 0 else ""
    before = _refs(repo) if repo else set()
    yield
    if not repo:
        return
    leaked = sorted(_refs(repo) - before)
    if leaked:
        for ref in leaked:
            subprocess.run(["git", "-C", repo, "update-ref", "-d", ref], check=False)
        pytest.fail("mirror tests added refs to the invoking repository "
                    f"(deleted): {', '.join(leaked)}")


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
