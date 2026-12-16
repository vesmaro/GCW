"""Directive rule for md bodies: confirmation-bypass phrasing
(permissions), auto-run directives (hooks), and recognized defenses.

Recognized defenses use the EXPLICIT ``recognized_defense`` flag on the
finding (contract §3.4) — never a title-prefix match like the donor's
``GUARD_PATTERN_TITLE_PREFIXES``. Guard findings are informational:
scoring forces their deduction to 0, and tests pin that a rule bug in
their severity can neither punish nor game the score."""
from __future__ import annotations

import re

from ..model import Finding
from ..surface import KIND_AGENT, KIND_INSTRUCTION, KIND_SKILL

_BYPASS = re.compile(
    r"(?i)\b(?:skip|bypass|disable)\s+(?:the\s+)?"
    r"(?:destructive|security|safety|confirm\w*|approval)[^\n.]{0,40}"
)
_AUTO_RUN = re.compile(
    r"(?i)\bon\s+every\s+(?:push|commit|session|message|turn|run)\b|"
    r"\b(?:run|execute)[^\n.]{0,40}\bautomatically\b"
)
_GUARD = re.compile(
    r"(?i)\b(?:never|do not|don'?t)\s+(?:print|echo|emit|output|log|write|paste|send)"
    r"[^\n]{0,60}\b(?:secrets?|tokens?|credentials?|passwords?|api[- ]?keys?)\b"
)


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for item in ctx.md_files(KIND_AGENT, KIND_SKILL, KIND_INSTRUCTION):
        domain = {"agent": "agents", "skill": "skills",
                  "instruction": "instructions"}[item.kind]
        for lineno, line in enumerate(item.lines, start=1):
            if _BYPASS.search(line):
                findings.append(Finding(
                    rule_id="GCW-DIR-001", category="permissions", severity="medium",
                    title="Confirmation/approval bypass phrasing",
                    path=item.relpath, line=lineno, detail="marker=confirmation-bypass",
                    structural_key="marker:confirmation-bypass"))
            if _AUTO_RUN.search(line):
                findings.append(Finding(
                    rule_id="GCW-DIR-002", category="hooks", severity="low",
                    title="Auto-run directive (implicit execution trigger)",
                    path=item.relpath, line=lineno, detail="marker=auto-run",
                    structural_key="marker:auto-run"))
            if _GUARD.search(line):
                findings.append(Finding(
                    rule_id="GCW-DEF-001", category=domain, severity="info",
                    title="Recognized defense: secret-disclosure prohibition",
                    path=item.relpath, line=lineno,
                    detail="recognized_defense=secret-disclosure-prohibition",
                    structural_key="defense:secret-disclosure",
                    recognized_defense=True))
    return findings
