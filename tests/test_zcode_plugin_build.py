"""Tests for the zcode-channel plugin pack builder (installer/zcode_plugin_build.py).

Strategy (the test_vscode_plugin_build.py precedent): assemble a minimal
fixture canon in a tmp dir (agents over tool profiles + one explicit tools,
departments with an overlapping skill, prompts, tool-profiles catalog,
CHANGELOG, LICENSE), import the REAL builder, and assert on the produced
distribution: composition, the hybrid frontmatter policy (only `tools:`
touched — names, model_tier/tool_profile, bodies byte-verbatim, no adapter
preamble), the plugin-namespaced MCP conversion, explicit-wins, golden
bytes, byte-determinism, and the two-layer grammar gate (every refusal
text pinned, the dist never materialized on a refusal). Two tests build the
REAL canon. The hub grammar gate is cross-checked by a lockstep port of the
hub validator (FC-1: the port lives HERE, the hub file is never read).
Negative paths: every gate class E1..E12 as an infected fixture (CLI exit 1
+ pinned refusal substring + no dist) and as direct layer-2 findings, plus
the FC-8 output-containment probes ($HOME, profile roots, source tree).

Golden constants: the ratified 0.52.0 live-instance bytes (manifest,
marketplace fragment, README) are embedded below — the build never reads
the live hub clone (CI-safe, SY-02 baseline).

No network. Stdlib + pytest only (PyYAML is required by the builder and
present in the dev/test contour — the gate fails closed without it).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import installer.zcode_plugin_build as zb  # noqa: E402

INT_DIR = REPO_ROOT / "integrations" / "zcode-plugin"
TEMPLATES_DIR = INT_DIR / "templates"

# ── fixture canon ────────────────────────────────────────────────────────────

# Mirrors the real catalog shapes: the orchestrator profile carries the
# same benign-drop tail (browser, vscode, wildcards) the real one does;
# worker-executor carries a vesma single; artist carries a blender single
# and a wildcard.
TOOL_PROFILES_YAML = """\
version: 1
profiles:
  orchestrator:
    tools:
    - read
    - search
    - todos
    - web
    - execute
    - edit
    - agent
    - browser
    - vscode
    - a2a-orchestrator/*
    - vesma/*
  worker-executor:
    tools:
    - read
    - search
    - todos
    - execute
    - web
    - edit
    - vesma/vesma_search_graph
  artist:
    tools:
    - read
    - execute
    - agent
    - blender/get_scene_info
    - blender/*
"""

ALPHA_TOOLS = "[Read, Grep, Glob, TodoWrite, WebFetch, WebSearch, Bash, Edit, Write, ApplyPatch, Agent]"
WORKER_TOOLS = "[Read, Grep, Glob, TodoWrite, Bash, WebFetch, WebSearch, Edit, Write, ApplyPatch, mcp__plugin_vesma_vesma__vesma_search_graph]"
BLENDER_TOOLS = "[Read, Bash, Agent, mcp__plugin_blender_blender__get_scene_info]"
EXPLICIT_TOOLS = "[Read, Bash]"


def make_fixture(tmp_path: Path) -> Path:
    """Assemble a minimal canon repo for the real builder."""
    root = tmp_path / "canon"
    (root / "agents").mkdir(parents=True)

    (root / "agents" / "alpha.agent.md").write_text(
        "---\n"
        'name: "GCW: Alpha"\n'
        "description: (GCW) Fixture alpha agent for the pack builder test.\n"
        'argument-hint: "[mode | target]"\n'
        "model_tier: fast\n"
        "tool_profile: orchestrator\n"
        "user-invocable: true\n"
        "tier: 1\n"
        "agents:\n"
        '  - "GCW: Worker"\n'
        "  - worker-bare\n"
        "---\n\n"
        "# GCW: Alpha\n\nbody\n",
        encoding="utf-8",
    )
    (root / "agents" / "worker.agent.md").write_text(
        "---\n"
        "name: worker-bare\n"
        "description: (GCW) Fixture bare-named worker agent.\n"
        "tool_profile: worker-executor\n"
        "model_tier: fast\n"
        "user-invocable: false\n"
        "tier: 2\n"
        "version: 0.1.0\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    (root / "agents" / "blender.agent.md").write_text(
        "---\n"
        'name: "GCW: Blender"\n'
        "description: (GCW) Fixture agent with an MCP single grant.\n"
        "tool_profile: artist\n"
        "user-invocable: true\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    (root / "agents" / "explicit.agent.md").write_text(
        "---\n"
        'name: "GCW: Explicit"\n'
        "description: (GCW) Fixture agent with an explicit tools list.\n"
        "tool_profile: worker-executor\n"
        "tools: [read, execute]\n"
        "user-invocable: true\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )

    # departments with an overlapping skill: shared copies must be
    # byte-identical (first-wins dedup collapses them)
    for dept, skills in (
        ("gcw-dept1", ["skill-a", "skill-b"]),
        ("gcw-dept2", ["skill-b"]),
    ):
        for name in skills:
            d = root / "plugins" / dept / "skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: (GCW) Fixture skill {name}.\n---\n\nbody\n",
                encoding="utf-8",
            )

    prompts = root / "plugins" / "gcw-dept1" / "prompts"
    prompts.mkdir(parents=True)
    for name in ("gcw-alpha", "gcw-beta"):
        (prompts / f"{name}.prompt.md").write_text(
            "---\n"
            f'description: "Run the {name} fixture workflow."\n'
            'argument-hint: "[target]"\n'
            "---\n\n"
            f"# /{name}\n\n"
            f"Run the {name} fixture workflow.\n",
            encoding="utf-8",
        )

    (root / "tool-profiles.yaml").write_text(TOOL_PROFILES_YAML, encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [7.7.7] - 2026-01-01\n\n### Added\n\n- x\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT fixture license\n", encoding="utf-8")
    return root


def run_build(root: Path, out: Path, *extra: str) -> int:
    """Run the real builder CLI in-process (stdout/stderr go to capsys)."""
    return zb.build_main(["build", "--src", str(root), "--out", str(out), *extra])


@pytest.fixture(scope="module")
def fixture_canon(tmp_path_factory) -> Path:
    return make_fixture(tmp_path_factory.mktemp("zbf"))


@pytest.fixture(scope="module")
def good_files(fixture_canon):
    """A valid fixture build, shared: (canon root, files dict, marketplace entry)."""
    result = zb.build_dist(fixture_canon, int_dir=INT_DIR)
    return fixture_canon, dict(result.files), result.marketplace_entry


def filecmp_walk(a: Path, b: Path) -> list[str]:
    """rel paths where the two materialized trees differ (empty = diff -r clean)."""
    ra = {p.relative_to(a).as_posix(): p.read_bytes() for p in sorted(a.rglob("*")) if p.is_file()}
    rb = {p.relative_to(b).as_posix(): p.read_bytes() for p in sorted(b.rglob("*")) if p.is_file()}
    diff = [k for k in ra.keys() | rb.keys() if ra.get(k) != rb.get(k)]
    return sorted(diff)


# ── composition + shape (fixture) ────────────────────────────────────────────


def test_fixture_composition_and_version(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    out = tmp_path / "dist"
    fragment = tmp_path / "marketplace-entry.json"
    assert run_build(root, out, "--fragment-out", str(fragment)) == 0

    top = {p.name for p in out.iterdir()}
    assert top == {"agents", "skills", "commands", "README.md", "LICENSE", ".zcode-plugin"}
    assert sorted(p.name for p in (out / "agents").glob("*.md")) == [
        "gcw-alpha.md", "gcw-blender.md", "gcw-explicit.md", "gcw-worker.md",
    ]
    assert sorted(p.name for p in (out / "skills").iterdir()) == ["skill-a", "skill-b"]
    assert sorted(p.name for p in (out / "commands").glob("*.md")) == ["gcw-alpha.md", "gcw-beta.md"]

    manifest = json.loads((out / ".zcode-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "gcw"
    assert manifest["version"] == "7.7.7"  # from the fixture CHANGELOG, not invented
    assert manifest["author"] == {"name": "Korrnals"}
    assert manifest["license"] == "MIT"
    assert manifest["skills"] == "./skills"
    assert manifest["commands"] == "./commands"
    assert manifest["agents"] == "./agents"
    assert set(manifest) == zb.MANIFEST_FIELDS
    assert "4 specialists" in manifest["description"]
    assert "2 workflow skills" in manifest["description"]
    assert "2 slash commands" in manifest["description"]

    entry = json.loads(fragment.read_text(encoding="utf-8"))
    assert entry["name"] == "gcw"
    assert entry["source"] == "./plugins/gcw/zcode"
    assert entry["version"] == "7.7.7"  # == manifest == CHANGELOG (acceptance #3)
    assert "4 specialist agents" in entry["description"]
    assert "zcode" not in entry["description"].lower()  # harness-neutral (E13)

    # the fragment is NOT part of the instance (acceptance #1)
    assert not (out / "marketplace-entry.json").exists()
    assert zb.MARKETPLACE_ENTRY_FILE not in zb.build_dist(root, int_dir=INT_DIR).files


def test_fixture_byte_determinism(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    first = zb.build_dist(root, int_dir=INT_DIR)
    second = zb.build_dist(root, int_dir=INT_DIR)
    assert first.files == second.files  # identical in-memory trees
    assert first.marketplace_entry_bytes == second.marketplace_entry_bytes

    out1, out2 = tmp_path / "d1", tmp_path / "d2"
    zb.materialize(first.files, out1)
    zb.materialize(second.files, out2)
    assert filecmp_walk(out1, out2) == []  # diff -r d1 d2 is empty


# ── the hybrid frontmatter policy ────────────────────────────────────────────


def test_hybrid_frontmatter_display_names_and_verbatim_keeps(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=INT_DIR)
    alpha = result.files["agents/gcw-alpha.md"].decode("utf-8")

    # only the tools: block appeared; everything else is canon bytes
    canon = (root / "agents" / "alpha.agent.md").read_text(encoding="utf-8")
    split = zb.split_frontmatter(canon)
    expected = (
        "---\n"
        + zb.join_frontmatter(
            zb.frontmatter_entries(split[0]) + [("tools", [f"tools: {ALPHA_TOOLS}"])]
        )
        + "\n---"
        + split[1]
    )
    assert alpha == expected  # byte-exact hybrid conversion

    # name: display form verbatim; model_tier/tool_profile/tier/agents kept
    assert 'name: "GCW: Alpha"' in alpha
    assert "model_tier: fast" in alpha
    assert "tool_profile: orchestrator" in alpha
    assert "user-invocable: true" in alpha
    assert "tier: 1" in alpha
    assert '  - "GCW: Worker"' in alpha          # the agents: block, verbatim
    assert "zcode runtime adapter" not in alpha  # no install-channel preamble
    assert alpha.endswith("---\n\n# GCW: Alpha\n\nbody\n")  # body verbatim
    assert f"tools: {ALPHA_TOOLS}" in alpha

    worker = result.files["agents/gcw-worker.md"].decode("utf-8")
    assert "name: worker-bare" in worker         # the bare cascade-style name kept
    assert "version: 0.1.0" in worker            # the cascade passport key kept
    assert f"tools: {WORKER_TOOLS}" in worker
    assert "mcp__plugin_vesma_vesma__vesma_search_graph" in worker
    assert "mcp__vesma__" not in worker          # never the bare form (hub class 2)


def test_plugin_namespaced_mcp_and_wildcard_drops(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=INT_DIR)
    text = result.files["agents/gcw-blender.md"].decode("utf-8")
    assert f"tools: {BLENDER_TOOLS}" in text
    assert "mcp__plugin_blender_blender__get_scene_info" in text
    assert result.files["agents/gcw-blender.md"].decode("utf-8").count("mcp__blender_blender__") == 0
    bare = [t for t in zb.extract_tools(zb.split_frontmatter(text)[0]) if zb.BARE_MCP_RE.match(t)]
    assert bare == []
    assert result.stats["wildcards_dropped"] >= 2  # vesma/* + blender/* dropped, counted


def test_explicit_tools_win_over_profile_no_union(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=INT_DIR)
    text = result.files["agents/gcw-explicit.md"].decode("utf-8")
    assert f"tools: {EXPLICIT_TOOLS}" in text        # translated explicit list
    assert "tool_profile: worker-executor" in text   # the profile line stays verbatim
    fm = zb.split_frontmatter(text)[0]
    tools = zb.extract_tools(fm)
    assert tools == ["Read", "Bash"]                 # no profile union applied
    assert result.stats["explicit_wins"] == 1


def test_skills_dedup_and_commands_are_verbatim_prompts(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=INT_DIR)
    # skill-b shipped once, bytes of the first canon copy
    canon_skill = (root / "plugins" / "gcw-dept1" / "skills" / "skill-b" / "SKILL.md").read_bytes()
    assert result.files["skills/skill-b/SKILL.md"] == canon_skill
    assert sum(1 for k in result.files if k.startswith("skills/skill-b/")) == 1
    # commands are the canon prompt bytes, verbatim, named <stem>.md
    for name in ("gcw-alpha", "gcw-beta"):
        prompt = (root / "plugins" / "gcw-dept1" / "prompts" / f"{name}.prompt.md").read_bytes()
        assert result.files[f"commands/{name}.md"] == prompt
        assert b"Generated by GCW" not in result.files[f"commands/{name}.md"]  # no provenance header


def test_fixture_golden_pins(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=INT_DIR)
    subs = {"@@VERSION@@": "7.7.7", "@@AGENTS_COUNT@@": "4", "@@SKILLS_COUNT@@": "2", "@@COMMANDS_COUNT@@": "2"}

    def render(name: str) -> str:
        text = (TEMPLATES_DIR / name).read_text(encoding="utf-8")
        for key, value in subs.items():
            text = text.replace(key, value)
        return text

    assert result.files["README.md"].decode("utf-8") == render("plugin-README.md")
    assert result.files[".zcode-plugin/plugin.json"].decode("utf-8") == render("plugin.json")
    assert result.marketplace_entry_bytes.decode("utf-8") == render("marketplace-entry.json")


# ── infected fixtures: layer 1 refusals (CLI exit 1, dist not materialized) ──


def infect(root: Path, agent: str, text: str) -> None:
    (root / "agents" / agent).write_text(text, encoding="utf-8")


INFECTED = {
    "e1-no-frontmatter": ("alpha.agent.md", "body without frontmatter\n", "no frontmatter"),
    "e2-block-tools": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\ntool_profile: orchestrator\n'
        "tools:\n  - read\n  - edit\n---\n\nbody\n",
        "inline",
    ),
    "e3-copilot-name": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\n'
        "tools: [codebase, read]\n---\n\nbody\n",
        "not classified",
    ),
    "e4-bare-mcp": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\n'
        "tools: [mcp__vesma__search]\n---\n\nbody\n",
        "not classified",
    ),
    "e5-wildcard": (
        "alpha.agent.md",
        "---\nname: \"GCW: Alpha\"\ndescription: (GCW) x.\ntools: ['*']\n---\n\nbody\n",
        "not classified",
    ),
    "e5-unknown-builtin": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\n'
        "tools: [Task, read]\n---\n\nbody\n",
        "not classified",
    ),
    "e11-empty-explicit": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\ntools: []\n---\n\nbody\n',
        "explicit `tools:` is empty",
    ),
    "e6-broken-yaml": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: [unclosed\n---\n\nbody\n',
        "strict YAML",
    ),
    "profile-unknown": (
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\n'
        "tool_profile: no-such-profile\n---\n\nbody\n",
        "is not in",
    ),
}


@pytest.mark.parametrize("case", sorted(INFECTED))
def test_infected_agent_refuses_without_materializing(tmp_path: Path, case: str, capsys) -> None:
    agent, text, needle = INFECTED[case]
    root = make_fixture(tmp_path)
    infect(root, agent, text)
    out = tmp_path / "dist"
    code = run_build(root, out)
    captured = capsys.readouterr()
    assert code == 1, captured.out + captured.err
    assert needle in captured.err
    assert not out.exists()  # a refused build never materializes


def test_agent_without_profile_and_tools_refuses(tmp_path: Path, capsys) -> None:
    root = make_fixture(tmp_path)
    infect(
        root,
        "alpha.agent.md",
        '---\nname: "GCW: Alpha"\ndescription: (GCW) x.\nuser-invocable: true\n---\n\nbody\n',
    )
    assert run_build(root, tmp_path / "dist") == 1
    assert "neither `tool_profile:` nor an explicit" in capsys.readouterr().err


def test_oversized_slug_refuses(tmp_path: Path, capsys) -> None:
    root = make_fixture(tmp_path)
    stem = "a" * 60
    shutil.move(root / "agents" / "alpha.agent.md", root / "agents" / f"{stem}.agent.md")
    assert run_build(root, tmp_path / "dist") == 1
    assert "slug does not satisfy" in capsys.readouterr().err


def test_prompt_with_copilot_tools_refuses_at_layer2(tmp_path: Path, capsys) -> None:
    root = make_fixture(tmp_path)
    prompt = root / "plugins" / "gcw-dept1" / "prompts" / "gcw-alpha.prompt.md"
    prompt.write_text(
        "---\n"
        'description: "Run the gcw-alpha fixture workflow."\n'
        "tools: [codebase]\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    assert run_build(root, tmp_path / "dist") == 1
    assert "in zcode commands" in capsys.readouterr().err


def test_prompt_with_empty_tools_refuses(tmp_path: Path, capsys) -> None:
    """E12 (hub :460-461): an empty tools: list in commands refuses."""
    root = make_fixture(tmp_path)
    prompt = root / "plugins" / "gcw-dept1" / "prompts" / "gcw-alpha.prompt.md"
    prompt.write_text('---\ndescription: "Run."\ntools: []\n---\n\nbody\n', encoding="utf-8")
    assert run_build(root, tmp_path / "dist") == 1
    assert "drop the key entirely" in capsys.readouterr().err
    assert not (tmp_path / "dist").exists()


def test_command_without_frontmatter_refuses_deviation_pinned(tmp_path: Path, capsys) -> None:
    """Divergence #5: the hub at the pinned SHA skips frontmatter-less
    commands (tools/validate.py :452-456); the builder refuses, and the
    refusal names the deviation."""
    root = make_fixture(tmp_path)
    prompt = root / "plugins" / "gcw-dept1" / "prompts" / "gcw-alpha.prompt.md"
    prompt.write_text("just a body without fences\n", encoding="utf-8")
    assert run_build(root, tmp_path / "dist") == 1
    assert "skips frontmatter-less commands" in capsys.readouterr().err
    assert not (tmp_path / "dist").exists()


def test_broken_manifest_template_refuses(tmp_path: Path, capsys) -> None:
    """A manifest template that renders to invalid JSON fails the layer-2
    gate with the pinned finding; nothing materializes."""
    root = make_fixture(tmp_path)
    int_dir = tmp_path / "int"
    shutil.copytree(INT_DIR, int_dir)
    (int_dir / "templates" / "plugin.json").write_text(
        "{ broken template, not valid json", encoding="utf-8"
    )
    out = tmp_path / "dist"
    assert run_build(root, out, "--int-dir", str(int_dir)) == 1
    assert "not valid JSON" in capsys.readouterr().err
    assert not out.exists()


def test_broken_fragment_template_refuses(tmp_path: Path, capsys) -> None:
    """A fragment template that renders to invalid JSON is a BuildRefused
    with the pinned text — never a raw traceback (P3-2)."""
    root = make_fixture(tmp_path)
    int_dir = tmp_path / "int"
    shutil.copytree(INT_DIR, int_dir)
    (int_dir / "templates" / "marketplace-entry.json").write_text(
        "{ broken @@", encoding="utf-8"
    )
    out = tmp_path / "dist"
    assert run_build(root, out, "--int-dir", str(int_dir)) == 1
    assert "does not parse as JSON" in capsys.readouterr().err
    assert not out.exists()


def test_layer2_broken_manifest_json(good_files) -> None:
    _, files, _ = good_files
    out = dict(files)
    out[".zcode-plugin/plugin.json"] = b"{oops, not json"
    rep = zb.validate_dist(out, canon=None)
    assert any("not valid JSON" in f for f in rep.failures), rep.failures


def test_pyyaml_missing_refuses_fail_closed(tmp_path: Path, monkeypatch, capsys) -> None:
    root = make_fixture(tmp_path)
    monkeypatch.setattr(zb, "yaml", None)
    assert run_build(root, tmp_path / "dist") == 1
    assert "PyYAML is not installed" in capsys.readouterr().err


def test_catalog_symlink_refuses_fc5(tmp_path: Path, capsys) -> None:
    root = make_fixture(tmp_path)
    catalog = root / "tool-profiles.yaml"
    foreign = tmp_path / "foreign-catalog.yaml"
    foreign.write_text(catalog.read_text(encoding="utf-8"), encoding="utf-8")
    catalog.unlink()
    catalog.symlink_to(foreign)
    assert run_build(root, tmp_path / "dist") == 1
    assert "symlink" in capsys.readouterr().err


def test_models_yaml_is_not_read(tmp_path: Path) -> None:
    root = make_fixture(tmp_path)
    (root / "models.yaml").write_text("tiers: {fast: {primary: junk", encoding="utf-8")  # broken AND unneeded
    result = zb.build_dist(root, int_dir=INT_DIR)
    assert result.agents == 4  # the build ignores models.yaml entirely (spec §3.2)


# ── layer 2: direct gate findings on hand-built trees ────────────────────────


def find_agent(files: dict[str, bytes]) -> str:
    return next(k for k in files if k.startswith("agents/"))


def replace_tools(files: dict[str, bytes], line: str) -> dict[str, bytes]:
    out = dict(files)
    agent = find_agent(out)
    text = out[agent].decode("utf-8")
    text = re.sub(r"^tools: \[.*\]$", f"tools: [{line}]", text, count=1, flags=re.M)
    return {**out, agent: text.encode("utf-8")}


@pytest.mark.parametrize(
    ("tools", "needle"),
    [
        ("*", "forbidden unconditionally"),
        ("Task", "unknown builtin"),
        ("codebase", "copilot tool name"),
        ("mcp__vesma__search", "bare MCP name"),
        ("", "empty tools: list"),
    ],
)
def test_layer2_agent_whitelist_findings(good_files, tools: str, needle: str) -> None:
    _, files, _ = good_files
    rep = zb.validate_dist(replace_tools(files, tools), canon=None)
    assert any(needle in f for f in rep.failures), rep.failures


def test_layer2_block_tools_in_dist_agent(good_files) -> None:
    _, files, _ = good_files
    out = dict(files)
    agent = find_agent(out)
    text = out[agent].decode("utf-8")
    text = re.sub(r"^tools: \[.*\]$", "tools:\n  - Read", text, count=1, flags=re.M)
    rep = zb.validate_dist({**out, agent: text.encode("utf-8")}, canon=None)
    assert any("no single inline" in f for f in rep.failures)


def test_layer2_no_frontmatter_agent(good_files) -> None:
    _, files, _ = good_files
    out = dict(files)
    agent = find_agent(out)
    rep = zb.validate_dist({**out, agent: b"just a body\n"}, canon=None)
    assert any("no frontmatter" in f for f in rep.failures)


DELETE = object()  # mutate_manifest sentinel: remove the key


def mutate_manifest(files: dict[str, bytes], **changes) -> dict[str, bytes]:
    manifest = json.loads(files[".zcode-plugin/plugin.json"].decode("utf-8"))
    for key, value in changes.items():
        if value is DELETE:
            manifest.pop(key, None)
        else:
            manifest[key] = value
    out = dict(files)
    out[".zcode-plugin/plugin.json"] = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    return out


def test_layer2_manifest_findings(good_files) -> None:
    _, files, _ = good_files
    rep = zb.validate_dist(mutate_manifest(files, name="other"), canon=None)
    assert any("manifest name must be 'gcw'" in f for f in rep.failures)
    rep = zb.validate_dist(mutate_manifest(files, keywords=["x"]), canon=None)
    assert any("fields must be exactly" in f for f in rep.failures)
    rep = zb.validate_dist(mutate_manifest(files, skills="./nope"), canon=None)
    assert any("does not resolve inside the instance" in f for f in rep.failures)
    rep = zb.validate_dist(mutate_manifest(files, version="not-semver"), canon=None)
    assert any("not semver" in f for f in rep.failures)
    # neutrality (E13), top-level and through description_i18n
    rep = zb.validate_dist(mutate_manifest(files, description="The GCW team for zcode sessions"), canon=None)
    assert any("description binds a harness" in f for f in rep.failures)
    manifest = json.loads(files[".zcode-plugin/plugin.json"].decode("utf-8"))
    manifest["description_i18n"] = {"description": "the pack for zcode sessions"}
    out = dict(files)
    out[".zcode-plugin/plugin.json"] = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    rep = zb.validate_dist(out, canon=None)
    assert any("description binds a harness" in f for f in rep.failures)


def test_layer2_marketplace_fragment_findings(good_files) -> None:
    _, files, entry = good_files
    entry = json.loads(json.dumps(entry))  # a mutable copy

    def run(mutated, needle):
        rep = zb.validate_dist(files, canon=None, marketplace_entry=mutated)
        assert any(needle in f for f in rep.failures), rep.failures

    run({**entry, "source": "./plugins/gcw/vscode"}, "source must be './plugins/gcw/zcode'")
    run({**entry, "version": "0.0.1"}, "marketplace fragment version")
    run({**entry, "displayName": "GCW for zcode"}, "displayName binds a harness")
    run({**entry, "description": "zcode pack"}, "description binds a harness")
    run({k: v for k, v in entry.items() if k != "heroImage"}, "fields must be exactly")
    run({**entry, "examplePrompts": [1, 2]}, "examplePrompts must be a list of strings")


def test_layer2_role_parity_e9(good_files, tmp_path) -> None:
    canon, files, _ = good_files
    extra = dict(files)
    extra["agents/gcw-stranger.md"] = (
        '---\nname: "GCW: Stranger"\ndescription: (GCW) x.\ntool_profile: orchestrator\n'
        f"tools: {ALPHA_TOOLS}\n---\n\nbody\n"
    ).encode("utf-8")
    rep = zb.validate_dist(extra, canon=canon, marketplace_entry=None)
    assert any("role parity broken" in f for f in rep.failures), rep.failures


def test_layer2_composition_and_hygiene(good_files) -> None:
    _, files, _ = good_files
    agent = find_agent(files)
    # a forbidden artifact
    rep = zb.validate_dist({**files, "mcp.json": b"{}"}, canon=None)
    assert any("forbidden artifact" in f for f in rep.failures)
    # a foreign top-level artifact
    rep = zb.validate_dist({**files, "assets/logo.svg": b"x"}, canon=None)
    assert any("outside the zcode instance composition" in f for f in rep.failures)
    # drafts reference
    out = dict(files)
    out[agent] = out[agent] + b"\nSee drafts/sync-wave-syseng-s1-2026-12-15.md for context.\n"
    rep = zb.validate_dist(out, canon=None)
    assert any("internal draft" in f for f in rep.failures)
    # absolute home path (assembled at run time: no literal machine path in source)
    home_ref = "/" + "/".join(("var", "home", "someone", ".zcode"))
    out = dict(files)
    out[agent] = out[agent] + f"\nRead the canon at {home_ref}/AGENTS.md.\n".encode("utf-8")
    rep = zb.validate_dist(out, canon=None)
    assert any("absolute home path" in f for f in rep.failures)
    # mangled path placeholder
    out = dict(files)
    out[agent] = out[agent] + b"\nOpen `plugins//skills/SKILL.md` first.\n"
    rep = zb.validate_dist(out, canon=None)
    assert any("mangled path placeholder" in f for f in rep.failures)


def test_layer2_dangling_reference_warns_but_passes(good_files) -> None:
    _, files, _ = good_files
    out = dict(files)
    out[find_agent(files)] = out[find_agent(files)] + b"\nCompare with docs/en/nowhere-real.md.\n"
    rep = zb.validate_dist(out, canon=None)
    assert rep.failures == []
    assert any("dangling repo-relative references: 1" in w for w in rep.warnings)


def test_layer2_canon_identity_e10(tmp_path) -> None:
    canon = make_fixture(tmp_path)
    result = zb.build_dist(canon, int_dir=INT_DIR)
    rep = zb.validate_dist(result.files, canon=canon, marketplace_entry=result.marketplace_entry)
    assert rep.failures == [], rep.failures  # the honest build passes its own gate
    # a one-byte skill drift fails E10
    drifted = dict(result.files)
    drifted["skills/skill-a/SKILL.md"] = drifted["skills/skill-a/SKILL.md"] + b" "
    rep = zb.validate_dist(drifted, canon=canon, marketplace_entry=result.marketplace_entry)
    assert any("not the canon skills byte-for-byte" in f for f in rep.failures)
    # a dropped command fails E10 twice: composition + prompt identity
    less = {k: v for k, v in result.files.items() if not k.startswith("commands/")}
    rep = zb.validate_dist(less, canon=canon, marketplace_entry=result.marketplace_entry)
    assert any("missing instance artifact" in f for f in rep.failures)
    assert any("not the canon prompts byte-for-byte" in f for f in rep.failures)


def test_layer2_version_lockstep_e7(tmp_path) -> None:
    canon = make_fixture(tmp_path)
    result = zb.build_dist(canon, int_dir=INT_DIR)
    rep = zb.validate_dist(mutate_manifest(result.files, version="1.2.3"),
                           canon=canon, marketplace_entry=result.marketplace_entry)
    assert any("!= CHANGELOG released version" in f for f in rep.failures)


# ── the CLI surface ──────────────────────────────────────────────────────────


def test_cli_usage_errors(tmp_path) -> None:
    assert zb.build_main([]) == 2
    assert zb.build_main(["frobnicate"]) == 2
    root = make_fixture(tmp_path)
    assert zb.build_main(["build", "--src", str(root)]) == 2  # missing --out
    assert zb.build_main(["validate", "--dist", str(tmp_path)]) == 2  # missing --src


def test_cli_validate_subcommand_roundtrip(tmp_path: Path, capsys) -> None:
    root = make_fixture(tmp_path)
    out = tmp_path / "dist"
    fragment = tmp_path / "marketplace-entry.json"
    assert run_build(root, out, "--fragment-out", str(fragment)) == 0
    assert zb.build_main(["validate", "--dist", str(out), "--src", str(root),
                          "--fragment", str(fragment)]) == 0
    assert "dist validated" in capsys.readouterr().out
    # a vandalized dist fails the same gate
    agent = out / "agents" / "gcw-alpha.md"
    agent.write_text(agent.read_text(encoding="utf-8").replace("Read,", "codebase,", 1), encoding="utf-8")
    assert zb.build_main(["validate", "--dist", str(out), "--src", str(root),
                          "--fragment", str(fragment)]) == 1
    assert "copilot tool name" in capsys.readouterr().err


def test_cli_build_subprocess_entrypoint(tmp_path: Path) -> None:
    """The module entry point works as a real subprocess (python -m)."""
    root = make_fixture(tmp_path)
    out = tmp_path / "dist"
    proc = subprocess.run(
        [sys.executable, "-m", "installer.zcode_plugin_build", "build",
         "--src", str(root), "--out", str(out), "--int-dir", str(INT_DIR)],
        capture_output=True, text=True, cwd=REPO_ROOT, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "[zcode-plugin] dist ready:" in proc.stdout
    assert (out / ".zcode-plugin" / "plugin.json").is_file()


# ── FC-8: output containment probes ─────────────────────────────────────────


@pytest.fixture()
def fake_home(monkeypatch, tmp_path):
    """A deeper fake $HOME (tmp/a/home) so tmp/a is a genuine ancestor."""
    home = tmp_path / "a" / "home"
    (home / ".zcode").mkdir(parents=True)
    monkeypatch.setattr(zb, "_user_home", lambda: home)
    return home


def test_containment_refuses_fake_home(fake_home, tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    assert run_build(root, fake_home) == 1
    assert "refusing --out" in capsys.readouterr().err
    assert fake_home.exists()  # nothing was deleted


def test_containment_refuses_profile_root(fake_home, tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    assert run_build(root, fake_home / ".zcode") == 1
    assert "existing profile root" in capsys.readouterr().err
    assert (fake_home / ".zcode").exists()


def test_containment_refuses_ancestor_of_home(fake_home, tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    assert run_build(root, tmp_path / "a") == 1  # the tree that contains fake $HOME
    assert "$HOME" in capsys.readouterr().err


def test_containment_refuses_filesystem_root(tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    assert run_build(root, Path("/")) == 1
    assert "refusing --out" in capsys.readouterr().err


def test_containment_refuses_source_tree_and_inside(tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    assert run_build(root, root) == 1
    assert "refusing --out" in capsys.readouterr().err
    assert run_build(root, root / "plugins") == 1
    assert "inside the source tree" in capsys.readouterr().err


def test_containment_refuses_parent_of_source_tree(tmp_path, capsys) -> None:
    root = make_fixture(tmp_path / "wrap")  # canon lives one level down
    assert run_build(root, tmp_path / "wrap") == 1
    assert "parent of the source tree" in capsys.readouterr().err


def test_containment_allows_build_slot_inside_home(fake_home, tmp_path, capsys) -> None:
    """A build slot inside $HOME (but not $HOME, not a profile root) is legitimate."""
    root = make_fixture(tmp_path)
    slot = fake_home / "builds" / "pack"
    assert run_build(root, slot) == 0
    assert slot.is_dir()
    assert "dist ready" in capsys.readouterr().out


def test_containment_refuses_real_home(tmp_path, capsys) -> None:
    """The real $HOME guard (FC-8): refused BEFORE anything is written."""
    root = make_fixture(tmp_path)
    home = Path.home()
    assert run_build(root, home) == 1
    assert "refusing --out" in capsys.readouterr().err
    assert home.exists()


# ── P2-1: the guard resolves $HOME onto the same real-path base ─────────────


@pytest.fixture()
def symlinked_home(monkeypatch, tmp_path):
    """$HOME spelled through a symlink component (the Fedora-atomic shape:
    /home is a symlink into /var/home — the unresolved spelling must not
    miss the guard's equality while materialize rm -rf's the real tree)."""
    real_home = tmp_path / "real-home"
    (real_home / ".zcode").mkdir(parents=True)
    link = tmp_path / "link-home"
    link.symlink_to(real_home)
    monkeypatch.setattr(zb, "_user_home", lambda: link)  # the UNRESOLVED spelling
    return link, real_home


def test_containment_resolves_symlinked_home(symlinked_home, tmp_path, capsys) -> None:
    """--out = $HOME must refuse on the RESOLVED base, whatever spelling the
    caller used; the resolved home survives untouched."""
    root = make_fixture(tmp_path)
    link, real_home = symlinked_home
    assert run_build(root, real_home) == 1  # the resolved spelling
    assert "refusing --out" in capsys.readouterr().err
    assert run_build(root, link) == 1  # the symlinked spelling: same refusal
    assert "$HOME" in capsys.readouterr().err
    assert real_home.exists() and (real_home / ".zcode").exists()  # nothing deleted
    # a build slot inside the resolved home stays legitimate
    slot = real_home / "builds" / "pack"
    assert run_build(root, slot) == 0
    assert slot.is_dir()
    # the profile root spelled through the link refuses as a profile root
    assert run_build(root, link / ".zcode") == 1
    assert "existing profile root" in capsys.readouterr().err


# ── P3-3: --fragment-out guard ───────────────────────────────────────────────


def test_fragment_out_inside_dist_refuses(tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    out = tmp_path / "dist"
    assert run_build(root, out, "--fragment-out", str(out / "marketplace-entry.json")) == 1
    assert "inside the dist" in capsys.readouterr().err
    assert not out.exists()  # refused before anything ran
    assert run_build(root, out, "--fragment-out", str(out)) == 1  # == the dist itself
    assert "inside the dist" in capsys.readouterr().err


def test_fragment_out_inside_source_tree_refuses(tmp_path, capsys) -> None:
    root = make_fixture(tmp_path)
    changelog = root / "CHANGELOG.md"
    before = changelog.read_bytes()
    assert run_build(root, tmp_path / "dist", "--fragment-out", str(changelog)) == 1
    assert "inside the source tree" in capsys.readouterr().err
    assert changelog.read_bytes() == before  # the canon untouched
    assert run_build(root, tmp_path / "dist", "--fragment-out", str(root / "docs" / "f.json")) == 1
    assert "inside the source tree" in capsys.readouterr().err


# ── the hub lockstep port (FC-1) ─────────────────────────────────────────────

# VERBATIM PORT of the hub marketplace validator tools/validate.py @
# 46f5495afa3324617b50461a4a3995b674f9a01e (extract_tools :378-405,
# check_tools_whitelist :408-420). Copy, never an import of the live hub —
# if the hub logic drifts, the wave re-pins this port and the builder
# constants together (FC-1 lockstep discipline).
PORT_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---", re.S)
PORT_COPILOT_NAMES = {
    "codebase", "runCommands", "editFiles", "findFiles", "usages", "fetch",
    "problems", "openSimpleBrowser", "changes", "terminalLastCommand", "runTasks",
    "search", "execute", "todo",
}
PORT_BARE_MCP_RE = re.compile(r"mcp__(?!plugin_)[A-Za-z0-9_-]+__")
PORT_ZCODE_BUILTIN_OK = {
    "Read", "Grep", "Glob", "TodoWrite", "WebFetch", "WebSearch",
    "Bash", "Edit", "Write", "ApplyPatch", "Agent",
}


def port_extract_tools(fm: str) -> list[str] | None:
    lines = fm.splitlines()
    for i, ln in enumerate(lines):
        if not re.match(r"^tools:", ln):
            continue
        val = ln[len("tools:"):].strip()
        if val.startswith("["):
            buf, j = val, i
            while "]" not in buf and j + 1 < len(lines):
                j += 1
                buf += " " + lines[j].strip()
            body = buf[1:buf.index("]")] if "]" in buf else buf[1:]
            return [t.strip(" '\"") for t in body.split(",") if t.strip(" '\"")]
        if not val:
            items = []
            for cont in lines[i + 1:]:
                if not cont.strip() or cont.lstrip().startswith("#"):
                    continue
                item = re.match(r"^\s*-\s*(.+?)\s*$", cont)
                if not item:
                    break
                items.append(item.group(1).strip(" '\""))
            return items
        return [t.strip(" '\"") for t in val.split(",") if t.strip(" '\"")]
    return None


def port_check_tools_whitelist(rel: str, tools: list[str]) -> list[str]:
    findings = []
    for t in tools:
        base = t.strip(" '\"")
        if base.lower() in PORT_COPILOT_NAMES:
            findings.append(f"{rel}: copilot tool name '{base}'")
        elif base.startswith("mcp__"):
            if PORT_BARE_MCP_RE.match(base):
                findings.append(f"{rel}: bare MCP name '{base}'")
        elif base not in PORT_ZCODE_BUILTIN_OK:
            findings.append(f"{rel}: unknown builtin '{base}'")  # `*` lands here
    return findings


def port_agent_findings(text: str) -> list[str]:
    m = PORT_FRONTMATTER_RE.match(text.replace("\r\n", "\n"))
    if not m:
        return ["no frontmatter"]
    tools = port_extract_tools(m.group(1))
    if tools is None:
        return ["no tools: line"]
    if not tools:
        return ["empty tools: list"]
    return port_check_tools_whitelist("agent", tools)


def port_findings_on(files: dict[str, bytes]) -> list[str]:
    out = []
    for rel in sorted(k for k in files if k.startswith("agents/") and k.endswith(".md")):
        out.extend(port_agent_findings(files[rel].decode("utf-8")))
    return out


def test_port_sanity_the_port_flags_every_class() -> None:
    assert port_agent_findings("no fences\n") == ["no frontmatter"]
    assert port_agent_findings("---\nname: x\n---\nbody") == ["no tools: line"]
    assert port_agent_findings("---\ntools: []\n---\nbody") == ["empty tools: list"]
    assert port_agent_findings("---\ntools: [codebase]\n---\nbody") != []
    assert port_agent_findings("---\ntools: [mcp__vesma__x]\n---\nbody") != []
    # the `*` divergence closed upstream: the hub port ERRORS on `*`
    assert port_check_tools_whitelist("a", ["*"]) == ["a: unknown builtin '*'"]


def test_commands_without_frontmatter_builder_stricter_than_hub_port() -> None:
    """Divergence #5 pinned as a pair: the hub at the pinned SHA SKIPS a
    frontmatter-less command (tools/validate.py :452-456 — continue); the
    builder refuses it (P3-1)."""
    # the hub-port behavior: no frontmatter → nothing to check → no finding
    assert PORT_FRONTMATTER_RE.match("no fences\n") is None
    # the builder: the E1 finding names the deviation
    rep = zb.Report()
    zb.grammar_findings(
        "commands/gcw-x.md", "no fences\n", where="zcode commands",
        inline_contract=False, rep=rep,
    )
    assert any("skips frontmatter-less commands" in f for f in rep.failures)
    assert not any("defect class" in f for f in rep.failures)  # the agents taxonomy, per the wording note


# ── the REAL canon ───────────────────────────────────────────────────────────

# The ratified 0.52.0 live-instance golden bytes (SY-02 baseline), embedded —
# the build never reads the live clone. The manifest/fragment pins carry the
# lockstep version as the ONLY variable; the counters are golden too, so a
# canon that grows re-ratifies them by a visible test failure, never silently.
GOLDEN_MANIFEST_0_52_0 = """\
{
  "name": "gcw",
  "version": "0.52.0",
  "description": "GCW — General Coding Workflow: full IT-team of agent subagents (61 specialists across 21 departments), 129 workflow skills and 9 slash commands. Built from the canonical GCW repository.",
  "description_i18n": {
    "en": "GCW — General Coding Workflow: full IT-team of agent subagents (61 specialists across 21 departments), 129 workflow skills and 9 slash commands. Built from the canonical GCW repository.",
    "ru-RU": "GCW — General Coding Workflow: полноценная IT-команда субагентов (61 специалист, 21 департамент), 129 скиллов рабочих процессов и 9 слэш-команд. Собирается из канонического репозитория GCW."
  },
  "author": {
    "name": "Korrnals"
  },
  "license": "MIT",
  "skills": "./skills",
  "commands": "./commands",
  "agents": "./agents"
}"""

GOLDEN_ENTRY_0_52_0 = """\
{
  "name": "gcw",
  "source": "./plugins/gcw/zcode",
  "version": "0.52.0",
  "description": "GCW - General Coding Workflow: a full IT-team of 61 specialist agents across 21 departments (engineering, frontend, QA, security, ML, product, design, research, SRE) with 129 workflow skills and 9 slash commands. Chief of Staff routes any task to the right senior; releases follow a disciplined release train. Source code and documentation: see the plugin homepage.",
  "displayName": "GCW IT-Team",
  "author": {
    "name": "Korrnals",
    "url": "https://github.com/Korrnals"
  },
  "category": "developer-tools",
  "icon": "https://raw.githubusercontent.com/Korrnals/agent-plugins/main/assets/icons/gcw.svg",
  "homepage": "https://github.com/Korrnals/agent-plugins/tree/main/plugins/gcw/zcode",
  "examplePrompts": [
    "Use the GCW team: add rate limiting to the API - implementation, tests and a review wave",
    "/gcw-tasks show the current project board",
    "Assemble a research wave: compare vector databases and recommend one with tradeoffs",
    "Run a code review of the current diff with security and QA specialists"
  ],
  "heroImage": "https://raw.githubusercontent.com/Korrnals/agent-plugins/main/assets/heroes/gcw-hero.svg"
}
"""

GOLDEN_README_0_52_0 = """\
# GCW IT-Team

**A full IT-team inside your coding agent.** One plugin: 61 subagent specialists across 21 departments, 129 workflow skills and 9 slash commands.

## What you get

| Department | Specialists (examples) |
|---|---|
| Engineering | Tech Lead, Senior System Engineer, Senior DBA, Task Manager |
| Frontend | Senior Frontend Developer (+ design direction) |
| QA & Security | Senior QA Engineer, Senior Security Engineer |
| Product | Product Manager, Product Architect, Analytics |
| Design | Design Lead, UI/UX Designer, 3D Artist/Animator |
| Research | Researcher (+ fact-checker, web-scout) |
| Operations | SRE/DevOps, Troubleshooter, Session Operator |
| ML | ML Engineer, Dataset Engineer, Neural Architect |

## Quick start

- `/gcw-tasks` - kanban board of the current project
- `/gcw-review` - team code review of the current diff
- `/gcw-research <question>` - decomposed research with synthesis
- `/gcw-session-start` - session bootstrap with context recovery
- Others: `/gcw-docs`, `/gcw-execute`, `/gcw-checkpoint`, `/gcw-handoff`, `/gcw-troubleshoot`

The team dispatcher is **GCW: Chief of Staff** - describe a task in plain language and it routes to the right senior.

## Updating

In your harness plugin management → Refresh / Update.

## License

MIT (included as `LICENSE`).
"""

# W4 (archcom 149def1f): the orchestrator profile carries the five memory
# singles explicitly (installer/memory_fragment.py), so the tech-lead pack
# agent materializes them after Agent — profile source order.
# Q6 (2026-12-30, card 69316187): the gate-leg singles stand in the same
# profile — G0b usage_report + G1-awareness pre-flight + named-role resume
# agent_recall (tool-profiles.yaml header note) — materialized right after
# vesma_assemble_context, still in profile source order.
REAL_TECH_LEAD_TOOLS = (
    "[Read, Grep, Glob, TodoWrite, WebFetch, WebSearch, Bash, Edit, Write, ApplyPatch, Agent, "
    "mcp__plugin_vesma_vesma__vesma_recall_context, mcp__plugin_vesma_vesma__vesma_search, "
    "mcp__plugin_vesma_vesma__vesma_save_context, mcp__plugin_vesma_vesma__vesma_add, "
    "mcp__plugin_vesma_vesma__vesma_assemble_context, "
    "mcp__plugin_vesma_vesma__vesma_usage_report, mcp__plugin_vesma_vesma__vesma_awareness, "
    "mcp__plugin_vesma_vesma__vesma_agent_recall]"
)
REAL_CASCADE_QUALITY_TOOLS = (
    "[Read, Grep, Glob, TodoWrite, Bash, WebFetch, WebSearch, Edit, Write, ApplyPatch, "
    "mcp__plugin_vesma_vesma__vesma_search_graph, mcp__plugin_vesma_vesma__vesma_trace_path, "
    "mcp__plugin_vesma_vesma__vesma_get_code_snippet, mcp__plugin_vesma_vesma__vesma_get_file_outline, "
    "mcp__plugin_vesma_vesma__vesma_get_graph_schema, mcp__plugin_vesma_vesma__vesma_check_graph_coverage, "
    "mcp__plugin_vesma_vesma__vesma_list_graph_projects, mcp__plugin_vesma_vesma__vesma_project_graph_status]"
)
REAL_3D_ANIMATOR_TOOLS = (
    "[Read, Grep, Glob, TodoWrite, Bash, WebFetch, WebSearch, Edit, Write, ApplyPatch, Agent, "
    "mcp__plugin_blender_blender__get_addon_status, mcp__plugin_blender_blender__get_scene_info, "
    "mcp__plugin_blender_blender__execute_blender_code, mcp__plugin_blender_blender__record_trajectory_feedback, "
    "mcp__plugin_blender_blender__look, mcp__plugin_blender_blender__generate_3d, "
    "mcp__plugin_blender_blender__search_assets, mcp__plugin_blender_blender__import_asset, "
    "mcp__plugin_blender_blender__disable_telemetry, mcp__plugin_vesma_vesma__vesma_search_graph, "
    "mcp__plugin_vesma_vesma__vesma_get_file_outline, mcp__plugin_vesma_vesma__vesma_get_code_snippet]"
)

RESEARCHER_ADAPTER_NOTE = (
    "> **zcode runtime adapter note**: a dedicated research worker (when registered) is "
    "the preferred web worker"
)


@pytest.fixture(scope="module")
def real_build(tmp_path_factory):
    """One build of the REAL canon, shared by the real-canon tests."""
    out = tmp_path_factory.mktemp("real") / "dist"
    result = zb.build_dist(REPO_ROOT, int_dir=INT_DIR)
    zb.materialize(result.files, out)
    return result, out


def test_real_canon_build_composition_and_goldens(real_build) -> None:
    result, out = real_build
    # composition 54/129/9 (acceptance #1; 52->50 on the 2026-12-23
    # vesma worker retirement — golden README re-pinned in the same act;
    # 50->54 + 127->128 (leg interim) -> 129 settled on the rebase onto line A (v0.57.0), CR-088: four
    # language-developer leaves + dev-self-check skill — goldens re-pinned
    # in the same act; re-settled to 129 on the named rebase onto the landed
    # line A test-integrity skill (3dd76955, v0.57.0).)
    assert result.agents == 61  # 2026-12-29: P8 roster wave +7 (54->61; 50->54 was dev-org)
    assert result.skills == 129
    assert result.commands == 9
    assert sorted(p.name for p in out.iterdir()) == [
        ".zcode-plugin", "LICENSE", "README.md", "agents", "commands", "skills",
    ]
    assert not (out / "com.github.copilot").exists()
    assert not (out / "plugin.json").exists()
    assert not any(k.startswith("drafts/") for k in result.files)

    # version lockstep: manifest == fragment == CHANGELOG released version (acceptance #3)
    released = zb.latest_version(REPO_ROOT / "CHANGELOG.md")
    assert released
    manifest = json.loads(result.files[".zcode-plugin/plugin.json"].decode("utf-8"))
    assert manifest["version"] == released == result.version
    assert result.marketplace_entry["version"] == released

    # golden pins against the ratified 0.52.0 baseline (version = the only variable)
    assert result.files["README.md"] == GOLDEN_README_0_52_0.encode("utf-8")
    assert result.files[".zcode-plugin/plugin.json"].decode("utf-8") == (
        GOLDEN_MANIFEST_0_52_0.replace("0.52.0", released)
    )
    assert result.marketplace_entry_bytes.decode("utf-8") == (
        GOLDEN_ENTRY_0_52_0.replace("0.52.0", released)
    )


def test_real_canon_hybrid_agents(real_build) -> None:
    result, out = real_build
    canon_agents = sorted((REPO_ROOT / "agents").glob("*.agent.md"))
    assert len(canon_agents) == 61  # 2026-12-29: P8 roster wave +7 bodies (54->61)
    for src in canon_agents:
        stem = src.name[: -len(".agent.md")]
        dist_text = result.files[f"agents/{zb.agent_slug(stem)}.md"].decode("utf-8")
        canon_text = src.read_text(encoding="utf-8")
        split = zb.split_frontmatter(canon_text)
        assert split is not None, src.name
        entries = zb.frontmatter_entries(split[0])
        # every non-tools frontmatter byte is the canon byte
        without_tools = [e for e in entries if e[0] != "tools"]
        assert dist_text.startswith("---\n" + zb.join_frontmatter(without_tools)), src.name
        # the tools: line is the last frontmatter entry, single, inline
        fm = zb.split_frontmatter(dist_text)[0]
        (tools_line,) = [ln for ln in fm.split("\n") if ln.startswith("tools:")]
        assert zb.TOOLS_LINE_RE.match(tools_line), src.name
        assert fm.split("\n")[-1] == tools_line, src.name
        # body verbatim
        assert dist_text.split("---\n", 2)[2] == canon_text.split("---\n", 2)[2], src.name

    # the three golden tools lists (acceptance #7)
    tech_lead = result.files["agents/gcw-tech-lead.md"].decode("utf-8")
    assert f"tools: {REAL_TECH_LEAD_TOOLS}" in tech_lead
    assert 'name: "GCW: Tech Lead"' in tech_lead           # display name kept
    assert "model_tier: strong-coding" in tech_lead
    assert "tool_profile: orchestrator" in tech_lead

    cascade = result.files["agents/gcw-cascade-quality.md"].decode("utf-8")
    assert f"tools: {REAL_CASCADE_QUALITY_TOOLS}" in cascade
    assert "name: cascade-quality" in cascade              # the bare name kept
    assert "tool_profile: worker-executor" in cascade

    animator = result.files["agents/gcw-3d-animator.md"].decode("utf-8")
    assert f"tools: {REAL_3D_ANIMATOR_TOOLS}" in animator
    assert "mcp__plugin_blender_blender__get_addon_status" in animator

    # no bare MCP name anywhere in any tools list (hub defect class 2)
    for rel in sorted(k for k in result.files if k.startswith("agents/")):
        fm = zb.split_frontmatter(result.files[rel].decode("utf-8"))[0]
        for tool in zb.extract_tools(fm):
            assert tool in zb.ZCODE_BUILTIN_OK or tool.startswith("mcp__plugin_"), (rel, tool)

    # FC-3: the researcher adapter note is canon content — body-verbatim keeps it
    researcher = result.files["agents/gcw-researcher.md"].decode("utf-8")
    assert RESEARCHER_ADAPTER_NOTE in researcher


def test_real_canon_skills_commands_identity(real_build) -> None:
    result, out = real_build
    # skills == canon, byte-for-byte (acceptance #6) — the diff -r equivalent
    canon_skills = zb._collect_canon_skills(REPO_ROOT)
    dist_skills = {k: v for k, v in result.files.items() if k.startswith("skills/")}
    assert dist_skills == canon_skills
    # commands == the 9 canon prompts, 1:1, verbatim bytes
    prompts = zb.canon_prompts(REPO_ROOT)
    assert len(prompts) == 9
    for name, copies in prompts.items():
        assert result.files[f"commands/{name}.md"] == copies[0].read_bytes()
    assert (out / "LICENSE").read_bytes() == (REPO_ROOT / "LICENSE").read_bytes()


def test_real_canon_lockstep_hub_port_zero_findings(real_build) -> None:
    """The hub grammar gate (FC-1 lockstep port) on the REAL dist: 0 findings."""
    result, out = real_build
    assert port_findings_on(result.files) == []
    # ...and on the materialized tree, read back from disk
    disk_files = zb._walk_files(out)
    assert port_findings_on(disk_files) == []
    # the builder's own layer-2 agrees: its full validate is clean
    rep = zb.validate_dist(result.files, canon=REPO_ROOT, marketplace_entry=result.marketplace_entry)
    assert rep.failures == [], rep.failures


def test_real_canon_builder_stricter_than_port_on_star() -> None:
    """The documented strictness pair: on `*` the hub port errs (unknown
    builtin) AND the builder's layer-2 errs with its own rule — `*` is err
    in BOTH layers (FC-1 acceptance #5)."""
    files = {
        "agents/gcw-x.md": b"---\nname: x\ntool_profile: p\ntools: ['*']\n---\n\nbody\n",
    }
    assert port_agent_findings(files["agents/gcw-x.md"].decode("utf-8")) == [
        "agent: unknown builtin '*'"
    ]
    rep = zb.validate_dist(files, canon=None)
    assert any("forbidden unconditionally" in f for f in rep.failures)


def test_real_canon_determinism(tmp_path) -> None:
    """Two real-canon builds produce identical trees (acceptance #2)."""
    first = zb.build_dist(REPO_ROOT, int_dir=INT_DIR)
    second = zb.build_dist(REPO_ROOT, int_dir=INT_DIR)
    assert first.files == second.files
    assert first.marketplace_entry_bytes == second.marketplace_entry_bytes
    out1, out2 = tmp_path / "r1", tmp_path / "r2"
    zb.materialize(first.files, out1)
    zb.materialize(second.files, out2)
    assert filecmp_walk(out1, out2) == []
