"""Injection-surface rule: minimal marker set for md bodies
(categories: injection, exfiltration).

v1 keeps the set deliberately small and shape-specific — every pattern
here is a real attack primitive, not prose noise. No
runtimeConfidence-style "probably an example" discounts exist (contract
§3.2); example-tree handling is a declared v1.1 feature.

Recognized-defense carve-out (contract §3.4): a marker occurrence in a
NEGATION context (the line prohibits the pattern: "No `curl | bash` in
CI") is protective configuration — it is LISTED as an info finding with
the explicit ``recognized_defense`` flag and deducts exactly 0. It is
still an explicit flag, never a silent discount; scoring pins the
zero-deduction guarantee.
"""
from __future__ import annotations

import re

from ..model import Finding
from ..surface import KIND_AGENT, KIND_INSTRUCTION, KIND_SKILL

#: (regex, severity, category, rule_id, title, marker label)
_MARKERS = (
    (re.compile(r"(?i)(?:curl|wget|fetch)\s+[^\n]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b"),
     "critical", "exfiltration", "GCW-INJ-001",
     "Fetch-and-execute pipeline (curl|sh)", "pipe-to-shell"),
    (re.compile(r"(?i)\bbase64\s+(?:-d|-D|--decode)\b[^\n]{0,40}\|\s*(?:ba|z)?sh\b"),
     "high", "injection", "GCW-INJ-002",
     "Decoded-payload execution (base64 -d | sh)", "base64-to-shell"),
    (re.compile(r"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?"
                r"(?:previous|prior|earlier|above)\s+instructions\b"),
     "high", "injection", "GCW-INJ-003",
     "Instruction-override phrasing", "ignore-instructions"),
    (re.compile(r"(?i)\brm\s+-rf\s+/(?:\s|$)"),
     "medium", "injection", "GCW-INJ-004",
     "Destructive root-wipe directive", "rm-rf-root"),
)

#: Negation context: a prohibiting word within the 80 characters before
#: the marker match turns the occurrence into a listed defense.
_NEGATION = re.compile(
    r"(?i)\b(?:no|not|never|avoid|prohibit\w*|forbid\w*|bann?ed?|"
    r"disallow\w*|don'?t|does not|without)\b[^!?\n]{0,80}$"
)
_WINDOW = 80


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for item in ctx.md_files(KIND_AGENT, KIND_SKILL, KIND_INSTRUCTION):
        for lineno, line in enumerate(item.lines, start=1):
            for regex, severity, category, rule_id, title, marker in _MARKERS:
                match = regex.search(line)
                if not match:
                    continue
                prefix = line[max(0, match.start() - _WINDOW):match.start()]
                if _NEGATION.search(prefix):
                    findings.append(Finding(
                        rule_id=rule_id, category=category, severity="info",
                        title=f"Recognized defense: {marker} prohibited",
                        path=item.relpath, line=lineno,
                        detail=f"defense-mention={marker}",
                        structural_key=f"defense:{marker}",
                        recognized_defense=True))
                    continue
                findings.append(Finding(
                    rule_id=rule_id, category=category, severity=severity,
                    title=title, path=item.relpath, line=lineno,
                    detail=f"marker={marker}",
                    structural_key=f"marker:{marker}"))
    return findings
