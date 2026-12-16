"""config_shield — GCW native config-surface scanner (v1, plan_ref
ECC/F0/S1). Python stdlib only, sibling of ``scripts/argv_shield``.

Public, pinned interface:

    from config_shield import run_scan, SecretLayer, Scoring, Finding

    layer = SecretLayer()                      # fingerprint store (may degrade)
    result = run_scan(Path("."), layer, Scoring())
    exit_code = 0 if not result.findings else (
        2 if any(f.severity == "critical" for f in result.findings) else 1)

Contract anchors (archcommittee 2026-12-05 §3, card ECC/F0/S1):
* fail-closed parsing — anything unparseable is a finding, never a skip;
* NO runtimeConfidence discounts — severity is the only scoring input;
* secrets are never discounted — guard findings carry the explicit
  ``recognized_defense`` flag and always deduct 0;
* baseline governance — explicit ack, commit-tied, degraded scans refuse;
* no secret value ever reaches stdout/stderr/disk/reports.
"""
from __future__ import annotations

from .baseline import Baseline, compare, load, write
from .engine import run_scan
from .model import (CATEGORIES, SEVERITIES, ConfigShieldError, Finding,
                    ScanCounts, assert_no_discount_fields, sha16)
from .scoring import DEFAULT_DEDUCTIONS, DEFAULT_GRADES, Scoring
from .secretlayer import SecretLayer

__version__ = "1.0.0"

__all__ = [
    "Baseline", "CATEGORIES", "ConfigShieldError", "DEFAULT_DEDUCTIONS",
    "DEFAULT_GRADES", "Finding", "ScanCounts", "Scoring", "SEVERITIES",
    "SecretLayer", "assert_no_discount_fields", "compare", "load", "run_scan",
    "sha16", "write", "__version__",
]
