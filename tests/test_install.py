import json
from pathlib import Path


def _write_skill(skills_dir: Path, dir_name: str, frontmatter_name: str) -> None:
    skill_dir = skills_dir / dir_name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "\n".join(
            [
                "---",
                f"name: {frontmatter_name}",
                "description: test skill",
                "---",
                "",
                "# Test skill",
            ]
        ),
        encoding="utf-8",
    )


def _write_agent(agents_dir: Path, name: str) -> None:
    (agents_dir / f"{name}.agent.md").write_text(
        "\n".join(
            [
                "---",
                f"name: {name}",
                "description: test agent",
                "---",
                "",
                "Uses global-agent-behavior",
            ]
        ),
        encoding="utf-8",
    )


def test_copy_and_remove_skill(module, temp_repo, tmp_path):
    _write_skill(temp_repo["skills"], "demo-skill", "demo-skill")

    target = tmp_path / "target" / "skills"
    dst = module.copy_skill("demo-skill", target)

    assert dst == target / "demo-skill"
    assert (dst / "SKILL.md").exists()
    assert module.remove_skill("demo-skill", target) is True
    assert not dst.exists()


def test_copy_skill_dry_run_does_not_write(module, temp_repo, tmp_path):
    _write_skill(temp_repo["skills"], "dry-skill", "dry-skill")

    target = tmp_path / "target" / "skills"
    dst = module.copy_skill("dry-skill", target, dry_run=True)

    assert dst == target / "dry-skill"
    assert not dst.exists()


def test_copy_and_remove_agent(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "demo-agent")

    target = tmp_path / "target" / "agents"
    dst = module.copy_agent("demo-agent", target)

    assert dst == target / "demo-agent.agent.md"
    assert dst.exists()
    assert module.remove_agent("demo-agent", target) is True
    assert not dst.exists()


def test_copy_agent_dry_run_does_not_write(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "dry-agent")

    target = tmp_path / "target" / "agents"
    dst = module.copy_agent("dry-agent", target, dry_run=True)

    assert dst == target / "dry-agent.agent.md"
    assert not dst.exists()


def test_copy_agent_dry_run_over_existing_file_keeps_file(module, temp_repo, tmp_path):
    # P0 regression (deep-review v029): dst.unlink() used to sit outside the
    # dry_run guard, so `install-agent --dry-run` DELETED the installed agent.
    _write_agent(temp_repo["agents"], "keep-agent")

    target = tmp_path / "target" / "agents"
    installed = module.copy_agent("keep-agent", target)
    before = installed.read_text(encoding="utf-8")

    module.copy_agent("keep-agent", target, dry_run=True)

    assert installed.exists()
    assert installed.read_text(encoding="utf-8") == before


def test_copy_instruction_same_source_and_destination_is_noop(module, temp_repo):
    inst_dir = temp_repo["instructions"]
    inst_file = inst_dir / "gcw-agent-behavior.instructions.md"
    inst_file.write_text("---\napplyTo: '**'\n---\nbody\n", encoding="utf-8")

    dst = module.copy_instruction(inst_file, inst_dir, overwrite=True)

    assert dst == inst_file
    assert inst_file.exists()
    assert inst_file.read_text(encoding="utf-8").startswith("---")


PINNED_MTIME = 1_000_000_000


def _pin_mtime(path: Path) -> None:
    import os

    os.utime(path, (PINNED_MTIME, PINNED_MTIME))


def _mtime(path: Path) -> int:
    return path.stat().st_mtime


def test_copy_skill_identical_content_keeps_mtime(module, temp_repo, tmp_path):
    _write_skill(temp_repo["skills"], "same-skill", "same-skill")

    target = tmp_path / "target" / "skills"
    dst = module.copy_skill("same-skill", target)
    _pin_mtime(dst / "SKILL.md")

    module.copy_skill("same-skill", target)

    assert _mtime(dst / "SKILL.md") == PINNED_MTIME


def test_copy_skill_changed_content_rewrites(module, temp_repo, tmp_path):
    _write_skill(temp_repo["skills"], "chg-skill", "chg-skill")

    target = tmp_path / "target" / "skills"
    dst = module.copy_skill("chg-skill", target)
    _pin_mtime(dst / "SKILL.md")
    (temp_repo["skills"] / "chg-skill" / "SKILL.md").write_text(
        "---\nname: chg-skill\ndescription: changed\n---\n\nnew body\n",
        encoding="utf-8",
    )

    module.copy_skill("chg-skill", target)

    assert "new body" in (dst / "SKILL.md").read_text(encoding="utf-8")
    assert _mtime(dst / "SKILL.md") != PINNED_MTIME


def test_copy_agent_identical_content_keeps_mtime(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "same-agent")

    target = tmp_path / "target" / "agents"
    dst = module.copy_agent("same-agent", target)
    _pin_mtime(dst)

    module.copy_agent("same-agent", target)

    assert dst.exists()
    assert _mtime(dst) == PINNED_MTIME


def test_copy_agent_resolved_identical_keeps_mtime(module, temp_repo, tmp_path):
    # Source declares tool_profile/model_tier; the installed copy carries the
    # RESOLVED text. A re-install must recognise the resolved copy as
    # up-to-date (this is the exact install-all rerun churn path).
    src = temp_repo["agents"] / "tiered-agent.agent.md"
    src.write_text(
        "\n".join(
            [
                "---",
                "name: tiered-agent",
                "description: test agent",
                "model_tier: fast",
                "tool_profile: worker-readonly",
                "user-invocable: false",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    target = tmp_path / "target" / "agents"
    dst = module.copy_agent("tiered-agent", target)
    assert "model:" in dst.read_text(encoding="utf-8")  # resolver fired
    _pin_mtime(dst)

    module.copy_agent("tiered-agent", target)

    assert _mtime(dst) == PINNED_MTIME


def test_copy_agent_changed_content_rewrites(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "chg-agent")

    target = tmp_path / "target" / "agents"
    dst = module.copy_agent("chg-agent", target)
    _pin_mtime(dst)
    (temp_repo["agents"] / "chg-agent.agent.md").write_text(
        "---\nname: chg-agent\ndescription: changed\n---\n\nnew body\n",
        encoding="utf-8",
    )

    module.copy_agent("chg-agent", target)

    assert "new body" in dst.read_text(encoding="utf-8")
    assert _mtime(dst) != PINNED_MTIME


def test_copy_instruction_identical_content_keeps_mtime(module, temp_repo, tmp_path):
    inst_file = temp_repo["instructions"] / "gcw-same.instructions.md"
    inst_file.write_text("---\napplyTo: '**'\n---\nbody\n", encoding="utf-8")

    target = tmp_path / "target" / "instructions"
    dst = module.copy_instruction(inst_file, target)
    _pin_mtime(dst)

    module.copy_instruction(inst_file, target)

    assert _mtime(dst) == PINNED_MTIME


def test_copy_prompt_identical_content_keeps_mtime(module, temp_repo, tmp_path):
    prompt_file = temp_repo["scratch"] / "gcw-same.prompt.md"
    prompt_file.write_text("# /gcw-same\n\nbody\n", encoding="utf-8")

    target = tmp_path / "target" / "prompts"
    dst = module.copy_prompt(prompt_file, target)
    _pin_mtime(dst)

    module.copy_prompt(prompt_file, target)

    assert _mtime(dst) == PINNED_MTIME


def test_install_plugin_copies_prompts_and_uninstall_removes_them(module, temp_repo, tmp_path, monkeypatch):
    # cwd-independence (2026-12-05, found cutting v0.49.0): install_plugin
    # resolves the bare name "scratch" against the INVOKING cwd first
    # (_get_plugin_path), so any untracked directory named scratch/ at the
    # desk (foreign session WIP) shadowed the fixture's plugins/scratch and
    # failed the suite. Pin cwd to the pytest tmp dir — PLUGINS_DIR is
    # already monkeypatched absolute by the temp_repo fixture.
    monkeypatch.chdir(tmp_path)
    plugin_dir = temp_repo["scratch"]
    prompts_dir = plugin_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = prompts_dir / "gcw-sample.prompt.md"
    prompt_file.write_text("# /gcw-sample\n\nbody\n", encoding="utf-8")

    target_skills = tmp_path / "home" / ".copilot" / "skills"
    target_agents = tmp_path / "home" / ".copilot" / "agents"
    plugin_base = tmp_path / "home" / ".copilot"

    module.install_plugin(
        "scratch",
        target_skills,
        target_agents,
        plugin_base,
        overwrite=True,
        dry_run=False,
    )

    installed_prompt = plugin_base / "prompts" / prompt_file.name
    assert installed_prompt.exists()

    module.uninstall_plugin("scratch", target_skills, target_agents, plugin_base)
    assert not installed_prompt.exists()


# ---------------------------------------------------------------------------
# Manifest-driven orphan purge — foreign files are never deleted
# ---------------------------------------------------------------------------

FOREIGN_AGENT = "acme-task-reports"


def test_install_all_agents_leaves_foreign_agent_untouched(module, temp_repo, tmp_path, capsys):
    _write_agent(temp_repo["agents"], "gcw-agent")
    target = tmp_path / "target" / "agents"
    target.mkdir(parents=True)
    foreign = target / f"{FOREIGN_AGENT}.agent.md"
    foreign.write_text("foreign\n", encoding="utf-8")

    module.install_all_agents(target)

    assert foreign.exists()
    assert (target / "gcw-agent.agent.md").exists()
    out = capsys.readouterr().out
    assert f"foreign agent {FOREIGN_AGENT}, left untouched" in out


def test_install_all_agents_seeds_manifest_on_first_run(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "gcw-agent")
    target = tmp_path / "target" / "agents"
    target.mkdir(parents=True)
    # Pre-existing foreign file + no manifest yet (legacy deployment state).
    (target / f"{FOREIGN_AGENT}.agent.md").write_text("foreign\n", encoding="utf-8")

    module.install_all_agents(target)

    manifest = json.loads((target / ".gcw-manifest.json").read_text(encoding="utf-8"))
    assert manifest["agents"] == ["gcw-agent"]
    assert (target / f"{FOREIGN_AGENT}.agent.md").exists()


def test_install_all_agents_purges_only_manifested_orphans(module, temp_repo, tmp_path, capsys):
    _write_agent(temp_repo["agents"], "gcw-agent")
    target = tmp_path / "target" / "agents"
    target.mkdir(parents=True)
    (target / "old-gcw.agent.md").write_text("old gcw\n", encoding="utf-8")
    (target / f"{FOREIGN_AGENT}.agent.md").write_text("foreign\n", encoding="utf-8")
    (target / ".gcw-manifest.json").write_text(
        json.dumps({"version": 1, "agents": ["old-gcw"]}), encoding="utf-8"
    )

    module.install_all_agents(target)

    assert not (target / "old-gcw.agent.md").exists()
    assert (target / f"{FOREIGN_AGENT}.agent.md").exists()
    assert (target / "gcw-agent.agent.md").exists()
    manifest = json.loads((target / ".gcw-manifest.json").read_text(encoding="utf-8"))
    assert manifest["agents"] == ["gcw-agent"]
    assert "purged orphan agent old-gcw" in capsys.readouterr().out


def test_install_all_agents_dry_run_writes_no_manifest(module, temp_repo, tmp_path):
    _write_agent(temp_repo["agents"], "gcw-agent")
    target = tmp_path / "target" / "agents"

    module.install_all_agents(target, dry_run=True)

    assert not (target / ".gcw-manifest.json").exists()
    assert not (target / "gcw-agent.agent.md").exists()


def test_install_all_skills_leaves_foreign_skill_untouched(module, temp_repo, tmp_path, capsys):
    _write_skill(temp_repo["skills"], "gcw-live", "gcw-live")
    target = tmp_path / "target" / "skills"
    target.mkdir(parents=True)
    _write_skill(target, "someone-elses", "someone-elses")

    module.install_all_skills(target)

    assert (target / "someone-elses").exists()
    assert (target / "gcw-live").exists()
    out = capsys.readouterr().out
    assert "foreign skill someone-elses, left untouched" in out


def test_install_all_skills_purges_only_manifested_orphans(module, temp_repo, tmp_path, capsys):
    # Removal-cycle parity with agents/instructions: a skill that left the
    # repo set is removed by the next install — but only with our record.
    _write_skill(temp_repo["skills"], "gcw-live", "gcw-live")
    target = tmp_path / "target" / "skills"
    target.mkdir(parents=True)
    _write_skill(target, "old-gcw", "old-gcw")
    _write_skill(target, "someone-elses", "someone-elses")
    (target / ".gcw-manifest.json").write_text(
        json.dumps({"version": 1, "skills": ["old-gcw"]}), encoding="utf-8"
    )

    module.install_all_skills(target)

    assert not (target / "old-gcw").exists()
    assert (target / "someone-elses").exists()
    assert (target / "gcw-live").exists()
    manifest = json.loads((target / ".gcw-manifest.json").read_text(encoding="utf-8"))
    assert manifest["skills"] == ["gcw-live"]
    assert "purged orphan skill old-gcw" in capsys.readouterr().out


def test_install_all_instructions_leaves_foreign_instruction_untouched(module, temp_repo, tmp_path, capsys):
    inst_dir = temp_repo["instructions"]
    (inst_dir / "gcw-agent-behavior.instructions.md").write_text(
        "---\napplyTo: '**'\n---\nbody\n", encoding="utf-8"
    )
    target = tmp_path / "target" / "instructions"
    target.mkdir(parents=True)
    foreign = target / "someone-else.instructions.md"
    foreign.write_text("foreign\n", encoding="utf-8")

    module.install_all_instructions(target)

    assert foreign.exists()
    out = capsys.readouterr().out
    assert "foreign instruction someone-else.instructions.md, left untouched" in out


def test_install_all_instructions_purges_only_manifested_orphans(module, temp_repo, tmp_path):
    inst_dir = temp_repo["instructions"]
    (inst_dir / "gcw-agent-behavior.instructions.md").write_text(
        "---\napplyTo: '**'\n---\nbody\n", encoding="utf-8"
    )
    target = tmp_path / "target" / "instructions"
    target.mkdir(parents=True)
    (target / "old-gcw.instructions.md").write_text("old\n", encoding="utf-8")
    (target / "someone-else.instructions.md").write_text("foreign\n", encoding="utf-8")
    (target / ".gcw-manifest.json").write_text(
        json.dumps({"version": 1, "instructions": ["old-gcw.instructions.md"]}),
        encoding="utf-8",
    )

    module.install_all_instructions(target)

    assert not (target / "old-gcw.instructions.md").exists()
    assert (target / "someone-else.instructions.md").exists()
    assert (target / "gcw-agent-behavior.instructions.md").exists()
    manifest = json.loads((target / ".gcw-manifest.json").read_text(encoding="utf-8"))
    assert manifest["instructions"] == ["gcw-agent-behavior.instructions.md"]


def test_maybe_prompt_memory_server_accepts_only_vesma(
    module, tmp_path, monkeypatch, capsys
):
    # P2 (deep-review v029): the memory MCP server is `vesma` — the only
    # registered key that suppresses the recommendation. The pre-rename
    # server key is dead on server 6.x, so it must NOT suppress the
    # prompt (a stale key is a broken memory config; ADR-0038), and the
    # install pointer must reference vesmaro/vesma, never the private
    # sibling org path.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    mcp_path = tmp_path / "Code" / "User" / "mcp.json"
    mcp_path.parent.mkdir(parents=True)

    mcp_path.write_text(json.dumps({"servers": {"vesma": {}}}), encoding="utf-8")
    module._maybe_prompt_memory_server()
    assert "Vesma Memory Server" not in capsys.readouterr().out

    # a stale non-vesma server map does not suppress the recommendation
    mcp_path.write_text(json.dumps({"servers": {"other-mcp": {}}}), encoding="utf-8")
    module._maybe_prompt_memory_server()
    assert "Vesma Memory Server" in capsys.readouterr().out

    mcp_path.write_text(json.dumps({"servers": {}}), encoding="utf-8")
    module._maybe_prompt_memory_server()
    out = capsys.readouterr().out
    assert "Vesma Memory Server" in out
    assert "vesmaro/vesma" in out
    assert "Korrnals/" not in out


# ---------------------------------------------------------------------------
# engine no-churn digest guard (publication incident, pre-fix main): a
# registry record whose bytes were cleaned OUTSIDE the engine crashed the
# whole install — the no-churn check called digest_of_path on the missing
# path (FileNotFoundError). These pins use the project engine fixture
# convention (tests/fixtures/hub_f2/support.py) — the same seam as
# tests/test_installer_orphan_cleanup.py / tests/test_g1_root_collision_gate.py.
# ---------------------------------------------------------------------------

import importlib.util  # noqa: E402
import sys  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer.ownership import resolve_key  # noqa: E402
from installer.plan import Seed  # noqa: E402

_FIXTURE_SUPPORT = (
    Path(__file__).resolve().parent / "fixtures" / "hub_f2" / "support.py"
)
_engine_spec = importlib.util.spec_from_file_location(
    "hub_f2_support", _FIXTURE_SUPPORT
)
_engine_support = importlib.util.module_from_spec(_engine_spec)
assert _engine_spec and _engine_spec.loader
_engine_spec.loader.exec_module(_engine_support)


def _fresh_engine(tmp_path: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    src = _engine_support.make_source(tmp_path, history=False)
    return _engine_support.make_engine("zcode", src, state), state


def test_engine_install_redeploys_stale_record_over_missing_bytes(tmp_path):
    """A stale record over MISSING bytes is NOT no-churn: the normal
    deploy rewrites the file and the record converges — the install must
    not crash digesting an absent path (pre-fix: FileNotFoundError)."""
    engine, state = _fresh_engine(tmp_path)
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    agent_final = engine.targets.zhome / "agents" / "gcw-agent-architect.md"
    assert agent_final.exists()
    record_key = resolve_key(agent_final)
    digests_before = _engine_support.ownership_digests(state, "zcode")
    assert record_key in digests_before
    # the bytes vanish OUTSIDE the engine (real-world cleanup)
    agent_final.unlink()
    outcome2 = engine.install(Seed.all())
    assert outcome2.rolled_back == []
    assert agent_final.exists(), "the missing file must be deployed anew"
    assert any(
        "agent-architect" in line for line in outcome2.installed
    ), "the component must go through the normal deploy, not no-churn"
    assert not any(
        "agent-architect" in line for line in outcome2.skipped_no_churn
    )
    # the record converges to the re-deployed bytes
    digests_after = _engine_support.ownership_digests(state, "zcode")
    assert digests_after[record_key] == digests_before[record_key]


def test_engine_install_keeps_no_churn_for_intact_bytes(tmp_path):
    """Negative pin: an intact file with the same digest stays no-churn
    (refresh, no registry write) — the exists() guard must not widen the
    no-churn doctrine (MUST-4)."""
    engine, state = _fresh_engine(tmp_path)
    engine.install(Seed.all())
    registry = state / "ownership.json"
    before = registry.read_bytes()
    agent_final = engine.targets.zhome / "agents" / "gcw-agent-architect.md"
    assert agent_final.exists()
    outcome2 = engine.install(Seed.all())
    assert outcome2.rolled_back == []
    assert any(
        "agent-architect" in line for line in outcome2.skipped_no_churn
    ), "own bytes in place stay no-churn"
    assert not any(
        "agent-architect" in line for line in outcome2.installed
    )
    assert registry.read_bytes() == before, "a no-churn run writes no registry"
