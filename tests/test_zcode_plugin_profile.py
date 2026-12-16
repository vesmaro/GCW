"""Tests for the zcode channel pack publish profile (sync-automation S2).

Strategy (the test_installer_vscode_plugin_profile.py precedent): a
minimal fixture canon + a LOCAL bare remote shaped like the live
agent-plugins marketplace + a tmp state root. No network, no real pushes.
The suite walks the S2 contract: SY-10 version normalization (pinned),
SY-01 MCP-carrier registry (pinned against the TL fact-base), P4
idempotency + lockstep, P6 atomic bump (one commit, own entries only,
foreign entries value-untouched, mode normalization 0o644), P7
fast-forward refusal on a denied push, P8 monotonicity (equal/lower
refuse), P5 verify verdicts (green + tampered bytes + tampered version),
the canonical marketplace.json dump (byte-pinned round-trip against the
live-shape fixture), and the step-10 leg order (FC-7 scans before every
publish leg) + the release_job.sh wiring.

No network. Stdlib + pytest only (PyYAML required by the builder, present
in the dev/test contour).
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import installer.zcode_plugin_build as zb  # noqa: E402
from installer.errors import InstallerError, ZPL_MARKET, ZPL_PUBLISH, ZPL_VERIFY  # noqa: E402
from installer.profiles import zcode_plugin as zpl  # noqa: E402

# ── fixtures: canon ──────────────────────────────────────────────────────────

TOOL_PROFILES_YAML = """\
version: 1
profiles:
  worker:
    tools:
    - read
    - execute
    - vesma/vesma_search_graph
"""

AGENT = """\
---
name: "GCW: Alpha"
description: (GCW) Fixture alpha agent for the publish profile test.
model_tier: fast
tool_profile: worker
user-invocable: true
---

body
"""


def make_canon(root: Path) -> Path:
    """A minimal canon both builders accept (1 agent, 1 skill, 1 prompt;
    the two vscode-preflight files are present but unread by the S1
    builder — models.yaml is deliberately not read there)."""
    (root / "agents").mkdir(parents=True)
    (root / "agents" / "alpha.agent.md").write_text(AGENT, encoding="utf-8")
    skill = root / "plugins" / "gcw-dep" / "skills" / "skill-a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: skill-a\ndescription: (GCW) Fixture skill.\n---\n\nbody\n",
        encoding="utf-8",
    )
    prompts = root / "plugins" / "gcw-dep" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "gcw-alpha.prompt.md").write_text(
        "---\ndescription: \"Run the alpha fixture workflow.\"\n---\n\n# /gcw-alpha\n\nRun it.\n",
        encoding="utf-8",
    )
    (root / "tool-profiles.yaml").write_text(TOOL_PROFILES_YAML, encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [1.2.3] - 2026-01-01\n\n### Added\n\n- x\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT fixture license\n", encoding="utf-8")
    (root / "models.yaml").write_text(
        "tiers:\n  fast:\n    primary: \"Test Model X (vendor)\"\n", encoding="utf-8"
    )
    (root / "docs" / "en").mkdir(parents=True)
    (root / "docs" / "en" / "third-party-credits.md").write_text(
        "# Third-party credits\n\nfixture: no sources.\n", encoding="utf-8"
    )
    return root


@pytest.fixture()
def canon(tmp_path: Path) -> Path:
    return make_canon(tmp_path / "canon")


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    """Clean env + the shared commit-identity contract."""
    for var in ("GCW_AGENT_PLUGINS_REMOTE", "GCW_PLUGIN_MARKETPLACE_REMOTE",
                "GCW_PLUGIN_COMMIT_NAME", "GCW_PLUGIN_COMMIT_EMAIL", "GCW_STATE_ROOT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GCW_PLUGIN_COMMIT_NAME", "Profile Test")
    monkeypatch.setenv("GCW_PLUGIN_COMMIT_EMAIL", "profile-test@example.invalid")
    return {}


# ── fixtures: the agent-plugins-shaped remote ────────────────────────────────


def _entry(name: str, version: str, source: str, *, with_hero: bool = True) -> dict:
    """A marketplace entry in the live key order (template order)."""
    entry = {
        "name": name,
        "source": source,
        "version": version,
        "description": f"{name} plugin (fixture entry, live-file shape @ 46f5495)",
        "displayName": name.title(),
        "author": {"name": "Korrnals", "url": "https://github.com/Korrnals"},
        "category": "developer-tools",
        "icon": f"https://raw.githubusercontent.com/Korrnals/agent-plugins/main/assets/icons/{name}.svg",
        "homepage": f"https://github.com/Korrnals/agent-plugins/tree/main/plugins/{name}/zcode",
        "examplePrompts": [f"Ask {name} to do something"],
    }
    if with_hero:
        entry["heroImage"] = (
            f"https://raw.githubusercontent.com/Korrnals/agent-plugins/main/assets/heroes/{name}-hero.svg"
        )
    return entry


OLD_GCW_ENTRY = _entry("gcw", "0.52.0", "./plugins/gcw/zcode")
FOREIGN_ENTRIES = [
    _entry("google-workspace", "0.1.5", "./plugins/google-workspace/zcode"),
    OLD_GCW_ENTRY,
    _entry("vesma", "6.22.0", "./plugins/vesma/zcode"),
    _entry("bathys", "0.15.0", "./plugins/bathys/zcode"),
    _entry("jira-tempo-mcp", "0.9.0", "./plugins/jira-tempo-mcp/zcode", with_hero=False),
    _entry("a2a-orchestrator", "1.2.0", "./plugins/a2a-orchestrator/zcode"),
]


def golden_marketplace_bytes(*, with_gcw: bool = True) -> bytes:
    """The shared surface in the live file's shape (top-level members +
    entry key order), in the canonical byte form."""
    plugins = list(FOREIGN_ENTRIES)
    if not with_gcw:
        plugins = [e for e in plugins if e["name"] != "gcw"]
    data = {
        "name": "agent-plugins",
        "displayName": "Agent Plugins",
        "description": "Korrnals community plugins (fixture shaped like the live file @ 46f5495)",
        "owner": {"name": "Korrnals"},
        "plugins": plugins,
    }
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _git(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(["git", *args], cwd=cwd and str(cwd), capture_output=True, text=True, env=env)
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc


def seed_remote(tmp_path: Path, market_bytes: bytes, instance_files: dict[str, bytes]) -> str:
    """A local bare remote carrying the shared surface + an old gcw
    instance — the hand-published 0.52.0 baseline the stage inherits."""
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(["init", "--quiet", "--initial-branch", "main", str(seed)])
    (seed / "marketplace.json").write_bytes(market_bytes)
    for rel, data in instance_files.items():
        path = seed / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    _git(["add", "-A"], cwd=seed)
    _git(["-c", "user.name=Seeder", "-c", "user.email=seed@example.invalid",
          "commit", "--quiet", "-m", "seed baseline"], cwd=seed)
    remote = tmp_path / "remote.git"
    _git(["clone", "--quiet", "--bare", str(seed), str(remote)])
    return str(remote)


def remote_state(remote: str, work: Path) -> dict:
    """{files, commits, head} of the bare remote's main (a fresh clone per
    call — tests read the remote state more than once)."""
    clone = work / f"checkout-{os.urandom(4).hex()}"
    subprocess.run(["git", "clone", "--quiet", remote, str(clone)], check=True,
                   capture_output=True, text=True)
    files = {}
    for path in sorted(clone.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(clone).parts:
            files[path.relative_to(clone).as_posix()] = path.read_bytes()
    commits = _git(["rev-list", "--count", "main"], cwd=remote).stdout.strip()
    head = _git(["rev-parse", "main"], cwd=remote).stdout.strip()
    return {"files": files, "commits": int(commits), "head": head, "clone": clone}


def make_surface(canon: Path, remote: str, tmp_path: Path) -> zpl.ZcodePackPublish:
    return zpl.ZcodePackPublish(canon, remote=remote, state_root=tmp_path / "state")


# ── SY-10: the version normalization (pinned) ────────────────────────────────


@pytest.mark.parametrize("value,expected", [
    ("v1.2.3", "1.2.3"),
    ("1.2.3", "1.2.3"),
    ("v0.52.0", "0.52.0"),
    ("v10.20.30", "10.20.30"),
])
def test_sy10_normalization_accepts_both_sides(value: str, expected: str) -> None:
    assert zpl.normalize_version(value) == expected


@pytest.mark.parametrize("value", [
    "", "v", "V1.2.3", "vv1.2.3", "1.2", "1.2.3-rc1", "v1.2.3-rc1",
    " 1.2.3", "v 1.2.3", "1.2.3.4", "vx.y.z", "0.52",
])
def test_sy10_normalization_refuses_everything_else(value: str) -> None:
    with pytest.raises(InstallerError) as ei:
        zpl.normalize_version(value)
    assert ei.value.code == ZPL_VERIFY
    assert "SY-10" in ei.value.message


def test_sy10_lockstep_refuses_mismatch(canon: Path) -> None:
    surface = zpl.ZcodePackPublish(canon)
    assert surface.check_lockstep("1.2.3", "v1.2.3") == "1.2.3"
    with pytest.raises(InstallerError) as ei:
        surface.check_lockstep("1.2.3", "v9.9.9")
    assert ei.value.code == ZPL_VERIFY
    assert "lockstep P4/SY-10" in ei.value.message


# ── SY-01: the MCP-carrier registry (pinned against the TL fact-base) ───────


def test_sy01_registry_pins_the_fact_base() -> None:
    assert set(zb.MCP_CARRIER_REGISTRY) == {
        "vesma_vesma", "blender_blender", "jira-tempo-mcp_jira-tempo",
        "bathys_bathys", "google-workspace",
    }
    assert zb.MCP_CARRIER_REGISTRY["jira-tempo-mcp_jira-tempo"]["plugin"] == "jira-tempo-mcp"
    assert zb.MCP_CARRIER_REGISTRY["jira-tempo-mcp_jira-tempo"]["server"] == "jira-tempo"
    assert zb.MCP_CARRIER_REGISTRY["bathys_bathys"]["plugin"] == "bathys"
    assert "agent-plugins" in zb.MCP_CARRIER_REGISTRY["vesma_vesma"]["market"]
    assert "official" in zb.MCP_CARRIER_REGISTRY["blender_blender"]["market"]
    assert zb.MCP_CARRIER_REGISTRY["google-workspace"]["referenced_by_gcw"].startswith("no")
    # The conversion table is exactly the referenced subset.
    assert zb._MCP_PLUGIN_PREFIXES == {"vesma": "vesma_vesma", "blender": "blender_blender"}


def test_sy01_registry_wiring_check_passes_on_shipped_data() -> None:
    zb._check_mcp_registry_wiring()  # no raise


def test_sy01_registry_wiring_refuses_unknown_pair(monkeypatch) -> None:
    table = dict(zb._MCP_PLUGIN_PREFIXES)
    table["unknown"] = "nosuch_nosuch"
    monkeypatch.setattr(zb, "_MCP_PLUGIN_PREFIXES", table)
    with pytest.raises(zb.BuildRefused, match="MCP_CARRIER_REGISTRY"):
        zb._check_mcp_registry_wiring()


def test_sy01_registry_wiring_refuses_broken_pair_composition(monkeypatch) -> None:
    registry = json.loads(json.dumps(zb.MCP_CARRIER_REGISTRY))  # deep copy
    registry["vesma_vesma"]["server"] = "renamed"
    monkeypatch.setattr(zb, "MCP_CARRIER_REGISTRY", registry)
    with pytest.raises(zb.BuildRefused, match="compose"):
        zb._check_mcp_registry_wiring()


def test_sy01_instance_dir_matches_fragment_source() -> None:
    assert zpl.INSTANCE_DIR_IN_MARKET == zb.MARKETPLACE_ENTRY_SOURCE[2:]


def test_f4_registry_wiring_covers_unreferenced_pairs(monkeypatch) -> None:
    """F-4: the wiring check judges EVERY pair-shaped registry entry — a
    stale UNREFERENCED pair (bathys, jira-tempo) would mis-namespace a
    future canon grant."""
    registry = json.loads(json.dumps(zb.MCP_CARRIER_REGISTRY))
    registry["bathys_bathys"]["server"] = "renamed"
    monkeypatch.setattr(zb, "MCP_CARRIER_REGISTRY", registry)
    with pytest.raises(zb.BuildRefused, match="bathys_bathys"):
        zb._check_mcp_registry_wiring()
    registry2 = json.loads(json.dumps(zb.MCP_CARRIER_REGISTRY))
    registry2["jira-tempo-mcp_jira-tempo"]["plugin"] = "jira-tempo"
    monkeypatch.setattr(zb, "MCP_CARRIER_REGISTRY", registry2)
    with pytest.raises(zb.BuildRefused, match="jira-tempo-mcp_jira-tempo"):
        zb._check_mcp_registry_wiring()


def test_f4_registry_schema_uniform() -> None:
    """F-4: every registry entry carries the SAME field set (the multi-
    server carrier names its servers in `server`, keyed by pluginId alone)."""
    for key, entry in zb.MCP_CARRIER_REGISTRY.items():
        assert set(entry) == {
            "plugin", "server", "market", "carrier_form", "live_proof", "referenced_by_gcw"
        }, f"{key}: registry entry schema diverged"


# ── F-1: P8 compares NUMERICALLY, not lexicographically ─────────────────────


def test_f1_p8_boundary_numeric() -> None:
    # Downgrades the lexicographic string form WRONGLY PASSED:
    with pytest.raises(InstallerError) as ei:
        zpl.check_monotonic("10.0.0", "9.9.1")
    assert ei.value.code == ZPL_PUBLISH
    with pytest.raises(InstallerError):
        zpl.check_monotonic("10.0.0", "2.0.0")
    # Legitimate upgrades the lexicographic form FALSELY REFUSED:
    zpl.check_monotonic("9.9.0", "10.0.0")  # no raise
    zpl.check_monotonic("0.52.0", "0.100.0")  # no raise
    # Equal = refuse (the publish-level content pin lives in
    # test_p8_monotonicity_refuses_downgrade_and_equal and stays).
    with pytest.raises(InstallerError) as ei:
        zpl.check_monotonic("1.2.3", "1.2.3")
    assert ei.value.code == ZPL_PUBLISH
    # First publish: nothing to compare against.
    zpl.check_monotonic(None, "0.0.1")
    # Non-numeric shapes cannot enter the comparison at all (SY-10 refuses
    # them before the numeric key is built).
    with pytest.raises(InstallerError) as ei:
        zpl.check_monotonic("1.2.3-rc1", "2.0.0")
    assert ei.value.code == ZPL_VERIFY


# ── F-2: both mutating legs hold the §4.3 profile mutex ─────────────────────


def test_f2_step10_legs_hold_the_profile_mutex() -> None:
    producer = _load_producer()
    zsrc = inspect.getsource(producer._zcode_leg)
    vsrc = inspect.getsource(producer._vscode_leg)
    assert "ProfileMutex(" in zsrc and "default_state_root()" in zsrc, \
        "the zcode leg must hold the profile mutex at the default state root"
    assert "ProfileMutex(" in vsrc and "default_state_root()" in vsrc, \
        "the vscode leg must hold the profile mutex at the default state root"


# ── F-3: P8 on the vscode channel too ───────────────────────────────────────


@pytest.fixture()
def vscode_dist(tmp_path: Path):
    """A real vscode builder output over the fixture canon (v1.2.3)."""
    from installer.vscode_plugin_build import build_dist as vscode_build_dist

    root = make_canon(tmp_path / "canon")
    result = vscode_build_dist(root)
    return root, result.files, result.version


def seed_vscode_remote(tmp_path: Path, plugin_json: bytes) -> str:
    """A local bare vscode-plugins-shaped remote carrying plugin.json."""
    seed = tmp_path / "vseed"
    seed.mkdir()
    _git(["init", "--quiet", "--initial-branch", "main", str(seed)])
    manifest = seed / "plugins" / "gcw" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes(plugin_json)
    (seed / "plugins" / "gcw" / "README.md").write_bytes(b"seed\n")
    _git(["add", "-A"], cwd=seed)
    _git(["-c", "user.name=Seeder", "-c", "user.email=seed@example.invalid",
          "commit", "--quiet", "-m", "seed vscode channel"], cwd=seed)
    remote = tmp_path / "vremote.git"
    _git(["clone", "--quiet", "--bare", str(seed), str(remote)])
    return str(remote)


def test_f3_vscode_channel_ahead_of_the_train_refuses(
    tmp_path: Path, vscode_dist, env
) -> None:
    producer = _load_producer()
    remote = seed_vscode_remote(tmp_path, json.dumps({"name": "gcw", "version": "9.9.0"}).encode())
    root, files, version = vscode_dist
    assert version == "1.2.3"
    with pytest.raises(InstallerError) as ei:
        producer._vscode_leg(
            root, SimpleNamespace(files=files, version=version), "1.2.3", remote, tmp_path
        )
    assert ei.value.code == ZPL_PUBLISH
    assert "P8 monotonicity" in ei.value.message
    # nothing was published: the refusal fires before the mutex/publish
    assert "9.9.0" in ei.value.message and "1.2.3" in ei.value.message


def test_f3_vscode_published_version_refuses_garbage(tmp_path: Path, env) -> None:
    producer = _load_producer()
    remote = seed_vscode_remote(tmp_path, b"{garbage")
    with pytest.raises(InstallerError) as ei:
        producer._vscode_published_version(remote)
    assert ei.value.code == ZPL_VERIFY
    assert "repair the channel by hand" in ei.value.message


# ── F-5: the vscode P5 verdict is fail-loud, never a traceback ──────────────


def test_f5_vscode_verify_fail_loud_on_garbage_manifest(
    tmp_path: Path, vscode_dist, capsys
) -> None:
    producer = _load_producer()
    remote = seed_vscode_remote(tmp_path, b"{not json at all")
    _, files, _ = vscode_dist
    assert producer._vscode_verify_fetch(remote, files, "1.2.3") == 1
    assert "VERDICT[pack-vscode]: FAIL" in capsys.readouterr().err


def test_f5_vscode_verify_fail_loud_on_missing_manifest(
    tmp_path: Path, vscode_dist, capsys
) -> None:
    producer = _load_producer()
    remote = seed_vscode_remote(tmp_path, json.dumps({"name": "gcw", "version": "1.2.3"}).encode())
    _, files, _ = vscode_dist
    work = tmp_path / "vtamper"
    subprocess.run(["git", "clone", "--quiet", remote, str(work)], check=True, capture_output=True)
    (work / "plugins" / "gcw" / "plugin.json").unlink()
    _git(["add", "-A"], cwd=work)
    _git(["-c", "user.name=Tamper", "-c", "user.email=tamper@example.invalid",
          "commit", "--quiet", "-m", "drop the manifest"], cwd=work)
    _git(["push", "--quiet", "origin", "main"], cwd=work)
    assert producer._vscode_verify_fetch(remote, files, "1.2.3") == 1
    assert "VERDICT[pack-vscode]: FAIL" in capsys.readouterr().err


# ── the canonical marketplace.json dump (byte-pinned round-trip) ────────────


def test_marketplace_dump_round_trips_the_live_shape_byte_stably() -> None:
    raw = golden_marketplace_bytes()
    assert zpl.dump_marketplace(json.loads(raw.decode("utf-8"))) == raw


def test_marketplace_dump_preserves_foreign_top_level_keys() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    data["sponsor"] = {"name": "fixture"}
    assert b'"sponsor"' in zpl.dump_marketplace(data)


# ── the P6 merge (pure) ──────────────────────────────────────────────────────


def test_p6_merge_appends_when_gcw_absent() -> None:
    data = json.loads(golden_marketplace_bytes(with_gcw=False).decode("utf-8"))
    merge = zpl.merge_marketplace_entry(data, dict(OLD_GCW_ENTRY))
    assert merge.changed and merge.action == "append" and merge.published_version is None
    assert merge.data["plugins"][-1] == OLD_GCW_ENTRY
    zpl.assert_foreign_untouched(data, merge.data)  # no raise


def test_p6_merge_replaces_diverged_entry_and_reports_published_version() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    merge = zpl.merge_marketplace_entry(data, dict(OLD_GCW_ENTRY) | {"version": "1.2.3"})
    assert merge.changed and merge.action == "replace"
    assert merge.published_version == "0.52.0"
    gcw = [e for e in merge.data["plugins"] if e["name"] == "gcw"]
    assert len(gcw) == 1 and gcw[0]["version"] == "1.2.3"
    zpl.assert_foreign_untouched(data, merge.data)  # no raise


def test_p6_merge_noop_when_entry_deep_equal() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    merge = zpl.merge_marketplace_entry(data, dict(OLD_GCW_ENTRY))
    assert not merge.changed and merge.action == "noop"
    assert merge.data is data


def test_p6_merge_refuses_ambiguous_surface() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    data["plugins"].append(dict(OLD_GCW_ENTRY))
    with pytest.raises(InstallerError) as ei:
        zpl.merge_marketplace_entry(data, dict(OLD_GCW_ENTRY))
    assert ei.value.code == ZPL_MARKET
    assert "never rewritten" in ei.value.message


def test_p6_merge_refuses_foreign_fragment_name() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    with pytest.raises(InstallerError) as ei:
        zpl.merge_marketplace_entry(data, {"name": "vesma"})
    assert ei.value.code == ZPL_MARKET


def test_p6_merge_refuses_entry_without_version() -> None:
    data = json.loads(golden_marketplace_bytes().decode("utf-8"))
    entry = dict(OLD_GCW_ENTRY)
    entry.pop("version")
    data["plugins"][1] = entry
    with pytest.raises(InstallerError) as ei:
        zpl.merge_marketplace_entry(data, dict(OLD_GCW_ENTRY) | {"version": "1.2.3"})
    assert ei.value.code == ZPL_MARKET
    assert "no version string" in ei.value.message


def test_p6_foreign_untouched_catches_foreign_churn() -> None:
    before = json.loads(golden_marketplace_bytes().decode("utf-8"))
    after = json.loads(json.dumps(before))
    after["owner"] = {"name": "Someone Else"}
    with pytest.raises(InstallerError) as ei:
        zpl.assert_foreign_untouched(before, after)
    assert ei.value.code == ZPL_MARKET
    assert "P6 violated" in ei.value.message
    after2 = json.loads(json.dumps(before))
    for entry in after2["plugins"]:
        if entry["name"] == "vesma":
            entry["version"] = "0.0.1"
    with pytest.raises(InstallerError):
        zpl.assert_foreign_untouched(before, after2)


def test_p6_load_marketplace_refuses_duplicate_keys_and_wrong_identity(
    tmp_path: Path,
) -> None:
    dup = tmp_path / "dup.json"
    dup.write_text('{"name": "agent-plugins", "name": "agent-plugins", "plugins": []}', encoding="utf-8")
    with pytest.raises(InstallerError) as ei:
        zpl._load_marketplace(dup)
    assert ei.value.code == ZPL_MARKET
    assert "duplicate JSON key" in ei.value.message

    wrong = tmp_path / "wrong.json"
    wrong.write_text('{"name": "vscode-plugins", "plugins": []}', encoding="utf-8")
    with pytest.raises(InstallerError) as ei:
        zpl._load_marketplace(wrong)
    assert ei.value.code == ZPL_MARKET
    assert "not the agent-plugins shared surface" in ei.value.message

    broken = tmp_path / "broken.json"
    broken.write_text('{"name": "agent-plugins", "plugins": [', encoding="utf-8")
    with pytest.raises(InstallerError) as ei:
        zpl._load_marketplace(broken)
    assert ei.value.code == ZPL_MARKET
    assert "not valid JSON" in ei.value.message


# ── the publish surface against a local bare remote ──────────────────────────


@pytest.fixture()
def seeded(tmp_path: Path, env) -> tuple[str, Path]:
    """The 0.52.0 hand-published baseline: old gcw entry + an old instance
    carrying a file the fresh dist does not have (deletion propagation)."""
    remote = seed_remote(
        tmp_path,
        golden_marketplace_bytes(),
        {
            "plugins/gcw/zcode/README.md": b"old readme\n",
            "plugins/gcw/zcode/LEGACY.txt": b"to be deleted by the bump\n",
        },
    )
    return remote, tmp_path


def test_publish_atomic_bump_one_commit_own_paths_only(seeded, canon) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    assert result.version == "1.2.3"
    surface.check_lockstep(result.version, "v1.2.3")
    outcome: list[str] = []
    published = surface.publish(
        files, result.marketplace_entry_bytes, result.version, outcome, dry_run=False
    )
    assert published["pushed"] is True and published["action"] == "replace"

    state = remote_state(remote, tmp)
    # P6: exactly ONE commit beyond the seed, and only own paths in it.
    assert state["commits"] == 2
    changed = _git(["diff-tree", "--no-commit-id", "--name-only", "-r", state["head"]],
                   cwd=remote).stdout.splitlines()
    assert "marketplace.json" in changed
    assert all(p == "marketplace.json" or p.startswith("plugins/gcw/zcode/") for p in changed)
    # The dist bytes are on the remote verbatim; the legacy file is gone.
    for rel, data in files.items():
        assert state["files"][f"plugins/gcw/zcode/{rel}"] == data
    assert "plugins/gcw/zcode/LEGACY.txt" not in state["files"]
    # Modes normalized to 0o644 (the v0.49.0 lesson).
    listing = _git(["ls-tree", "-r", "main", "--", "plugins/gcw/zcode"], cwd=remote).stdout
    assert listing and all(line.split()[0] == "100644" for line in listing.splitlines())
    # The shared surface: foreign entries value-untouched, gcw bumped.
    market = json.loads(state["files"]["marketplace.json"].decode("utf-8"))
    before = json.loads(golden_marketplace_bytes().decode("utf-8"))
    zpl.assert_foreign_untouched(before, market)
    gcw = next(e for e in market["plugins"] if e["name"] == "gcw")
    assert gcw == json.loads(result.marketplace_entry_bytes.decode("utf-8"))
    assert gcw["version"] == "1.2.3"
    # The precedent commit subject.
    subject = _git(["log", "-1", "--format=%s", "main"], cwd=remote).stdout.strip()
    assert subject == "GCW v1.2.3 marketplace distribution"


def test_publish_byte_equal_repeat_is_a_noop(seeded, canon) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    assert surface.publish(files, result.marketplace_entry_bytes, result.version,
                           outcome, dry_run=False)["pushed"] is True
    state_before = remote_state(remote, tmp)
    outcome2: list[str] = []
    second = surface.publish(files, result.marketplace_entry_bytes, result.version,
                             outcome2, dry_run=False)
    assert second["pushed"] is False and second["action"] == "noop"
    assert "no commit, no push" in outcome2[0]
    state_after = remote_state(remote, tmp)
    assert state_after["commits"] == state_before["commits"]
    assert state_after["head"] == state_before["head"]


def test_publish_dry_run_moves_nothing(seeded, canon) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    published = surface.publish(files, result.marketplace_entry_bytes, result.version,
                                outcome, dry_run=True)
    assert published.get("would_publish") is True
    state = remote_state(remote, tmp)
    assert state["commits"] == 1  # the seed only
    assert "WOULD happen" in outcome[0]


def test_p8_monotonicity_refuses_downgrade_and_equal(seeded, canon) -> None:
    remote, tmp = seeded
    # A channel already AHEAD of the release (backport scenario): the seed
    # carries gcw 0.52.0 — move it to 9.9.0 by hand.
    work = tmp / "hand"
    subprocess.run(["git", "clone", "--quiet", remote, str(work)], check=True, capture_output=True)
    market = json.loads((work / "marketplace.json").read_text(encoding="utf-8"))
    for entry in market["plugins"]:
        if entry["name"] == "gcw":
            entry["version"] = "9.9.0"
    (work / "marketplace.json").write_bytes(
        (json.dumps(market, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    _git(["add", "-A"], cwd=work)
    _git(["-c", "user.name=Hand", "-c", "user.email=hand@example.invalid",
          "commit", "--quiet", "-m", "hand bump to 9.9.0"], cwd=work)
    _git(["push", "--quiet", "origin", "main"], cwd=work)

    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    with pytest.raises(InstallerError) as ei:
        surface.publish(files, result.marketplace_entry_bytes, result.version,
                        outcome, dry_run=False)
    assert ei.value.code == ZPL_PUBLISH
    assert "P8 monotonicity" in ei.value.message
    assert "9.9.0" in ei.value.message and "1.2.3" in ei.value.message

    # Equal version with DIFFERENT content: still not strictly greater.
    work2 = tmp / "hand2"
    subprocess.run(["git", "clone", "--quiet", remote, str(work2)], check=True, capture_output=True)
    market = json.loads((work2 / "marketplace.json").read_text(encoding="utf-8"))
    for entry in market["plugins"]:
        if entry["name"] == "gcw":
            entry["version"] = "1.2.3"
    (work2 / "marketplace.json").write_bytes(
        (json.dumps(market, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    _git(["add", "-A"], cwd=work2)
    _git(["-c", "user.name=Hand", "-c", "user.email=hand@example.invalid",
          "commit", "--quiet", "-m", "hand pin to 1.2.3 (foreign bytes)"], cwd=work2)
    _git(["push", "--quiet", "origin", "main"], cwd=work2)
    with pytest.raises(InstallerError) as ei:
        surface.publish(files, result.marketplace_entry_bytes, result.version,
                        outcome, dry_run=False)
    assert ei.value.code == ZPL_PUBLISH
    assert "P8 monotonicity" in ei.value.message


def test_publish_first_time_appends_entry(seeded, canon, tmp_path) -> None:
    remote, tmp = seeded
    # Strip the gcw entry from the shared surface (pre-first-publish world).
    work = tmp / "strip"
    subprocess.run(["git", "clone", "--quiet", remote, str(work)], check=True, capture_output=True)
    (work / "marketplace.json").write_bytes(golden_marketplace_bytes(with_gcw=False))
    _git(["add", "-A"], cwd=work)
    _git(["-c", "user.name=Hand", "-c", "user.email=hand@example.invalid",
          "commit", "--quiet", "-m", "remove gcw entry (test seed)"], cwd=work)
    _git(["push", "--quiet", "origin", "main"], cwd=work)

    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    published = surface.publish(files, result.marketplace_entry_bytes, result.version,
                                outcome, dry_run=False)
    assert published["pushed"] is True and published["action"] == "append"
    state = remote_state(remote, tmp)
    market = json.loads(state["files"]["marketplace.json"].decode("utf-8"))
    before = json.loads(golden_marketplace_bytes(with_gcw=False).decode("utf-8"))
    zpl.assert_foreign_untouched(before, market)
    assert [e["name"] for e in market["plugins"]][-1] == "gcw"


def test_p7_push_denial_refuses_without_touching_the_channel(seeded, canon, tmp_path) -> None:
    remote, tmp = seeded
    hook = Path(remote) / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    with pytest.raises(InstallerError) as ei:
        surface.publish(files, result.marketplace_entry_bytes, result.version,
                        outcome, dry_run=False)
    assert ei.value.code == ZPL_PUBLISH
    assert "Force-push is FORBIDDEN" in ei.value.message
    assert "re-fetch and re-run" in ei.value.message
    state = remote_state(remote, tmp)
    assert state["commits"] == 1  # the channel was NOT touched


def test_publish_refuses_remote_without_the_shared_surface(seeded, canon, tmp_path) -> None:
    """A reachable remote without marketplace.json is not this stage's
    surface — a fresh marketplace is a GWS hand-provisioning act."""
    remote, tmp = seeded
    bare = tmp / "empty.git"
    _git(["init", "--quiet", "--bare", "--initial-branch", "main", str(bare)])
    surface = make_surface(canon, str(bare), tmp)
    files, result = surface.build_validated()
    outcome: list[str] = []
    with pytest.raises(InstallerError) as ei:
        surface.publish(files, result.marketplace_entry_bytes, result.version,
                        outcome, dry_run=False)
    assert ei.value.code == ZPL_PUBLISH
    assert "hand-provisioning" in ei.value.message


# ── P5: the verify verdicts ──────────────────────────────────────────────────


def test_p5_verify_green_after_publish(seeded, canon, capsys) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    surface.publish(files, result.marketplace_entry_bytes, result.version, [], dry_run=False)
    assert surface.verify(files, result.marketplace_entry_bytes, result.version) == 0
    out = capsys.readouterr().out
    assert "VERDICT[pack-zcode]: PASS" in out


def _push_tamper(remote: str, work: Path, mutate) -> None:
    subprocess.run(["git", "clone", "--quiet", remote, str(work)], check=True, capture_output=True)
    mutate(work)
    _git(["add", "-A"], cwd=work)
    _git(["-c", "user.name=Tamper", "-c", "user.email=tamper@example.invalid",
          "commit", "--quiet", "-m", "tamper leg"], cwd=work)
    _git(["push", "--quiet", "origin", "main"], cwd=work)


def test_p5_verify_red_on_tampered_instance_bytes(seeded, canon, tmp_path, capsys) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    surface.publish(files, result.marketplace_entry_bytes, result.version, [], dry_run=False)

    def tamper(work: Path) -> None:
        target = work / "plugins/gcw/zcode/README.md"
        target.write_bytes(target.read_bytes() + b"tampered\n")

    _push_tamper(remote, tmp / "tamper", tamper)
    assert surface.verify(files, result.marketplace_entry_bytes, result.version) == 1
    err = capsys.readouterr().err
    assert "VERDICT[pack-zcode]: FAIL" in err
    assert "published instance bytes != builder output" in err


def test_p5_verify_red_on_missing_instance_file(seeded, canon, tmp_path, capsys) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    surface.publish(files, result.marketplace_entry_bytes, result.version, [], dry_run=False)

    def tamper(work: Path) -> None:
        (work / "plugins/gcw/zcode/LICENSE").unlink()

    _push_tamper(remote, tmp / "tamper", tamper)
    assert surface.verify(files, result.marketplace_entry_bytes, result.version) == 1
    assert "missing:" in capsys.readouterr().err


def test_p5_verify_red_on_marketplace_version_drift(seeded, canon, tmp_path, capsys) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    surface.publish(files, result.marketplace_entry_bytes, result.version, [], dry_run=False)

    def tamper(work: Path) -> None:
        market = json.loads((work / "marketplace.json").read_text(encoding="utf-8"))
        for entry in market["plugins"]:
            if entry["name"] == "gcw":
                entry["version"] = "9.9.9"
        (work / "marketplace.json").write_bytes(
            (json.dumps(market, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        )

    _push_tamper(remote, tmp / "tamper", tamper)
    assert surface.verify(files, result.marketplace_entry_bytes, result.version) == 1
    err = capsys.readouterr().err
    assert "9.9.9" in err and "SY-10-normalized" in err


def test_p5_verify_red_when_gcw_entry_absent(seeded, canon, tmp_path, capsys) -> None:
    remote, tmp = seeded
    surface = make_surface(canon, remote, tmp)
    files, result = surface.build_validated()
    surface.publish(files, result.marketplace_entry_bytes, result.version, [], dry_run=False)

    def tamper(work: Path) -> None:
        market = json.loads((work / "marketplace.json").read_text(encoding="utf-8"))
        market["plugins"] = [e for e in market["plugins"] if e["name"] != "gcw"]
        (work / "marketplace.json").write_bytes(
            (json.dumps(market, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        )

    _push_tamper(remote, tmp / "tamper", tamper)
    assert surface.verify(files, result.marketplace_entry_bytes, result.version) == 1
    assert "0 gcw entries" in capsys.readouterr().err


# ── the profile CLI ──────────────────────────────────────────────────────────


def test_cli_publish_and_verify_roundtrip(seeded, canon, tmp_path, capsys) -> None:
    remote, tmp = seeded
    state = tmp / "cli-state"
    args = ["--src", str(canon), "--tag", "v1.2.3", "--remote", remote, "--state-root", str(state)]
    assert zpl.main(["publish", *args]) == 0
    assert "published v1.2.3" in capsys.readouterr().out
    assert zpl.main(["verify", *args]) == 0
    assert "VERDICT[pack-zcode]: PASS" in capsys.readouterr().out


def test_cli_lockstep_refusal_shape(seeded, canon, tmp_path) -> None:
    remote, tmp = seeded
    with pytest.raises(InstallerError) as ei:
        zpl.main(["publish", "--src", str(canon), "--tag", "v9.9.9",
                  "--remote", remote, "--state-root", str(tmp / "state")])
    assert ei.value.code == ZPL_VERIFY
    assert "lockstep P4/SY-10" in ei.value.message


def test_cli_usage_requires_a_known_subcommand(capsys) -> None:
    with pytest.raises(SystemExit):
        zpl.main(["frobnicate"])


# ── step 10 wiring: the leg order + the job structure ────────────────────────


def _load_producer():
    path = REPO_ROOT / "scripts" / "release" / "publish_channel_packs.py"
    spec = importlib.util.spec_from_file_location("publish_channel_packs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_step10_leg_order_fc7_before_every_publish() -> None:
    producer = _load_producer()
    plan = producer.step_plan(live=True)
    assert plan == [
        "rebuild-and-compare", "lockstep",
        "fc7-pack-zcode", "fc7-pack-vscode",
        "publish-pack-zcode", "verify-pack-zcode",
        "publish-pack-vscode", "verify-pack-vscode",
    ]
    last_scan = max(plan.index("fc7-pack-zcode"), plan.index("fc7-pack-vscode"))
    first_publish = min(plan.index("publish-pack-zcode"), plan.index("publish-pack-vscode"))
    assert last_scan < first_publish  # FC-7: scan BEFORE any push


def test_step10_plan_only_has_no_scan_and_no_publish() -> None:
    producer = _load_producer()
    plan = producer.step_plan(live=False)
    assert not [leg for leg in plan if leg.startswith(("fc7-", "publish-", "verify-"))]


def test_release_job_wiring_pins_the_stage_order() -> None:
    text = (REPO_ROOT / "scripts" / "release" / "release_job.sh").read_text(encoding="utf-8")
    step6 = text.index('run_gate "6/build-assets"')
    step6d = text.index('run_gate "6d/pack-build"')
    step9 = text.index('run_gate "9/post-tag-verdicts"')
    fc7 = text.index('run_gate "10/fc7-pack-zcode"')
    publish = text.index('run_gate "10/pack-publish"')
    assert step6d > step6  # P1: pack build right after the digest manifest
    assert fc7 > step9 > 0  # P1: publish strictly after the step 9 verdicts
    assert publish > fc7  # FC-7 before the push gate
    assert "--plan-only" in text  # P2 dry half
    assert "ABSENT BY DESIGN" in text  # fixture mode publishes nothing
