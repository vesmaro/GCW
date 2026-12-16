"""Scoring for config_shield: 100 − deductions, grades A–F.

Contract anchors (archcommittee 2026-12-05 §3.2/§3.4):

* severity is the ONLY deduction input. There is no confidence weight,
  no example discount, no category cap that a finding could hide behind
  (the donor's ``confidenceWeight``/template-cap path was rejected as a
  gaming vector). Secrets can never be discounted — mechanical
  invariant, enforced in :func:`deduction_for` and by tests.
* findings flagged ``recognized_defense`` are listed but contribute
  exactly 0, whatever their severity field says: a guard can neither be
  punished nor farmed for score.
* weights and grade thresholds are configurable; defaults mirror the
  donor's published ladder and grade cut-offs.
"""
from __future__ import annotations

from typing import Iterable, Mapping

from .model import Finding, ConfigShieldError

#: Default per-severity deductions (donor ladder, contract §3.5).
DEFAULT_DEDUCTIONS: dict[str, int] = {
    "critical": 25,
    "high": 15,
    "medium": 5,
    "low": 2,
    "info": 0,
}

#: Default grade cut-offs (donor thresholds).
DEFAULT_GRADES: dict[str, int] = {
    "A": 90,
    "B": 75,
    "C": 60,
    "D": 40,
    "F": 0,
}


class Scoring:
    """Configured weights + grade cut-offs; validates its own config."""

    def __init__(self, deductions: Mapping[str, int] | None = None,
                 grades: Mapping[str, int] | None = None) -> None:
        self.deductions = dict(DEFAULT_DEDUCTIONS)
        if deductions:
            unknown = set(deductions) - set(self.deductions)
            if unknown:
                raise ConfigShieldError(f"scoring config: unknown severities {sorted(unknown)}")
            for sev, weight in deductions.items():
                if not isinstance(weight, int) or weight < 0:
                    raise ConfigShieldError(
                        f"scoring config: deduction for {sev!r} must be a non-negative int")
                self.deductions[sev] = weight
        self.grades = dict(DEFAULT_GRADES)
        if grades:
            unknown = set(grades) - set(self.grades)
            if unknown:
                raise ConfigShieldError(f"scoring config: unknown grades {sorted(unknown)}")
            self.grades.update(grades)
        ladder = [self.grades[g] for g in ("A", "B", "C", "D", "F")]
        if ladder != sorted(ladder, reverse=True):
            raise ConfigShieldError("scoring config: grade cut-offs must descend A..F")

    def deduction_for(self, finding: Finding) -> int:
        """Deduction a finding contributes — the ONE severity→points site.

        Recognized defenses are hard-zeroed first: an explicit guard flag
        (not a title-prefix heuristic) that can never cost points even if
        a rule mis-sets its severity. Everything else pays the full
        configured weight for its severity — no discounts exist.
        """
        if finding.recognized_defense:
            return 0
        return self.deductions[finding.severity]

    def grade_for(self, score: int) -> str:
        if score >= self.grades["A"]:
            return "A"
        if score >= self.grades["B"]:
            return "B"
        if score >= self.grades["C"]:
            return "C"
        if score >= self.grades["D"]:
            return "D"
        return "F"

    def compute(self, findings: Iterable[Finding]) -> dict:
        """Score block for the report: numeric, grade, deduction counters."""
        total = 0
        by_severity: dict[str, int] = {}
        by_category: dict[str, int] = {}
        penalized = 0
        guards = 0
        for finding in findings:
            deduction = self.deduction_for(finding)
            if finding.recognized_defense:
                guards += 1
            total += deduction
            by_severity[finding.severity] = by_severity.get(finding.severity, 0) + deduction
            by_category[finding.category] = by_category.get(finding.category, 0) + deduction
            if deduction > 0:
                penalized += 1
        score = max(0, 100 - total)
        return {
            "numeric": score,
            "grade": self.grade_for(score),
            "total_deduction": total,
            "deduction_by_severity": by_severity,
            "deduction_by_category": by_category,
            "penalized_findings": penalized,
            "recognized_defenses": guards,
        }
