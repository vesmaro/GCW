"""tool_budget_audit — GCW measurable tool-surface budget (v1, plan_ref
ECC/F0/S2). Python stdlib only; sibling of ``scripts/config_shield``
(the ECC/F0/S1 slice, whose CLI/exit/report conventions this package
mirrors).

Public, pinned interface:

    from tool_budget_audit import build_inventory, load_snapshot, compare
    from tool_budget_audit import budget_from_doc, suggest_caps, evaluate

    inventory = build_inventory(Path("."))          # words×1.3 relative scale
    delta = compare(load_snapshot(old), inventory)  # CHANGES only
    verdicts = evaluate(inventory, budget)          # ok/warning/critical/stale
    exit_code = exit_code_for(verdicts)             # 0 / 1 / 2 (3 = error)

Contract anchors (ECC roadmap 2026-12-10 §3.2, card ECC/F0/S2):

* words×1.3 is a RELATIVE scale — reports carry the unit label and
  never convert it into absolute tokens;
* the main signal is the DELTA between snapshots (changes only);
* caps live in the machine-readable ``budget:`` block of
  ``tool-profiles.yaml``, derived ONLY from a first-run baseline
  (cap = ceil(1.2 × current healthy weight)); the ECC donor anchors
  (<10 MCP / <80 tools) are external references, not GCW norms;
* the vesma usage_report mapping is a coarse juxtaposition, honestly
  limited in usage.py — it never influences caps or exit codes;
* fail-closed everywhere: a partially-read surface or a doctored
  snapshot is an operational error, never a silent undercount.
"""
from __future__ import annotations

from .budget import (BUDGET_VERSION, BudgetSpec, SUGGEST_FACTOR, Verdict,
                     budget_from_doc, evaluate, exit_code_for, suggest_caps)
from .delta import Delta, compare
from .inventory import build_inventory, load_snapshot, write_snapshot
from .model import (SNAPSHOT_VERSION, UNITS, AgentEntry, Inventory,
                    ProfileEntry, ServerEntry, ToolBudgetAuditError,
                    ident_segments, prose_words, weight_of)
from .usage import UsageBlock, load_usage

__version__ = "1.0.0"

__all__ = [
    "AgentEntry", "BUDGET_VERSION", "BudgetSpec", "Delta", "Inventory",
    "ProfileEntry", "SNAPSHOT_VERSION", "SUGGEST_FACTOR", "ServerEntry",
    "ToolBudgetAuditError", "UNITS", "UsageBlock", "Verdict",
    "build_inventory", "budget_from_doc", "compare", "evaluate",
    "exit_code_for", "ident_segments", "load_snapshot", "load_usage",
    "prose_words", "suggest_caps", "weight_of", "write_snapshot",
    "__version__",
]
