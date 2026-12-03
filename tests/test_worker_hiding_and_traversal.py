"""Regression tests for the high-severity findings raised by GCW: Code Reviewer.

Covers:
- worker hiding via `user-invocable: false` is scoped to YAML frontmatter
- plugin manifest cannot escape the plugin tree via `../` skill/agent names
- `verify_repo()` rejects multi-line `description:` without YAML continuation
- `verify_repo()` rejects duplicate top-level keys in models/tool-profiles YAML
- `update_installed()` is idempotent for tier/profile-resolved agents
"""
from pathlib import Path


# ---------------------------------------------------------------------------
# _is_worker_agent / _resolve_agent_text — frontmatter scoping
# ---------------------------------------------------------------------------

def test_is_worker_agent_true_when_frontmatter_declares_false(module):
    text = "---\nname: w\nuser-invocable: false\n---\n\nbody\n"
    assert module._is_worker_agent(text) is True


def test_is_worker_agent_false_when_only_body_mentions_phrase(module):
    """A senior agent whose body documents the literal phrase must NOT be
    treated as a worker. Regression for cr-security #2 / critic quality-1."""
    text = (
        "---\n"
        "name: senior\n"
        "user-invocable: true\n"
        "---\n"
        "\n"
        "# Body\n"
        "Workers carry `user-invocable: false` in their frontmatter.\n"
    )
    assert module._is_worker_agent(text) is False


def test_resolve_agent_text_resolves_workers(module):
    """Workers (user-invocable: false) also get tool_profile/model_tier resolved.

    Rationale (2026-06-23): VS Code shows warnings "unknown fields ignored:
    tool_profile, model_tier" for workers. We want clean frontmatter for all
    agents. Workers stay hidden from the chat picker via user-invocable: false,
    not via invalid frontmatter.

    Note (2026-06-24): model_tier is resolved to `model: <primary>` (scalar).
    VS Code rejects `model:` arrays but accepts a scalar string, so we inject
    the tier's primary model as a scalar.
    """
    text = (
        "---\nname: w\ntool_profile: worker-readonly\nmodel_tier: fast\n"
        "user-invocable: false\n---\n"
    )
    out = module._resolve_agent_text(text)
    # tool_profile IS expanded into a concrete tools: array.
    assert "tools:" in out
    # model_tier IS resolved to `model: <primary>` (scalar, NOT array).
    assert "model:" in out
    assert "model: [" not in out
    assert "tool_profile:" not in out
    assert "model_tier:" not in out
    # Worker must remain non-user-invocable.
    assert "user-invocable: false" in out


def test_resolve_agent_text_resolves_seniors(module):
    """Non-worker with valid tier/profile — tools expanded, model_tier → model: primary."""
    text = (
        "---\nname: s\ntool_profile: implementer\nmodel_tier: strong\n"
        "user-invocable: true\n---\n"
    )
    out = module._resolve_agent_text(text)
    assert "tools:" in out
    # model_tier resolved to `model: <primary>` scalar.
    assert "model:" in out
    assert "model: [" not in out
    assert "tool_profile:" not in out
    assert "model_tier:" not in out


# ---------------------------------------------------------------------------
# Path traversal — _resolve_skill_source / _resolve_agent_source
# ---------------------------------------------------------------------------

def test_resolve_skill_source_rejects_parent_traversal(module, tmp_path):
    plugin = tmp_path / "plug"
    (plugin / "skills" / "real-skill").mkdir(parents=True)
    # Sibling outside the plugin tree that an attacker might target.
    (tmp_path / "outside").mkdir()
    assert module._resolve_skill_source(plugin, "../outside") is None
    assert module._resolve_skill_source(plugin, "..") is None


def test_resolve_agent_source_rejects_absolute_and_separators(module, tmp_path):
    plugin = tmp_path / "plug"
    (plugin / "agents").mkdir(parents=True)
    assert module._resolve_agent_source(plugin, "/etc/passwd") is None
    assert module._resolve_agent_source(plugin, "nested/agent") is None
    assert module._resolve_agent_source(plugin, "..\\evil") is None


def test_resolve_skill_source_accepts_valid_name(module, tmp_path):
    plugin = tmp_path / "plug"
    (plugin / "skills" / "real-skill").mkdir(parents=True)
    resolved = module._resolve_skill_source(plugin, "real-skill")
    assert resolved is not None and resolved.is_dir()


# ---------------------------------------------------------------------------
# verify_repo — multi-line description regression (cr-test #test-2)
# ---------------------------------------------------------------------------

def _write_agent_raw(agents_dir: Path, name: str, frontmatter_body: str) -> None:
    (agents_dir / f"{name}.agent.md").write_text(
        f"---\n{frontmatter_body}\n---\n\nbody\n", encoding="utf-8"
    )


def test_verify_rejects_multiline_description_without_marker(module, temp_repo):
    """VS Code parser breaks on this — must fail loudly."""
    _write_agent_raw(
        temp_repo["agents"],
        "bad-multi",
        "name: bad-multi\ndescription: line one\nline two continued",
    )
    assert module.verify_repo() == 1


def test_verify_accepts_block_scalar_description(module, temp_repo):
    """Description with `>` marker is valid YAML — must pass."""
    _write_agent_raw(
        temp_repo["agents"],
        "ok-block",
        "name: ok-block\ndescription: >\n  line one\n  line two continued",
    )
    (temp_repo["instructions"] / "x.instructions.md").write_text(
        "---\napplyTo: '**'\n---\n", encoding="utf-8"
    )
    assert module.verify_repo() == 0


# ---------------------------------------------------------------------------
# verify_repo — duplicate top-level YAML keys (cr-test #test-3)
# ---------------------------------------------------------------------------

def test_verify_detects_duplicate_top_level_yaml_keys(module, temp_repo):
    (temp_repo["repo_root"] / "models.yaml").write_text(
        "tiers:\n  flagship: []\ntiers:\n  strong: []\n", encoding="utf-8"
    )
    (temp_repo["instructions"] / "x.instructions.md").write_text(
        "---\napplyTo: '**'\n---\n", encoding="utf-8"
    )
    assert module.verify_repo() == 1


# ---------------------------------------------------------------------------
# update_installed idempotency for resolved agents (cr-test #test-4)
# ---------------------------------------------------------------------------

def test_update_installed_idempotent_for_resolved_agents(module, temp_repo, tmp_path):
    """After install, a second update must report 0 updated."""
    # Senior agent with model_tier/tool_profile — will be resolved on install.
    _write_agent_raw(
        temp_repo["agents"],
        "senior-x",
        "name: senior-x\ndescription: test\nmodel_tier: strong\n"
        "tool_profile: senior-implementer\nuser-invocable: true",
    )
    target_skills = tmp_path / "install_skills"
    target_agents = tmp_path / "install_agents"
    target_instructions = tmp_path / "install_instructions"
    for p in (target_skills, target_agents, target_instructions):
        p.mkdir()

    updated1, _ = module.update_installed(
        target_skills, target_agents, target_instructions, dry_run=False
    )
    assert updated1 >= 1

    updated2, unchanged2 = module.update_installed(
        target_skills, target_agents, target_instructions, dry_run=False
    )
    assert updated2 == 0
    assert unchanged2 >= 1
