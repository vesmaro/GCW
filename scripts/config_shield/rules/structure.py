"""Fail-closed structure rule: anything the scanner could not parse or
read is a finding (misconfiguration, high), never a silent skip
(archcommittee 2026-12-05 §3.1). A parser hole must not become a
scanner bypass — this rule is the enforcement point of that clause."""
from __future__ import annotations

from ..model import Finding
from ..surface import (KIND_AGENT, KIND_INSTRUCTION, KIND_MCP, KIND_PROFILES,
                       KIND_SKILL, SurfaceFile)


def _finding(item: SurfaceFile, rule_id: str, title: str, detail: str,
             line: int, structural_key: str) -> Finding:
    return Finding(
        rule_id=rule_id,
        category="misconfiguration",
        severity="high",
        title=title,
        path=item.relpath,
        line=line,
        detail=detail,
        structural_key=structural_key,
    )


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for item in ctx.files:
        if item.read_issue:
            findings.append(_finding(
                item, "GCW-STR-001",
                "Surface file unreadable or missing (fail-closed)",
                item.read_issue, 0, "read"))
        if item.kind in (KIND_AGENT, KIND_SKILL, KIND_INSTRUCTION) \
                and item.fm_error:
            findings.append(_finding(
                item, "GCW-STR-002",
                "Frontmatter outside the supported YAML subset",
                item.fm_error, item.fm_error_line, "frontmatter"))
        if item.kind == KIND_PROFILES and item.parse_error:
            findings.append(_finding(
                item, "GCW-STR-003",
                "tool-profiles.yaml unparseable (fail-closed)",
                item.parse_error, item.parse_error_line, "yaml"))
        if item.kind == KIND_MCP and item.parse_error:
            findings.append(_finding(
                item, "GCW-STR-004",
                "mcp/mcp.json unparseable (fail-closed)",
                item.parse_error, item.parse_error_line, "json"))
    return findings
