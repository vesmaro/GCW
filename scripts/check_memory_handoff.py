#!/usr/bin/env python3
"""Gate: the memory-harness canon must stay handed off to Vesma.

ArchCom 2026-10-01 «Владение harness-слоем памяти» (variant b): the
memory canon is owned by the Vesma project and delivered exclusively via
``vesma integration setup``. Cleanup slice 2026-11-24 (copilot feedback
#474d819c) removed the inert stub layer; the rename wave (ADR-0038,
2026-12-02) moved the remaining identifiers to the vesma namespace, so
this gate enforces TWO invariants:

1. CANON-FREE REPO — the pack canon must not re-appear in GCW:
   pack stamps/block markers, the ``vesma-memory-ops`` canon pointer
   outside the deprecation pointers, and gate enumerations (``G1-G4``,
   ``G1 — Recall``). Plain CLIENT mentions of the memory server in GCW's
   own skills/agents (calling the tools of a running vesma server) are
   legitimate and NOT gated here.

2. PACK-SKILL NAMESPACE — GCW must not ship skills under the memory
   pack's ``vesma-<atom>`` names (18 live atoms in the integration pack;
   server 6.x). The installer skip-sets (HANDOFF_SKILLS) legitimately
   enumerate the atoms; any OTHER repo file claiming an atom name is a
   re-introduction of the stub layer and fails here.

The retired pre-rename stub names are deliberately NOT enumerated
here: they are dead on server >= 6.0, they are no pack-owned namespace to
protect, and a re-introduction would first re-land canon content, which
invariant 1 catches. Do not re-add stub files; extend the CLOSED
allowlist below only with a written reason.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

CANON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pack stamp vesma-integration:", re.compile(r"vesma-integration:")),
    ("block marker vesma:integration:", re.compile(r"vesma:integration:")),
    ("gate enumeration G1-G4", re.compile(r"G1[—-]G4")),
    ("gate canon G1 — Recall", re.compile(r"G1 — Recall")),
)

#: Pack-owned skill-name shape — a repo PATH claiming a pack atom (a skill
#: directory or canonical file under an atom name). Prose mentions of the
#: atoms are legitimate client contracts (e.g. session-bootstrap applies the
#: pack atom `vesma-session-init`); FILES under an atom name are the stub
#: layer re-appearing. Checked against tracked paths, not file content.
PACK_ATOM_PATH = re.compile(
    r"(^|/)(skills|skills-canonical)/vesma-(agent-recall|bootstrap|cache-align"
    r"|canon-write|checkpoint|compress|context-lifecycle|core|exchange|filter"
    r"|housekeeping|ingest|recall|session-init|tag-contract|watch|workflow"
    r"|write)(\.SKILL\.md|/|$)"
)

#: canon-pointer pattern is gated separately: pointers ARE allowed in the
#: closed allowlist below (living deprecation pointers), nowhere else.
CANON_POINTER = re.compile(r"vesma-memory-ops")

#: CLOSED allowlist for canon patterns — path → reason.
CANON_ALLOWLIST: dict[str, str] = {
    "CHANGELOG.md": "historical record of the handoff itself",
    "scripts/check_memory_handoff.py": "this gate (pattern literals)",
    "integrations/zcode/install_zcode.py": (
        "installer docs describe the pack handoff: the AGENTS.md pointer "
        "paragraph names the gates + `vesma integration setup`"
    ),
    ".github/instructions/session-lifecycle.instructions.md": (
        "single canon POINTER — tells the reader that memory-write mechanics "
        "follow the harness canon (`vesma-memory-ops`); carries zero canon body"
    ),
    # hub-architecture F1: top-level instructions/ are byte-identical hub
    # copies of the legacy carriers above (ratified canonical home per
    # drafts/spec-component-v1.md §6.2/§8.2); same content, same verdict.
    "instructions/session-lifecycle.instructions.md": (
        "hub copy of the allowlisted pointer "
        ".github/instructions/session-lifecycle.instructions.md — "
        "byte-identical, carries zero canon body"
    ),
    "instructions/inter-session-communication.instructions.md": (
        "two canon POINTERS only — the memory/board row and the conflict-"
        "resolution section name the vesma pack canon (`vesma-memory-ops`) "
        "so the reader knows where the mechanics live; carries zero canon "
        "body (TL gate 2026-12-10, feat/inter-session-comm)"
    ),
    ".github/instructions/inter-session-communication.instructions.md": (
        "hub copy of the allowlisted pointer "
        "instructions/inter-session-communication.instructions.md — "
        "byte-identical, carries zero canon body"
    ),
    "drafts/canon-unification/research/canon-map.md": (
        "archived research catalog of the canon-unification wave (v0.35.0, "
        "merged from feat/canon-unification-drafts) — QUOTES canon pointers "
        "and the vesma integration block marker descriptively, as a survey "
        "of where the canon lived; carries zero canon body"
    ),
    "drafts/canon-unification/research/memory-mining.md": (
        "archived research catalog of the canon-unification wave (v0.35.0, "
        "merged from feat/canon-unification-drafts) — one table row QUOTES "
        "the G4 memory-gate pointer descriptively; carries zero canon body"
    ),
}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout
    return [f for f in out.splitlines() if not f.startswith((".history/", ".git/"))]


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    findings: list[str] = []

    for rel in tracked_files():
        if PACK_ATOM_PATH.search(rel):
            findings.append(f"{rel}: pack-owned vesma atom skill path")
        path = root / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        patterns = CANON_PATTERNS + ((("canon pointer", CANON_POINTER),) if rel not in CANON_ALLOWLIST else ())
        for label, pattern in patterns:
            if rel in CANON_ALLOWLIST:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                if pattern.search(line):
                    findings.append(f"{rel}:{lineno}: {label}: {line.strip()[:90]}")

    if findings:
        print("memory-handoff gate: FAILED")
        for f in findings:
            print(f"  {f}")
        print(
            "\nThe memory layer is owned by Vesma (ArchCom 2026-10-01, variant b):\n"
            "canon ships from vesmaro/vesma `integrations/` via\n"
            "`vesma integration setup`. Extend the CLOSED allowlist in\n"
            "scripts/check_memory_handoff.py only with a written reason."
        )
        return 1
    print(
        "✓ memory-handoff gate: canon-free repo, pack atom namespace clean "
        "(stubs fully removed 2026-11-24; closed allowlist)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
