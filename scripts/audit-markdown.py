#!/usr/bin/env python3
"""
Authoritative Markdown audit for the GCW project.

This is NOT a general markdown linter (use markdownlint-cli2 / lint-markdown.py
for MD0xx style rules). This tool finds the classes of defects that BREAK
loading, parsing, or rendering:

  CRITICAL — breaks parsing / loading:
    FM_INVALID       YAML frontmatter does not parse (applyTo/description unreadable)
    UNCLOSED_FENCE   a ``` opening has no matching closing fence

  HIGH — breaks rendering / lint:
    FENCE_AS_HEADING real MD003 damage: `` ## ```yaml `` (heading + fence glued)
    FM_DUP_KEYS      duplicate keys in YAML frontmatter
    PLUGIN_DANGLING  plugin.json lists an agent/skill that has no matching file

  MEDIUM — style / metadata:
    BROKEN_LINK      `` [text](relative/path.md) `` points at a non-existent file
    HEADING_SKIP     heading level jumps by more than one (markdownlint MD001)

By design this tool ELIMINATES the four false-positive classes reported by the
earlier inline deep-audit (2026-08-08):

  * FENCE_WITH_CONTENT `` ```mermaid `` / `` ```yaml `` is a LEGITIMATE language
    tag, not content. We only flag a fence that carries non-language content
    after the tag (`` ```bash extra text ``).
  * HEADING_SKIP we honour frontmatter: the first body heading after ``---`` is
    the top level; subsequent headings must increment by at most one.
  * STRAY_FM_MARKER `` --- `` in the body is a horizontal rule or a YAML
    delimiter inside a code block. We only consider it suspect when it appears
    OUTSIDE any code fence, and even then we do not flag it (horizontal rules are
    legal). The earlier tool produced 606 false positives here.
  * ODD_BACKTICK multi-line code spans are legal in CommonMark. We only check
    fence parity at file scope (paired open/close), not inline backtick parity.

Usage:
    python3 scripts/audit-markdown.py                # audit whole repo
    python3 scripts/audit-markdown.py path/to/file   # audit specific file(s)
    python3 scripts/audit-markdown.py --json         # machine-readable output
    python3 scripts/audit-markdown.py --severity CRITICAL,HIGH

Exit codes:
    0  no findings at or above the severity filter
    1  findings present at or above the severity filter
    2  tool error (could not read files, etc.)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

# --- optional YAML support -------------------------------------------------
# PyYAML is listed in requirements-dev.txt. If unavailable we degrade: FM_INVALID
# cannot be checked and we warn once. We never hard-fail on a missing optional
# dependency (graceful degradation, per the Vesma pack memory canon).
try:
    import yaml  # type: ignore
    _HAVE_YAML = True
except ImportError:  # pragma: no cover
    _HAVE_YAML = False


# ---------------------------------------------------------------------------
# Severity model
# ---------------------------------------------------------------------------

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
DEFAULT_SEVERITY = "MEDIUM"  # report CRITICAL + HIGH + MEDIUM by default


@dataclass
class Finding:
    code: str
    severity: str
    file: str
    line: int           # 1-based; 0 if file-level
    message: str
    detail: str = ""

    def fmt(self) -> str:
        loc = self.file
        if self.line:
            loc = f"{self.file}:{self.line}"
        tail = f" — {self.detail}" if self.detail else ""
        return f"[{self.severity}] {self.code} {loc}: {self.message}{tail}"


# ---------------------------------------------------------------------------
# File discovery
# ---------------------------------------------------------------------------

EXCLUDE_DIRS = {
    ".git", "node_modules", "__pycache__", ".history",
    "artifacts", ".pytest_cache", ".venv", "venv",
}


def find_markdown_files(roots: list[Path]) -> list[Path]:
    """Return all ``.md`` files under the given roots, excluding noise dirs."""
    out: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if root.is_file():
            if root.suffix == ".md" and root not in seen:
                out.append(root)
                seen.add(root)
            continue
        for p in sorted(root.rglob("*.md")):
            if any(part in EXCLUDE_DIRS for part in p.parts):
                continue
            if p in seen:
                continue
            seen.add(p)
            out.append(p)
    return out


# ---------------------------------------------------------------------------
# Low-level markdown helpers (shared by all checks)
# ---------------------------------------------------------------------------

FENCE_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})")
FENCE_OPENER_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")
SETTEXT_UNDERLINE_RE = re.compile(r"^(=+|-+)\s*$")
ATX_HEADING_RE = re.compile(r"^(#{1,6})(\s|$)")


def split_frontmatter(lines: list[str]) -> tuple[list[str], int]:
    """Return (frontmatter_lines, body_start_index).

    frontmatter_lines is empty if the file has none. body_start_index is the
    index of the first line after the closing ``---``.
    """
    if len(lines) < 2 or lines[0].rstrip("\n") != "---":
        return [], 0
    for i in range(1, len(lines)):
        if lines[i].rstrip("\n") == "---":
            return lines[1:i], i + 1
    # No closing ---: treat as no frontmatter (will be flagged elsewhere)
    return [], 0


def compute_fence_state(lines: list[str]) -> list[int]:
    """For each line index return -1 if outside a fence, else the indent of the
    fence opener that is currently open (>=0). Used to skip code-block content.
    """
    state = [-1] * len(lines)
    in_fence = False
    opener_indent = 0
    for i, line in enumerate(lines):
        m = FENCE_OPENER_RE.match(line)
        if not in_fence:
            if m:
                in_fence = True
                opener_indent = len(m.group(1))
                # the opener line itself is "on the boundary"; mark it outside
                # so heading/link checks still treat it as a structural line.
                state[i] = -1
            else:
                state[i] = -1
        else:
            # closing fence: same indent and same marker char as opener
            cm = re.match(r"^(\s{0,3})(`{3,}|~{3,})", line)
            if cm and len(cm.group(1)) == opener_indent:
                # only closes if marker kind matches what we track; we are lax
                # here because mixed backtick/tilde closers are rare and the
                # parity check below catches true unbalanced cases.
                in_fence = False
                opener_indent = 0
                state[i] = -1
            else:
                state[i] = opener_indent
    return state


def analyze_fences(
    lines: list[str],
) -> tuple[list[tuple[int, int]], list[int]]:
    """Walk lines once and return ``(pairs, unclosed_openers)``.

    ``pairs`` is a list of ``(open_idx, close_idx)`` for every well-formed
    fenced block. ``unclosed_openers`` is a list of opener line indices whose
    block was never closed.

    Closing rules (CommonMark): a fence is closed by a line that starts with
    the same marker char (`` ` `` or ``~``), is indented no more than the
    opener, and carries NO info string. Everything else that matches the
    fence-opener regex is a new opener (possibly nested).

    This single pass is authoritative: it avoids the double-counting false
    positive where a closing fence (which also matches the opener regex) is
    mistaken for an unbalanced opener.
    """
    pairs: list[tuple[int, int]] = []
    stack: list[tuple[int, str, int]] = []  # (line_idx, marker_char, indent)
    for i, line in enumerate(lines):
        m = FENCE_OPENER_RE.match(line)
        if not m:
            continue
        indent = len(m.group(1))
        marker = m.group(2)[0]  # '`' or '~'
        info = m.group(3).strip()
        if stack:
            top_idx, top_marker, top_indent = stack[-1]
            # A closing fence: same marker, indent <= opener indent, no info.
            if marker == top_marker and indent <= top_indent and not info:
                stack.pop()
                pairs.append((top_idx, i))
                continue
        # Otherwise this line opens a new (possibly nested) fence.
        stack.append((i, marker, indent))
    unclosed = [idx for idx, _, _ in stack]
    return pairs, unclosed


def compute_fence_pairs(lines: list[str]) -> list[tuple[int, int]]:
    """Back-compat shim — returns only the pairs from :func:`analyze_fences`."""
    pairs, _ = analyze_fences(lines)
    return pairs


def is_inside_fence(line_idx: int, fence_state: list[int]) -> bool:
    return 0 <= line_idx < len(fence_state) and fence_state[line_idx] >= 0


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_frontmatter_validity(
    path: Path, lines: list[str], fm_lines: list[str]
) -> list[Finding]:
    """FM_INVALID — does the YAML frontmatter parse?"""
    if not fm_lines:
        return []
    if not _HAVE_YAML:
        return []  # graceful degradation
    fm_text = "\n".join(fm_lines)
    try:
        yaml.safe_load(fm_text)
    except yaml.YAMLError as e:
        msg = str(e).strip().replace("\n", " ")
        # the FM block closes at index len(fm_lines)+1 (--- opener + fm lines)
        return [Finding(
            code="FM_INVALID",
            severity="CRITICAL",
            file=str(path),
            line=1,
            message="YAML frontmatter does not parse — applyTo/description will be unreadable",
            detail=msg[:200],
        )]
    return []


def check_frontmatter_dup_keys(
    path: Path, lines: list[str], fm_lines: list[str]
) -> list[Finding]:
    """FM_DUP_KEYS — duplicate top-level keys in frontmatter (last-wins silently)."""
    if not fm_lines:
        return []
    seen: dict[str, int] = {}
    findings: list[Finding] = []
    for i, raw in enumerate(fm_lines):
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:", raw)
        if not m:
            continue
        key = m.group(1)
        line_no = i + 2  # +1 for 1-based, +1 for opening ---
        if key in seen:
            findings.append(Finding(
                code="FM_DUP_KEYS",
                severity="HIGH",
                file=str(path),
                line=line_no,
                message=f"duplicate frontmatter key '{key}' (first at line {seen[key]})",
            ))
        else:
            seen[key] = line_no
    return findings


def check_unclosed_fences(
    path: Path, lines: list[str], unclosed_openers: list[int]
) -> list[Finding]:
    """UNCLOSED_FENCE — a ``` opener with no matching close.

    ``unclosed_openers`` is produced by :func:`analyze_fences` (single pass,
    authoritative) and contains ONLY genuine openers that never closed —
    closing fences are never in this list, so there is no double-counting.
    """
    findings: list[Finding] = []
    for idx in unclosed_openers:
        findings.append(Finding(
            code="UNCLOSED_FENCE",
            severity="CRITICAL",
            file=str(path),
            line=idx + 1,
            message="code fence opened but never closed",
            detail=lines[idx].rstrip()[:60],
        ))
    return findings


def check_fence_as_heading(path: Path, lines: list[str]) -> list[Finding]:
    """FENCE_AS_HEADING — the MD003 damage signature: `` ## ```yaml ``.

    A heading line whose visible text BEGINS with a fence marker is always
    damage: someone (the MD003 setext fixer) glued a fence opener to a
    setext underline. This never appears in well-formed markdown.
    """
    findings: list[Finding] = []
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s*", line)
        if not m:
            continue
        rest = line[m.end():]
        if rest.startswith("```") or rest.startswith("~~~"):
            findings.append(Finding(
                code="FENCE_AS_HEADING",
                severity="HIGH",
                file=str(path),
                line=i + 1,
                message="heading line starts with a code fence — MD003 setext damage",
                detail=line.rstrip()[:80],
            ))
    return findings


def check_heading_skip(
    path: Path, lines: list[str], body_start: int, fence_state: list[int]
) -> list[Finding]:
    """HEADING_SKIP — heading level jumps by more than one (markdownlint MD001).

    Honours frontmatter: the first body heading sets the floor; subsequent
    headings may increment by at most one level. Decrements of any size are
    allowed (this matches markdownlint MD001 behaviour).
    """
    findings: list[Finding] = []
    prev_level = 0
    for i in range(body_start, len(lines)):
        if is_inside_fence(i, fence_state):
            continue
        m = ATX_HEADING_RE.match(lines[i])
        if not m:
            continue
        # ensure the line is not actually a fence-as-heading (already flagged)
        rest = lines[i][len(m.group(1)):].lstrip()
        if rest.startswith("```") or rest.startswith("~~~"):
            continue
        level = len(m.group(1))
        if prev_level and level > prev_level + 1:
            findings.append(Finding(
                code="HEADING_SKIP",
                severity="MEDIUM",
                file=str(path),
                line=i + 1,
                message=f"heading level jumps {prev_level} -> {level} (max +1)",
            ))
        prev_level = level
    return findings


# Inline link regex: [text](dest). Excludes images ![alt](src) via negative
# lookbehind; excludes reference-style [text][ref] and code spans.
INLINE_LINK_RE = re.compile(r"(?<![\\!])\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

# Placeholder link targets that appear inside TEMPLATE files as worked
# examples (``[link](url)``, ``[other](path-to-other.md)``). They are not
# real links and must not be reported as BROKEN_LINK.
PLACEHOLDER_TARGETS = {"url", "path-to-other.md", "./run.sh", "path/to/file"}


def _is_template_file(path: Path) -> bool:
    """TEMPLATE files carry worked examples with placeholder paths.

    Files whose stem ends in ``_TEMPLATE`` (or contains ``TEMPLATE``) hold
    documentation *about* the link syntax, not real links.
    """
    name = path.stem.upper()
    return "TEMPLATE" in name


def check_broken_links(
    path: Path, lines: list[str], fence_state: list[int], repo_root: Path
) -> list[Finding]:
    """BROKEN_LINK — relative `` [text](path) `` where path does not exist.

    Only checks relative links (no scheme, not starting with #, mailto, etc.).
    Absolute paths from repo root (`` /docs/... ``) are also resolved.

    Skips:
      * links inside fenced code blocks
      * wildcard glob targets (`` *.md ``) — these are meta-references, not files
      * placeholder targets in TEMPLATE files (`` url ``, `` path-to-other.md ``)
    """
    if _is_template_file(path):
        return []
    findings: list[Finding] = []
    for i, line in enumerate(lines):
        if is_inside_fence(i, fence_state):
            continue
        for m in INLINE_LINK_RE.finditer(line):
            dest = m.group(2).strip()
            if not dest:
                continue
            # skip URLs, anchors, mailto
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", dest):
                continue
            if dest.startswith("#") or dest.startswith("mailto:"):
                continue
            # skip wildcard globs (meta-references like "agent*skills.md")
            if "*" in dest or "?" in dest or "[" in dest:
                continue
            # skip documented placeholder targets
            if dest in PLACEHOLDER_TARGETS:
                continue
            # strip optional anchor
            target = dest.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            # resolve
            if target.startswith("/"):
                resolved = (repo_root / target.lstrip("/")).resolve()
            else:
                resolved = (path.parent / target).resolve()
            if not resolved.exists():
                findings.append(Finding(
                    code="BROKEN_LINK",
                    severity="MEDIUM",
                    file=str(path),
                    line=i + 1,
                    message=f"link target does not exist: {dest}",
                ))
    return findings


# ---------------------------------------------------------------------------
# Plugin manifest cross-reference (PLUGIN_DANGLING)
# ---------------------------------------------------------------------------

def check_plugin_manifests(repo_root: Path) -> list[Finding]:
    """PLUGIN_DANGLING — every agent/skill in plugin.json must exist as a file."""
    plugins_dir = repo_root / "plugins"
    findings: list[Finding] = []
    if not plugins_dir.is_dir():
        return findings
    for plugin_json in sorted(plugins_dir.glob("*/plugin.json")):
        try:
            data = json.loads(plugin_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            findings.append(Finding(
                code="PLUGIN_INVALID_JSON",
                severity="HIGH",
                file=str(plugin_json.relative_to(repo_root)),
                line=0,
                message=f"plugin.json is not valid JSON: {e}",
            ))
            continue
        plugin_dir = plugin_json.parent
        # skills live in plugins/<p>/skills/<name>/SKILL.md
        for skill in data.get("skills", []):
            skill_md = plugin_dir / "skills" / skill / "SKILL.md"
            if not skill_md.exists():
                # may be a shared canonical skill — check skills-canonical/
                canonical = repo_root / "skills-canonical" / f"{skill}.SKILL.md"
                if not canonical.exists():
                    findings.append(Finding(
                        code="PLUGIN_DANGLING",
                        severity="HIGH",
                        file=str(plugin_json.relative_to(repo_root)),
                        line=0,
                        message=f"plugin lists skill '{skill}' but {skill_md.relative_to(repo_root)} (and skills-canonical fallback) does not exist",
                    ))
        # agents live in plugins/<p>/agents/<name>.agent.md
        for agent in data.get("agents", []):
            agent_md = plugin_dir / "agents" / f"{agent}.agent.md"
            if not agent_md.exists():
                findings.append(Finding(
                    code="PLUGIN_DANGLING",
                    severity="HIGH",
                    file=str(plugin_json.relative_to(repo_root)),
                    line=0,
                    message=f"plugin lists agent '{agent}' but {agent_md.relative_to(repo_root)} does not exist",
                ))
    return findings


# ---------------------------------------------------------------------------
# Per-file audit
# ---------------------------------------------------------------------------

def audit_file(path: Path, repo_root: Path) -> list[Finding]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return [Finding(
            code="READ_ERROR",
            severity="CRITICAL",
            file=str(path),
            line=0,
            message=f"could not read file: {e}",
        )]
    lines = text.splitlines()
    # re-add trailing newline marker so splitlines indices match editor lines
    fm_lines, body_start = split_frontmatter(lines)
    fence_state = compute_fence_state(lines)
    fence_pairs, unclosed_openers = analyze_fences(lines)

    findings: list[Finding] = []
    findings += check_frontmatter_validity(path, lines, fm_lines)
    findings += check_frontmatter_dup_keys(path, lines, fm_lines)
    findings += check_unclosed_fences(path, lines, unclosed_openers)
    findings += check_fence_as_heading(path, lines)
    findings += check_heading_skip(path, lines, body_start, fence_state)
    findings += check_broken_links(path, lines, fence_state, repo_root)
    return findings


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def filter_findings(
    findings: list[Finding], min_severity: str
) -> list[Finding]:
    threshold = SEVERITY_ORDER[min_severity]
    return [f for f in findings if SEVERITY_ORDER[f.severity] <= threshold]


def summarise(findings: list[Finding]) -> dict[str, dict[str, int]]:
    """Return {code: {severity: count, ...}, ...} summary."""
    summary: dict[str, dict[str, int]] = {}
    for f in findings:
        summary.setdefault(f.code, {})
        summary[f.code][f.severity] = summary[f.code].get(f.severity, 0) + 1
    return summary


def print_text_report(findings: list[Finding], repo_root: Path) -> None:
    # group by severity then by code
    by_severity: dict[str, list[Finding]] = {}
    for f in findings:
        by_severity.setdefault(f.severity, []).append(f)

    print(f"Audit scope: {repo_root}")
    print(f"Total findings: {len(findings)}")
    for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
        items = by_severity.get(sev, [])
        if not items:
            continue
        print(f"\n{sev} ({len(items)})")
        print("-" * (len(sev) + len(f" ({len(items)})")))
        # sort by file then line for stable output
        for f in sorted(items, key=lambda x: (x.file, x.line)):
            # make paths relative for readability
            try:
                rel = str(Path(f.file).relative_to(repo_root))
            except ValueError:
                rel = f.file
            loc = rel if not f.line else f"{rel}:{f.line}"
            tail = f" — {f.detail}" if f.detail else ""
            print(f"  {f.code} {loc}: {f.message}{tail}")

    # summary table
    print("\nSummary by code:")
    print(f"  {'CODE':<22} {'SEVERITY':<10} {'COUNT':>6}")
    summary = summarise(findings)
    for code in sorted(summary):
        for sev, count in sorted(summary[code].items(), key=lambda kv: SEVERITY_ORDER[kv[0]]):
            print(f"  {code:<22} {sev:<10} {count:>6}")


def print_json_report(findings: list[Finding]) -> None:
    payload = {
        "total": len(findings),
        "summary": summarise(findings),
        "findings": [asdict(f) for f in sorted(
            findings, key=lambda x: (SEVERITY_ORDER[x.severity], x.file, x.line)
        )],
    }
    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def parse_severity_arg(raw: str) -> str:
    """Accept comma-separated severities; return the lowest (most permissive)."""
    parts = [p.strip().upper() for p in raw.split(",") if p.strip()]
    if not parts:
        return DEFAULT_SEVERITY
    invalid = [p for p in parts if p not in SEVERITY_ORDER]
    if invalid:
        raise SystemExit(f"unknown severity: {invalid} (valid: {list(SEVERITY_ORDER)})")
    # the effective floor is the most permissive severity named
    return max(parts, key=lambda p: SEVERITY_ORDER[p])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Authoritative markdown audit (eliminates false positives).",
    )
    parser.add_argument(
        "paths", nargs="*", default=["."],
        help="files or dirs to audit (default: current dir)",
    )
    parser.add_argument(
        "--severity", default=DEFAULT_SEVERITY,
        help=f"minimum severity to report (default: {DEFAULT_SEVERITY}); "
             f"comma-separated list also accepted",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="emit machine-readable JSON instead of a text report",
    )
    parser.add_argument(
        "--no-plugins", action="store_true",
        help="skip plugin.json cross-reference check",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    if not _HAVE_YAML:
        print(
            "warning: PyYAML not installed — FM_INVALID check disabled "
            "(pip install pyyaml)",
            file=sys.stderr,
        )

    min_severity = parse_severity_arg(args.severity)

    roots = [Path(p).resolve() for p in args.paths]
    md_files = find_markdown_files(roots)

    findings: list[Finding] = []
    for path in md_files:
        findings += audit_file(path, repo_root)

    if not args.no_plugins:
        findings += check_plugin_manifests(repo_root)

    findings = filter_findings(findings, min_severity)

    if args.json:
        print_json_report(findings)
    else:
        print_text_report(findings, repo_root)

    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
