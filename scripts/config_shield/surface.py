"""Surface discovery + strict reading for config_shield (v1 scope).

v1 surface (contract §2; archcommittee 2026-12-05):

* ``agents/*.agent.md``
* ``skills/**/SKILL.md`` (recursive)
* ``tool-profiles.yaml``
* ``mcp/mcp.json``
* ``instructions/*.md`` (top level)

NOT in v1 (v1.1 backlog, recorded in the README): AGENTS.md mirrors,
``integrations/*``, ``models.yaml``, ``canon/registry.md``, SARIF.

Reading is strict: a file that cannot be decoded as UTF-8 or contains a
NUL byte becomes a :class:`ReadIssue` (the caller turns it into a
fail-closed misconfiguration finding) — mangled text is never silently
scanned as if it were clean.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .yamlmini import ParseError, parse, parse_frontmatter

KIND_AGENT = "agent"
KIND_SKILL = "skill"
KIND_INSTRUCTION = "instruction"
KIND_PROFILES = "tool-profiles"
KIND_MCP = "mcp-json"


@dataclass
class SurfaceFile:
    kind: str
    relpath: str           # repo-relative, forward slashes — report identity
    text: str = ""
    read_issue: str = ""   # non-empty: strict read failed (fail-closed)
    fm: Optional[dict] = None
    fm_error: str = ""     # frontmatter ParseError reason (md kinds only)
    fm_error_line: int = 0
    parse_error: str = ""  # structured-kind parse failure (yaml/json)
    parse_error_line: int = 0
    doc: object = None     # parsed profiles/mcp document
    lines: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.read_issue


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


def _load_md(root: Path, path: Path, kind: str) -> SurfaceFile:
    item = SurfaceFile(kind=kind, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    # frontmatter is REQUIRED for agents/skills (adapter contract) and
    # OPTIONAL for instructions — but when present it must parse
    # (fail-closed applies to every kind that carries one)
    if kind == KIND_INSTRUCTION and \
            (not item.lines or item.lines[0].strip() != "---"):
        return item
    try:
        item.fm, _body_start = parse_frontmatter(item.text, item.relpath)
    except ParseError as exc:
        item.fm_error = exc.reason
        item.fm_error_line = exc.line
    return item


def _load_profiles(root: Path, path: Path) -> SurfaceFile:
    item = SurfaceFile(kind=KIND_PROFILES, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    try:
        item.doc = parse(item.text, item.relpath)
    except ParseError as exc:
        item.parse_error = exc.reason
        item.parse_error_line = exc.line
    return item


def _load_mcp(root: Path, path: Path) -> SurfaceFile:
    item = SurfaceFile(kind=KIND_MCP, relpath=_rel(root, path))
    item.text, item.read_issue = _read_strict(path)
    if item.read_issue:
        return item
    item.lines = item.text.splitlines()
    import json

    try:
        item.doc = json.loads(item.text)
    except ValueError as exc:
        item.parse_error = f"invalid JSON: {exc.__class__.__name__}"
        item.parse_error_line = 1
    return item


def discover(root: Path) -> list[SurfaceFile]:
    """Build the v1 surface list. Missing REQUIRED anchors (the
    tool-profiles.yaml / mcp/mcp.json files themselves) are represented
    as SurfaceFile entries with a read_issue — fail-closed, never a
    silent shrink of the audited surface."""
    files: list[SurfaceFile] = []

    agents_dir = root / "agents"
    if agents_dir.is_dir():
        for path in sorted(agents_dir.glob("*.agent.md")):
            files.append(_load_md(root, path, KIND_AGENT))
    else:
        files.append(SurfaceFile(kind=KIND_AGENT, relpath="agents/",
                                 read_issue="agents/ directory missing"))

    skills_dir = root / "skills"
    if skills_dir.is_dir():
        for path in sorted(skills_dir.rglob("SKILL.md")):
            files.append(_load_md(root, path, KIND_SKILL))
    else:
        files.append(SurfaceFile(kind=KIND_SKILL, relpath="skills/",
                                 read_issue="skills/ directory missing"))

    instructions_dir = root / "instructions"
    if instructions_dir.is_dir():
        for path in sorted(instructions_dir.glob("*.md")):
            files.append(_load_md(root, path, KIND_INSTRUCTION))
    else:
        files.append(SurfaceFile(kind=KIND_INSTRUCTION, relpath="instructions/",
                                 read_issue="instructions/ directory missing"))

    profiles = root / "tool-profiles.yaml"
    if profiles.is_file():
        files.append(_load_profiles(root, profiles))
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
