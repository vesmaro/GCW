#!/usr/bin/env python3
"""Gate: the W4 subagent memory fragment is coherent and still real in vesma.

W4 (archcom 149def1f): the five memory tool grants exist in THREE places
that must agree — the fragment definition (installer/memory_fragment.py),
the tool-profile catalog (9 profiles), the 15 role bodies, and the vesma
server itself (the committed MCP schema snapshot). This gate fails LOUDLY
on drift:

(a) PROFILE GRANTS — every target role resolves to a fragment profile and
    that profile carries all five canon grants ``vesma/<tool>`` (explicit
    singles, the loud-edit rule of the graph set);
(b) BODY ANCHORS — every role body anchors the canonical one-liner: all
    five tool names verbatim (word-bounded, so ``vesma_search`` never
    passes via ``vesma_search_graph``);
(c) SERVER CONTRACT — every fragment tool is present in
    ``schemas/vesma-memory-tools.json``; a name missing from the snapshot
    means vesma renamed or removed a tool — update the fragment and
    refresh the snapshot (``scripts/refresh_vesma_memory_schema.py``),
    never silently shrink the grant set.

CI has no vesma install: the snapshot is COMMITTED and this gate runs from
the file; the live probe is a developer/release-gate option. Exit codes:
0 = coherent, 1 = findings (loud), 2 = usage/environment error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[1]
if str(REPO_DEFAULT) not in sys.path:
    sys.path.insert(0, str(REPO_DEFAULT))  # the `installer` package lives here

from installer.memory_fragment import (  # noqa: E402
    MEMORY_GRANTS,
    MEMORY_TOOLS,
    SNAPSHOT_REL,
    TARGET_PROFILES,
    TARGET_ROLES,
)

#: The role frontmatter pin (line-anchored: the body prose of tech-lead
#: mentions `tool_profile:` backticked mid-line — never a profile pin).
_TOOL_PROFILE_LINE = re.compile(r"^tool_profile:\s*([A-Za-z0-9_-]+)\s*$", re.MULTILINE)


def _anchor_re(tool: str) -> re.Pattern[str]:
    """Word-bounded pattern for one tool name — `vesma_search` must not
    match inside `vesma_search_graph` (underscores are word characters, so
    the trailing boundary refuses the longer name)."""
    return re.compile(r"(?<![\w.])" + re.escape(tool) + r"(?![\w.])")


def check_profiles(root: Path) -> list[str]:
    """(a) the 15 roles × the 9 profiles × the five canon grants.

    Findings accumulate — a missing catalog must not mask the per-role
    verdicts (each invariant reports independently)."""
    try:
        import yaml
    except ImportError:
        return ["PyYAML is not installed — the gate cannot read "
                "tool-profiles.yaml (install the dev requirements)"]
    findings: list[str] = []
    catalog: dict = {}
    catalog_path = root / "tool-profiles.yaml"
    if not catalog_path.is_file():
        findings.append(f"{catalog_path}: not found — the gate cannot check profile grants")
    else:
        try:
            catalog = (yaml.safe_load(catalog_path.read_text(encoding="utf-8")) or {}).get("profiles") or {}
        except Exception as exc:
            findings.append(f"{catalog_path}: does not parse as YAML: {exc}")
    for stem in TARGET_ROLES:
        agent_path = root / "agents" / f"{stem}.agent.md"
        if not agent_path.is_file():
            findings.append(f"agents/{stem}.agent.md: not found — TARGET_ROLES drifted "
                            "from the repo (fix installer/memory_fragment.py)")
            continue
        text = agent_path.read_text(encoding="utf-8")
        pin = _TOOL_PROFILE_LINE.search(text)
        if not pin:
            findings.append(f"agents/{stem}.agent.md: no `tool_profile:` pin — "
                            "the gate cannot resolve the role's profile")
            continue
        profile = pin.group(1)
        if profile not in TARGET_PROFILES:
            findings.append(
                f"agents/{stem}.agent.md: tool_profile `{profile}` is not a fragment "
                f"profile {sorted(TARGET_PROFILES)} — update installer/memory_fragment.py "
                "or the role pin (the role must keep its memory grants)"
            )
            continue
        if profile not in catalog:
            findings.append(f"tool-profiles.yaml: profile `{profile}` (role {stem}) "
                            "is missing from the catalog")
            continue
        tools = (catalog.get(profile) or {}).get("tools") or []
        for grant in MEMORY_GRANTS:
            if grant not in tools:
                findings.append(
                    f"tool-profiles.yaml: profile `{profile}` (role {stem}) lost the "
                    f"memory grant `{grant}` — removing it silently revokes the "
                    "subagent's memory access; restore the single"
                )
    return findings


def check_roles(root: Path) -> list[str]:
    """(b) every role body anchors all five tool names verbatim."""
    findings: list[str] = []
    for stem in TARGET_ROLES:
        agent_path = root / "agents" / f"{stem}.agent.md"
        if not agent_path.is_file():
            continue  # already reported by check_profiles
        body = agent_path.read_text(encoding="utf-8")
        for tool in MEMORY_TOOLS:
            if not _anchor_re(tool).search(body):
                findings.append(
                    f"agents/{stem}.agent.md: the memory anchor is incomplete — "
                    f"`{tool}` is not mentioned in the body; restore the canonical "
                    "one-liner (installer/memory_fragment.py MEMORY_ONE_LINER)"
                )
    return findings


def check_snapshot(root: Path) -> list[str]:
    """(c) the committed MCP schema snapshot still carries every fragment tool."""
    findings: list[str] = []
    snapshot_path = root / SNAPSHOT_REL
    if not snapshot_path.is_file():
        return [
            f"{SNAPSHOT_REL}: not found — the gate cannot verify the server contract; "
            "refresh the snapshot from a live server: "
            "python3 scripts/refresh_vesma_memory_schema.py"
        ]
    try:
        doc = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{SNAPSHOT_REL}: unreadable as JSON: {exc} — refresh the snapshot "
                "with scripts/refresh_vesma_memory_schema.py"]
    if not isinstance(doc, dict) or not isinstance(doc.get("tools"), list):
        return [f"{SNAPSHOT_REL}: malformed (expected an object with a tools list) — "
                "refresh the snapshot with scripts/refresh_vesma_memory_schema.py"]
    present = {str(name) for name in doc["tools"]}
    for tool in MEMORY_TOOLS:
        if tool not in present:
            findings.append(
                f"{SNAPSHOT_REL}: fragment tool `{tool}` is absent from the vesma MCP "
                f"snapshot (server {doc.get('server_version', '?')}) — vesma "
                "renamed/removed the tool — update the fragment "
                "(installer/memory_fragment.py) and refresh the snapshot "
                "(scripts/refresh_vesma_memory_schema.py); never shrink the grant "
                "set silently"
            )
    return findings


def run(root: Path) -> list[str]:
    """All three invariants; findings accumulate (report everything, not fail-fast)."""
    return check_profiles(root) + check_roles(root) + check_snapshot(root)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--root",
        default=None,
        help="repo root (default: the repo this script lives in)",
    )
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_DEFAULT
    findings = run(root)
    if findings:
        print("memory-fragment gate: FAILED")
        for finding in findings:
            print(f"  - {finding}")
        print(
            "\nThe subagent memory fragment (archcom 149def1f) must stay coherent: "
            "fragment constants (installer/memory_fragment.py), the 9 tool profiles, "
            "the 15 role bodies, and the committed vesma MCP snapshot "
            f"({SNAPSHOT_REL}). Refresh the snapshot from a live server with "
            "scripts/refresh_vesma_memory_schema.py."
        )
        return 1
    print(
        f"✓ memory-fragment gate: coherent — {len(TARGET_ROLES)} roles, "
        f"{len(TARGET_PROFILES)} profiles, {len(MEMORY_TOOLS)} tools, "
        "snapshot agrees"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
