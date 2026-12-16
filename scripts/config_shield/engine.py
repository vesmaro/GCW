"""Scan engine: assembles the context, runs the rule set, counts.

The engine owns no policy — every judgment lives in ``rules/``. It
guarantees the shared invariants: findings sorted deterministically,
counts honest, and the secrets layer's degradation state surfaced in
every report (a degraded secrets layer is reported, never hidden).
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .model import Finding, ScanCounts
from .rules import RULES
from .scoring import Scoring
from .secretlayer import SecretLayer
from .surface import SurfaceFile, discover


@dataclass
class ScanContext:
    root: Path
    files: list[SurfaceFile]
    secrets: SecretLayer
    commit: Optional[str]

    def md_files(self, *kinds: str) -> list[SurfaceFile]:
        return [f for f in self.files if f.kind in kinds and not f.read_issue]


@dataclass
class ScanResult:
    root: str
    commit: Optional[str]
    findings: list[Finding]
    counts: ScanCounts
    score: dict = field(default_factory=dict)


def head_commit(root: Path) -> Optional[str]:
    """HEAD digest of the scanned repo, or None outside a git repo."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    digest = out.stdout.strip()
    return digest or None


def run_scan(root: Path, secrets: SecretLayer, scoring: Scoring) -> ScanResult:
    """Discover the surface, run every rule, assemble the result."""
    root = root.resolve()
    files = discover(root)
    ctx = ScanContext(root=root, files=files, secrets=secrets,
                      commit=head_commit(root))

    findings: list[Finding] = []
    for rule in RULES:
        findings.extend(rule(ctx))

    findings.sort(key=lambda f: (f.path, f.line or 0, f.rule_id, f.detail))

    counts = ScanCounts()
    counts.files_scanned = len(files)
    for item in files:
        counts.files_by_kind[item.kind] = counts.files_by_kind.get(item.kind, 0) + 1
        if item.read_issue or item.fm_error or item.parse_error:
            counts.parse_failures += 1
    for finding in findings:
        counts.findings_by_severity[finding.severity] = \
            counts.findings_by_severity.get(finding.severity, 0) + 1
        counts.findings_by_category[finding.category] = \
            counts.findings_by_category.get(finding.category, 0) + 1
        if finding.recognized_defense:
            counts.recognized_defenses += 1
    counts.secrets_layer = "primary" if secrets.available else "degraded"
    counts.secrets_layer_reason = secrets.degraded_reason
    counts.store_records = secrets.record_count

    result = ScanResult(root=str(root), commit=ctx.commit, findings=findings,
                        counts=counts)
    result.score = scoring.compute(findings)
    return result


def max_severity(findings: list[Finding]) -> Optional[str]:
    """Highest severity present, on the ladder critical > high > medium > low > info."""
    ladder = ("critical", "high", "medium", "low", "info")
    present = {f.severity for f in findings}
    for sev in ladder:
        if sev in present:
            return sev
    return None


def set_known_tools(tools: list, namespaces: list) -> None:
    """Deployment extras for the tool-profiles rule's known vocabulary."""
    from .rules import profiles
    profiles.configure_known(tools, namespaces)


def reset_known_tools() -> None:
    from .rules import profiles
    profiles.reset_known()
