"""Coarse mapping to vesma usage_report (card ECC/F0/S2, roadmap T4).

HONEST METHODOLOGY — read before trusting any number here:

1. Different measurement bases. The inventory counts DECLARATIONS
   (words×1.3 of descriptions and tool grants); the vesma
   ``vesma_usage_report`` counters count actual session behaviour
   (tokens_out of used memory blocks). The juxtaposition below is a
   coarse sanity check, NEVER a per-tool token attribution.
2. words×1.3 is not tokens. Tokenizers vary by model (CR-034 keeps
   token cost measured by the platform, not estimated here); the ×1.3
   factor only orders declarations by size on ONE relative scale.
3. Declaration ≠ consumption. A granted tool costs tokens only when
   the hosting agent is instantiated and its schema is injected; the
   same profile weight can be paid 0..N times per session. The
   inventory measures the ceiling of the rent, not the paid rent.
4. Session counters are not tool-scoped. vesma usage counters include
   non-tool tokens (memory blocks, conversation, handoffs); sessions
   differ in length and workload, so no normalization here pretends
   otherwise.

Consequently: the mapping is REPORTED (numbers side by side), it never
influences caps and never influences any exit code.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .model import ToolBudgetAuditError


@dataclass
class UsageBlock:
    """The coarse juxtaposition block for the inventory report."""

    source: str
    sessions: int = 0
    tokens_in_total: int = 0
    tokens_out_total: int = 0
    skipped_entries: int = 0
    caveats: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "sessions": self.sessions,
            "tokens_in_total": self.tokens_in_total,
            "tokens_out_total": self.tokens_out_total,
            "skipped_entries": self.skipped_entries,
            "caveats": list(self.caveats),
            "methodology": (
                "coarse juxtaposition of declaration weight (words×1.3) "
                "against vesma usage_report session counters; different "
                "measurement bases — no per-tool attribution, no exit-code "
                "influence; see tool_budget_audit/usage.py"),
        }


def load_usage(path: Path) -> UsageBlock:
    """Read a session-usage JSON produced around ``vesma_usage_report``.

    Accepted shape (sums whatever integer counters it recognizes,
    skips what it does not — and says so):

        {"sessions": [{"date": "...", "tokens_in": 123, "tokens_out": 456},
                      ...]}
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ToolBudgetAuditError(f"usage file unreadable: {path} "
                                   f"({exc.__class__.__name__})") from exc
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise ToolBudgetAuditError(f"usage file corrupt JSON: {path}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("sessions"), list):
        raise ToolBudgetAuditError(
            f"usage file must be an object with a 'sessions' list: {path}")

    block = UsageBlock(source=str(path))
    block.caveats = [
        "declaration weight is a relative scale (words×1.3), not tokens",
        "usage counters include non-tool tokens; sessions are not normalized",
    ]
    for entry in doc["sessions"]:
        if not isinstance(entry, dict):
            block.skipped_entries += 1
            continue
        block.sessions += 1
        for key, target in (("tokens_in", "tokens_in_total"),
                            ("tokens_out", "tokens_out_total")):
            value = entry.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                setattr(block, target, getattr(block, target) + value)
    return block
