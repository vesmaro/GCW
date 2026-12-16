"""Snapshot build + persistence for tool_budget_audit.

An inventory is fully derived from the tree: two runs over one tree
produce identical counters (roadmap acceptance T1, pinned by tests).
The only run-to-run variance is the metadata (created_at, commit,
root) — deliberately excluded from the state_digest so a snapshot
stays verifiable across checkouts.

Persistence: write_snapshot produces the machine-readable JSON the
delta mode consumes; load_snapshot verifies the state_digest and the
totals block — hand-edited snapshots are refused (fail-closed: a
doctored baseline would forge the delta signal).
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Optional

from .model import (AgentEntry, Inventory, ProfileEntry, ServerEntry,
                    ToolBudgetAuditError, ident_segments)
from .surface import discover, agent_weight_parts, server_entries


def head_commit(root: Path) -> str | None:
    """HEAD digest of the scanned repo, or None outside a git repo."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _single(files: list, kind: str) -> object:
    """The one SurfaceFile of a singleton kind, fail-closed."""
    matches = [f for f in files if f.kind == kind]
    if len(matches) != 1:
        raise ToolBudgetAuditError(
            f"surface discovery returned {len(matches)} entries for {kind}")
    item = matches[0]
    if item.read_issue:
        raise ToolBudgetAuditError(f"{item.relpath}: {item.read_issue}")
    if item.error:
        where = f"{item.relpath}:{item.error_line}" if item.error_line else item.relpath
        raise ToolBudgetAuditError(f"{where}: {item.error}")
    return item.doc


def build_inventory(root: Path) -> Inventory:
    """Read the whole surface strictly and derive the inventory.

    Any read/parse/shape failure is an operational error — a partially
    read surface would silently undercount weights and forge a
    too-low budget gate."""
    root = root.resolve()
    if not root.is_dir():
        raise ToolBudgetAuditError(f"inventory root is not a directory: {root}")

    files = discover(root)
    parts: list[tuple[str, str, Optional[str], int, int]] = []
    for item in (f for f in files if f.kind == "agent"):
        if item.read_issue or item.error:
            where = f"{item.relpath}:{item.error_line}" if item.error_line else item.relpath
            detail = item.read_issue or item.error
            raise ToolBudgetAuditError(f"{where}: {detail}")
        name, profile, words, segments = agent_weight_parts(item)
        parts.append((item.relpath, name, profile, words, segments))

    from .model import weight_of, heavy_flags
    agent_flags = heavy_flags([weight_of(p[3], p[4]) for p in parts])
    agents = tuple(
        AgentEntry(path=p[0], name=p[1], profile=p[2], description_words=p[3],
                   inline_tool_segments=p[4],
                   flag="heavy" if heavy else None)
        for p, heavy in zip(parts, agent_flags))

    profiles_doc = _single(files, "tool-profiles")
    if not isinstance(profiles_doc, dict) or \
            not isinstance(profiles_doc.get("profiles"), dict):
        raise ToolBudgetAuditError(
            "tool-profiles.yaml must be a mapping with a 'profiles' mapping")
    profile_parts: list[tuple[str, tuple[str, ...], int]] = []
    for name in sorted(profiles_doc["profiles"]):
        entry = profiles_doc["profiles"][name]
        if not isinstance(entry, dict) or not isinstance(entry.get("tools"), list) \
                or not all(isinstance(t, str) for t in entry["tools"]):
            raise ToolBudgetAuditError(
                f"tool-profiles.yaml: profile {name!r} must be a mapping "
                f"with a 'tools' list of strings")
        grants = tuple(entry["tools"])
        profile_parts.append(
            (str(name), grants, sum(ident_segments(t) for t in grants)))
    profile_flags = heavy_flags([weight_of(0, p[2]) for p in profile_parts])
    profiles = tuple(
        ProfileEntry(name=p[0], grants=p[1], tool_segments=p[2],
                     flag="heavy" if heavy else None)
        for p, heavy in zip(profile_parts, profile_flags))

    mcp_doc = _single(files, "mcp-json")
    servers = tuple(ServerEntry(name=name, kind=kind)
                    for name, kind in server_entries(mcp_doc, "mcp/mcp.json"))

    return Inventory(
        created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        commit=head_commit(root),
        root=str(root),
        agents=agents,
        profiles=profiles,
        servers=servers,
    )


def write_snapshot(inventory: Inventory, path: Path) -> dict:
    """Persist a snapshot; returns a small summary for the CLI."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_snapshot_text(inventory), encoding="utf-8")
    return {"path": str(path), "totals": inventory.totals}


def _snapshot_text(inventory: Inventory) -> str:
    import json
    return json.dumps(inventory.as_dict(), ensure_ascii=False, indent=2,
                      sort_keys=True) + "\n"


def load_snapshot(path: Path) -> Inventory:
    """Load + integrity-check a snapshot (refuses hand edits)."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ToolBudgetAuditError(f"snapshot unreadable: {path} "
                                   f"({exc.__class__.__name__})") from exc
    import json
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise ToolBudgetAuditError(f"snapshot corrupt JSON: {path}") from exc
    return Inventory.from_dict(doc)
