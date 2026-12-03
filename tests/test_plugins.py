import json


def test_verify_repo_fails_when_plugin_references_missing_skill(module, temp_repo):
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    plugin_dir = temp_repo["plugins"] / "broken-plugin"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "name": "broken-plugin",
                "description": "missing skill",
                "version": "1.0.0",
                "skills": ["missing-skill"],
                "agents": [],
            }
        ),
        encoding="utf-8",
    )

    rc = module.verify_repo()
    assert rc == 1


def test_verify_repo_accepts_valid_plugin_references(module, temp_repo):
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    plugin_dir = temp_repo["plugins"] / "ok-plugin"
    skill_dir = plugin_dir / "skills" / "valid-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "\n".join(
            [
                "---",
                "name: valid-skill",
                "description: skill",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    agents_dir = plugin_dir / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "valid-agent.agent.md").write_text(
        "\n".join(
            [
                "---",
                "name: valid-agent",
                "description: agent",
                "---",
                "",
                "global-agent-behavior",
            ]
        ),
        encoding="utf-8",
    )

    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "name": "ok-plugin",
                "description": "valid",
                "version": "1.0.0",
                "skills": ["valid-skill"],
                "agents": ["valid-agent"],
            }
        ),
        encoding="utf-8",
    )

    rc = module.verify_repo()
    assert rc == 0


def test_verify_repo_accepts_plugin_json_with_nested_layout(module, temp_repo):
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    plugin_dir = temp_repo["plugins"] / "gcw-sample"
    nested_skill = plugin_dir / "skills" / "sample-skill"
    nested_skill.mkdir(parents=True, exist_ok=True)
    (nested_skill / "SKILL.md").write_text(
        "\n".join(
            [
                "---",
                "name: sample-skill",
                "description: nested",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )
    nested_agents = plugin_dir / "agents"
    nested_agents.mkdir(parents=True, exist_ok=True)
    (nested_agents / "sample-agent.agent.md").write_text(
        "\n".join(
            [
                "---",
                "name: sample-agent",
                "description: nested agent",
                "---",
                "",
                "body",
            ]
        ),
        encoding="utf-8",
    )

    (plugin_dir / "plugin.json").write_text(
        json.dumps(
            {
                "name": "gcw-sample",
                "description": "Sample plugin using official plugin.json format",
                "version": "0.1.0",
                "skills": ["sample-skill"],
                "agents": ["sample-agent"],
            }
        ),
        encoding="utf-8",
    )

    rc = module.verify_repo()
    assert rc == 0


def test_load_plugin_manifest_requires_plugin_json(module, temp_repo):
    plugin_dir = temp_repo["plugins"] / "no-manifest"
    plugin_dir.mkdir(parents=True, exist_ok=True)

    import pytest
    with pytest.raises(FileNotFoundError):
        module._load_plugin_manifest(plugin_dir)
