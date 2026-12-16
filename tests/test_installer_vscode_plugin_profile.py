"""Tests for the vscode-plugin engine profile (S2a-v1).

Strategy: a minimal fixture canon + a LOCAL bare remote + a tmp home +
a tmp state root. No network, no real pushes, no real consumer homes.
The suite walks the whole engine contract: install (publish + consume),
MUST-4 no-op idempotency, delta publish + fast-forward, adoption of a
hand-installed consumer (the reference home's recover semantics), dry-run
read-only behavior, verify A/B/C/D, remove (consumer-side only), and the
fail-closed negative gates (foreign clone, wrong origin, diverged
registration, corrupt settings, denied push, the portability gate).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_DIR = REPO_ROOT / "integrations" / "vscode-plugin"

MODELS_YAML = """\
tiers:
  fast:
    primary: "Test Model X (vendor)"
"""

TOOL_PROFILES_YAML = """\
version: 1
profiles:
  worker:
    tools:
    - read
"""

AGENT = """\
---
name: "GCW: Alpha"
description: (GCW) Fixture alpha agent for the profile test.
model_tier: fast
tool_profile: worker
user-invocable: true
---

body {body}
"""


def _git(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(["git", *args], cwd=cwd and str(cwd), capture_output=True, text=True, env=env)
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc


def make_fixture(root: Path) -> Path:
    """A minimal canon the engine builder accepts (1 agent, 1 skill, 1 prompt)."""
    (root / "agents").mkdir(parents=True)
    (root / "docs" / "en").mkdir(parents=True)
    (root / "agents" / "alpha.agent.md").write_text(AGENT.format(body="v1"), encoding="utf-8")
    skill = root / "plugins" / "gcw-dep" / "skills" / "skill-a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: skill-a\ndescription: (GCW) Fixture skill.\n---\n\nbody\n", encoding="utf-8"
    )
    prompts = root / "plugins" / "gcw-dep" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "gcw-alpha.prompt.md").write_text(
        "---\ndescription: \"Run the alpha fixture workflow.\"\n---\n\n# /gcw-alpha\n\nRun it.\n",
        encoding="utf-8",
    )
    (root / "models.yaml").write_text(MODELS_YAML, encoding="utf-8")
    (root / "tool-profiles.yaml").write_text(TOOL_PROFILES_YAML, encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [1.2.3] - 2026-01-01\n\n### Added\n\n- x\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT fixture license\n", encoding="utf-8")
    (root / "docs" / "en" / "third-party-credits.md").write_text(
        "# Third-party credits\n\nfixture: no sources.\n", encoding="utf-8"
    )
    return root


def make_bare_remote(path: Path) -> Path:
    _git(["init", "--quiet", "--initial-branch", "main", "--bare", str(path)])
    return path


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    """Isolated surface: local bare remote, tmp home, tmp state root; the
    desk's GCW_PLUGIN_* env must not leak in."""
    for var in (
        "GCW_PLUGIN_HOME",
        "GCW_PLUGIN_MARKETPLACE_REMOTE",
        "GCW_PLUGIN_SETTINGS",
        "GCW_PLUGIN_COMMIT_NAME",
        "GCW_PLUGIN_COMMIT_EMAIL",
    ):
        monkeypatch.delenv(var, raising=False)
    root = make_fixture(tmp_path / "canon")
    remote = make_bare_remote(tmp_path / "market.git")
    home = tmp_path / "home"
    home.mkdir()
    state = tmp_path / "state"
    monkeypatch.setenv("GCW_PLUGIN_MARKETPLACE_REMOTE", str(remote))
    monkeypatch.setenv("GCW_PLUGIN_COMMIT_NAME", "Profile Test")
    monkeypatch.setenv("GCW_PLUGIN_COMMIT_EMAIL", "profile-test@example.invalid")
    return {
        "root": root,
        "remote": remote,
        "home": home,
        "state": state,
        "clone": home / ".vscode" / "agent-plugins" / "github.com" / "market",
        "installed": home / ".vscode" / "agent-plugins" / "installed.json",
        # The settings path is redirected to a tmp file: the real default
        # (<home>/.config/Code/User/settings.json) is exercised by the
        # unit-level path-derivation test, not by every fixture run.
        "settings": home / "settings.json",
    }


def run_cli(args: list[str], e: dict, *, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    run_env = dict(os.environ)
    run_env["PYTHONPATH"] = str(REPO_ROOT)
    run_env["GCW_PLUGIN_SETTINGS"] = str(e["settings"])
    run_env.update(env_extra or {})
    if "--source" not in args:
        args = [*args, "--source", str(e["root"])]
    return subprocess.run(
        [sys.executable, "-m", "installer", *args],
        capture_output=True,
        text=True,
        env=run_env,
        timeout=180,
        cwd=str(REPO_ROOT),
    )


def surface_snapshot(e: dict) -> dict[str, bytes | str | None]:
    """Everything a no-op run must NOT change, hashed by content."""

    def digest(path: Path) -> str | None:
        if not path.exists():
            return None
        import hashlib

        return hashlib.sha256(path.read_bytes()).hexdigest()

    clone = e["clone"]
    return {
        "settings": digest(e["settings"]),
        "installed": digest(e["installed"]),
        "state": digest(e["state"] / "vscode-plugin" / "state.json"),
        "ownership": digest(e["state"] / "ownership.json"),
        "clone_head": _git(["rev-parse", "HEAD"], cwd=clone).stdout.strip() if clone.exists() else None,
        "remote_head": _git(["rev-parse", "main"], cwd=e["remote"]).stdout.strip(),
    }


# ── install: publish + consume ───────────────────────────────────────────────


def test_install_publishes_and_registers(env: dict) -> None:
    e = env
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "published v1.2.3" in result.stdout
    clone = e["clone"]
    assert (clone / "plugins" / "gcw" / "plugin.json").is_file()
    settings = json.loads(e["settings"].read_text(encoding="utf-8"))
    assert settings["chat.plugins.marketplaces"] == ["market"]
    installed = json.loads(e["installed"].read_text(encoding="utf-8"))
    assert installed["installed"][0]["marketplace"] == "market"
    assert installed["installed"][0]["relativePath"] == "github.com/market/plugins/gcw"
    # ownership + state live in the state root
    registry = json.loads((e["state"] / "ownership.json").read_text(encoding="utf-8"))
    surfaces = {rec["surface"] for rec in registry["records"]}
    assert surfaces == {"vscode-plugin"}
    assert {rec["kind"] for rec in registry["records"]} == {
        "plugin-marketplace", "settings-key", "plugin-registration",
    }
    assert (e["state"] / "vscode-plugin" / "state.json").is_file()


def test_install_is_a_byte_level_noop_on_second_run(env: dict) -> None:
    e = env
    first = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                     "--state-root", str(e["state"])], e)
    assert first.returncode == 0, first.stderr
    before = surface_snapshot(e)
    second = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert second.returncode == 0, second.stderr
    assert "changed=no (no-op)" in second.stdout
    assert surface_snapshot(e) == before


def test_canon_change_publishes_exactly_one_commit_and_updates_clone(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    before = surface_snapshot(e)
    agent = e["root"] / "agents" / "alpha.agent.md"
    agent.write_text(AGENT.format(body="v2"), encoding="utf-8")
    second = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert second.returncode == 0, second.stderr
    assert "published v1.2.3" in second.stdout
    after = surface_snapshot(e)
    assert after["remote_head"] != before["remote_head"]
    assert after["clone_head"] == after["remote_head"]  # fast-forwarded to the new tip
    commits = _git(["log", "--format=%s", "main"], cwd=e["remote"]).stdout.splitlines()
    assert len(commits) == 2  # the initial publish + exactly one delta commit
    assert commits == ["GCW v1.2.3 marketplace distribution"] * 2


def test_update_mode_equivalent_to_install(env: dict) -> None:
    e = env
    first = run_cli(["update", "--profile", "vscode-plugin", "--home", str(e["home"]),
                     "--state-root", str(e["state"])], e)
    assert first.returncode == 0, first.stderr
    assert "published v1.2.3" in first.stdout
    before = surface_snapshot(e)
    second = run_cli(["update", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert second.returncode == 0
    assert "changed=no (no-op)" in second.stdout
    assert surface_snapshot(e) == before


# ── adoption: the hand-installed consumer (recover semantics) ───────────────


def test_adoption_of_manual_install_is_a_noop(env: dict, tmp_path: Path) -> None:
    e = env
    # Publish first (the manual install being simulated consumed a REAL
    # published marketplace), then reproduce the hand-made consumer exactly
    # in the VS Code style: clone + settings key + installed.json entry —
    # and adopt it with a FRESH state root (recover semantics: the engine
    # has never seen this consumer).
    build = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                     "--state-root", str(e["state"])], e)
    assert build.returncode == 0, build.stderr
    shutil.rmtree(e["home"] / ".vscode")
    e["settings"].write_text(
        "{\n"
        "    \"editor.fontSize\": 12,\n"
        "    \"chat.plugins.marketplaces\": [\n"
        "        \"market\"\n"
        "    ]\n"
        "}\n",
        encoding="utf-8",
    )
    e["installed"].parent.mkdir(parents=True)
    entry = {
        "pluginUri": (e["clone"] / "plugins" / "gcw").as_uri(),
        "relativePath": "github.com/market/plugins/gcw",
        "marketplace": "market",
    }
    entry_lines = "".join(
        f'\t\t\t"{key}": {json.dumps(value, ensure_ascii=False)}{",\n" if i < 2 else "\n"}'
        for i, (key, value) in enumerate(entry.items())
    )
    e["installed"].write_text(
        "{\n"
        '\t"version": 1,\n'
        '\t"installed": [\n'
        "\t\t{\n"
        f"{entry_lines}"
        "\t\t}\n"
        "\t]\n"
        "}\n",
        encoding="utf-8",
    )
    _git(["clone", "--quiet", str(e["remote"]), str(e["clone"])])
    fresh_state = tmp_path / "state-adoption"
    before = surface_snapshot(e)
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(fresh_state)], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "changed=no (no-op)" in result.stdout
    after = surface_snapshot(e)
    assert after["settings"] == before["settings"]      # foreign key + order untouched
    assert after["installed"] == before["installed"]    # tab style preserved, no rewrite
    assert after["clone_head"] == before["clone_head"]
    assert after["remote_head"] == before["remote_head"]
    # The fresh engine state still records ownership of what it recognized.
    registry = json.loads((fresh_state / "ownership.json").read_text(encoding="utf-8"))
    kinds = {rec["kind"] for rec in registry["records"]}
    assert {"plugin-marketplace", "settings-key", "plugin-registration"} == kinds


# ── dry-run: read-only ───────────────────────────────────────────────────────


def test_dry_run_mutates_nothing(env: dict) -> None:
    e = env
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"]), "--dry-run"], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "WOULD happen (dry-run)" in result.stdout
    # the home stays empty; the remote gets no refs; the state root stays empty
    assert not any(e["home"].iterdir())
    assert not (e["state"] / "vscode-plugin" / "state.json").exists()
    refs = _git(["for-each-ref"], cwd=e["remote"]).stdout.strip()
    assert refs == ""
    assert not (e["state"] / "ownership.json").exists()


# ── verify ───────────────────────────────────────────────────────────────────


def test_verify_passes_after_install_and_fails_after_tamper(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    ok = run_cli(["verify", "--profile", "vscode-plugin", "--home", str(e["home"])], e)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    for gate in ("A dist fresh", "B marketplace", "C consumer clone", "D settings", "D installed.json"):
        assert f"[PASS] {gate}" in ok.stdout
    # tamper the clone: dirty tree -> C fails
    (e["clone"] / "plugins" / "gcw" / "tampered.txt").write_text("x", encoding="utf-8")
    bad = run_cli(["verify", "--profile", "vscode-plugin", "--home", str(e["home"])], e)
    assert bad.returncode == 1
    assert "[FAIL] C consumer clone" in bad.stdout
    # un-register the settings key -> D fails
    e["settings"].write_text("{}\n", encoding="utf-8")
    bad2 = run_cli(["verify", "--profile", "vscode-plugin", "--home", str(e["home"])], e)
    assert bad2.returncode == 1
    assert "[FAIL] D settings" in bad2.stdout


# ── remove ───────────────────────────────────────────────────────────────────


def test_remove_deregisters_consumer_only(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    e["settings"].write_text(
        "{\n    \"editor.fontSize\": 12,\n    \"chat.plugins.marketplaces\": [\"other/market\", \"market\"]\n}\n",
        encoding="utf-8",
    )
    remote_before = surface_snapshot(e)["remote_head"]
    result = run_cli(["remove", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert not e["clone"].exists()
    assert not e["installed"].exists() or "market" not in e["installed"].read_text(encoding="utf-8")
    settings = json.loads(e["settings"].read_text(encoding="utf-8"))
    # the foreign key survives; only our slug is gone
    assert settings["editor.fontSize"] == 12
    assert settings["chat.plugins.marketplaces"] == ["other/market"]
    assert surface_snapshot(e)["remote_head"] == remote_before  # marketplace NOT touched
    registry = json.loads((e["state"] / "ownership.json").read_text(encoding="utf-8"))
    assert not any(rec["profile"] == "vscode-plugin" for rec in registry["records"])
    assert not (e["state"] / "vscode-plugin" / "state.json").exists()


def test_remove_on_fresh_home_is_a_clean_noop(env: dict) -> None:
    e = env
    result = run_cli(["remove", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "changed=yes" not in result.stdout


def test_remove_refuses_a_foreign_clone(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    other = e["home"] / "other.git"
    _git(["init", "--quiet", "--initial-branch", "main", str(other)])
    _git(["remote", "set-url", "origin", str(other)], cwd=e["clone"])
    result = run_cli(["remove", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert e["clone"].exists()  # nothing foreign was deleted


# ── negative gates ───────────────────────────────────────────────────────────


def test_install_refuses_a_foreign_dir_in_the_clone_path(env: dict) -> None:
    e = env
    e["clone"].mkdir(parents=True)
    (e["clone"] / "not-a-repo.txt").write_text("someone's junk\n", encoding="utf-8")
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert "not a git clone" in result.stderr
    assert (e["clone"] / "not-a-repo.txt").read_text(encoding="utf-8") == "someone's junk\n"


def test_install_refuses_a_clone_with_the_wrong_origin(env: dict) -> None:
    e = env
    e["clone"].parent.mkdir(parents=True)
    other = make_bare_remote(e["home"] / "other.git")
    _git(["clone", "--quiet", str(other), str(e["clone"])])
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert "clone of" in result.stderr


def test_install_refuses_a_clone_with_local_commits(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    # advance the remote, then commit locally on top of the OLD tip -> diverged
    agent = e["root"] / "agents" / "alpha.agent.md"
    agent.write_text(AGENT.format(body="remote-v2"), encoding="utf-8")
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    _git(["checkout", "--quiet", "HEAD~1"], cwd=e["clone"])
    proc = subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
         "--allow-empty", "--quiet", "-m", "local drift"],
        cwd=str(e["clone"]), capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    agent.write_text(AGENT.format(body="remote-v3"), encoding="utf-8")
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert "cannot fast-forward" in result.stderr


def test_install_refuses_a_diverged_installed_entry(env: dict) -> None:
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    before = e["installed"].read_bytes()
    data = json.loads(before.decode("utf-8"))
    data["installed"][0]["pluginUri"] = "file:///somewhere/else"
    e["installed"].write_text(json.dumps(data, indent="\t") + "\n", encoding="utf-8")
    tampered = e["installed"].read_bytes()
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert "diverged registration" in result.stderr
    assert e["installed"].read_bytes() == tampered  # the engine never clobbers silently


def test_install_refuses_corrupt_settings_and_never_rewrites(env: dict) -> None:
    e = env
    e["settings"].write_text("{ // not json\n", encoding="utf-8")
    corrupt = e["settings"].read_bytes()
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-REGISTRY" in result.stderr
    assert e["settings"].read_bytes() == corrupt


def test_publish_denial_leaves_the_consumer_untouched(env: dict) -> None:
    e = env
    # first install works
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    before = surface_snapshot(e)
    # advance the canon so a NEW commit would be needed, then revoke the
    # remote's write permissions (emulated permission denial)
    agent = e["root"] / "agents" / "alpha.agent.md"
    agent.write_text(AGENT.format(body="v3"), encoding="utf-8")
    for path in e["remote"].rglob("*"):
        path.chmod(0o444 if path.is_file() else 0o555)
    e["remote"].chmod(0o555)
    try:
        result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                          "--state-root", str(e["state"])], e)
        assert result.returncode == 1
        assert "VSP-PUBLISH" in result.stderr
        assert surface_snapshot(e) == before  # remote AND consumer untouched
    finally:
        for path in sorted(e["remote"].rglob("*"), reverse=True):
            path.chmod(0o644 if path.is_file() else 0o755)
        e["remote"].chmod(0o755)


def test_verify_without_install_reports_missing_surface(env: dict) -> None:
    e = env
    result = run_cli(["verify", "--profile", "vscode-plugin", "--home", str(e["home"])], e)
    assert result.returncode == 1
    assert "[FAIL] B marketplace" in result.stdout
    assert "[FAIL] C consumer clone" in result.stdout


def test_bad_target_is_refused(env: dict) -> None:
    e = env
    result = run_cli(["install", "plugin:nope", "--profile", "vscode-plugin",
                      "--home", str(e["home"]), "--state-root", str(e["state"])], e)
    assert result.returncode != 0
    assert "no sub-targets" in (result.stderr + result.stdout)


def test_rollback_is_refused_for_the_profile(env: dict) -> None:
    e = env
    result = run_cli(["rollback", "--previous", "--profile", "vscode-plugin",
                      "--home", str(e["home"]), "--state-root", str(e["state"])], e)
    assert result.returncode != 0
    assert "rollback does not apply" in (result.stderr + result.stdout)


# ── unit level: path derivation against the real consumer-home shapes ───────


def test_target_derivation_matches_vscode_box_ground_truth(tmp_path: Path) -> None:
    from installer.profiles.vscode_plugin import VSCodePluginTargets

    home = tmp_path / "home"
    targets = VSCodePluginTargets(home=home, remote="https://github.com/Korrnals/vscode-plugins.git")
    assert targets.slug == "Korrnals/vscode-plugins"
    assert targets.clone_dir == home / ".vscode" / "agent-plugins" / "github.com" / "Korrnals" / "vscode-plugins"
    assert targets.installed_json == home / ".vscode" / "agent-plugins" / "installed.json"
    assert targets.settings_path == home / ".config" / "Code" / "User" / "settings.json"
    # The exact entry shape of the hand-made consumer registration
    # (pluginUri file-scheme, relativePath with the github.com/ prefix).
    entry = targets.expected_installed_entry()
    assert entry == {
        "pluginUri": (targets.clone_dir / "plugins" / "gcw").as_uri(),
        "relativePath": "github.com/Korrnals/vscode-plugins/plugins/gcw",
        "marketplace": "Korrnals/vscode-plugins",
    }


def test_normalize_and_slug() -> None:
    from installer.profiles.vscode_plugin import normalize_remote, slug_from_remote

    assert normalize_remote("https://github.com/Korrnals/vscode-plugins.git") == \
        "https://github.com/Korrnals/vscode-plugins"
    # The reference clone was made from the URL WITHOUT the .git suffix —
    # both spellings must arbitrate as one origin.
    assert normalize_remote("https://github.com/Korrnals/vscode-plugins") == \
        normalize_remote("https://github.com/Korrnals/vscode-plugins.git")
    assert slug_from_remote("https://github.com/Korrnals/vscode-plugins.git") == "Korrnals/vscode-plugins"
    assert slug_from_remote("git@github.com:Korrnals/vscode-plugins.git") == "Korrnals/vscode-plugins"
    assert slug_from_remote("/tmp/pytest/market.git") == "market"


def test_merge_settings_preserves_foreign_keys_and_order() -> None:
    from installer.profiles.vscode_plugin import merge_settings, remove_from_settings

    data = {"a.key": 1, "chat.plugins.marketplaces": ["other/repo"]}
    merged, changed = merge_settings(data, "market")
    assert changed and list(merged) == ["a.key", "chat.plugins.marketplaces"]
    assert merged["chat.plugins.marketplaces"] == ["other/repo", "market"]
    again, changed2 = merge_settings(merged, "market")
    assert not changed2 and again == merged
    # our slug leaves, the foreign marketplace entry and the foreign key stay
    removed, changed3 = remove_from_settings(merged, "market")
    assert changed3 and removed["chat.plugins.marketplaces"] == ["other/repo"]
    assert removed["a.key"] == 1
    # removing our slug from a list where it is absent is a no-op
    untouched, changed4 = remove_from_settings(data, "market")
    assert not changed4 and untouched == data


def test_merge_installed_refuses_divergence_and_keeps_foreign() -> None:
    from installer.errors import InstallerError
    from installer.profiles.vscode_plugin import merge_installed

    foreign = {"pluginUri": "file:///x/other", "relativePath": "other", "marketplace": "other/repo"}
    entry = {"pluginUri": "file:///x/gcw", "relativePath": "github.com/m/plugins/gcw", "marketplace": "m"}
    data = {"version": 1, "installed": [foreign]}
    merged, changed = merge_installed(data, entry, "m")
    assert changed and len(merged["installed"]) == 2 and merged["installed"][0] == foreign
    again, changed2 = merge_installed(merged, entry, "m")
    assert not changed2
    # a hand-edited (diverged) registration of OUR marketplace refuses
    diverged_state = {"version": 1, "installed": [foreign, dict(entry, pluginUri="file:///ELSEWHERE")]}
    with pytest.raises(InstallerError) as exc:
        merge_installed(diverged_state, entry, "m")
    assert exc.value.code == "VSP-CONSUMER"


def test_dump_json_keeps_tab_style_for_installed_and_spaces_for_settings() -> None:
    from installer.profiles.vscode_plugin import _dump_json

    tabs = "{\n\t\"version\": 1\n}\n"
    out = _dump_json({"version": 1}, tabs.encode("utf-8"))
    assert b"\n\t" in out
    spaces = "{\n    \"a\": 1\n}\n"
    out2 = _dump_json({"a": 1}, spaces.encode("utf-8"))
    assert b"\n    " in out2


# ── review-fixup regression tests (fix/vscode-plugin-review-fixups) ─────────


def test_partial_remove_still_reports_changed(env: dict) -> None:
    """P2-1: a removal where SOME units are already absent must still report
    `changed=yes` — the mutated verdict ORs the three unit flags and the
    flags are never rebound (the old code's tuple unpacking clobbered the
    clone-removal flag and reported a partial removal as a no-op)."""
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    # the registrations are already gone by hand; only the clone remains
    e["settings"].write_text("{\n    \"editor.fontSize\": 12\n}\n", encoding="utf-8")
    e["installed"].unlink()
    result = run_cli(["remove", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "changed=yes" in result.stdout, result.stdout
    assert not e["clone"].exists()


def test_install_refused_on_divergent_installed_leaves_settings_untouched(env: dict) -> None:
    """P2-2 (install side): BOTH registrations load+merge before the FIRST
    write — a diverged installed.json entry refuses the run with
    settings.json byte-untouched (nothing is half-registered)."""
    e = env
    e["settings"].write_text(
        "{\n    \"editor.fontSize\": 12\n}\n", encoding="utf-8"
    )
    e["installed"].parent.mkdir(parents=True)
    entry = {
        "pluginUri": "file:///ELSEWHERE/plugins/gcw",
        "relativePath": "github.com/market/plugins/gcw",
        "marketplace": "market",
    }
    e["installed"].write_text(json.dumps({"version": 1, "installed": [entry]}, indent="\t") + "\n", encoding="utf-8")
    before = e["settings"].read_bytes()
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-CONSUMER" in result.stderr
    assert "diverged registration" in result.stderr
    assert e["settings"].read_bytes() == before  # the key was NOT added


def test_remove_refuses_before_deleting_the_clone(env: dict) -> None:
    """P2-2 (remove side): every load and ownership check runs BEFORE the
    rmtree — a corrupt installed.json refuses the run with the clone still
    in place (nothing is half-removed)."""
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    e["installed"].write_text("{ // not json\n", encoding="utf-8")
    result = run_cli(["remove", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 1
    assert "VSP-REGISTRY" in result.stderr
    assert e["clone"].exists() and (e["clone"] / ".git").is_dir()


def test_load_json_refuses_duplicate_keys_and_tolerates_bom(tmp_path: Path) -> None:
    """P3-1 + Info-1: duplicate JSON keys refuse (a rewrite would silently
    collapse them); a UTF-8 BOM is tolerated (VS Code writes one), while
    real jsonc content keeps refusing."""
    from installer.errors import InstallerError
    from installer.profiles.vscode_plugin import _load_json

    dup = tmp_path / "dup.json"
    dup.write_text('{\n    "a": 1,\n    "a": 2\n}\n', encoding="utf-8")
    with pytest.raises(InstallerError) as exc:
        _load_json(dup)
    assert exc.value.code == "VSP-REGISTRY"
    assert "duplicate JSON key 'a'" in exc.value.message
    assert dup.read_bytes() == '{\n    "a": 1,\n    "a": 2\n}\n'.encode("utf-8")  # untouched

    bom = tmp_path / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf" + '{\n    "a": 1\n}\n'.encode("utf-8"))
    data, raw = _load_json(bom)
    assert data == {"a": 1}
    assert raw.startswith(b"\xef\xbb\xbf")


def test_ownership_digest_ignores_foreign_churn(env: dict) -> None:
    """P3-2 (mutant killer for the digest granularity): the ownership units
    are digested by OUR bytes (the key / the entry / the clone tree), never
    by the whole shared file — foreign churn of settings.json and
    installed.json between two installs must leave ownership.json
    byte-identical. A mutant that digests whole files flips the record
    here."""
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    # foreign churn: a new foreign key in settings + a foreign entry in installed
    settings = json.loads(e["settings"].read_text(encoding="utf-8"))
    settings["foreign.editor.key"] = "value"
    e["settings"].write_text(json.dumps(settings, indent=4) + "\n", encoding="utf-8")
    installed = json.loads(e["installed"].read_text(encoding="utf-8"))
    installed["installed"].append({"pluginUri": "file:///x/other", "relativePath": "o", "marketplace": "other/repo"})
    e["installed"].write_text(json.dumps(installed, indent="\t") + "\n", encoding="utf-8")
    before = (e["state"] / "ownership.json").read_bytes()
    result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                      "--state-root", str(e["state"])], e)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "changed=no (no-op)" in result.stdout
    assert (e["state"] / "ownership.json").read_bytes() == before


def test_consumer_git_failure_reports_vsp_consumer(env: dict) -> None:
    """P3-3: consumer-side git failures carry VSP-CONSUMER (the surface the
    operator must look at), not VSP-PUBLISH — both in install's clone sync
    and in verify's C check."""
    e = env
    assert run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                    "--state-root", str(e["state"])], e).returncode == 0
    # make every .git write fail: fetch cannot update the clone
    git_dir = e["clone"] / ".git"
    for path in git_dir.rglob("*"):
        path.chmod(0o444 if path.is_file() else 0o555)
    git_dir.chmod(0o555)
    try:
        result = run_cli(["install", "all", "--profile", "vscode-plugin", "--home", str(e["home"]),
                          "--state-root", str(e["state"])], e)
        assert result.returncode == 1
        assert "VSP-CONSUMER" in result.stderr
        assert "VSP-PUBLISH" not in result.stderr
        verify = run_cli(["verify", "--profile", "vscode-plugin", "--home", str(e["home"])], e)
        assert verify.returncode == 1
        c_line = next(line for line in verify.stdout.splitlines() if "[FAIL] C consumer clone" in line)
        assert "VSP-CONSUMER" in c_line
    finally:
        for path in sorted(git_dir.rglob("*"), reverse=True):
            path.chmod(0o644 if path.is_file() else 0o755)
        git_dir.chmod(0o755)
