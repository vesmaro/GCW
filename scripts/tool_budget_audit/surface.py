"""Surface discovery + strict reading for tool_budget_audit (v1 scope).

The audited surface (card ECC/F0/S2):

* ``agents/*.agent.md`` — frontmatter description + any inline tools;
* ``tool-profiles.yaml`` — the profile grant lists;
* ``mcp/mcp.json`` — declared MCP servers.

NOT in v1 (recorded in the README): skills, instructions,
``plugins/*/agents/*`` mirrors, AGENTS.md. The inventory measures the
declaration surface the card names; widening it is a schema change
(snapshot_version bump), not a silent extra.

Reading reuses the ONE YAML-subset parser of this repo
(``config_shield.yamlmini`` — proven against exactly this surface and
locked by its own test suite) instead of growing a second dialect.
Reading is strict: a file that cannot be decoded as UTF-8, or a
document outside the parser subset, is an operational error — a
partially-read surface would silently UNDERCOUNT weights and forge a
too-low budget gate (fail-closed).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config_shield.yamlmini import ParseError, parse, parse_frontmatter

from .model import ToolBudgetAuditError, ident_segments, prose_words

KIND_AGENT = "agent"
KIND_PROFILES = "tool-profiles"
KIND_MCP = "mcp-json"


@dataclass
class SurfaceFile:
    kind: str
    relpath: str                    # repo-relative, forward slashes
    text: str = ""
    read_issue: str = ""            # strict read failed → fail-closed
    doc: object = None              # parsed doc (profiles / mcp kinds)
    fm: Optional[dict] = None       # parsed frontmatter (agent kind)
    error: str = ""
    error_line: int = 0
    lines: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.read_issue and not self.error


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _read_strict(path: Path) -> tuple[str, str]:
    """(text, issue) — issue empty when the strict read succeeded."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return "", f"unreadable: {exc.__class__.__name__}"
    if b"\x00" in raw[:8192]:
        return "", "binary content (NUL byte)"
    try:
        return raw.decode("utf-8"), ""
    except UnicodeDecodeError:
        return "", "not valid utf-8 (strict decode refused)"


def _load_agent(root: Path, path: Path) -> SurfaceFile:
    item = SurfaceFile(kind=KIND_AGENT, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    try:
        item.fm, _body_start = parse_frontmatter(item.text, item.relpath)
    except ParseError as exc:
        item.error = exc.reason
        item.error_line = exc.line
    return item


def _load_yaml(root: Path, path: Path, kind: str) -> SurfaceFile:
    item = SurfaceFile(kind=kind, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    try:
        item.doc = parse(item.text, item.relpath)
    except ParseError as exc:
        item.error = exc.reason
        item.error_line = exc.line
    return item


def _load_mcp(root: Path, path: Path) -> SurfaceFile:
    import json
    item = SurfaceFile(kind=KIND_MCP, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    try:
        item.doc = json.loads(item.text)
    except ValueError as exc:
        item.error = f"invalid JSON: {exc.__class__.__name__}"
        item.error_line = 1
    return item


def discover(root: Path) -> list[SurfaceFile]:
    """Build the surface list. Missing anchors are read-issue entries —
    the caller (inventory.py) turns any issue into a fail-closed error;
    a missing anchor must never silently shrink the audited surface."""
    files: list[SurfaceFile] = []

    agents_dir = root / "agents"
    if agents_dir.is_dir():
        for path in sorted(agents_dir.glob("*.agent.md")):
            files.append(_load_agent(root, path))
    else:
        files.append(SurfaceFile(kind=KIND_AGENT, relpath="agents/",
                                 read_issue="agents/ directory missing"))

    profiles = root / "tool-profiles.yaml"
    if profiles.is_file():
        files.append(_load_yaml(root, profiles, KIND_PROFILES))
    else:
        files.append(SurfaceFile(kind=KIND_PROFILES, relpath="tool-profiles.yaml",
                                 read_issue="tool-profiles.yaml missing"))

    mcp_json = root / "mcp" / "mcp.json"
    if mcp_json.is_file():
        files.append(_load_mcp(root, mcp_json))
    else:
        files.append(SurfaceFile(kind=KIND_MCP, relpath="mcp/mcp.json",
                                 read_issue="mcp/mcp.json missing"))

    return files


def _fm_str(fm: dict, key: str, where: str) -> Optional[str]:
    value = fm.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ToolBudgetAuditError(
            f"{where}: frontmatter {key!r} must be a string, "
            f"got {value.__class__.__name__}")
    return value


def agent_weight_parts(item: SurfaceFile) -> tuple[str, Optional[str], int, int]:
    """(name, tool_profile, description_words, inline_tool_segments)
    extracted STRICTLY from a parsed agent frontmatter."""
    fm = item.fm or {}
    name = _fm_str(fm, "name", item.relpath) or Path(item.relpath).stem
    profile = _fm_str(fm, "tool_profile", item.relpath)
    description = _fm_str(fm, "description", item.relpath)
    words = prose_words(description) if description else 0
    segments = 0
    tools = fm.get("tools")
    if tools is not None:
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            raise ToolBudgetAuditError(
                f"{item.relpath}: frontmatter 'tools' must be a list of strings")
        segments = sum(ident_segments(t) for t in tools)
    return name, profile, words, segments


def server_entries(doc: object, where: str) -> list[tuple[str, str]]:
    """(name, kind) pairs from a parsed mcp.json document. The file
    declares SERVERS; per-server tool inventories are runtime state
    and are deliberately not represented here."""
    if not isinstance(doc, dict) or not isinstance(doc.get("servers"), dict):
        raise ToolBudgetAuditError(f"{where}: mcp.json must be an object "
                                   f"with a 'servers' mapping")
    out: list[tuple[str, str]] = []
    for name in sorted(doc["servers"]):
        entry = doc["servers"][name]
        if not isinstance(entry, dict):
            raise ToolBudgetAuditError(
                f"{where}: server {name!r} entry must be an object")
        if isinstance(entry.get("command"), str):
            kind = "command"
        elif isinstance(entry.get("type"), str):
            kind = entry["type"]
        else:
            kind = "unknown"
        out.append((str(name), kind))
    return out
