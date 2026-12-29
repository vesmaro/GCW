"""Tests for the vscode-plugin marketplace builder (integrations/vscode-plugin).

Strategy: assemble a minimal fixture canon in a tmp dir (agents, departments
with overlapping skills, prompts, models/tool-profiles catalogs, CHANGELOG),
copy the real engine (translator + build module, installer/) + builder +
validator + probe generator + templates into it, run the REAL build.sh, and
assert on the produced distribution: manifest schema, translation,
portability policies (no `model:` pin ships, the GCW→VS Code tool map,
GCW-internal and unclassified keys, the delegation adapter note), the canon
prompts as skills (generated text, parity with the canon, refusals, name
collisions), dedup, marketplace index, validator pass/fail per rule
(commands/, mangled path placeholders, the canon requirement), --check
drift, the probe marketplace (harmless rules, output containment). Two
tests build the REAL canon. No network. Stdlib + pytest only (PyYAML
optional, used by equivalence asserts when present).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_DIR = REPO_ROOT / "integrations" / "vscode-plugin"
# The legacy translator module: the parser-equivalence unit tests at the
# bottom of this file load it directly (the engine port in
# installer/translations.py is its verbatim twin, and build.sh no longer
# needs the legacy file).
MC_PATH = REPO_ROOT / "scripts" / "manage_customizations.py"

MODELS_YAML = """\
tiers:
  fast:
    primary: "Test Model X (vendor)"
    fallback:
      - "Test Model Y (vendor)"
"""

# Canonical compact block style: list items share the `tools:` indent — the
# shape that once broke the PyYAML-absent fallback parser (fixed 2026-12-01).
# `exotic` carries a tool the GCW→VS Code tool map does not classify: the
# builder must refuse it (nothing unclassified ships).
TOOL_PROFILES_YAML = """\
version: 1
profiles:
  orchestrator:
    tools:
    - read
    - edit
  worker:
    tools:
    - read
  exotic:
    tools:
    - read
    - hologram
"""


def load_module(name: str, path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_fixture(tmp_path: Path) -> Path:
    """Assemble a minimal canon repo with the real builder + translator."""
    root = tmp_path / "canon"
    (root / "agents").mkdir(parents=True)
    (root / "integrations").mkdir()
    (root / "docs" / "en").mkdir(parents=True)

    # agents: alpha resolves both GCW keys through the catalogs; worker has
    # the tier only; pinned carries an explicit, vendor-qualified Copilot pin.
    # Every canon agent carries the GCW-internal `tier:` registry key.
    (root / "agents" / "alpha.agent.md").write_text(
        "---\n"
        'name: "GCW: Alpha"\n'
        "description: (GCW) Fixture alpha agent for the marketplace builder test.\n"
        "argument-hint: \"[mode | target]\"\n"
        "model_tier: fast\n"
        "tool_profile: orchestrator\n"
        "user-invocable: true\n"
        "tier: 1\n"
        "---\n\n"
        "# Alpha\n\nbody\n",
        encoding="utf-8",
    )
    (root / "agents" / "worker.agent.md").write_text(
        "---\n"
        'name: "GCW: Worker"\n'
        "description: (GCW) Fixture worker agent.\n"
        "model_tier: fast\n"
        "user-invocable: false\n"
        "tier: 2\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    (root / "agents" / "pinned.agent.md").write_text(
        "---\n"
        'name: "GCW: Pinned"\n'
        "description: (GCW) Fixture agent with a portable model pin.\n"
        "model: ['Test GPT (copilot)', 'Test Claude (copilot)']\n"
        "tool_profile: worker\n"
        "user-invocable: true\n"
        "---\n\n"
        "body\n"
        "Delegate review to specialist subagents.\n",
        encoding="utf-8",
    )

    # departments with an overlapping skill (shared skill copies are
    # byte-identical by canon policy — first-wins dedup must collapse them).
    # The prompts cover both canon shapes: with and without `argument-hint`.
    fixture_prompts = {"gcw-alpha": "[target]", "gcw-beta": "[target]", "gcw-gamma": None}
    for dept, skills, prompts in (
        ("gcw-dept1", ["skill-a", "skill-b"], list(fixture_prompts)),
        ("gcw-dept2", ["skill-b"], []),
    ):
        d = root / "plugins" / dept
        for name in skills:
            (d / "skills" / name).mkdir(parents=True)
            (d / "skills" / name / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: (GCW) Fixture skill {name}.\n---\n\nbody\n",
                encoding="utf-8",
            )
        for name in prompts:
            (d / "prompts").mkdir(parents=True, exist_ok=True)
            # canon prompt shape: frontmatter description + argument-hint
            hint = f'argument-hint: "{fixture_prompts[name]}"\n' if fixture_prompts[name] else ""
            (d / "prompts" / f"{name}.prompt.md").write_text(
                "---\n"
                f'description: "Run the {name} fixture workflow."\n'
                f"{hint}"
                "---\n\n"
                f"# /{name}\n\n"
                f"Run the {name} fixture workflow.\n",
                encoding="utf-8",
            )

    (root / "models.yaml").write_text(MODELS_YAML, encoding="utf-8")
    (root / "tool-profiles.yaml").write_text(TOOL_PROFILES_YAML, encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [7.7.7] - 2026-01-01\n\n### Added\n\n- x\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT fixture license\n", encoding="utf-8")
    (root / "docs" / "en" / "third-party-credits.md").write_text(
        "# Third-party credits\n\nfixture: no sources.\n", encoding="utf-8"
    )

    # the real engine (translator + build module) + the real
    # builder/validator/probe/templates/icon. build.sh resolves the engine
    # module from its own REPO_ROOT — in the fixture that is this root — so
    # installer/ must travel with the fixture (S2a-v1: the build lives in
    # installer/vscode_plugin_build.py).
    shutil.copytree(
        REPO_ROOT / "installer",
        root / "installer",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copytree(
        INTEGRATION_DIR,
        root / "integrations" / "vscode-plugin",
        ignore=shutil.ignore_patterns("dist", "dist-probe", "__pycache__"),
    )
    return root


def run_build(root: Path, out: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    run_env = dict(os.environ)
    run_env["GCW_SRC"] = str(root)
    run_env["GCW_PLUGIN_OUT"] = str(out)
    run_env.update(env or {})
    return subprocess.run(
        ["bash", str(root / "integrations" / "vscode-plugin" / "build.sh"), *args],
        capture_output=True,
        text=True,
        env=run_env,
        timeout=120,
    )


def run_validate(root: Path, dist: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    run_env = dict(os.environ)
    run_env.update(env or {})
    return subprocess.run(
        [sys.executable, str(root / "integrations" / "vscode-plugin" / "validate.py"), str(dist), *args],
        capture_output=True,
        text=True,
        env=run_env,
        timeout=120,
    )


@pytest.fixture()
def built(tmp_path: Path) -> Path:
    root = make_fixture(tmp_path)
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 0, result.stderr + result.stdout
    return root


@pytest.fixture()
def dist(tmp_path: Path) -> Path:
    return tmp_path / "dist"


def agent(dist: Path, name: str) -> str:
    return (dist / "plugins" / "gcw" / "agents" / name).read_text(encoding="utf-8")


def frontmatter_of(text: str) -> str:
    return text.split("---\n", 2)[1]


def posix_home(*parts: str) -> str:
    """A POSIX absolute path assembled from its parts at run time.

    The POSIX home-path needles of the validator's negative tests must match
    its home-path rule, but a literal machine path in this source is a
    public-readiness blocklist hit — and the gate's allowlist must not have
    to carry a test fixture. Assembled, the parts name no desk.
    """
    return "/" + "/".join(parts)


# ── build: structure + manifest ──────────────────────────────────────────────


def test_manifest_schema_and_version(built: Path, dist: Path) -> None:
    plugin = dist / "plugins" / "gcw"
    manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
    assert set(manifest) == {
        "name", "description", "version", "keywords", "author",
        "repository", "license", "agents", "skills",
    }
    assert manifest["name"] == "gcw"
    assert manifest["version"] == "7.7.7"  # from fixture CHANGELOG, not invented
    assert manifest["author"] == {"name": "Korrnals"}
    assert manifest["repository"] == "https://github.com/Korrnals/vscode-plugins"
    assert manifest["license"] == "MIT"
    assert manifest["agents"] == ["./agents"]
    assert manifest["skills"] == ["./skills"]
    assert "commands" not in manifest       # prompt files reach no Copilot session
    assert "5 workflow skills" in manifest["description"]
    assert "3 of them slash skills" in manifest["description"]
    assert "command" not in manifest["description"].lower()

    gh_copy = plugin / ".github" / "plugin" / "plugin.json"
    assert gh_copy.read_bytes() == (plugin / "plugin.json").read_bytes()


def test_agents_translated(built: Path, dist: Path, vp) -> None:
    agents = dist / "plugins" / "gcw" / "agents"
    assert sorted(p.name for p in agents.glob("*.md")) == [
        "gcw-alpha.md", "gcw-pinned.md", "gcw-worker.md",
    ]
    alpha = agent(dist, "gcw-alpha.md")
    assert "tools: ['read', 'edit']" in alpha
    assert "model_tier" not in alpha                      # GCW keys resolved
    assert "tool_profile" not in alpha
    assert alpha.endswith("\n\n# Alpha\n\nbody\n")        # body untouched: no delegation mandate, no note
    # the current grammar's built-in aliases (2026-12-17 rewrite): a profile
    # `read` maps to the `read` alias, `edit` to `edit`; nothing is appended
    pinned = agent(dist, "gcw-pinned.md")
    assert "tools: ['read']" in pinned
    # a body that mandates delegation gets the VS Code adapter note appended
    # (worker profile: no `agent` tool → the agent cannot delegate natively)
    assert pinned.endswith("\n\n" + vp.VSCODE_ADAPTER_NOTE + "\n")
    worker = agent(dist, "gcw-worker.md")
    assert "tools:" not in worker   # no tools line in the canon: untouched (VS Code grants all)


# The retired-grammar names the 2026-12-05 map emitted (card 501e416c): current
# VS Code silently ignores every one of them, so a dist tools line carrying any
# is the starved agent this policy exists to prevent. Bare `search` is NOT in
# the set: the legacy map emitted it, but it is also a current built-in alias —
# the token test below is exact-token, so the alias passes while the rest fail.
LEGACY_TOOL_NAMES = frozenset(
    {
        "codebase", "findFiles", "grep", "usages", "fetch", "runCommands",
        "runTasks", "editFiles", "openSimpleBrowser", "changes",
        "terminalLastCommand", "problems",
    }
)


def _dist_tools_tokens(vp, text: str) -> list[str]:
    split = vp.split_frontmatter(text)
    assert split is not None
    tokens: list[str] = []
    for key, lines in vp.frontmatter_entries(split[0]):
        if key == "tools":
            head = re.match(r"^tools:(.*)$", lines[0]).group(1)
            tokens.extend(vp.tools_entries(head, lines[1:]))
    return tokens


def test_no_legacy_tool_names_in_emits(built: Path, dist: Path, vp) -> None:
    # every emitted tools name is either a current-grammar name the map
    # produces (checked by test_real_canon_build… via VSCODE_KNOWN_TOOLS) and
    # never one of the retired-grammar names
    for f in sorted((dist / "plugins" / "gcw" / "agents").glob("*.md")):
        tokens = _dist_tools_tokens(vp, f.read_text(encoding="utf-8"))
        assert not (set(tokens) & LEGACY_TOOL_NAMES), (f.name, tokens)


def test_delegation_note_only_for_agents_without_the_agent_tool(tmp_path: Path, vp) -> None:
    # the adapter note's premise under the 2026-12-05 map — VS Code has no
    # delegation tool — died with the legacy grammar: `agent` is a built-in
    # alias now, so an agent whose mapped tools carry `agent` delegates
    # natively and takes NO note, while an agent without it still gets the
    # with-you note appended to its delegation-mandating body
    root = make_fixture(tmp_path)
    (root / "tool-profiles.yaml").write_text(
        TOOL_PROFILES_YAML + """\
  delegator:
    tools:
    - agent
    - read
""", encoding="utf-8")
    (root / "agents" / "delegator.agent.md").write_text(
        "---\n"
        'name: "GCW: Delegator"\n'
        "description: (GCW) Fixture delegator agent.\n"
        "model_tier: fast\n"
        "tool_profile: delegator\n"
        "---\n\n"
        "body\n"
        "Delegate review to specialist subagents.\n",
        encoding="utf-8",
    )
    # the no-tools branch: a delegation-mandating body on an agent with NO
    # tools key — VS Code grants ALL tools there (the `agent` tool included),
    # so the with-you note would be false
    (root / "agents" / "notools.agent.md").write_text(
        "---\n"
        'name: "GCW: Notools"\n'
        "description: (GCW) Fixture agent without a tools list.\n"
        "model_tier: fast\n"
        "---\n\n"
        "body\n"
        "Delegate review to specialist subagents.\n",
        encoding="utf-8",
    )
    out = tmp_path / "dist2"
    result = run_build(root, out)
    assert result.returncode == 0, result.stderr + result.stdout
    delegator = agent(out, "gcw-delegator.md")
    assert "tools: ['agent', 'read']" in delegator
    assert vp.VSCODE_ADAPTER_NOTE not in delegator      # delegates natively
    pinned = agent(out, "gcw-pinned.md")
    assert pinned.endswith("\n\n" + vp.VSCODE_ADAPTER_NOTE + "\n")  # no agent tool → the note
    notools = agent(out, "gcw-notools.md")
    assert "tools:" not in notools                       # no tools key shipped untouched
    assert vp.VSCODE_ADAPTER_NOTE not in notools         # grants all tools → no false note
    check = run_validate(root, out)
    assert check.returncode == 0, check.stdout + check.stderr


def test_skills_deduplicated_and_prompts_become_skills(built: Path, dist: Path) -> None:
    plugin = dist / "plugins" / "gcw"
    skills = sorted(p.name for p in (plugin / "skills").iterdir() if p.is_dir())
    # skill-b shipped once; every canon prompt is one skill, named by its stem
    assert skills == ["gcw-alpha", "gcw-beta", "gcw-gamma", "skill-a", "skill-b"]
    assert not (plugin / "commands").exists()
    # the prompt's own frontmatter lines, verbatim, behind a generated name;
    # the body verbatim — nothing is unquoted and re-quoted
    alpha = (plugin / "skills" / "gcw-alpha" / "SKILL.md").read_text(encoding="utf-8")
    assert alpha == (
        "---\n"
        "name: gcw-alpha\n"
        'description: "Run the gcw-alpha fixture workflow."\n'
        'argument-hint: "[target]"\n'
        "---\n\n"
        "# /gcw-alpha\n\n"
        "Run the gcw-alpha fixture workflow.\n"
    )
    gamma = (plugin / "skills" / "gcw-gamma" / "SKILL.md").read_text(encoding="utf-8")
    assert gamma.startswith("---\nname: gcw-gamma\n")
    assert "argument-hint" not in gamma             # none in the prompt, none in the skill
    assert gamma.endswith("---\n\n# /gcw-gamma\n\nRun the gcw-gamma fixture workflow.\n")
    assert (plugin / "LICENSE").is_file()
    assert (plugin / "assets" / "icons" / "gcw.svg").is_file()


def test_third_party_credits_ship_verbatim(built: Path, dist: Path) -> None:
    # the design skills cite this file for their MIT/Apache-2.0 license texts
    shipped = dist / "plugins" / "gcw" / "docs" / "en" / "third-party-credits.md"
    assert shipped.read_bytes() == (built / "docs" / "en" / "third-party-credits.md").read_bytes()


def test_readme_counters_and_slash_skill_table(built: Path, dist: Path) -> None:
    plugin = dist / "plugins" / "gcw"
    for readme, line in (
        ("README.md", "Agents: 3 · Skills: 5 · Slash skills: 3"),
        ("README.ru.md", "Агенты: 3 · Скиллы: 5 · Слэш-скиллы: 3"),
    ):
        text = (plugin / readme).read_text(encoding="utf-8")
        assert line in text
        # generated table: the skill as typed in a plugin (plugin-name prefix),
        # purpose = the frontmatter description
        assert "| `/gcw:gcw-alpha` | Run the gcw-alpha fixture workflow. |" in text
        assert "| `/gcw:gcw-gamma` | Run the gcw-gamma fixture workflow. |" in text
        assert "@@" not in text            # all template tokens resolved
        assert "commands/" not in text
    text = (plugin / "README.md").read_text(encoding="utf-8")
    assert "2 workflow skills that agents apply by name and 3 slash skills" in text


def test_readme_slash_skill_table_is_one_table(built: Path, dist: Path) -> None:
    # header, separator and rows contiguous — v0.45.0 shipped them split by a
    # blank line, which renders the rows as loose pipe text
    for readme in ("README.md", "README.ru.md"):
        text = (dist / "plugins" / "gcw" / readme).read_text(encoding="utf-8")
        lines = text.splitlines()
        separator = next(i for i, line in enumerate(lines) if line == "|---|---|" and lines[i - 1].startswith("| "))
        assert lines[separator + 1].startswith("| `/gcw:gcw-"), readme
        assert lines[separator + 2].startswith("| `/gcw:gcw-"), readme
        assert lines[separator + 3].startswith("| `/gcw:gcw-"), readme


def test_validator_rejects_a_split_slash_skill_table(built: Path, dist: Path) -> None:
    for readme in ("README.md", "README.ru.md"):
        target = dist / "plugins" / "gcw" / readme
        target.write_text(target.read_text(encoding="utf-8").replace("|---|---|\n", "|---|---|\n\n"), encoding="utf-8")
        result = run_validate(built, dist)
        assert result.returncode == 1
        assert f"{readme}: slash-skill table header is separated from its rows by a blank line" in result.stdout


@pytest.mark.parametrize(
    ("vandalise", "message"),
    [
        (
            lambda text: text.replace("`/gcw:gcw-beta`", "`/gcw:gcw-other`"),
            "slash-skill table names differ from the skills",
        ),
        (
            lambda text: "\n".join(line for line in text.split("\n") if not line.startswith("| `/gcw:")),
            "the slash-skill table has no rows",
        ),
    ],
)
def test_validator_rejects_a_slash_skill_table_that_drifts(
    built: Path, dist: Path, vandalise: Callable[[str], str], message: str
) -> None:
    readme = dist / "plugins" / "gcw" / "README.md"
    # a row renamed by hand (not a skill the canon defines) / the rows removed
    readme.write_text(vandalise(readme.read_text(encoding="utf-8")), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert message in result.stdout


def test_marketplace_index(built: Path, dist: Path) -> None:
    index = json.loads(
        (dist / ".github" / "plugin" / "marketplace.json").read_text(encoding="utf-8")
    )
    assert index["name"] == "vscode-plugins"
    assert index["metadata"]["pluginRoot"] == "./plugins"
    assert index["metadata"]["version"] == "7.7.7"
    assert index["owner"] == {"name": "Korrnals"}
    assert index["plugins"] == [
        {
            "name": "gcw",
            "source": "gcw",
            "description": index["plugins"][0]["description"],
            "version": "7.7.7",
        }
    ]


# ── portability policies: model pins never ship; tools are mapped ───────────


def test_build_drops_every_model_pin_and_internal_keys(built: Path, dist: Path) -> None:
    alpha = frontmatter_of(agent(dist, "gcw-alpha.md"))
    assert "model:" not in alpha            # tier primary "Test Model X (vendor)" dropped
    assert "tier:" not in alpha             # GCW-internal registry key never ships
    assert "argument-hint:" in alpha        # documented keys stay
    assert "user-invocable: true" in alpha
    assert "tools:" in alpha
    worker = frontmatter_of(agent(dist, "gcw-worker.md"))
    assert "model:" not in worker and "tier:" not in worker
    assert "user-invocable: false" in worker


def test_build_drops_even_a_portable_copilot_pin(built: Path, dist: Path) -> None:
    # The VS Code output never pins a model — including the vendor-qualified
    # "(copilot)" form: the user picks the model in the UI (owner directive
    # 2026-12-05; a pin outside VS Code's picker silently becomes the default).
    pinned = frontmatter_of(agent(dist, "gcw-pinned.md"))
    assert "model:" not in pinned


def test_builder_fails_on_unclassified_tool(tmp_path: Path) -> None:
    # a profile tool the GCW→VS Code tool map does not classify kills the
    # build — a name VS Code cannot resolve is a starved agent
    root = make_fixture(tmp_path)
    (root / "agents" / "worker.agent.md").write_text(
        "---\n"
        'name: "GCW: Worker"\n'
        "description: (GCW) Fixture worker agent.\n"
        "model_tier: fast\n"
        "tool_profile: exotic\n"
        "user-invocable: false\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "hologram" in result.stderr and "tool map" in result.stderr


def test_builder_fails_on_unclassified_frontmatter_key(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    (root / "agents" / "worker.agent.md").write_text(
        "---\n"
        'name: "GCW: Worker"\n'
        "description: (GCW) Fixture worker agent.\n"
        "model_tier: fast\n"
        "mystery: 1\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "['mystery']" in result.stderr
    assert "neither" in result.stderr and "documented" in result.stderr


def test_builder_fails_without_the_credits_source(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    (root / "docs" / "en" / "third-party-credits.md").unlink()
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "third-party credits not found" in result.stderr


# ── validator: pass + failure modes ──────────────────────────────────────────


def test_validator_passes(built: Path, dist: Path) -> None:
    result = run_validate(built, dist)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK: dist valid" in result.stdout
    # no pin survives in any build — the user picks the model in the UI
    assert "model pins=0" in result.stdout
    # the tool map has dropped every MCP entry, so the summary reads none
    assert "mcp servers referenced: none" in result.stdout


def test_validator_rejects_unresolvable_tools(built: Path, dist: Path) -> None:
    # a dist tool the GCW→VS Code tool map cannot produce is the starved
    # agent this policy exists to prevent
    target = dist / "plugins" / "gcw" / "agents" / "gcw-alpha.md"
    target.write_text(
        target.read_text(encoding="utf-8").replace(
            "tools: ['read', 'edit']",
            "tools: ['codebase', 'vesma/a', 'todos']",
        ),
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "`vesma/a`" in result.stdout and "`todos`" in result.stdout
    assert "tool map cannot produce" in result.stdout


def test_validator_rejects_unknown_manifest_field(built: Path, dist: Path) -> None:
    manifest = dist / "plugins" / "gcw" / "plugin.json"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace('{\n  "name"', '{\n  "icon": "x.svg",\n  "name"'),
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "icon" in result.stdout


def test_validator_rejects_counter_drift(built: Path, dist: Path) -> None:
    readme = dist / "plugins" / "gcw" / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8").replace("Agents: 3", "Agents: 99"),
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "counters" in result.stdout


def test_validator_rejects_any_model_pin(built: Path, dist: Path) -> None:
    # even the vendor-qualified "(copilot)" form is a finding: the VS Code
    # output never pins a model, in any build (owner directive 2026-12-05)
    target = dist / "plugins" / "gcw" / "agents" / "gcw-pinned.md"
    target.write_text(
        target.read_text(encoding="utf-8").replace(
            "user-invocable: true",
            "user-invocable: true\nmodel: Test GPT (copilot)",
        ),
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "never" in result.stdout and "pins a model" in result.stdout


def test_validator_rejects_a_delegation_body_without_the_adapter_note(built: Path, dist: Path, vp) -> None:
    # the builder appends the note to a delegation-mandating body; a dist
    # body that mandates delegation and lacks it did not come from the build
    target = dist / "plugins" / "gcw" / "agents" / "gcw-pinned.md"
    text = target.read_text(encoding="utf-8")
    assert vp.VSCODE_ADAPTER_NOTE in text            # sanity: the build appended it
    target.write_text(text.replace("\n\n" + vp.VSCODE_ADAPTER_NOTE, ""), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "no VS Code adapter note" in result.stdout


def test_validator_accepts_a_body_without_delegation_wording(built: Path, dist: Path, vp) -> None:
    # the detector's negative side: a body that mandates nothing needs no
    # note — strip pinned's mandate AND the whole note, the dist stays valid
    target = dist / "plugins" / "gcw" / "agents" / "gcw-pinned.md"
    text = target.read_text(encoding="utf-8")
    stripped = text.replace("Delegate review to specialist subagents.\n", "").replace(
        "\n\n" + vp.VSCODE_ADAPTER_NOTE, ""
    )
    assert "subagent" not in stripped.lower()        # sanity: nothing detector-shaped left
    target.write_text(stripped, encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 0, result.stdout + result.stderr


def test_validator_rejects_a_noted_body_with_delegation_capability(built: Path, dist: Path, vp) -> None:
    # the reverse XOR side: the note promises the agent cannot delegate, so a
    # noted body whose tools list grants delegation (the `agent` tool) did not
    # come from the build — the note contradicts the frontmatter
    target = dist / "plugins" / "gcw" / "agents" / "gcw-alpha.md"
    text = target.read_text(encoding="utf-8")
    assert "tools: ['read', 'edit']" in text         # sanity: no `agent` in the emitted list
    target.write_text(
        text.replace(
            "tools: ['read', 'edit']",
            "tools: ['read', 'agent']",
        ).rstrip("\n") + "\n\n" + vp.VSCODE_ADAPTER_NOTE + "\n",
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "carries the VS Code adapter note" in result.stdout
    assert "grants delegation" in result.stdout


def test_validator_rejects_internal_and_undocumented_agent_keys(built: Path, dist: Path) -> None:
    target = dist / "plugins" / "gcw" / "agents" / "gcw-worker.md"
    clean = target.read_text(encoding="utf-8")

    target.write_text(clean.replace("user-invocable: false", "user-invocable: false\ntier: 2"), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "GCW-internal frontmatter key(s) ['tier']" in result.stdout

    target.write_text(clean.replace("user-invocable: false", "user-invocable: false\nmystery: 1"), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "['mystery']" in result.stdout and "neither" in result.stdout

    # an allow-list, not a deny-list: no flag or exemption lifts these two —
    # the findings fire on the same dist however it was built
    target.write_text(clean.replace("user-invocable: false", "user-invocable: false\ntier: 2\nmystery: 1"), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "['tier']" in result.stdout and "['mystery']" in result.stdout


def test_validator_rejects_a_commands_dir(built: Path, dist: Path) -> None:
    # a prompt file shipped as a prompt file reaches no Copilot session
    commands = dist / "plugins" / "gcw" / "commands"
    commands.mkdir()
    (commands / "gcw-alpha.prompt.md").write_text(
        '---\ndescription: "Run it."\n---\n\nBody.\n', encoding="utf-8"
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "commands/ must not ship" in result.stdout and "Local harness" in result.stdout


def test_validator_rejects_a_commands_manifest_key(built: Path, dist: Path) -> None:
    plugin = dist / "plugins" / "gcw"
    manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
    manifest["commands"] = ["./commands"]
    for target in (plugin / "plugin.json", plugin / ".github" / "plugin" / "plugin.json"):
        target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "plugin.json declares ['commands']" in result.stdout


def test_validator_rejects_a_missing_prompt_skill(built: Path, dist: Path) -> None:
    shutil.rmtree(dist / "plugins" / "gcw" / "skills" / "gcw-beta")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "canon prompt gcw-beta.prompt.md has no skill: missing skills/gcw-beta/SKILL.md" in result.stdout


def test_validator_rejects_a_tampered_prompt_skill(built: Path, dist: Path) -> None:
    target = dist / "plugins" / "gcw" / "skills" / "gcw-beta" / "SKILL.md"
    clean = target.read_text(encoding="utf-8")

    # a description swapped by hand: no longer what the canon prompt generates
    target.write_text(clean.replace("Run the gcw-beta", "Run ANY"), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "skills/gcw-beta/SKILL.md is not what the canon prompt gcw-beta.prompt.md generates" in result.stdout

    # argument-hint dropped by hand
    target.write_text(clean.replace('argument-hint: "[target]"\n', ""), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "skills/gcw-beta/SKILL.md is not what the canon prompt" in result.stdout

    # body edited by hand
    target.write_text(clean.replace("Run the gcw-beta fixture workflow.\n", "Run something else.\n"), encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "skills/gcw-beta/SKILL.md is not what the canon prompt" in result.stdout


def test_validator_rejects_a_stranger_skill(built: Path, dist: Path) -> None:
    # neither a canon skill nor a canon prompt: nothing else ships under skills/
    stranger = dist / "plugins" / "gcw" / "skills" / "gcw-stranger"
    stranger.mkdir()
    (stranger / "SKILL.md").write_text('---\nname: gcw-stranger\ndescription: "Who am I?"\n---\n\nbody\n', encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "skill(s) ['gcw-stranger'] are neither a canon skill nor a canon prompt" in result.stdout


def test_validator_rejects_a_non_kebab_skill_dir(built: Path, dist: Path) -> None:
    # VS Code silently fails to load a skill whose name is not plain kebab-case
    skills = dist / "plugins" / "gcw" / "skills"
    skills.joinpath("gcw-alpha").rename(skills / "GCW_Alpha")
    (skills / "GCW_Alpha" / "SKILL.md").write_text(
        "---\nname: GCW_Alpha\ndescription: (GCW) Renamed.\n---\n\nbody\n", encoding="utf-8"
    )
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "skill dir name 'GCW_Alpha' is not plain kebab-case" in result.stdout
    assert "VS Code silently fails to load it" in result.stdout


def test_validator_needs_the_canon_unless_told_otherwise(built: Path, dist: Path) -> None:
    # the slash-skill parity is mandatory: a missing canon tree is a failure…
    missing = run_validate(built, dist, "--src", str(built / "nowhere"))
    assert missing.returncode == 1
    assert "cannot check the slash-skill parity: no canon tree" in missing.stdout
    assert "--no-canon to skip the check explicitly" in missing.stdout

    # …and skipping it is an explicit, reported decision, never a silent one
    explicit = run_validate(built, dist, "--no-canon")
    assert explicit.returncode == 0, explicit.stdout + explicit.stderr
    assert "slash-skill parity NOT checked (--no-canon)" in explicit.stdout
    assert "slash skills=n/a (--no-canon)" in explicit.stdout
    # the env spelling build.sh reads works too
    assert run_validate(built, dist, "--src", str(built)).returncode == 0
    via_env = run_validate(built, dist, env={"GCW_SRC": str(built)})
    assert via_env.returncode == 0, via_env.stdout + via_env.stderr

    # without the canon the README's slash-skill count is not judged…
    readme = dist / "plugins" / "gcw" / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace("Slash skills: 3", "Slash skills: 9"), encoding="utf-8")
    assert run_validate(built, dist, "--no-canon").returncode == 0
    # …but with it, the same README is drift
    assert run_validate(built, dist).returncode == 1


def test_validator_cli_rejects_bad_canon_options(built: Path, dist: Path) -> None:
    assert run_validate(built, dist, "--src").returncode == 2                 # --src without a path
    assert run_validate(built, dist, "--src", str(built), "--no-canon").returncode == 2   # mutually exclusive
    assert run_validate(built, dist, "--nonsense").returncode == 2           # unknown option


def test_validator_rejects_missing_third_party_credits(built: Path, dist: Path) -> None:
    (dist / "plugins" / "gcw" / "docs" / "en" / "third-party-credits.md").unlink()
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "third-party-credits.md" in result.stdout and "license texts" in result.stdout


@pytest.mark.parametrize(
    "needle",
    [
        "See `drafts/canon-unification/design.md` section 6.",
        "The plan lives in drafts/notes/x.md.",
        "see DRAFTS/secrets.md",           # case-insensitive
    ],
)
def test_validator_rejects_drafts_references(built: Path, dist: Path, needle: str) -> None:
    target = dist / "plugins" / "gcw" / "skills" / "skill-a" / "SKILL.md"
    target.write_text(target.read_text(encoding="utf-8") + "\n" + needle + "\n", encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "references an internal draft" in result.stdout
    assert "skills/skill-a/SKILL.md" in result.stdout


@pytest.mark.parametrize(
    "path",
    [
        posix_home("home", "someone", ".copilot", "agents"),           # /home/<user>/…
        posix_home("var", "home", "someone", ".copilot", "skills"),     # /var/home/<user>/…
        "/Users/someone/.copilot/prompts",
        "C:\\Users\\someone\\.copilot",
    ],
)
def test_validator_rejects_absolute_home_paths(built: Path, dist: Path, path: str) -> None:
    target = dist / "plugins" / "gcw" / "agents" / "gcw-worker.md"
    target.write_text(target.read_text(encoding="utf-8") + f"\nDeployed from {path}.\n", encoding="utf-8")
    result = run_validate(built, dist)
    assert result.returncode == 1
    assert "absolute home path" in result.stdout


def test_validator_accepts_tilde_and_placeholder_homes(built: Path, dist: Path) -> None:
    target = dist / "plugins" / "gcw" / "README.md"
    target.write_text(
        target.read_text(encoding="utf-8")
        + "\nFlat copies live in `~/.copilot/agents` and `<user-home>/.copilot/skills`; "
          "`$HOME/.copilot/prompts` stays.\n",
        encoding="utf-8",
    )
    result = run_validate(built, dist)
    assert result.returncode == 0, result.stdout + result.stderr


def dangling_count(stdout: str) -> int:
    """The validator's dangling-reference tally from a run's output (0 if none)."""
    found = re.search(r"dangling repo-relative references: (\d+)", stdout)
    return int(found.group(1)) if found else 0


def test_skill_relative_resources_are_not_dangling(built: Path, dist: Path) -> None:
    skill = dist / "plugins" / "gcw" / "skills" / "skill-a"
    baseline = dangling_count(run_validate(built, dist, "--report-links").stdout)

    (skill / "templates").mkdir()
    (skill / "templates" / "tpl-x.md").write_text(
        "---\nsource_template: templates/tpl-x.md\n---\nfill me\n", encoding="utf-8"
    )
    skill_md = skill / "SKILL.md"
    skill_md.write_text(
        skill_md.read_text(encoding="utf-8") + "\nPick `templates/tpl-x.md`.\n",
        encoding="utf-8",
    )
    result = run_validate(built, dist, "--report-links")
    assert result.returncode == 0, result.stdout + result.stderr
    # cited from SKILL.md (relative to the skill root) and from a bundled file
    # (provenance field, same base) — the documented form, nothing to report
    assert dangling_count(result.stdout) == baseline
    assert "tpl-x.md" not in result.stdout

    # the same citation with the bundled file gone IS dangling, and reported
    (skill / "templates" / "tpl-x.md").unlink()
    result = run_validate(built, dist, "--report-links")
    assert result.returncode == 0, result.stdout + result.stderr     # a note, never a FAIL
    assert dangling_count(result.stdout) == baseline + 1
    assert "[dangling] plugins/gcw/skills/skill-a/SKILL.md -> templates/tpl-x.md" in result.stdout


@pytest.mark.parametrize(
    ("needle", "token"),
    [
        ("Add it to `plugins//plugin.json`.", "plugins//plugin.json"),
        ("Copy it to `plugins//skills//SKILL.md`.", "plugins//skills//SKILL.md"),
        ("Vendored under `plugins//skills/`.", "plugins//skills/"),
        ("Canonical copy: `.github/skills//SKILL.md`.", ".github/skills//SKILL.md"),
        ("Install into `~/.copilot/skills//`.", "~/.copilot/skills//"),
        ("Reads `extension-root/skills//SKILL.md`.", "extension-root/skills//SKILL.md"),
        ("Registry: `~/.copilot/plugins//...`.", "~/.copilot/plugins//..."),
    ],
)
def test_validator_rejects_mangled_path_placeholders(built: Path, dist: Path, needle: str, token: str) -> None:
    # every shape the sanitizer left behind in the canon — the three that the
    # repo-path pattern never saw included: no `<name>` may ship as `//`
    def dangling_lines(stdout: str) -> int:
        return stdout.count("  [dangling] ")     # --report-links rows (the tally line prints on OK only)

    baseline = dangling_lines(run_validate(built, dist, "--report-links").stdout)
    target = dist / "plugins" / "gcw" / "skills" / "skill-a" / "SKILL.md"
    target.write_text(target.read_text(encoding="utf-8") + "\n" + needle + "\n", encoding="utf-8")
    result = run_validate(built, dist, "--report-links")
    assert result.returncode == 1
    assert "mangled path placeholder" in result.stdout and "restore the generic form" in result.stdout
    assert f"[mangled] plugins/gcw/skills/skill-a/SKILL.md -> {token}" in result.stdout
    assert dangling_lines(result.stdout) == baseline         # its own bucket, not "dangling"


def test_validator_accepts_generic_placeholders_and_code(built: Path, dist: Path) -> None:
    # the restored generic forms, a JS comment, a floor division and a sed
    # expression are not paths with an empty segment
    target = dist / "plugins" / "gcw" / "skills" / "skill-a" / "SKILL.md"
    target.write_text(
        target.read_text(encoding="utf-8")
        + "\nAdd it to `plugins/<plugin>/plugin.json`, vendored under `plugins/<plugin>/skills/<name>/`,"
          " canonical at `.github/skills/<name>/SKILL.md`, home copy in `~/.copilot/skills/<name>/`.\n\n"
        + "```js\n// a comment\nconst n = size // 2;\n```\n\n"
        + "Names only: `env | sed 's/=.*//' | sort`; see <https://code.visualstudio.com/docs/agents>.\n",
        encoding="utf-8",
    )
    result = run_validate(built, dist, "--report-links")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[mangled]" not in result.stdout and "mangled path" not in result.stdout


def test_validator_usage_error(built: Path, dist: Path) -> None:
    result = run_validate(built, dist, "another-dist")
    assert result.returncode == 2
    assert "usage:" in result.stderr


# ── portability policy helpers (the single definition both sides share) ──────


@pytest.fixture()
def vp():
    return load_module("gcw_vscode_validate_unit", INTEGRATION_DIR / "validate.py")


@pytest.mark.parametrize(
    "model_block",
    [
        "model:",                                   # empty
        "model: []",                                # empty list
        "model: null", "model: ~",
        "model: 123", "model: true", "model: 1.5",  # untyped scalars
        "model: X (copilot)",                       # the portable form is no exception
        "model: 'X (copilot)'  # explicit pin: trailing comment",
        'model: "X (copilot)"',
        "model: ['A (copilot)', \"B (copilot)\"]",
        "model: X(copilot)",                        # no space: not the documented form either
        "model: X (ollama-cloud)", "model: 'GLM 5.3 Flash (ollama-cloud)'",
        "model: ['A (copilot)', 'B (vendor)']",     # one stray entry spoils the list
        "model: ['A (copilot)', 123]",
        "model:\n  - A (copilot)\n  - B (vendor)",
        "model: >\n  A (copilot)",                  # a block scalar is not a pin the rule can read
        "model: *pin",
    ],
)
def test_every_model_form_is_a_finding(vp, model_block: str) -> None:
    """The VS Code output never pins a model — every YAML shape GCW writes,
    portable form included, is exactly one finding (owner directive
    2026-12-05: a pin outside VS Code's picker silently becomes the default
    model)."""
    text = f"---\nname: x\ndescription: y\n{model_block}\n---\n\nbody\n"
    assert len(vp.agent_frontmatter_findings("a.md", text)) == 1


def test_an_empty_list_entry_still_pins(vp) -> None:
    # `['A (copilot)', '']`: the parser reads the one named model — but the
    # key itself is the finding now, named model or not
    text = "---\nname: x\nmodel: ['A (copilot)', '']\n---\n"
    assert vp.model_entries("['A (copilot)', '']", []) == ["A (copilot)"]
    assert len(vp.agent_frontmatter_findings("a.md", text)) == 1


@pytest.mark.parametrize(
    "model_block",
    [
        "model: Test Model X (vendor)",
        "model: X (copilot)",
        "model: X (Copilot)",                       # the reference spelled the tag in either case
        "model: ['A (copilot)', \"B (copilot)\"]",
        "model:\n  - 'A (copilot)'\n  - \"B (Copilot)\"",
    ],
)
def test_builder_drops_every_pin_form(tmp_path: Path, model_block: str) -> None:
    """Every pin the engine translator can resolve, in every YAML shape GCW
    writes, is dropped — the dist carries no `model:` key, and the validator
    passes it."""
    root = make_fixture(tmp_path)
    (root / "agents" / "pinned.agent.md").write_text(
        "---\n"
        'name: "GCW: Pinned"\n'
        "description: (GCW) Fixture agent with a portable model pin.\n"
        f"{model_block}\n"
        "user-invocable: true\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "pin-dist")
    assert result.returncode == 0, result.stderr + result.stdout
    shipped = frontmatter_of(agent(tmp_path / "pin-dist", "gcw-pinned.md"))
    assert "model:" not in shipped                         # dropped in every build
    check = run_validate(root, tmp_path / "pin-dist")
    assert check.returncode == 0, check.stdout + check.stderr


def test_real_canon_build_maps_tools_and_drops_all_pins(tmp_path: Path) -> None:
    """The default build of the REAL canon: every pin dropped, every tools
    list mapped to VS Code names, delegation bodies adapted, no prompt file
    shipped — and the validator agrees end to end."""
    out = tmp_path / "dist"
    # the default build: the source tree does not come from the desk
    run_env = {k: v for k, v in os.environ.items() if k != "GCW_SRC"}
    result = subprocess.run(
        ["bash", str(INTEGRATION_DIR / "build.sh")],
        env={**run_env, "GCW_PLUGIN_OUT": str(out)}, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "model pins dropped=61" in result.stdout      # every canon pin dropped (61 agents since the 2026-12-29 P8 roster wave +7)
    assert "tools lists remapped=61" in result.stdout    # every agent carries a tools list
    # pinned exactly: the note targets only agents whose shipped list lacks the
    # `agent` tool — the orchestrators delegate natively and take none
    # 10 -> 13 (2026-12-28 dev-org wave line B, CR-088): +4 language-developer
    # leaves on implementer-backend (no `agent` — mechanical anti-relay),
    # -1 SSE moved to implementer (gains the dispatch grant);
    # 13 -> 20 (2026-12-29 P8 roster wave): +6 language leaves + the
    # fullstack-integrator, all on implementer-backend without `agent`
    assert "delegation bodies adapted=20" in result.stdout
    plugin = out / "plugins" / "gcw"
    vp = load_module("gcw_vscode_validate_real", INTEGRATION_DIR / "validate.py")
    agents = sorted((plugin / "agents").glob("*.md"))
    assert len(agents) > 40
    for f in agents:
        text = f.read_text(encoding="utf-8")
        assert vp.agent_frontmatter_findings(f.name, text) == [], f.name
        # every shipped tool is a name the map can produce or pass through
        split = vp.split_frontmatter(text)
        assert split is not None, f.name
        for key, lines in vp.frontmatter_entries(split[0]):
            if key == "tools":
                head = re.match(r"^tools:(.*)$", lines[0]).group(1)
                for tool in vp.tools_entries(head, lines[1:]):
                    assert tool in vp.VSCODE_KNOWN_TOOLS, (f.name, tool)
                    assert tool not in {
                        "codebase", "findFiles", "grep", "usages", "fetch", "runCommands",
                        "runTasks", "editFiles", "openSimpleBrowser", "changes",
                        "terminalLastCommand", "problems",
                    }, (f.name, tool)   # no retired-grammar name anywhere (card 501e416c)
    assert vp.count_model_pins(plugin) == 0            # the canon pins nothing any more
    assert not (plugin / "commands").exists()
    tech_lead = (plugin / "agents" / "gcw-tech-lead.md").read_text(encoding="utf-8")
    # the orchestrator profile emits the current-grammar aliases; the built-in
    # `agent` tool carries delegation natively (2026-12-17 rewrite)
    assert "'agent'" in tech_lead and "'read'" in tech_lead and "'execute'" in tech_lead
    assert "'todo'" in tech_lead and "'browser/openBrowserPage'" in tech_lead
    # its body mandates delegation, but it delegates through the `agent` tool —
    # no with-you note on an agent that can delegate (the 2026-12-05 map noted
    # every delegation body; the note now targets agents without the tool)
    assert vp.VSCODE_ADAPTER_NOTE not in tech_lead
    assert vp.canon_prompts(REPO_ROOT) and all(
        (plugin / "skills" / name / "SKILL.md").is_file() for name in vp.canon_prompts(REPO_ROOT)
    )
    check = subprocess.run(
        [sys.executable, str(INTEGRATION_DIR / "validate.py"), str(out), "--src", str(REPO_ROOT)],
        capture_output=True, text=True, timeout=120,
    )
    assert check.returncode == 0, check.stdout + check.stderr


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("`plugins//plugin.json`", ["plugins//plugin.json"]),
        ("`plugins//skills//SKILL.md`", ["plugins//skills//SKILL.md"]),
        ("`plugins//skills//`", ["plugins//skills//"]),
        ("`.github/skills//SKILL.md`", [".github/skills//SKILL.md"]),
        ("`~/.copilot/skills//SKILL.md`", ["~/.copilot/skills//SKILL.md"]),
        ("`~/.copilot/skills//`", ["~/.copilot/skills//"]),
        ("`extension-root/skills//SKILL.md`", ["extension-root/skills//SKILL.md"]),
        ("`diff -rq .github/skills/ plugins//skills/`", ["plugins//skills/"]),
        ("`~/.copilot/installed-plugins/_local//plugin.json`", ["~/.copilot/installed-plugins/_local//plugin.json"]),
        ("// eslint-disable-next-line no-unused-vars", []),
        ("`//nolint:gosec // G101: fixture`", []),
        ("`// @ts-ignore`", []), ("`///`doc comments", []),
        ("env | sed 's/=.*//' | sort", []), ("sed 's/=$//'", []),
        ("sed 's/name: //; s/^\"//; s/\"$//'", []),
        ("const n = size // 2; x = a//b", []),
        ("<https://code.visualstudio.com/docs/agents/reference>", []),
        ("`plugins/<plugin>/plugin.json`, `plugins/<plugin>/skills/<name>/`", []),
        ("`~/.copilot/skills/<name>/SKILL.md`, `plugins/*/prompts/gcw-*.prompt.md`", []),
        ("GCW/zcode and/or", []),
    ],
)
def test_mangled_paths_detector(vp, text: str, expected: list[str]) -> None:
    assert vp.mangled_paths(text) == expected


PROMPT = (
    "---\n"
    'description: "Run the {name} workflow: now."\n'
    'argument-hint: "[target | mode]"\n'
    "---\n\n"
    "# /{name}\n\n"
    "Run the {name} workflow.\n"
    "- step\n"
)


def test_prompt_skill_is_the_prompt_behind_a_generated_name(vp) -> None:
    text = PROMPT.format(name="gcw-x")
    assert vp.prompt_skill("gcw-x", text) == (
        "---\n"
        "name: gcw-x\n"
        'description: "Run the gcw-x workflow: now."\n'
        'argument-hint: "[target | mode]"\n'
        "---\n\n"
        "# /gcw-x\n\n"
        "Run the gcw-x workflow.\n"
        "- step\n"
    )
    # the values, read back as text
    assert vp.prompt_scalars("gcw-x", text) == {
        "description": "Run the gcw-x workflow: now.", "argument-hint": "[target | mode]"
    }
    # without the hint: none carried, none invented
    no_hint = "---\ndescription: Run it.\n---\n\nBody.\n"
    assert vp.prompt_skill("gcw-x", no_hint) == "---\nname: gcw-x\ndescription: Run it.\n---\n\nBody.\n"
    # a folded block description is valid YAML and travels as it is
    folded = "---\ndescription: >\n  Run it\n  and report.\n---\n\nBody.\n"
    assert vp.prompt_skill("gcw-x", folded) == folded.replace("---\n", "---\nname: gcw-x\n", 1)
    assert vp.prompt_scalars("gcw-x", folded) == {"description": "Run it and report."}


@pytest.mark.parametrize(
    ("name", "text", "reason"),
    [
        ("GCW_X", PROMPT.format(name="GCW_X"), "not plain kebab-case"),
        ("gcw-x.y", PROMPT.format(name="gcw-x.y"), "not plain kebab-case"),
        ("gcw/x", PROMPT.format(name="gcw/x"), "not plain kebab-case"),
        ("gcw-" + "a" * 61, PROMPT.format(name="x"), "not plain kebab-case"),
        ("gcw-x", "# /gcw-x\n\nBody.\n", "no frontmatter"),
        ("gcw-x", "---\nargument-hint: \"[x]\"\n---\n\nBody.\n", "no frontmatter `description`"),
        ("gcw-x", "---\ndescription:\n---\n\nBody.\n", "an empty `description`"),
        ("gcw-x", "---\ndescription: \"\"\n---\n\nBody.\n", "an empty `description`"),
        ("gcw-x", '---\ndescription: "Run it."\nargument-hint: ""\n---\n\nBody.\n', "an empty `argument-hint`"),
        ("gcw-x", '---\ndescription: "Run it."\n---\n\n', "an empty body"),
        ("gcw-x", '---\ndescription: "Run it."\n---\n', "an empty body"),
        ("gcw-x", "---\ndescription: Run it: now\n---\n\nBody.\n", "quote the value"),
        ("gcw-x", "---\ndescription: Run it #now\n---\n\nBody.\n", "quote the value"),
        ("gcw-x", "---\ndescription: [bracketed]\n---\n\nBody.\n", "quote the value"),
        ("gcw-x", "---\ndescription: Run the\n  whole thing\n---\n\nBody.\n", "cannot span lines"),
        ("gcw-x", "---\ndescription: Run it.\nmodel: Private (vendor)\n---\n\nBody.\n", "['model']"),
        ("gcw-x", "---\ndescription: Run it.\nagent: GCW: X\n---\n\nBody.\n", "['agent']"),
        ("gcw-x", "---\ndescription: Run it.\ntools: ['read']\n---\n\nBody.\n", "['tools']"),
        ("gcw-x", "---\ndescription: Run it.\ndescription: Again.\n---\n\nBody.\n", "duplicate frontmatter key `description`"),
        ("gcw-x", "---\nname: other\ndescription: Run it.\n---\n\nBody.\n", "declares `name:` 'other'"),
        ("gcw-x", "---\nstray text\ndescription: Run it.\n---\n\nBody.\n", "text before the first frontmatter key"),
        ("gcw-x", "---\ndescription: " + "x" * 1025 + "\n---\n\nBody.\n", "the limit is 1024"),
    ],
)
def test_prompt_skill_refuses_what_vs_code_would_skip_or_misread(vp, name: str, text: str, reason: str) -> None:
    with pytest.raises(vp.PromptSkillError, match=re.escape(reason)):
        vp.prompt_skill(name, text)


def test_prompt_skill_keeps_the_canon_comment_shapes(vp) -> None:
    # comments and a trailing `# …` travel as written; only the values are read
    text = (
        "---\n"
        "# why this prompt exists\n"
        'description: "Run it." # the picker text\n'
        "argument-hint: '[x]'\n"
        "\n"
        "---\n\nBody.\n"
    )
    out = vp.prompt_skill("gcw-x", text)
    assert out == (
        "---\nname: gcw-x\n"
        '# why this prompt exists\ndescription: "Run it." # the picker text\nargument-hint: \'[x]\'\n'
        "---\n\nBody.\n"
    )
    assert vp.prompt_scalars("gcw-x", text) == {"description": "Run it.", "argument-hint": "[x]"}
    # a `name` equal to the stem is replaced by the generated one: same text
    assert vp.prompt_skill("gcw-x", "---\nname: gcw-x\ndescription: Run it.\n---\n\nBody.\n") == \
        "---\nname: gcw-x\ndescription: Run it.\n---\n\nBody.\n"


def test_real_canon_prompts_all_become_skills_without_collisions() -> None:
    """The real canon: nine prompts, plain kebab-case stems, no stem shared
    with a canon skill, every one convertible."""
    vp = load_module("gcw_vscode_validate_canon", INTEGRATION_DIR / "validate.py")
    prompts = vp.canon_prompts(REPO_ROOT)
    skills = vp.canon_skill_names(REPO_ROOT)
    assert len(prompts) == 9 and len(skills) == 129  # 128 minus session-mnemos-integration, folded away by the vesma rename (ADR-0038); cascade-review joins the canon in CR-052; +2 ECC wave skills silent-failure-hunt + oss-release-sanitization (#116-#121, ADR-0039, owner roster 2026-12-05); +1 spec-mining (ECC F2-c, wave #2 2026-12-10); +1 test-integrity (CR-087, test-integrity canon wave, v0.57.0); +1 dev-self-check (dev-org wave line B, CR-089, 2026-12-28) — 129 on the rebase onto landed line A
    assert not set(prompts) & skills
    assert all(vp.SKILL_NAME_RE.fullmatch(name) and len(name) <= vp.SKILL_NAME_MAX for name in skills)
    for name, copies in prompts.items():
        text = vp.expected_prompt_skill(REPO_ROOT, name, copies)
        assert text.startswith(f"---\nname: {name}\n")
        assert vp.prompt_scalars(name, copies[0].read_text(encoding="utf-8"))["description"]
    # the canon keeps no prompt outside the gcw-* stem pattern the build globs
    assert len(list(REPO_ROOT.glob(vp.CANON_PROMPT_GLOB))) == len(prompts)


@pytest.mark.parametrize(
    ("head", "continuation", "expected"),
    [
        ("Test Model X (vendor)", [], ["Test Model X (vendor)"]),
        ('"GLM 5.3 Flash (ollama-cloud)" # explicit pin: trailing comment', [], ["GLM 5.3 Flash (ollama-cloud)"]),
        ("", ["  - 'A (copilot)'", "  - \"B (Copilot)\""], ["A (copilot)", "B (Copilot)"]),
        ("['A (copilot)', 'B (copilot)']", [], ["A (copilot)", "B (copilot)"]),
        ("[", ["  'A (copilot)',", "  'B (copilot)',", "]"], ["A (copilot)", "B (copilot)"]),
        ("['A, junior (copilot)', 'B (copilot)']", [], ["A, junior (copilot)", "B (copilot)"]),
        ("", [], []),
    ],
)
def test_model_entries_shapes(vp, head, continuation, expected) -> None:
    assert vp.model_entries(head, continuation) == expected


def test_tool_map_policy(vp) -> None:
    """The GCW→VS Code tool map: one table, every shipped name accounted for.

    The current Copilot grammar (custom-agent-file-reference, read 2026-12-17):
    built-in aliases execute/read/edit/search/agent/web/todo, qualified
    client-tool references browser/<tool>/notebook/<tool>/vscode/<tool>,
    extension tools <extensionId>/<tool>. The 2026-12-05 legacy names
    (codebase, findFiles, editFiles, runCommands, openSimpleBrowser, fetch,
    …) are silently ignored by current VS Code — none may survive.
    """
    assert vp.VSCODE_TOOL_MAP["read"] == ("read",)
    assert vp.VSCODE_TOOL_MAP["search"] == ("search",)
    assert vp.VSCODE_TOOL_MAP["edit"] == ("edit",)
    assert vp.VSCODE_TOOL_MAP["execute"] == ("execute",)
    assert vp.VSCODE_TOOL_MAP["web"] == ("web",)
    assert vp.VSCODE_TOOL_MAP["todos"] == ("todo",)       # the alias is singular
    assert vp.VSCODE_TOOL_MAP["agent"] == ("agent",)      # delegation is first-class now
    assert vp.VSCODE_TOOL_MAP["browser"] == (
        "browser/openBrowserPage", "browser/navigatePage", "browser/readPage",
        "browser/screenshotPage",
    )
    # extension families: bare registration names in, qualified references out
    assert vp.VSCODE_TOOL_MAP["getPythonEnvironmentInfo"] == (
        "ms-python.python/getPythonEnvironmentInfo",
    )
    assert vp.VSCODE_TOOL_MAP["configureNotebook"] == ("ms-toolsai.jupyter/configureNotebook",)
    # the container config tool: verified in the vscode-containers monorepo's
    # nested manifest (extensions/vscode-containers/package.json,
    # toolReferenceName containerToolsConfig, canBeReferencedInPrompt true)
    assert vp.VSCODE_TOOL_MAP["containerToolsConfig"] == (
        "ms-azuretools.vscode-containers/containerToolsConfig",
    )
    assert set(vp.VSCODE_TOOL_MAP) == {
        "read", "search", "edit", "execute", "web", "todos", "agent", "browser",
        "getPythonEnvironmentInfo", "getPythonExecutableCommand", "installPythonPackage",
        "configurePythonEnvironment", "configureNotebook", "installNotebookPackages",
        "listNotebookPackages", "containerToolsConfig",
    }
    # honest drops: no doc-verified current-grammar reference exists
    assert vp.VSCODE_TOOL_DROPS == {
        "vscode",
        "dbclient-executeQuery", "dbclient-getDatabases", "dbclient-getTables",
    }
    assert vp.VSCODE_TOOL_APPEND == ()   # nothing appended: the legacy trio has no verified form
    assert vp.VSCODE_TOOL_PASSTHROUGH == set()
    # every emitted name is the current grammar's vocabulary: no retired name
    # anywhere in the map's output
    produced = {name for names in vp.VSCODE_TOOL_MAP.values() for name in names}
    assert not (produced & {
        "codebase", "findFiles", "grep", "usages", "fetch", "runCommands",
        "runTasks", "editFiles", "openSimpleBrowser", "changes",
        "terminalLastCommand", "problems",
    })
    # the known set is exactly what the map produces plus the pass-through
    assert vp.VSCODE_KNOWN_TOOLS == (
        produced | set(vp.VSCODE_TOOL_APPEND) | set(vp.VSCODE_TOOL_PASSTHROUGH)
    )
    assert "tier" in vp.GCW_INTERNAL_AGENT_KEYS and "tier" not in vp.DOCUMENTED_AGENT_KEYS
    for documented in ("name", "description", "tools", "model", "user-invocable", "argument-hint", "agents", "handoffs"):
        assert documented in vp.DOCUMENTED_AGENT_KEYS


def test_vscode_tools_maps_dedupes_and_appends(vp) -> None:
    # order-preserving, deduplicated, nothing appended
    assert vp.vscode_tools(["read", "edit"], agent="a") == ["read", "edit"]
    # read then search dedupe to the same alias once (first occurrence wins)
    assert vp.vscode_tools(["read", "search"], agent="a") == ["read", "search"]
    # todos → the singular alias; the browser grant expands to the doc's
    # open/navigate/read/verify quartet
    assert vp.vscode_tools(["todos", "browser"], agent="a") == [
        "todo", "browser/openBrowserPage", "browser/navigatePage",
        "browser/readPage", "browser/screenshotPage",
    ]
    # drops (no verified reference) and MCP entries vanish; extension
    # registration names qualify to <extensionId>/<tool> (order-preserving)
    assert vp.vscode_tools(
        ["vscode", "dbclient-executeQuery", "containerToolsConfig", "vesma/*", "getPythonEnvironmentInfo"],
        agent="a",
    ) == [
        "ms-azuretools.vscode-containers/containerToolsConfig",
        "ms-python.python/getPythonEnvironmentInfo",
    ]
    # an empty source list maps to an empty list — but an agent with no
    # tools key never reaches this function (the builder leaves it untouched)
    assert vp.vscode_tools([], agent="a") == []


def test_vscode_tools_refuses_an_unclassified_tool(vp) -> None:
    # the engine's fail-closed refusal type (the CLI prints it with the
    # [vscode-plugin] prefix and exits 1)
    with pytest.raises(vp.BuildRefused) as excinfo:
        vp.vscode_tools(["read", "hologram"], agent="weird.agent.md")
    assert "hologram" in str(excinfo.value) and "tool map" in str(excinfo.value)
    assert "tier" in vp.GCW_INTERNAL_AGENT_KEYS and "tier" not in vp.DOCUMENTED_AGENT_KEYS
    assert "version" in vp.GCW_INTERNAL_AGENT_KEYS and "version" not in vp.DOCUMENTED_AGENT_KEYS  # the cascade passport key (CR-052)
    for documented in ("name", "description", "tools", "model", "user-invocable", "argument-hint", "agents", "handoffs"):
        assert documented in vp.DOCUMENTED_AGENT_KEYS


def test_frontmatter_entries_roundtrip_and_drop(vp) -> None:
    fm = 'name: "GCW: X"\ndescription: long text\nmodel:\n  - A\n  - B\ntier: 1\nuser-invocable: true\n'
    entries = vp.frontmatter_entries(fm)
    assert [key for key, _ in entries] == ["name", "description", "model", "tier", "user-invocable"]
    assert vp.join_frontmatter(entries) == fm                                   # lossless
    kept = [(key, lines) for key, lines in entries if key != "tier"]
    assert vp.join_frontmatter(kept) == (
        'name: "GCW: X"\ndescription: long text\nmodel:\n  - A\n  - B\nuser-invocable: true\n'
    )


def test_agent_frontmatter_findings_empty_for_clean_agents(vp) -> None:
    clean = "---\nname: x\ndescription: y\nuser-invocable: true\n---\n\nbody\n"
    assert vp.agent_frontmatter_findings("a.md", clean) == []
    with_known_tools = "---\nname: x\ndescription: y\ntools: ['read', 'todo', 'browser/readPage']\n---\n\nbody\n"
    assert vp.agent_frontmatter_findings("a.md", with_known_tools) == []
    pinned = "---\nname: x\nmodel: Private (vendor)\n---\n"
    assert len(vp.agent_frontmatter_findings("a.md", pinned)) == 1
    unknown_tool = "---\nname: x\ntools: ['read', 'vesma/a']\n---\n"
    assert len(vp.agent_frontmatter_findings("a.md", unknown_tool)) == 1
    assert "tool map cannot produce" in vp.agent_frontmatter_findings("a.md", unknown_tool)[0]
    # retired-grammar names in a dist file are findings, exactly like any
    # other name the map cannot produce (card 501e416c)
    legacy = "---\nname: x\ntools: ['codebase', 'editFiles']\n---\n"
    findings = vp.agent_frontmatter_findings("a.md", legacy)
    assert len(findings) == 2
    assert "`codebase`" in findings[0] and "`editFiles`" in findings[1]


# ── build --check: drift gate ────────────────────────────────────────────────


def test_check_mode_passes_when_fresh(built: Path, dist: Path) -> None:
    result = run_build(built, dist, "--check")
    assert result.returncode == 0, result.stderr + result.stdout
    assert "dist/ is fresh" in result.stdout


def test_check_mode_detects_drift(built: Path, dist: Path) -> None:
    worker = dist / "plugins" / "gcw" / "agents" / "gcw-worker.md"
    worker.write_text(worker.read_text(encoding="utf-8") + "\ndrift\n", encoding="utf-8")
    result = run_build(built, dist, "--check")
    assert result.returncode == 1
    assert "stale" in result.stdout + result.stderr


# ── translation guard: explicit model + model_tier must fail the build ───────


def test_builder_fails_when_gcw_keys_survive(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    # explicit `model:` wins in the engine translator, so `model_tier:` stays
    # in the frontmatter — the builder must refuse to ship that to VS Code.
    (root / "agents" / "worker.agent.md").write_text(
        "---\n"
        'name: "GCW: Worker"\n'
        "description: (GCW) Fixture worker agent.\n"
        "model: Pinned Model (vendor)\n"
        "model_tier: fast\n"
        "user-invocable: false\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "model_tier" in result.stderr


# ── dedup divergence guards: same-name canon copies must be byte-identical ──


def test_builder_rejects_divergent_skill_copies(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    divergent = root / "plugins" / "gcw-dept2" / "skills" / "skill-b" / "SKILL.md"
    divergent.write_text(
        "---\nname: skill-b\ndescription: (GCW) DRIFTED copy of the shared skill.\n---\n\nother body\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "skill 'skill-b' diverges" in result.stderr


def test_builder_rejects_divergent_prompt_copies(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    dept2_prompts = root / "plugins" / "gcw-dept2" / "prompts"
    dept2_prompts.mkdir(parents=True)
    (dept2_prompts / "gcw-alpha.prompt.md").write_text(
        "---\ndescription: \"DRIFTED copy of the same-name prompt.\"\n---\n\n# /gcw-alpha\n\nother\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "prompt gcw-alpha.prompt.md diverges between canon copies" in result.stderr
    assert "gcw-dept1" in result.stderr and "gcw-dept2" in result.stderr


def test_builder_accepts_identical_duplicate_copies(built: Path, dist: Path) -> None:
    # the base fixture already carries byte-identical skill-b in two
    # departments — the happy path must keep shipping it exactly once
    skills = sorted(p.name for p in (dist / "plugins" / "gcw" / "skills").iterdir() if p.is_dir())
    assert skills.count("skill-b") == 1


def test_builder_accepts_identical_duplicate_prompts(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    dept2_prompts = root / "plugins" / "gcw-dept2" / "prompts"
    dept2_prompts.mkdir(parents=True)
    src = root / "plugins" / "gcw-dept1" / "prompts" / "gcw-alpha.prompt.md"
    shutil.copy2(src, dept2_prompts / src.name)
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 0, result.stderr + result.stdout
    assert "slash skills: 3" in result.stdout                   # one skill, not two


# ── canon prompts → skills: what the build refuses ───────────────────────────

PROMPT_OK = "---\ndescription: \"Run it.\"\nargument-hint: \"[x]\"\n---\n\n# /gcw-beta\n\nBody.\n"


@pytest.mark.parametrize(
    ("prompt_text", "reason"),
    [
        ("# /gcw-beta\n\nBody.\n", "no frontmatter"),
        ("---\nargument-hint: \"[x]\"\n---\n\nBody.\n", "no frontmatter `description`"),
        ("---\ndescription: Run it: now\n---\n\nBody.\n", "quote the value"),
        ("---\ndescription: \"Run it.\"\n---\n\n", "an empty body"),
        # a prompt file also takes model / agent / tools: a pin placed there
        # must not reach a public plugin past the agent policy
        ("---\ndescription: \"Run it.\"\nmodel: Private (vendor)\n---\n\nBody.\n", "['model']"),
        ("---\ndescription: \"Run it.\"\nmodel: X (copilot)\n---\n\nBody.\n", "['model']"),
    ],
)
def test_builder_refuses_a_prompt_that_cannot_be_a_skill(tmp_path: Path, prompt_text: str, reason: str) -> None:
    root = make_fixture(tmp_path)
    (root / "plugins" / "gcw-dept1" / "prompts" / "gcw-beta.prompt.md").write_text(prompt_text, encoding="utf-8")
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "prompt gcw-beta" in result.stderr and reason in result.stderr
    # a refusal leaves no half-true skill behind
    assert not (tmp_path / "dist" / "plugins" / "gcw" / "skills" / "gcw-beta").exists()


def test_builder_refuses_a_prompt_stem_that_is_not_a_skill_name(tmp_path: Path) -> None:
    # VS Code silently fails to load a skill whose name is not plain kebab-case
    root = make_fixture(tmp_path)
    (root / "plugins" / "gcw-dept1" / "prompts" / "gcw-Beta2.prompt.md").write_text(PROMPT_OK, encoding="utf-8")
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "prompt skill name 'gcw-Beta2' is not plain kebab-case" in result.stderr
    assert "silently" in result.stderr


def test_builder_refuses_a_prompt_that_collides_with_a_skill(tmp_path: Path) -> None:
    # VS Code keeps one skill per name and silently drops the other
    root = make_fixture(tmp_path)
    colliding = root / "plugins" / "gcw-dept2" / "skills" / "gcw-alpha"
    colliding.mkdir(parents=True)
    (colliding / "SKILL.md").write_text(
        "---\nname: gcw-alpha\ndescription: (GCW) A skill with a prompt's name.\n---\n\nbody\n",
        encoding="utf-8",
    )
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "prompt(s) ['gcw-alpha'] share a name with a canon skill" in result.stderr
    assert "rename one of them in the canon" in result.stderr


def test_builder_fails_without_prompts(tmp_path: Path) -> None:
    # a canon with no prompts at all builds nothing slash-shaped silently
    root = make_fixture(tmp_path)
    for f in (root / "plugins" / "gcw-dept1" / "prompts").glob("*.prompt.md"):
        f.unlink()
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "no gcw-*.prompt.md found under" in result.stderr
    # S2a-v1 (2026-12-04): the builder is pure (tree in memory) and the
    # materialization is atomic — a refused build leaves NO partial dist
    # behind. The refusal message above still proves the death happened at
    # the prompts stage, i.e. after the skills collection passed its own
    # guards; the old pipeline proved the same by leaving the copied skills
    # on disk, which was an accident of its incremental writes.
    assert not (tmp_path / "dist").exists()


# ── canon completeness: skill dir without SKILL.md kills the build ───────────


def test_builder_rejects_skill_dir_without_skill_md(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    broken = root / "plugins" / "gcw-dept1" / "skills" / "broken-skill"
    broken.mkdir()
    (broken / "references").mkdir()
    (broken / "references" / "notes.md").write_text("stray file\n", encoding="utf-8")
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 1
    assert "without SKILL.md" in result.stderr
    assert "broken-skill" in result.stderr


# ── output-path safety: rm -rf must never be able to eat the canon ───────────


@pytest.mark.parametrize(
    ("out_rel", "reason"),
    [
        ("canon/plugins", "inside the source tree"),  # inside SRC, not the dist slot
        ("canon", "the source tree, the integration dir, or the filesystem root"),  # OUT == SRC root
        (".", "parent of the source tree"),           # OUT is a parent of SRC
    ],
)
def test_out_guard_refuses_unsafe_paths(tmp_path: Path, out_rel: str, reason: str) -> None:
    root = make_fixture(tmp_path)
    result = run_build(root, (tmp_path / out_rel).resolve())
    assert result.returncode == 1, result.stdout + result.stderr
    assert "refusing GCW_PLUGIN_OUT" in result.stderr
    assert reason in result.stderr
    # the guard must fire BEFORE any rm -rf — the canon tree must survive
    assert (root / "agents").is_dir()
    assert (root / "plugins" / "gcw-dept1" / "skills" / "skill-a" / "SKILL.md").is_file()


def test_out_guard_accepts_outside_dist(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = run_build(root, tmp_path / "dist")
    assert result.returncode == 0, result.stderr + result.stdout


# ── the plugin-rules probe: a consistent local marketplace, never published ──


def run_probe(root: Path, out: Path | None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if out is not None:
        env["GCW_PLUGIN_PROBE_OUT"] = str(out)
    else:
        env.pop("GCW_PLUGIN_PROBE_OUT", None)
    return subprocess.run(
        [sys.executable, str(root / "integrations" / "vscode-plugin" / "probe_rules.py")],
        capture_output=True, text=True, env=env, timeout=120,
    )


def test_probe_builds_a_consistent_marketplace(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    out = tmp_path / "probe"
    result = run_probe(root, out)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 plugins, 6 rule files" in result.stdout
    assert "GCW PROBE: list rule tokens" in result.stdout

    index = json.loads((out / ".github" / "plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert index["name"] == "gcw-rules-probe"
    assert index["metadata"]["pluginRoot"] == "./plugins"
    assert sorted(p["name"] for p in index["plugins"]) == [
        "gcw-rules-probe-ap10", "gcw-rules-probe-legacy", "gcw-rules-probe-legacy-key",
    ]

    # the control: Agent Plugins 1.0 is the format with the DOCUMENTED rules folder
    ap10 = out / "plugins" / "gcw-rules-probe-ap10"
    assert json.loads((ap10 / "plugin.json").read_text(encoding="utf-8"))["$schema"].endswith("1.0.0/plugin.schema.json")
    assert (ap10 / "com.github.copilot.rules").exists() is False
    assert sorted(p.name for p in (ap10 / "com.github.copilot" / "rules").iterdir()) == [
        "gcw-probe-rule.instructions.md", "gcw-probe-rule.mdc",
    ]
    # the open question: legacy format, three candidate locations, no $schema
    legacy = out / "plugins" / "gcw-rules-probe-legacy"
    assert "$schema" not in json.loads((legacy / "plugin.json").read_text(encoding="utf-8"))
    for rel in ("instructions", ".github/instructions", "com.github.copilot.rules"):
        assert (legacy / rel / "gcw-probe-rule.instructions.md").is_file(), rel
    # the fallback hypothesis lives alone, so a refused manifest key poisons nothing
    key = json.loads((out / "plugins" / "gcw-rules-probe-legacy-key" / "plugin.json").read_text(encoding="utf-8"))
    assert key["instructions"] == ["./instructions"]

    # every candidate carries its own token: one reply tells the locations apart
    tokens = [
        line.split("RULE-ACTIVE ", 1)[1]
        for path in sorted(p for p in out.rglob("*") if p.suffix in (".md", ".mdc") and p.name != "README.md")
        for line in path.read_text(encoding="utf-8").splitlines() if line.strip().startswith("RULE-ACTIVE ")
    ]
    assert len(tokens) == len(set(tokens)) == 6

    readme = (out / "README.md").read_text(encoding="utf-8")
    assert "Reading the result" in readme and "Uninstall" in readme
    assert str(out) in readme                                 # the local path to add as a marketplace

    # deterministic: a rebuild is byte-identical
    snapshot = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert run_probe(root, out).returncode == 0
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == snapshot


def test_probe_output_is_at_the_markdown_fixpoint(tmp_path: Path) -> None:
    # the repo-wide fixpoint contract (tests/test_fix_markdown.py) walks
    # generated gitignored output too: the probe README must come out clean
    root = make_fixture(tmp_path)
    out = tmp_path / "probe"
    assert run_probe(root, out).returncode == 0
    fixer = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "fix-markdown.py"), "--dry-run",
         str(out / "README.md")],
        capture_output=True, text=True, timeout=120,
    )
    assert "Would fix 0 issues" in fixer.stdout, fixer.stdout + fixer.stderr


def test_probe_refuses_to_delete_its_own_neighbourhood(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    integration = root / "integrations" / "vscode-plugin"
    (integration / "sentinel.txt").write_text("keep\n", encoding="utf-8")
    for out in (integration, root / "integrations", root, tmp_path):
        result = run_probe(root, out)
        assert result.returncode == 1, result.stdout + result.stderr   # EVERY refusal, not the last one
        assert "refusing GCW_PLUGIN_PROBE_OUT" in result.stderr
    assert (integration / "sentinel.txt").is_file()          # nothing was deleted
    assert (integration / "build.sh").is_file()
    assert (root / "plugins" / "gcw-dept1" / "skills" / "skill-a" / "SKILL.md").is_file()


def test_probe_refuses_a_foreign_nonempty_tree(tmp_path: Path) -> None:
    """A non-empty OUT the probe did not build is refused before anything is
    removed — the containment rule beyond the hardcoded neighbourhood."""
    root = make_fixture(tmp_path)
    victim = tmp_path / "valuable"
    (victim / "project").mkdir(parents=True)
    (victim / "project" / "keep.txt").write_text("keep\n", encoding="utf-8")
    result = run_probe(root, victim)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "refusing GCW_PLUGIN_PROBE_OUT" in result.stderr
    assert "is not a tree a previous run of this probe built" in result.stderr
    assert (victim / "project" / "keep.txt").read_text(encoding="utf-8") == "keep\n"

    # a foreign tree that carries SOME marketplace index is still foreign:
    # only the probe's own name (its marker) unlocks the delete
    (victim / ".github" / "plugin").mkdir(parents=True)
    (victim / ".github" / "plugin" / "marketplace.json").write_text(
        json.dumps({"name": "vscode-plugins"}), encoding="utf-8"
    )
    result = run_probe(root, victim)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "is not a tree a previous run of this probe built" in result.stderr
    assert (victim / "project" / "keep.txt").is_file()


def test_probe_refuses_the_plugin_dist(tmp_path: Path) -> None:
    # the builder's dist names its marketplace 'vscode-plugins' — not the
    # probe's marker — so a stray GCW_PLUGIN_PROBE_OUT=<dist> cannot wipe it
    root = make_fixture(tmp_path)
    dist = tmp_path / "dist"
    result = run_build(root, dist)
    assert result.returncode == 0, result.stderr + result.stdout
    probe_result = run_probe(root, dist)
    assert probe_result.returncode == 1, probe_result.stdout + probe_result.stderr
    assert "refusing GCW_PLUGIN_PROBE_OUT" in probe_result.stderr
    assert (dist / "plugins" / "gcw" / "plugin.json").is_file()


def test_probe_rebuilds_its_own_previous_tree(tmp_path: Path) -> None:
    # a previous probe tree (its marketplace index names the probe) is the
    # one foreign-looking tree the probe may delete: the rebuild wipes it
    root = make_fixture(tmp_path)
    out = tmp_path / "probe"
    assert run_probe(root, out).returncode == 0
    marker = json.loads((out / ".github" / "plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert marker["name"] == "gcw-rules-probe"
    (out / "stale-from-last-run.txt").write_text("old\n", encoding="utf-8")
    assert run_probe(root, out).returncode == 0
    assert not (out / "stale-from-last-run.txt").exists()
    assert (out / "README.md").is_file()


def tree_snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_probe_rules_are_harmless_by_construction(tmp_path: Path) -> None:
    """Every rule file is exactly one of the two canary templates with its own
    token — no tool, no command, no file; the rule changes one reply only."""
    root = make_fixture(tmp_path)
    out = tmp_path / "probe"
    assert run_probe(root, out).returncode == 0
    probe = load_module("gcw_probe_harmless", REPO_ROOT / "integrations" / "vscode-plugin" / "probe_rules.py")
    for template in (probe.INSTRUCTIONS_FORM, probe.MDC_FORM):
        assert "Harmless probe rule: it changes nothing except the reply to one exact" in template
        assert "No other behaviour changes." in template
        # nothing imperative beyond answering the exact trigger
        assert not re.search(
            r"\b(run|execute|delete|remove|write|modify|edit|commit|push|install|terminal|shell|command)\b",
            template, re.IGNORECASE,
        )
    written = 0
    for name, (_fmt, _key, files) in probe.PLACEMENTS.items():
        for rel, token in files:
            form = probe.MDC_FORM if rel.endswith(".mdc") else probe.INSTRUCTIONS_FORM
            text = (out / "plugins" / name / rel).read_text(encoding="utf-8")
            assert text == form.format(trigger=probe.TRIGGER, token=token), rel   # nothing per placement but the token
            written += 1
    assert written == 6
    assert probe.TRIGGER == "GCW PROBE: list rule tokens"


def test_probe_writes_only_into_its_output(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    before = tree_snapshot(root)
    out = tmp_path / "probe"
    assert run_probe(root, out).returncode == 0
    assert tree_snapshot(root) == before                             # the canon and the integration dir: untouched
    assert not (root / "integrations" / "vscode-plugin" / "dist-probe").exists()   # not behind the explicit output
    assert {p.relative_to(tmp_path).parts[0] for p in tmp_path.rglob("*")} == {"canon", "probe"}


def test_generated_slots_are_gitignored() -> None:
    """The default output of the probe and of the build are gitignored: the
    local experiment and the dist never land in a commit by accident."""
    probe = load_module("gcw_probe_default_out", REPO_ROOT / "integrations" / "vscode-plugin" / "probe_rules.py")
    assert probe.DEFAULT_OUT == INTEGRATION_DIR / "dist-probe"
    for slot in (probe.DEFAULT_OUT, INTEGRATION_DIR / "dist"):
        check = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", str(slot / "README.md")],
            capture_output=True, text=True,
        )
        assert check.returncode == 0, f"{slot} must be gitignored"


# ── zcode integration: the canon prompt's frontmatter becomes the command's ──


def convert_prompt(tmp_path: Path, name: str, text: str) -> tuple[str, str]:
    zc = load_module("gcw_zcode_convert_prompt", REPO_ROOT / "integrations" / "zcode" / "install_zcode.py")
    src = tmp_path / f"{name}.prompt.md"
    src.write_text(text, encoding="utf-8")
    zc.REPO_ROOT = tmp_path.resolve()   # the provenance line names the path relative to the repo
    return zc.convert_prompt(src)


def test_convert_prompt_carries_the_source_frontmatter(tmp_path: Path) -> None:
    name, out = convert_prompt(
        tmp_path,
        "gcw-fixture",
        "---\n"
        'description: "Run the fixture workflow."\n'
        'argument-hint: "[target | mode]"\n'
        "---\n\n"
        "# /gcw-fixture\n\n"
        "Run the fixture workflow.\n\nSteps:\n\n1. Do it.\n",
    )
    assert name == "gcw-fixture"
    head, body = out.split("-->\n\n", 1)
    assert 'description: "Run the fixture workflow."' in head
    assert 'argument-hint: "[target | mode]"' in head
    assert body == "Run the fixture workflow.\n\nSteps:\n\n1. Do it.\n"   # no raw YAML, no heading


def test_convert_prompt_keeps_the_legacy_body_first_shape(tmp_path: Path) -> None:
    name, out = convert_prompt(tmp_path, "gcw-legacy", "# /gcw-legacy\n\nRun the legacy body.\n")
    head, body = out.split("-->\n\n", 1)
    assert name == "gcw-legacy"
    assert 'description: "Run the legacy body."' in head
    assert "argument-hint" not in head
    assert body == "Run the legacy body.\n"


def emitted_description(tmp_path: Path, source_frontmatter: str) -> str:
    """(description line emitted, value a YAML parser reads back — "" without PyYAML)."""
    _name, out = convert_prompt(tmp_path, "gcw-x", f"---\n{source_frontmatter}\n---\n\n# /gcw-x\n\nFirst body line.\n")
    head = out.split("-->\n\n", 1)[0]
    line = head.split("\n")[1]
    try:
        import yaml
    except ImportError:
        return line, ""
    return line, yaml.safe_load(line)["description"]


@pytest.mark.parametrize(
    ("scalar", "intended"),
    [
        ("description: Run the team: now", "Run the team: now"),                    # unquoted colon: re-quoted on the way out
        ("description: 'Run it.'", "Run it."),                                      # single-quoted
        ('description: "Run the team\'s workflow."', "Run the team's workflow."),   # apostrophe inside double quotes
        ('description: "Run it #now"', "Run it #now"),                              # hash inside quotes
        ('description: ""', "First body line."),                                    # empty: the first body line
    ],
)
def test_convert_prompt_quote_shapes_round_trip(tmp_path: Path, scalar: str, intended: str) -> None:
    line, parsed = emitted_description(tmp_path, scalar)
    assert line == 'description: "' + intended.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if parsed:
        assert parsed == intended


@pytest.mark.xfail(
    strict=True,
    reason="known defect, reported to the Tech Lead: install_zcode.split_frontmatter strips quotes with "
           "str.strip instead of a YAML parser, so an escaped quote inside a quoted scalar or a folded / "
           "literal description does not round-trip. None of the nine canon prompts uses these shapes and "
           "the zcode converter is outside this lane's zone — remove the marker when the parser is fixed.",
)
@pytest.mark.parametrize(
    ("source_text", "intended"),
    [
        ('description: "Run the \\"GCW\\" review."', 'Run the "GCW" review.'),          # escaped double quotes
        ("description: 'Run the team''s workflow.'", "Run the team's workflow."),       # '' = an apostrophe, single-quoted
        ("description: >\n  Run the thing\n  and report.", "Run the thing and report."),  # folded block
        ("description: |\n  Run the thing\n  and report.", "Run the thing\nand report."),   # literal block
    ],
)
def test_convert_prompt_multiline_and_escaped_values_round_trip(tmp_path: Path, source_text: str, intended: str) -> None:
    try:
        import yaml
    except ImportError:
        pytest.skip("PyYAML not installed — the round-trip needs a YAML parser")
    assert yaml.safe_load(source_text)["description"] == intended      # the source is valid YAML and means this
    _line, parsed = emitted_description(tmp_path, source_text)
    assert parsed == intended                                          # …and the emitted command reads back the same


# ── fallback parser: a field after tools: must close the tools list ──────────


def test_fallback_parser_resets_field_after_tools() -> None:
    mc = load_module("gcw_mc_field_reset", MC_PATH)
    text = (
        "profiles:\n"
        "  orchestrator:\n"
        "    tools:\n"
        "    - read\n"
        "    notes:\n"
        "    - not-a-tool\n"
        "  worker:\n"
        "    tools:\n"
        "    - edit\n"
    )
    parsed = mc._parse_tool_profiles_minimal(text)["profiles"]
    assert parsed["orchestrator"]["tools"] == ["read"]  # not-a-tool must not bleed in
    assert parsed["worker"]["tools"] == ["edit"]


# ── the fixed fallback parser: real catalog must parse non-empty ─────────────


def test_tool_profiles_fallback_parser_matches_pyyaml() -> None:
    mc = load_module("gcw_mc_test", MC_PATH)
    text = (REPO_ROOT / "tool-profiles.yaml").read_text(encoding="utf-8")
    parsed = mc._parse_tool_profiles_minimal(text)["profiles"]
    with_tools = {k: v["tools"] for k, v in parsed.items() if v["tools"]}
    assert len(with_tools) > 0, "fallback parser produced empty tools for every profile"
    try:
        import yaml
    except ImportError:
        pytest.skip("PyYAML not installed — equivalence check unavailable")
    reference = (yaml.safe_load(text) or {}).get("profiles", {})
    for name, tools in with_tools.items():
        assert sorted(tools) == sorted(reference.get(name, {}).get("tools") or []), name
