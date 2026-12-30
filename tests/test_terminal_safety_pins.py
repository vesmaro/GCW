"""Cause-4 pin tests for the Kubernetes secret-store enumeration hardening.

vesma cards: 0ebaa126 (bug-pattern, two PAT-exposure incidents) / 4249aee4
(security-triage checkpoint). Incidents: 406c4cfe (2026-12-29,
`kubectl get secret -o jsonpath='{.data}'` — sed mask never matched the
quoted jsonpath shape, base64 of 3 PATs in the transcript) and 047d2d6a /
5d803b72 (same day +6 h, REPEAT of the same root cause via
`-o custom-columns=...:.data` — a different printer, the same hole).

The CR-046 root-cause verdict: cause 2 — the first lesson said "mask the
.data output" instead of banning the printer class; cause 4 — nothing
checked: §3 carried no kubectl secret line, T1 never fired, no test pinned
the pattern. This file is the missing mechanical backstop, the pattern of
test_user_panel_bundle.py: no monkeypatching, every assertion runs against
the real repo tree.

Mirror parity split: byte-identity of the skill carriers (skills-canonical/ ↔
plugins/gcw-concierge/skills/... ↔ skills/...) is already enforced by the
TWINNED_SKILLS convention in test_gcw_plugins.py and the installer-index
NAME-DUP (VG-04) check behind `make diff-gate` — not duplicated here; this
file only asserts the evidence ids reach every carrier. The instruction pair
(instructions/ ↔ .github/instructions/) had no such mechanism, so its
byte-identity is pinned below.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

INSTRUCTION_COPIES = [
    REPO / "instructions" / "terminal-safety.instructions.md",
    REPO / ".github" / "instructions" / "terminal-safety.instructions.md",
]

SKILL_COPIES = [
    REPO / "skills-canonical" / "terminal-safety-examples.SKILL.md",
    REPO / "plugins" / "gcw-concierge" / "skills" / "terminal-safety-examples" / "SKILL.md",
    REPO / "skills" / "terminal-safety-examples" / "SKILL.md",
]

# Anchors the §3 subsection + the T1/T4 edits must carry in BOTH instruction
# copies. "sha256sum | cut -c1-16" appears unescaped inside the §3 bash fence
# (table cells escape the pipe for markdown, so assert on the normalized
# whole-file view and rely on the fence for the exact substring).
INSTRUCTION_ANCHORS = (
    "Kubernetes secret-store enumeration",
    "sha256sum | cut -c1-16",
    "custom-columns",
)

# Incident ids the evidence table must carry in BOTH skill copies.
SKILL_EVIDENCE_IDS = ("406c4cfe", "047d2d6a")


def _bodies(paths):
    for p in paths:
        assert p.is_file(), f"missing {p.relative_to(REPO)}"
    return [p.read_text(encoding="utf-8") for p in paths]


def test_terminal_safety_instruction_mirrors_are_byte_identical():
    datas = [p.read_bytes() for p in INSTRUCTION_COPIES]
    assert datas[0] == datas[1], (
        "terminal-safety instruction mirror drifted — edit "
        "instructions/terminal-safety.instructions.md, then copy byte-for-byte "
        "to .github/instructions/terminal-safety.instructions.md"
    )


def test_instruction_carries_k8s_secret_enumeration_anchors():
    for body in _bodies(INSTRUCTION_COPIES):
        for anchor in INSTRUCTION_ANCHORS:
            assert anchor in body, f"anchor {anchor!r} missing from the terminal-safety instruction"


def test_instruction_bans_data_printers_and_pins_one_way_pipeline():
    """The countermeasure shape: printer-class ban + the one safe pipeline."""
    for body in _bodies(INSTRUCTION_COPIES):
        assert "-o jsonpath='{.data.token}' | base64 -d | sha256sum | cut -c1-16" in body, (
            "the one-way fp pipeline is missing from the terminal-safety instruction"
        )
        # T1/T4 must reference the banned class, not just the §3 table.
        assert "kubectl get secret(s)" in body, "T1/T4 do not reference the banned secret printer class"


def test_skill_copies_carry_incident_evidence():
    for body in _bodies(SKILL_COPIES):
        for vid in SKILL_EVIDENCE_IDS:
            assert vid in body, f"evidence id {vid} missing from the terminal-safety-examples skill"
