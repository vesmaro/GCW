"""Contract tests for the W4 subagent memory fragment (archcom 149def1f).

The fragment (installer/memory_fragment.py) grants the five vesma memory
tools to 15 roles / 9 profiles as a MANAGED constant set. These tests pin
the contract three ways:

- coherence — fragment ↔ tool-profiles.yaml ↔ role bodies agree (all 15
  roles, all 9 profiles, all 5 grants, every body anchored);
- the committed vesma MCP schema snapshot covers the fragment, and the
  gate dies LOUDLY (exit != 0, tool name in the output) when the snapshot
  loses one — the rename/remove contract of the slice;
- the zcode plugin-pack build materializes the five canon singles as
  ``mcp__plugin_vesma_vesma__*`` (derived through the builder's own rename
  logic — ZCODE_FORMS), per the existing zcode-plugin-build test patterns.

No network, no live vesma server: CI runs these from the committed
snapshot (the live probe is scripts/refresh_vesma_memory_schema.py, a
developer/release-gate option).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import installer.memory_fragment as mf  # noqa: E402
import installer.zcode_plugin_build as zb  # noqa: E402

GATE_SCRIPT = REPO_ROOT / "scripts" / "check_memory_fragment.py"
SNAPSHOT_PATH = REPO_ROOT / mf.SNAPSHOT_REL


def _anchor_ok(body: str, tool: str) -> bool:
    """The same word-bounded anchor semantics the gate uses."""
    import re

    return bool(re.search(r"(?<![\w.])" + re.escape(tool) + r"(?![\w.])", body))


# ── (d) the fragment shapes are pinned against drift ─────────────────────────


def test_fragment_sizes_are_pinned() -> None:
    assert len(mf.TARGET_ROLES) == 15
    assert len(set(mf.TARGET_ROLES)) == 15
    assert len(mf.TARGET_PROFILES) == 9
    assert len(set(mf.TARGET_PROFILES)) == 9
    assert len(mf.MEMORY_TOOLS) == 5
    assert len(set(mf.MEMORY_TOOLS)) == 5


def test_memory_grants_are_canon_grammar() -> None:
    assert mf.MEMORY_GRANTS == tuple(f"vesma/{tool}" for tool in mf.MEMORY_TOOLS)


def test_one_liner_carries_all_five_names() -> None:
    for tool in mf.MEMORY_TOOLS:
        assert f"`{tool}`" in mf.MEMORY_ONE_LINER, tool


def test_zcode_forms_are_plugin_namespaced_via_builder_logic() -> None:
    expected = tuple(f"mcp__plugin_vesma_vesma__{tool}" for tool in mf.MEMORY_TOOLS)
    assert mf.ZCODE_FORMS == expected
    # The constant is DERIVED, not transcribed: re-running the builder's
    # rename logic over the canon grants reproduces it exactly.
    assert mf.zcode_forms() == expected
    assert all(not form.startswith("mcp__vesma__") for form in mf.ZCODE_FORMS)


# ── (a) profiles: every fragment profile carries all five grants ─────────────


def _catalog() -> dict:
    data = yaml.safe_load((REPO_ROOT / "tool-profiles.yaml").read_text(encoding="utf-8"))
    return data["profiles"]


def test_every_target_profile_carries_all_grants() -> None:
    catalog = _catalog()
    for profile in mf.TARGET_PROFILES:
        assert profile in catalog, f"profile `{profile}` missing from tool-profiles.yaml"
        tools = catalog[profile]["tools"]
        for grant in mf.MEMORY_GRANTS:
            assert grant in tools, f"profile `{profile}` lost memory grant `{grant}`"


def test_every_target_role_pins_a_fragment_profile() -> None:
    import re

    catalog = _catalog()
    pin_re = re.compile(r"^tool_profile:\s*([A-Za-z0-9_-]+)\s*$", re.MULTILINE)
    for stem in mf.TARGET_ROLES:
        text = (REPO_ROOT / "agents" / f"{stem}.agent.md").read_text(encoding="utf-8")
        pin = pin_re.search(text)
        assert pin, f"{stem} has no `tool_profile:` pin"
        profile = pin.group(1)
        assert profile in mf.TARGET_PROFILES, (
            f"{stem} pinned `{profile}` — outside the fragment profile set"
        )
        assert profile in catalog


# ── (b) role bodies: the one-liner anchor ────────────────────────────────────


def test_every_role_body_anchors_all_five_tools() -> None:
    for stem in mf.TARGET_ROLES:
        body = (REPO_ROOT / "agents" / f"{stem}.agent.md").read_text(encoding="utf-8")
        for tool in mf.MEMORY_TOOLS:
            assert _anchor_ok(body, tool), (
                f"agents/{stem}.agent.md does not anchor `{tool}` verbatim"
            )


def test_anchor_semantics_reject_graph_namesakes() -> None:
    # `vesma_search` must NOT be satisfied by `vesma_search_graph` (the
    # graph-grounding paragraphs of the senior roles carry the longer name).
    assert not _anchor_ok("prefer `vesma_search_graph` over grep", "vesma_search")
    assert _anchor_ok("call `vesma_search` first", "vesma_search")


# ── (c) the committed snapshot: the server contract ──────────────────────────


def test_committed_snapshot_covers_fragment() -> None:
    assert SNAPSHOT_PATH.is_file(), (
        f"{mf.SNAPSHOT_REL} missing — refresh it from a live server "
        "(scripts/refresh_vesma_memory_schema.py); the gate and CI run from it"
    )
    doc = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert doc["schema_version"] == mf.SNAPSHOT_SCHEMA_VERSION
    assert isinstance(doc["server_version"], str) and doc["server_version"]
    present = set(doc["tools"])
    for tool in mf.MEMORY_TOOLS:
        assert tool in present, f"snapshot lost `{tool}` — vesma renamed/removed it?"


def test_gate_is_green_over_the_real_repo() -> None:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import check_memory_fragment as gate

    assert gate.run(REPO_ROOT) == []


def _gate_exit(root: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(GATE_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_gate_dies_loudly_when_snapshot_loses_a_tool(tmp_path: Path) -> None:
    doc = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    doc["tools"] = [t for t in doc["tools"] if t != "vesma_add"]
    snapshot = tmp_path / mf.SNAPSHOT_REL
    snapshot.parent.mkdir(parents=True)
    snapshot.write_text(json.dumps(doc), encoding="utf-8")

    rc, output = _gate_exit(tmp_path)
    assert rc != 0, "the gate passed while the snapshot lost vesma_add"
    assert "vesma_add" in output
    assert "renamed/removed" in output  # the refresh hint, per the contract


def test_gate_dies_loudly_when_a_profile_loses_a_grant(tmp_path: Path) -> None:
    (tmp_path / "agents").mkdir()
    for stem in mf.TARGET_ROLES:
        shutil.copyfile(
            REPO_ROOT / "agents" / f"{stem}.agent.md", tmp_path / "agents" / f"{stem}.agent.md"
        )
    catalog = _catalog()
    lost = catalog["dba"]["tools"]
    lost.remove("vesma/vesma_recall_context")
    broken = {"profiles": {name: {"tools": catalog[name]["tools"]} for name in mf.TARGET_PROFILES}}
    (tmp_path / "tool-profiles.yaml").write_text(
        yaml.safe_dump(broken, sort_keys=False), encoding="utf-8"
    )

    rc, output = _gate_exit(tmp_path)
    assert rc != 0
    assert "vesma/vesma_recall_context" in output
    assert "dba" in output


def test_gate_names_missing_role_file(tmp_path: Path) -> None:
    """A TARGET_ROLES entry without its agent file is a loud fragment drift."""
    (tmp_path / "agents").mkdir()
    rc, output = _gate_exit(tmp_path)
    assert rc != 0
    assert "agents/executor.agent.md: not found" in output


# ── (c-build) the zcode pack materializes the fragment singles ────────────────

FRAGMENT_PROFILE_TOOLS = [
    "read", "search", "todos", "execute", "edit", "agent",
    *mf.MEMORY_GRANTS,
    "vesma/*",
]


def _fragment_fixture(tmp_path: Path) -> Path:
    """A minimal canon carrying a fragment profile — the make_fixture
    pattern of test_zcode_plugin_build.py, one memory-pinned agent."""
    root = tmp_path / "canon"
    (root / "agents").mkdir(parents=True)
    (root / "agents" / "mem.agent.md").write_text(
        "---\n"
        'name: "GCW: Mem Fixture"\n'
        "description: (GCW) Fixture agent over a fragment profile.\n"
        "tool_profile: memprofile\n"
        "user-invocable: true\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    skill = root / "plugins" / "gcw-dept" / "skills" / "skill-a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: skill-a\ndescription: (GCW) Fixture skill.\n---\n\nbody\n",
        encoding="utf-8",
    )
    prompts = root / "plugins" / "gcw-dept" / "prompts"
    prompts.mkdir(parents=True)
    (prompts / "gcw-mem.prompt.md").write_text(
        "---\ndescription: \"Run the mem fixture workflow.\"\n"
        'argument-hint: "[target]"\n---\n\n# /gcw-mem\n\nRun it.\n',
        encoding="utf-8",
    )
    (root / "tool-profiles.yaml").write_text(
        yaml.safe_dump(
            {"version": 1, "profiles": {"memprofile": {"tools": FRAGMENT_PROFILE_TOOLS}}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [7.7.7] - 2026-01-01\n\n### Added\n\n- x\n",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT fixture license\n", encoding="utf-8")
    return root


def test_zcode_build_materializes_fragment_singles(tmp_path: Path) -> None:
    root = _fragment_fixture(tmp_path)
    result = zb.build_dist(root, int_dir=REPO_ROOT / "integrations" / "zcode-plugin")
    agent = result.files["agents/gcw-mem.md"].decode("utf-8")
    for form in mf.ZCODE_FORMS:
        assert form in agent, f"the pack build did not materialize `{form}`"
        assert form.startswith("mcp__plugin_vesma_vesma__")
    assert "mcp__vesma__" not in agent  # never the bare form (hub defect class 2)
