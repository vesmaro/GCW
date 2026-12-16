"""Budget caps: the machine-readable ``budget:`` block, cap suggestion,
and the check verdict ladder (card ECC/F0/S2, roadmap T3/T2).

The ``budget:`` block in ``tool-profiles.yaml`` is machine-readable
data consumed by `check`:

    budget:
      version: 1
      units: words×1.3
      derived_from: <free text — the first-run baseline reference>
      warning_at_pct: 100
      critical_at_pct: 125
      profiles:
        <profile>: <int cap in words×1.3>

Cap derivation (the ONLY sanctioned origin): cap = ceil(1.2 × the
profile's current healthy weight from the FIRST inventory run — the
current tree at cap-authoring time is, by definition, the healthy
maximum). Caps are never taken from external anchors; the ECC donor
references (<10 MCP / <80 tools) are explicitly NOT GCW norms.

Verdict ladder (exit contract of `check`):

* weight ≤ cap                                  → ok        (exit 0)
* cap < weight ≤ cap × critical_at_pct/100      → warning   (exit 1)
* weight > cap × critical_at_pct/100            → critical /
  bloated                                                   (exit 2)
* a cap without a live profile                  → stale_cap (exit 1)
* a profile without a cap                       → operational error
  (exit 3 — fail-closed: an uncapped profile could grow arbitrarily
  and silently pass the gate)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional

from .model import (UNITS, Inventory, ProfileEntry, ToolBudgetAuditError)

BUDGET_VERSION = 1

#: Default cap suggestion factor (roadmap T3: ≈120% of the healthy max).
SUGGEST_FACTOR = 1.2

#: Defaults for the relative warning/critical ladder (percent of cap).
DEFAULT_WARNING_PCT = 100
DEFAULT_CRITICAL_PCT = 125

#: The closed key set of the budget block (fail-closed: unknown keys
#: are refused, mirroring the repo's parser discipline).
BUDGET_KEYS = frozenset({
    "version", "units", "derived_from", "warning_at_pct",
    "critical_at_pct", "profiles",
})

#: Verdict states, in escalation order.
STATES = ("ok", "warning", "critical", "stale_cap")


@dataclass(frozen=True)
class BudgetSpec:
    """A validated ``budget:`` block."""

    caps: dict[str, int]
    warning_at_pct: int = DEFAULT_WARNING_PCT
    critical_at_pct: int = DEFAULT_CRITICAL_PCT
    derived_from: str = ""

    def as_dict(self) -> dict:
        return {
            "version": BUDGET_VERSION,
            "units": UNITS,
            "derived_from": self.derived_from,
            "warning_at_pct": self.warning_at_pct,
            "critical_at_pct": self.critical_at_pct,
            "profiles": dict(sorted(self.caps.items())),
        }


def budget_from_doc(doc: object, where: str) -> BudgetSpec:
    """Validate + extract the ``budget:`` block from a parsed
    tool-profiles.yaml document. Missing/malformed block = operational
    error (fail-closed: a gate that cannot read its caps must not
    silently pass)."""
    if not isinstance(doc, dict):
        raise ToolBudgetAuditError(f"{where}: document is not a mapping")
    block = doc.get("budget")
    if not isinstance(block, dict):
        raise ToolBudgetAuditError(
            f"{where}: no machine-readable 'budget:' block — write the caps "
            f"first (budget-suggest + the first-run baseline)")
    unknown = sorted(set(block) - BUDGET_KEYS)
    if unknown:
        raise ToolBudgetAuditError(
            f"{where}: unknown budget keys {unknown} "
            f"(known: {sorted(BUDGET_KEYS)})")
    if block.get("version") != BUDGET_VERSION:
        raise ToolBudgetAuditError(
            f"{where}: budget version must be {BUDGET_VERSION}, "
            f"got {block.get('version')!r}")
    if block.get("units") != UNITS:
        raise ToolBudgetAuditError(
            f"{where}: budget units must be {UNITS!r}, got {block.get('units')!r}")
    caps_doc = block.get("profiles")
    if not isinstance(caps_doc, dict) or not caps_doc:
        raise ToolBudgetAuditError(
            f"{where}: budget 'profiles' must be a non-empty mapping "
            f"of profile → int cap")
    caps: dict[str, int] = {}
    for name, cap in caps_doc.items():
        if not isinstance(name, str) or not name:
            raise ToolBudgetAuditError(f"{where}: budget profile name invalid")
        if not isinstance(cap, int) or isinstance(cap, bool) or cap < 0:
            raise ToolBudgetAuditError(
                f"{where}: budget cap for {name!r} must be a non-negative int")
        caps[name] = cap
    warning_pct = block.get("warning_at_pct", DEFAULT_WARNING_PCT)
    critical_pct = block.get("critical_at_pct", DEFAULT_CRITICAL_PCT)
    for label, pct in (("warning_at_pct", warning_pct),
                       ("critical_at_pct", critical_pct)):
        if not isinstance(pct, int) or isinstance(pct, bool) or not 1 <= pct <= 1000:
            raise ToolBudgetAuditError(
                f"{where}: budget {label} must be an int percent in 1..1000")
    if critical_pct < warning_pct:
        raise ToolBudgetAuditError(
            f"{where}: budget critical_at_pct must be ≥ warning_at_pct")
    derived_from = block.get("derived_from", "")
    if derived_from is not None and not isinstance(derived_from, str):
        raise ToolBudgetAuditError(f"{where}: budget derived_from must be a string")
    return BudgetSpec(caps=caps, warning_at_pct=warning_pct,
                      critical_at_pct=critical_pct,
                      derived_from=str(derived_from or ""))


def suggest_caps(inventory: Inventory,
                 factor: float = SUGGEST_FACTOR) -> dict[str, int]:
    """cap = ceil(factor × current weight) per profile — the sanctioned
    derivation from a first-run baseline (roadmap T3)."""
    if factor <= 1.0:
        raise ToolBudgetAuditError(
            f"suggest factor must exceed 1.0 (got {factor}) — a cap below "
            f"the healthy maximum is not a budget, it is a permanent red")
    return {
        p.name: math.ceil(factor * p.weight)
        for p in sorted(inventory.profiles, key=lambda x: x.name)
    }


@dataclass(frozen=True)
class Verdict:
    """One profile's gate result (or one stale cap)."""

    profile: str
    weight: float
    cap: Optional[int]
    pct_of_cap: Optional[float]
    state: str                        # ok | warning | critical | stale_cap

    @property
    def bloated(self) -> bool:
        """`bloated` = the critical over-cap state (roadmap T2 flag)."""
        return self.state == "critical"

    def as_dict(self) -> dict:
        return {
            "profile": self.profile,
            "weight": self.weight,
            "cap": self.cap,
            "pct_of_cap": self.pct_of_cap,
            "state": self.state,
            "bloated": self.bloated,
        }


def evaluate(inventory: Inventory, budget: BudgetSpec) -> list[Verdict]:
    """Verdicts for every live profile + every stale cap.

    Fails closed on an uncapped live profile: the gate must gate the
    whole surface or refuse to gate at all."""
    profiles: Mapping[str, ProfileEntry] = {
        p.name: p for p in inventory.profiles}
    uncapped = sorted(set(profiles) - set(budget.caps))
    if uncapped:
        raise ToolBudgetAuditError(
            "uncapped profile(s) in tool-profiles.yaml — the budget block "
            "must cover every live profile: " + ", ".join(uncapped))

    verdicts: list[Verdict] = []
    for name in sorted(profiles):
        profile = profiles[name]
        cap = budget.caps[name]
        critical_line = cap * budget.critical_at_pct / 100.0
        if profile.weight > critical_line:
            state = "critical"
        elif profile.weight > cap:
            state = "warning"
        else:
            state = "ok"
        pct = round(profile.weight / cap * 100.0, 1) if cap else None
        verdicts.append(Verdict(profile=name, weight=profile.weight,
                                cap=cap, pct_of_cap=pct, state=state))
    for name in sorted(set(budget.caps) - set(profiles)):
        verdicts.append(Verdict(profile=name, weight=0.0,
                                cap=budget.caps[name], pct_of_cap=None,
                                state="stale_cap"))
    return verdicts


def exit_code_for(verdicts: list[Verdict]) -> int:
    """The `check` exit contract: 0 within caps, 1 warning-class
    exceedance (warning/stale_cap), 2 critical (bloated)."""
    states = {v.state for v in verdicts}
    if "critical" in states:
        return 2
    if states - {"ok"}:
        return 1
    return 0
