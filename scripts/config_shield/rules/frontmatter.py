"""Frontmatter hygiene for agents and skills (categories: agents, skills,
hygiene). Structured parse failures are the structure rule's job; this
module judges the parsed mapping."""
from __future__ import annotations

from ..model import Finding
from ..surface import KIND_AGENT, KIND_SKILL

AGENT_REQUIRED = ("name", "description", "tool_profile")
AGENT_KNOWN = frozenset(AGENT_REQUIRED + (
    "argument-hint", "model_tier", "user-invocable", "tier", "agents"))
SKILL_REQUIRED = ("name", "description")
SKILL_KNOWN = frozenset(SKILL_REQUIRED + (
    "user-invocable", "argument-hint", "context"))


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for item in ctx.md_files(KIND_AGENT, KIND_SKILL):
        fm = item.fm or {}
        is_agent = item.kind == KIND_AGENT
        required = AGENT_REQUIRED if is_agent else SKILL_REQUIRED
        known = AGENT_KNOWN if is_agent else SKILL_KNOWN
        domain = "agents" if is_agent else "skills"
        id_prefix = "GCW-AG" if is_agent else "GCW-SK"

        for key in required:
            value = fm.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                severity = "medium" if key in ("name", "tool_profile") else "low"
                findings.append(Finding(
                    rule_id=f"{id_prefix}-001", category=domain,
                    severity=severity,
                    title=("Agent frontmatter missing key"
                           if is_agent else "Skill frontmatter missing key")
                    + f": {key}",
                    path=item.relpath, line=1, detail=f"key={key}",
                    structural_key=f"fm-missing:{key}"))

        for key in sorted(set(fm) - known):
            findings.append(Finding(
                rule_id="GCW-HYG-002", category="hygiene", severity="low",
                title="Unknown frontmatter key",
                path=item.relpath, line=1,
                detail=f"key={key} kind={item.kind}",
                structural_key=f"fm-unknown:{key}"))
    return findings
