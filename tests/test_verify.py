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


def _write_agent(
    agents_dir: Path,
    name: str,
    *,
    extra_frontmatter: list[str] | None = None,
) -> None:
    frontmatter = [
        "---",
        f"name: {name}",
        "description: test agent",
    ]
    if extra_frontmatter:
        frontmatter.extend(extra_frontmatter)
    frontmatter.extend([
        "---",
        "",
        "Agent body",
    ])
    (agents_dir / f"{name}.agent.md").write_text(
        "\n".join(
            frontmatter
        ),
        encoding="utf-8",
    )


def test_verify_repo_success(module, temp_repo):
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(temp_repo["agents"], "ok-agent")
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    rc = module.verify_repo()
    assert rc == 0


def test_verify_repo_fails_on_skill_name_mismatch(module, temp_repo):
    _write_skill(temp_repo["skills"], "dir-name", "other-name")
    _write_agent(temp_repo["agents"], "ok-agent")
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    rc = module.verify_repo()
    assert rc == 1


def test_verify_repo_fails_on_unsupported_agent_frontmatter(module, temp_repo):
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(temp_repo["agents"], "bad-agent", extra_frontmatter=["source: gcw"])

    rc = module.verify_repo()
    assert rc == 1


def test_verify_repo_fails_when_subagents_missing_agent_tool(module, temp_repo):
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['search', 'file']",
            "agents: ['worker']",
        ],
    )
    _write_agent(temp_repo["agents"], "worker")

    rc = module.verify_repo()
    assert rc == 1


def test_verify_repo_block_agents_missing_agent_tool(module, temp_repo):
    """Block-format `agents:` must also be checked for the 'agent' tool."""
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['search', 'read']",
            "agents:",
            "  - worker",
        ],
    )
    _write_agent(temp_repo["agents"], "worker")

    rc = module.verify_repo()
    assert rc == 1


def test_verify_repo_tool_profile_without_agent_tool(module, temp_repo):
    """tool_profile: that lacks 'agent' must fail when agents: is declared."""
    import yaml
    profiles_file = temp_repo["repo_root"] / "tool-profiles.yaml"
    profiles_file.write_text(yaml.dump({
        "version": 3,
        "profiles": {
            "no-agent-profile": {
                "tools": ["read", "search", "todos"],
            },
        },
    }), encoding="utf-8")
    # Point the loader at our temp profiles file.
    module._TOOL_PROFILES_CACHE = None
    import importlib
    # Monkeypatch the path function used by _load_tool_profiles.
    orig_load = module._load_tool_profiles
    def _mock_load(path=None):
        return {"profiles": {"no-agent-profile": {"tools": ["read", "search", "todos"]}}}
    module._load_tool_profiles = _mock_load
    try:
        _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
        _write_agent(
            temp_repo["agents"],
            "orchestrator",
            extra_frontmatter=[
                "tool_profile: no-agent-profile",
                "agents: ['worker']",
            ],
        )
        _write_agent(temp_repo["agents"], "worker")

        rc = module.verify_repo()
        assert rc == 1
    finally:
        module._load_tool_profiles = orig_load


def _write_named_agent(agents_dir: Path, stem: str, display_name: str) -> None:
    """Agent file whose name: differs from its filename stem (senior form)."""
    (agents_dir / f"{stem}.agent.md").write_text(
        "\n".join(
            [
                "---",
                f'name: "{display_name}"',
                "description: test agent",
                "---",
                "",
                "Agent body",
            ]
        ),
        encoding="utf-8",
    )


def test_verify_repo_agents_slug_entry_for_named_agent_fails(module, temp_repo, capsys):
    """A filename slug for an agent whose name: differs must fail with the
    slug message naming the expected exact name: value (issue #50)."""
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['agent']",
            "agents:",
            "  - helper",
        ],
    )
    _write_named_agent(temp_repo["agents"], "helper", "GCW: Helper")

    rc = module.verify_repo()
    assert rc == 1
    out = capsys.readouterr().out
    assert "filename slug" in out
    assert "'GCW: Helper'" in out


def test_verify_repo_agents_name_form_entry_passes(module, temp_repo):
    """An agents: entry equal to the target's exact name: value passes."""
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['agent']",
            "agents:",
            '  - "GCW: Helper"',
        ],
    )
    _write_named_agent(temp_repo["agents"], "helper", "GCW: Helper")
    (temp_repo["instructions"] / "gcw-agent-behavior.instructions.md").write_text("---\napplyTo: '**'\n---\n", encoding="utf-8")

    rc = module.verify_repo()
    assert rc == 0


def test_verify_repo_agents_dead_reference_fails(module, temp_repo, capsys):
    """An entry matching neither a name: nor a stem reports non-existent."""
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['agent']",
            "agents: ['ghost-worker']",
        ],
    )

    rc = module.verify_repo()
    assert rc == 1
    out = capsys.readouterr().out
    assert "non-existent agent 'ghost-worker'" in out


def test_verify_repo_agents_dashless_block_entry_fails(module, temp_repo, capsys):
    """A block `agents:` whose entry lines lack the `-` marker must fail.

    Pre-fix (issue #57): dashless lines never matched block_m, so the block
    was treated as empty and verification silently passed.
    """
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['agent']",
            "agents:",
            "  worker",
        ],
    )
    _write_agent(temp_repo["agents"], "worker")

    rc = module.verify_repo()
    assert rc == 1
    out = capsys.readouterr().out
    assert "must start with '-'" in out
    assert "'worker'" in out


def test_verify_repo_agents_dashless_tail_after_valid_entries_fails(module, temp_repo, capsys):
    """A dashless line after valid `- entry` lines must fail (mixed block).

    Pre-fix (issue #57): block_m's `(?:\\s+-\\s+\\S.*\\n?)+` run stops at the
    dashless line, so only the dash-ful prefix was checked and the tail was
    silently dropped from the allowlist.
    """
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tools: ['agent']",
            "agents:",
            "  - worker",
            "  ghost-worker",
        ],
    )
    _write_agent(temp_repo["agents"], "worker")

    rc = module.verify_repo()
    assert rc == 1
    out = capsys.readouterr().out
    assert "must start with '-'" in out
    assert "'ghost-worker'" in out


def test_verify_repo_tool_profile_with_agent_tool_passes(module, temp_repo):
    """tool_profile: that includes 'agent' must pass when agents: is declared."""
    _write_skill(temp_repo["skills"], "ok-skill", "ok-skill")
    _write_agent(
        temp_repo["agents"],
        "orchestrator",
        extra_frontmatter=[
            "tool_profile: orchestrator-noedit",
            "agents: ['worker']",
        ],
    )
    _write_agent(temp_repo["agents"], "worker")

    # Monkeypatch the profile loader to return a profile with 'agent'.
    orig_load = module._load_tool_profiles
    def _mock_load(path=None):
        return {"profiles": {"orchestrator-noedit": {"tools": ["read", "search", "todos", "web", "agent"]}}}
    module._load_tool_profiles = _mock_load
    try:
        rc = module.verify_repo()
        assert rc == 0
    finally:
        module._load_tool_profiles = orig_load
