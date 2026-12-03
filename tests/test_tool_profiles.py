"""Tests for tool-profile resolution (symmetric to model-tier tests)."""
from __future__ import annotations

import pytest


TOOL_PROFILES_FIXTURE = """\
version: 1
profiles:
  senior-implementer:
    tools:
      - file
      - search
      - terminal
      - fetch
      - agent
      - edit
  senior-writer:
    tools:
      - file
      - search
      - fetch
      - edit
  worker-readonly:
    tools:
      - file
      - search
      - fetch
"""


def _agent_text(extra: str = "") -> str:
    lines = ["---", "name: demo-agent", "description: test"]
    if extra:
        lines.append(extra.rstrip())
    lines += ["---", "", "Body"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# tool-profiles.yaml parser
# ---------------------------------------------------------------------------

def test_tool_profiles_minimal_parser(module):
    parsed = module._parse_tool_profiles_minimal(TOOL_PROFILES_FIXTURE)
    assert set(parsed["profiles"]) == {
        "senior-implementer",
        "senior-writer",
        "worker-readonly",
    }
    assert parsed["profiles"]["senior-implementer"]["tools"] == [
        "file",
        "search",
        "terminal",
        "fetch",
        "agent",
        "edit",
    ]
    assert parsed["profiles"]["senior-writer"]["tools"] == [
        "file",
        "search",
        "fetch",
        "edit",
    ]
    assert parsed["profiles"]["worker-readonly"]["tools"] == [
        "file",
        "search",
        "fetch",
    ]


@pytest.fixture
def tool_profiles_yaml(tmp_path, monkeypatch, module):
    src = tmp_path / "tool-profiles.yaml"
    src.write_text(TOOL_PROFILES_FIXTURE, encoding="utf-8")
    monkeypatch.setattr(module, "TOOL_PROFILES_YAML", src)
    monkeypatch.setattr(module, "_TOOL_PROFILES_CACHE", None)
    return src


# ---------------------------------------------------------------------------
# _resolve_tool_profile_in_text
# ---------------------------------------------------------------------------

def test_resolve_injects_tools_from_profile(module, tool_profiles_yaml):
    text = _agent_text("tool_profile: senior-implementer")
    out = module._resolve_tool_profile_in_text(text)
    assert "tool_profile:" not in out
    assert (
        "tools: ['file', 'search', 'terminal', 'fetch', 'agent', 'edit']" in out
    )
    # Body preserved.
    assert "Body" in out


def test_resolve_explicit_inline_tools_wins(module, tool_profiles_yaml):
    text = _agent_text("tool_profile: senior-implementer\ntools: ['file']")
    out = module._resolve_tool_profile_in_text(text)
    # Explicit inline tools left intact; tool_profile line stays as well.
    assert "tools: ['file']" in out
    assert "tool_profile: senior-implementer" in out


def test_resolve_explicit_block_tools_wins(module, tool_profiles_yaml):
    text = _agent_text(
        "tool_profile: senior-implementer\ntools:\n  - file\n  - search"
    )
    out = module._resolve_tool_profile_in_text(text)
    assert "tools:\n  - file\n  - search" in out
    # No injected inline tools line.
    assert "tools: [" not in out


def test_resolve_unknown_profile_leaves_text_unchanged(module, tool_profiles_yaml):
    text = _agent_text("tool_profile: does-not-exist")
    out = module._resolve_tool_profile_in_text(text)
    assert out == text


def test_resolve_no_profile_no_change(module, tool_profiles_yaml):
    text = _agent_text()
    out = module._resolve_tool_profile_in_text(text)
    assert out == text


def test_resolve_idempotent(module, tool_profiles_yaml):
    text = _agent_text("tool_profile: senior-writer")
    once = module._resolve_tool_profile_in_text(text)
    twice = module._resolve_tool_profile_in_text(once)
    assert once == twice


def test_resolve_worker_profile(module, tool_profiles_yaml):
    text = _agent_text("tool_profile: worker-readonly")
    out = module._resolve_tool_profile_in_text(text)
    assert "tools: ['file', 'search', 'fetch']" in out


# ---------------------------------------------------------------------------
# Real catalog smoke tests
# ---------------------------------------------------------------------------

EXPECTED_PROFILES = {
    "orchestrator",
    "implementer",
    "writer",
    "analyst",
    "reviewer",
    "context-only",
    "worker-readonly",
    "worker-research",
    "worker-writer",
    "worker-executor",
    "worker-implementer",
    "worker-browser",
}


def test_real_catalog_has_all_profiles(module):
    # Clear cache so we read the actual repo catalog, not a test fixture.
    module._TOOL_PROFILES_CACHE = None
    data = module._load_tool_profiles()
    assert set(data["profiles"]) >= EXPECTED_PROFILES


def test_worker_implementer_has_full_write_power(module):
    module._TOOL_PROFILES_CACHE = None
    data = module._load_tool_profiles()
    tools = data["profiles"]["worker-implementer"]["tools"]
    # Must be able to read, write, run, and delegate (canonical VS Code names).
    for required in ("read", "search", "execute", "edit", "agent"):
        assert required in tools, f"worker-implementer missing {required}"


def test_worker_writer_can_write_but_not_run(module):
    module._TOOL_PROFILES_CACHE = None
    data = module._load_tool_profiles()
    tools = data["profiles"]["worker-writer"]["tools"]
    assert "edit" in tools
    assert "read" in tools
    assert "execute" not in tools


def test_all_migrated_agents_have_tool_profile_or_explicit_tools(module):
    """Every agent under plugins/*/agents/ must declare either
    `tool_profile:` or explicit `tools:` — never neither."""
    repo_root = module.REPO_ROOT
    missing: list[str] = []
    for agent_file in sorted((repo_root / "plugins").glob("*/agents/*.agent.md")):
        text = agent_file.read_text(encoding="utf-8")
        # Crude frontmatter scan — good enough for this guard.
        header = text.split("---", 2)[1] if text.startswith("---") else ""
        if "tool_profile:" not in header and "tools:" not in header:
            missing.append(str(agent_file.relative_to(repo_root)))
    assert not missing, f"Agents without tool spec: {missing}"


# ---------------------------------------------------------------------------
# copy_agent applies both resolutions
# ---------------------------------------------------------------------------

def test_copy_agent_applies_tool_profile(module, tool_profiles_yaml, tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = src_dir / "demo.agent.md"
    src.write_text(_agent_text("tool_profile: senior-writer"), encoding="utf-8")
    dst_dir = tmp_path / "dst"
    out = module.copy_agent("demo", dst_dir, source=src)
    installed = out.read_text(encoding="utf-8")
    assert "tools: ['file', 'search', 'fetch', 'edit']" in installed
    assert "tool_profile:" not in installed
    # Source untouched.
    assert "tool_profile: senior-writer" in src.read_text(encoding="utf-8")


def test_copy_agent_applies_both_tier_and_profile(
    module, tool_profiles_yaml, tmp_path, monkeypatch
):
    # Set up a minimal models.yaml so tier resolution also kicks in.
    models = tmp_path / "models.yaml"
    models.write_text(
        "version: 1\n"
        "tiers:\n"
        "  strong:\n"
        '    primary: "Claude Sonnet 4.6 (copilot)"\n'
        "    fallback:\n"
        '      - "GPT-5 (copilot)"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(module, "MODELS_YAML", models)
    monkeypatch.setattr(module, "_MODELS_CACHE", None)

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = src_dir / "demo.agent.md"
    src.write_text(
        _agent_text("model_tier: strong\ntool_profile: senior-implementer"),
        encoding="utf-8",
    )
    dst_dir = tmp_path / "dst"
    out = module.copy_agent("demo", dst_dir, source=src)
    installed = out.read_text(encoding="utf-8")
    # model_tier resolved to `model: <primary>` scalar (NOT an array).
    assert "model: Claude Sonnet 4.6 (copilot)" in installed
    assert "model: [" not in installed
    assert "model_tier:" not in installed
    # tool_profile is expanded into a concrete tools: array.
    assert (
        "tools: ['file', 'search', 'terminal', 'fetch', 'agent', 'edit']" in installed
    )
    assert "tool_profile:" not in installed
