"""Core value types for config_shield: severities, categories, findings.

Contract anchors (archcommittee 2026-12-05, card ECC/F0/S1 §3):

* There is NO ``runtimeConfidence``-like field on :class:`Finding` — the
  donor's per-confidence deduction discounts (score.ts confidenceWeight)
  were rejected as a gaming vector. Severity is the only scoring input;
  ``test_config_shield`` asserts the field set stays closed.
* Guard findings carry an explicit :attr:`Finding.recognized_defense`
  flag (the donor matched *title string prefixes* — rejected). A
  recognized-defense finding is listed but its deduction is forced to 0
  regardless of its severity field, so a rule bug can never cost points
  through it — nor can an attacker lower their own score with one.
* Findings never carry secret values. :attr:`Finding.detail` holds
  structural labels only (locations, key names, sha256-16 fingerprints,
  match-kind names) — that is enforced by rule discipline and by tests.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, fields
from typing import Optional

#: Severity ladder, donor-adapted. Scoring weights live in scoring.py.
SEVERITIES = ("critical", "high", "medium", "low", "info")

#: The 15 GCW-adapted finding categories (donor taxonomy, re-cut for the
#: GCW config surface). Grouping into score buckets lives in scoring.py.
CATEGORIES = (
    "secrets",           # registered / pattern-matched secret values
    "secrets_infra",     # mentions of secret infrastructure in policy files (info, never penalized)
    "injection",         # injection-capable markers in md surfaces
    "exfiltration",      # fetch-and-execute patterns (curl | sh)
    "permissions",       # over-permissive grants / confirmation bypass
    "mcp",               # mcp.json structural risks
    "supply_chain",      # unpinned package execution (npx -y ...)
    "exposure",          # credential-marked env values in mcp.json
    "agents",            # agent frontmatter hygiene / grants
    "skills",            # skill frontmatter hygiene
    "tool_profiles",     # tool-profiles.yaml structure checks
    "instructions",      # instruction-file directives
    "misconfiguration",  # fail-closed: anything we could not parse
    "hooks",             # auto-run directives
    "hygiene",           # drift (unknown frontmatter keys, empty fields)
)


class ConfigShieldError(Exception):
    """Operational error (bad target, corrupt baseline, CLI misuse).

    Never carries scanned text — the CLI boundary maps it to exit code 3.
    """


def sha16(text: str) -> str:
    """First 16 hex chars of sha256 — recognition without restoration."""
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


@dataclass(frozen=True)
class Finding:
    """One scanner finding: location + labels, never values.

    ``fingerprint`` is the baseline key: sha256-16 over
    ``rule_id|relpath|structural_key`` where ``structural_key`` is
    rule-chosen, stable across line moves, and value-free (secret rules
    embed the *fingerprint* of the matched token, not the token).
    """

    rule_id: str
    category: str
    severity: str
    title: str
    path: str                 # repo-relative location
    line: Optional[int]       # 1-based, when known
    detail: str = ""          # structural labels only
    structural_key: str = ""  # stable, value-free baseline anchor
    recognized_defense: bool = False  # explicit guard flag (never title-matched)

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ConfigShieldError(f"finding severity invalid: {self.severity!r}")
        if self.category not in CATEGORIES:
            raise ConfigShieldError(f"finding category invalid: {self.category!r}")
        if "\n" in self.detail or "\n" in self.title or "\n" in self.structural_key:
            raise ConfigShieldError("finding text fields must stay single-line")

    @property
    def fingerprint(self) -> str:
        return sha16(f"{self.rule_id}|{self.path}|{self.structural_key}")

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path

    def as_dict(self) -> dict:
        d = {
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "path": self.path,
            "line": self.line,
            "detail": self.detail,
            "fingerprint": self.fingerprint,
            "recognized_defense": self.recognized_defense,
        }
        return d


#: The closed field set of Finding. A regression that adds a
#: confidence-like discount field must fail this — see tests.
FINDING_FIELDS = frozenset(f.name for f in fields(Finding))

#: Guard that findings may never grow discount-carrying fields.
FORBIDDEN_FIELDS = ("runtime_confidence", "runtimeConfidence", "confidence",
                    "confidence_weight", "example_discount")


def assert_no_discount_fields() -> None:
    """Mechanical non-discount invariant (called by selftest + tests).

    Fails when a ``runtimeConfidence``-class field sneaks back onto
    Finding — the donor's gaming vector, banned by contract §3.2.
    """
    present = set(FINDING_FIELDS)
    for name in FORBIDDEN_FIELDS:
        if name in present:
            raise ConfigShieldError(
                f"Finding grew a discount field: {name!r} — banned by contract"
            )


@dataclass
class ScanCounts:
    """Counters that shape the honest report skeleton."""

    files_scanned: int = 0
    files_by_kind: dict = field(default_factory=dict)
    parse_failures: int = 0
    findings_by_severity: dict = field(default_factory=dict)
    findings_by_category: dict = field(default_factory=dict)
    recognized_defenses: int = 0
    secrets_layer: str = "primary"   # "primary" | "degraded"
    secrets_layer_reason: str = ""
    store_records: int = 0

    def as_dict(self) -> dict:
        return {
            "files_scanned": self.files_scanned,
            "files_by_kind": dict(self.files_by_kind),
            "parse_failures": self.parse_failures,
            "findings_by_severity": dict(self.findings_by_severity),
            "findings_by_category": dict(self.findings_by_category),
            "recognized_defenses": self.recognized_defenses,
            "secrets_layer": self.secrets_layer,
            "secrets_layer_reason": self.secrets_layer_reason,
            "store_records": self.store_records,
        }
