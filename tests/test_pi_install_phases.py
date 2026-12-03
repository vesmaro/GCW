"""install.sh phase-order and fail-closed tests (re-review P2-2).

Pins at the INSTALLER level, not the helper level:

- a dirty canon/registry.md REFUSES the whole install BEFORE any home
  mutation — no mkdir, no orphan purge, no agent/skill copy, no canon core
  write (the canon phase must be the FIRST mutation);
- when the install proceeds, the canon phase output appears BEFORE the
  orphan-purge output — the phase order is load-bearing, not cosmetic.

The tests build a synthetic mini-repo (real install.sh + canon_core.py +
install_zcode.py + manage_customizations.py copies, a git repo with an
untracked or committed canon/registry.md) so the REAL guard code runs
against a REAL git state — no repo mutation, no network.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _make_mini_repo(tmp: Path, *, dirty_registry: bool) -> tuple[Path, Path, Path]:
    mini = tmp / "mini-repo"
    (mini / "integrations" / "zcode").mkdir(parents=True)
    (mini / "integrations" / "pi" / "agents").mkdir(parents=True)
    (mini / "integrations" / "pi" / "skills" / "keep-skill").mkdir(parents=True)
    (mini / "scripts").mkdir()
    (mini / "canon").mkdir()

    # Real guard chain, resolving REPO_ROOT to the mini repo.
    shutil.copy2(ROOT / "scripts" / "manage_customizations.py", mini / "scripts" / "manage_customizations.py")
    shutil.copy2(ROOT / "integrations" / "zcode" / "install_zcode.py", mini / "integrations" / "zcode" / "install_zcode.py")
    shutil.copy2(ROOT / "integrations" / "pi" / "install.sh", mini / "integrations" / "pi" / "install.sh")
    shutil.copy2(ROOT / "integrations" / "pi" / "canon_core.py", mini / "integrations" / "pi" / "canon_core.py")

    # Bridge set: keeper (survives) + doomed (leaves after gen 1).
    (mini / "integrations" / "pi" / "agents" / "gcw-keeper.md").write_text(
        "---\nname: gcw-keeper\ndescription: test\n---\nbody\n", encoding="utf-8")
    (mini / "integrations" / "pi" / "agents" / "gcw-doomed.md").write_text(
        "---\nname: gcw-doomed\ndescription: test\n---\nbody\n", encoding="utf-8")
    (mini / "integrations" / "pi" / "skills" / "keep-skill" / "SKILL.md").write_text(
        "# keep\n", encoding="utf-8")
    (mini / "integrations" / "pi" / "skills" / "doomed-skill").mkdir()
    (mini / "integrations" / "pi" / "skills" / "doomed-skill" / "SKILL.md").write_text(
        "# doomed\n", encoding="utf-8")
    (mini / "integrations" / "pi" / "manifest.json").write_text(json.dumps({
        "agents": [
            {"pi_file": "integrations/pi/agents/gcw-keeper.md"},
            {"pi_file": "integrations/pi/agents/gcw-doomed.md"},
        ],
        "skills": [{"name": "keep-skill"}, {"name": "doomed-skill"}],
    }), encoding="utf-8")
    (mini / "integrations" / "pi" / "exclusions.txt").write_text("# none\n", encoding="utf-8")

    # Canon registry: record-free, but TRACKED STATE decides the dirty gate.
    (mini / "canon" / "registry.md").write_text("# canon registry — no records\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(mini)], check=True)
    if not dirty_registry:
        subprocess.run(["git", "-C", str(mini), "add", "canon/registry.md"], check=True)
        subprocess.run(
            ["git", "-C", str(mini), "-c", "user.email=test@example.com",
             "-c", "user.name=test", "commit", "-qm", "registry"],
            check=True,
        )
    home = tmp / "agents-home"
    return mini, home, home / ".pi" / "agent"


def _install(mini: Path, home: Path, pi_agent_dir: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(mini / "integrations" / "pi" / "install.sh"), *extra],
        env={**os.environ, "PI_AGENTS_DIR": str(home), "PI_AGENT_DIR": str(pi_agent_dir)},
        capture_output=True, text=True,
    )


def test_dirty_registry_refuses_before_any_home_mutation(tmp_path):
    mini, home, pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=True)
    # Pre-existing home state: if the orphan purge or the copy ran before the
    # canon guard, this file would be gone / new files would appear.
    home.mkdir()
    (home / "stale-survivor.md").write_text("pre-existing\n", encoding="utf-8")

    r = _install(mini, home, pi_agent_dir)

    assert r.returncode != 0, "dirty registry must refuse the install"
    assert "REFUSED" in r.stdout + r.stderr
    # No mutation happened: no canon core, no agent/skill copy, no purge.
    assert not (pi_agent_dir / "AGENTS.md").exists()
    assert not (home / "gcw-keeper.md").exists()
    assert not (home / "skills" / "keep-skill").exists()
    assert (home / "stale-survivor.md").read_text(encoding="utf-8") == "pre-existing\n"


def test_canon_phase_is_the_first_mutation_before_orphan_purge(tmp_path):
    mini, home, pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)

    # Generation 1: full set deployed.
    r1 = _install(mini, home, pi_agent_dir)
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert (pi_agent_dir / "AGENTS.md").exists()

    # Generation 2: doomed entities leave the bridge set.
    (mini / "integrations" / "pi" / "agents" / "gcw-doomed.md").unlink()
    shutil.rmtree(mini / "integrations" / "pi" / "skills" / "doomed-skill")
    manifest = json.loads((mini / "integrations" / "pi" / "manifest.json").read_text(encoding="utf-8"))
    manifest["agents"] = [a for a in manifest["agents"] if "doomed" not in a["pi_file"]]
    manifest["skills"] = [s for s in manifest["skills"] if s["name"] != "doomed-skill"]
    (mini / "integrations" / "pi" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    r2 = _install(mini, home, pi_agent_dir)
    assert r2.returncode == 0, r2.stdout + r2.stderr
    out = r2.stdout + r2.stderr

    canon_idx = out.find("GCW canon core")
    purge_idx = out.find("removed orphan agent gcw-doomed")
    assert canon_idx != -1, "canon phase must announce itself"
    assert purge_idx != -1, "orphan purge must run for the removed agent"
    assert canon_idx < purge_idx, (
        "canon phase output must precede the orphan purge — it must be the FIRST home mutation"
    )

    # End state intact: core written, keeper survived, doomed purged.
    assert "GCW" in (pi_agent_dir / "AGENTS.md").read_text(encoding="utf-8")
    assert (home / "gcw-keeper.md").exists()
    assert not (home / "gcw-doomed.md").exists()
    assert not (home / "skills" / "doomed-skill").exists()


@pytest.mark.parametrize("extra,expect_written", [
    (("--skip-canon",), False),
    ((), True),
])
def test_skip_canon_flag_controls_core_writing(tmp_path, extra, expect_written):
    mini, home, pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)
    r = _install(mini, home, pi_agent_dir, *extra)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (pi_agent_dir / "AGENTS.md").exists() is expect_written


# ---------------------------------------------------------------------------
# installer-home-hardening wave (2026-11-10): ambiguous-HOME guard.
# v0.40.1 deviation 2: tool shells flip between host and distrobox homes;
# write modes refuse to guess when several homes carry Pi profiles and no
# explicit vars were given. Explicit vars keep the old behavior.
# ---------------------------------------------------------------------------


def _pi_topology(tmp_path: Path) -> tuple[Path, Path]:
    """Synthetic distrobox topology with TWO homes carrying Pi profiles.

    Returns (fake_home, other_home). fake_home sits inside
    topo/.distrobox/boxA/home (the subprocess's HOME); other_home is the
    boxB sibling whose profile makes the machine ambiguous.
    """
    topo = tmp_path / "topo"
    fake_home = topo / ".distrobox" / "boxA" / "home"
    other_home = topo / ".distrobox" / "boxB" / "home"
    for d in (fake_home, other_home, topo):
        d.mkdir(parents=True, exist_ok=True)
    (fake_home / ".agents").mkdir()
    (other_home / ".agents").mkdir()
    return fake_home, other_home


def _run_install_home(mini: Path, fake_home: Path, *extra: str,
                      **env_extra: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(fake_home), **env_extra}
    return subprocess.run(
        ["bash", str(mini / "integrations" / "pi" / "install.sh"), *extra],
        env=env,
        capture_output=True, text=True,
    )


def test_write_mode_refuses_ambiguous_home_without_explicit_vars(tmp_path):
    mini, _home, _pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)
    fake_home, other_home = _pi_topology(tmp_path)

    r = _run_install_home(mini, fake_home)

    combined = r.stdout + r.stderr
    assert r.returncode != 0, combined
    assert "REFUSED" in combined
    # The error names both variables and lists the competing profile.
    assert "PI_AGENTS_DIR" in combined
    assert "PI_AGENT_DIR" in combined
    assert str(other_home) in combined
    # Nothing was written anywhere: no copies, no canon core, no mkdirs.
    assert not (fake_home / ".agents" / "gcw-keeper.md").exists()
    assert not (fake_home / ".agents" / "skills").exists()
    assert not (fake_home / ".pi").exists()
    assert not (other_home / ".agents" / "gcw-keeper.md").exists()
    assert not (other_home / ".pi").exists()


def test_explicit_vars_bypass_the_ambiguity_guard(tmp_path):
    mini, home, pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)
    fake_home, _other_home = _pi_topology(tmp_path)

    r = _run_install_home(
        mini, fake_home,
        PI_AGENTS_DIR=str(home), PI_AGENT_DIR=str(pi_agent_dir),
    )

    assert r.returncode == 0, r.stdout + r.stderr
    assert (pi_agent_dir / "AGENTS.md").exists()
    assert (home / "gcw-keeper.md").exists()


def test_dry_run_and_list_modes_stay_ungated(tmp_path):
    mini, _home, _pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)
    # A recorded install state so --list reports normally instead of its
    # pre-wave "Bridge not installed" exit.
    (mini / "integrations" / "pi" / "installed.json").write_text(
        json.dumps({"agents": [], "skills": []}), encoding="utf-8"
    )
    fake_home, _other_home = _pi_topology(tmp_path)

    for extra in (("--dry-run",), ("--list",)):
        r = _run_install_home(mini, fake_home, *extra)
        assert r.returncode == 0, (
            f"{extra} must stay ungated: " + r.stdout + r.stderr
        )
        assert "REFUSED" not in (r.stdout + r.stderr)


def test_deployed_bridge_without_canon_helper_needs_only_pi_agents_dir(tmp_path):
    # A deployed bridge copy (no canon_core.py next to install.sh) has a
    # single active surface: explicit PI_AGENTS_DIR must suffice — the
    # pinned synthetic-bridge contract keeps working unchanged.
    mini, home, _pi_agent_dir = _make_mini_repo(tmp_path, dirty_registry=False)
    (mini / "integrations" / "pi" / "canon_core.py").unlink()
    fake_home, _other_home = _pi_topology(tmp_path)

    r = _run_install_home(mini, fake_home, PI_AGENTS_DIR=str(home))

    assert r.returncode == 0, r.stdout + r.stderr
    assert (home / "gcw-keeper.md").exists()
