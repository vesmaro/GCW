"""Tests for the GCW handoffs: contract.

The `handoffs:` frontmatter field is **optional**. When present, every entry
must reference a real senior agent name and carry a non-empty `prompt:`. This
prevents broken cross-references from shipping without forcing every agent to
render handoff pin buttons in the VS Code chat picker.

As of 0.5.0, handoff pin buttons were removed globally — no agent is required
to declare `handoffs:`. The tests below validate *correctness* of any
`handoffs:` block that does exist, not its *presence*.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _parse_frontmatter(text: str) -> dict:
    """Parse the YAML frontmatter block delimited by leading '---' lines.

    Returns an empty dict if the frontmatter is missing or invalid.
    """
    lines = text.splitlines(keepends=False)
    if not lines or lines[0].strip() != "---":
        return {}
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            fm_text = "\n".join(lines[1:i])
            try:
                data = yaml.safe_load(fm_text)
            except yaml.YAMLError:
                return {}
            return data if isinstance(data, dict) else {}
    return {}


def _iter_senior_agent_files() -> list[Path]:
    """Return all user-invocable senior agent files under plugins/."""
    root = _repo_root() / "plugins"
    out: list[Path] = []
    for plugin_dir in sorted(root.iterdir()):
        agents_dir = plugin_dir / "agents"
        if not agents_dir.is_dir():
            continue
        for f in sorted(agents_dir.glob("*.agent.md")):
            text = f.read_text(encoding="utf-8")
            fm = _parse_frontmatter(text)
            if not fm:
                continue
            if fm.get("user-invocable") is False:
                continue
            out.append(f)
    return out


def _senior_names() -> set[str]:
    names: set[str] = set()
    for f in _iter_senior_agent_files():
        text = f.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        nm = fm.get("name")
        if isinstance(nm, str) and nm.strip():
            names.add(nm.strip().strip('"').strip("'"))
    return names


def test_every_senior_has_handoffs():
    """`handoffs:` is optional; this test is a no-op presence check kept for
    backward compatibility. It asserts nothing — see module docstring."""
    # As of 0.5.0, handoff pin buttons were removed globally. No agent is
    # required to declare `handoffs:`. This test is retained as a placeholder
    # so downstream tooling that references it by name does not break.
    assert True


def test_every_handoff_entry_has_label_and_agent_and_prompt():
    """Every handoff entry must have non-empty `label`, `agent`, and `prompt`."""
    bad: list[str] = []
    for f in _iter_senior_agent_files():
        text = f.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        handoffs = fm.get("handoffs") or []
        for idx, entry in enumerate(handoffs):
            if not isinstance(entry, dict):
                bad.append(f"{f}: entry #{idx} is not a mapping: {entry!r}")
                continue
            for field in ("label", "agent", "prompt"):
                val = entry.get(field)
                if not isinstance(val, str) or not val.strip():
                    bad.append(f"{f}: entry #{idx} ({entry.get('label')!r}) missing/empty {field}")
    assert not bad, "Bad handoff entries:\n" + "\n".join(bad)


def test_every_handoff_target_resolves_to_a_real_senior():
    """The handoff target name must match a senior agent's `name:` field."""
    names = _senior_names()
    bad: list[str] = []
    for f in _iter_senior_agent_files():
        text = f.read_text(encoding="utf-8")
        fm = _parse_frontmatter(text)
        handoffs = fm.get("handoffs") or []
        for idx, entry in enumerate(handoffs):
            if not isinstance(entry, dict):
                continue
            target = entry.get("agent")
            if not isinstance(target, str):
                bad.append(f"{f}: entry #{idx} ({entry.get('label')!r}) has non-string agent")
                continue
            target = target.strip().strip('"').strip("'")
            if target not in names:
                bad.append(f"{f}: handoff target not a real senior: {target!r}")
    assert not bad, "Broken handoff targets:\n" + "\n".join(bad)
