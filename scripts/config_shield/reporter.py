"""Report renderers: JSON, Markdown, human text. Locations and labels
only — a secret value is structurally absent from every renderer
output, because Finding carries no values (contract §3.10)."""
from __future__ import annotations

import json
from typing import Optional, Sequence

from .baseline import Baseline
from .model import Finding, ScanCounts

SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")


def report_json(result, baseline_block: Optional[dict]) -> str:
    baseline = None
    if baseline_block is not None:
        baseline = {k: v for k, v in baseline_block.items()
                    if k != "new_findings"}  # delta counts only; new findings
        # are already listed in "findings" below (full list for context)
    payload = {
        "scanner": "config_shield",
        "version": 1,
        "root": result.root,
        "commit": result.commit,
        "counts": result.counts.as_dict(),
        "score": result.score,
        "findings": [f.as_dict() for f in result.findings],
        "baseline": baseline,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _group(findings: Sequence[Finding]) -> list[tuple[str, list[Finding]]]:
    groups: list[tuple[str, list[Finding]]] = []
    for sev in SEVERITY_ORDER:
        bucket = [f for f in findings if f.severity == sev]
        if bucket:
            groups.append((sev, bucket))
    return groups


def report_markdown(result, baseline_block: Optional[dict]) -> str:
    counts: ScanCounts = result.counts
    score = result.score
    out: list[str] = []
    out.append("# config_shield report")
    out.append("")
    out.append(f"- root: `{result.root}`")
    out.append(f"- commit: `{result.commit or 'n/a'}`")
    out.append(f"- files scanned: {counts.files_scanned}")
    out.append(f"- secrets layer: **{counts.secrets_layer}**"
               + (f" ({counts.secrets_layer_reason})" if counts.secrets_layer_reason else ""))
    out.append(f"- score: **{score.get('numeric')}** "
               f"(grade **{score.get('grade')}**), "
               f"total deduction {score.get('total_deduction')}")
    out.append(f"- findings: {len(result.findings)} "
               f"(penalized {score.get('penalized_findings')}, "
               f"recognized defenses {score.get('recognized_defenses')})")
    if baseline_block is not None:
        out.append(f"- baseline mode: new={baseline_block['new_count']}, "
                   f"unchanged={baseline_block['unchanged']}, "
                   f"resolved={baseline_block['resolved']}, "
                   f"commit_match={baseline_block['commit_match']}")
    out.append("")
    out.append("## Findings (locations and labels only — no values)")
    if not result.findings:
        out.append("")
        out.append("None.")
    for sev, bucket in _group(result.findings):
        out.append("")
        out.append(f"### {sev} ({len(bucket)})")
        out.append("")
        out.append("| rule | category | location | detail |")
        out.append("|---|---|---|---|")
        for f in bucket:
            flag = " [guard]" if f.recognized_defense else ""
            out.append(f"| {f.rule_id}{flag} | {f.category} "
                       f"| `{f.location}` | {f.detail or f.title} |")
    out.append("")
    out.append("## Deductions by category")
    out.append("")
    for cat in sorted(score.get("deduction_by_category", {})):
        out.append(f"- {cat}: {score['deduction_by_category'][cat]}")
    if not score.get("deduction_by_category"):
        out.append("- none")
    out.append("")
    return "\n".join(out)


def report_text(result, baseline_block: Optional[dict]) -> str:
    """Human one-line summary + finding lines (argv_shield style)."""
    counts = result.counts
    score = result.score
    lines = [
        f"config_shield: scan root={result.root} "
        f"files={counts.files_scanned} findings={len(result.findings)} "
        f"score={score.get('numeric')} grade={score.get('grade')} "
        f"secrets_layer={counts.secrets_layer}"
    ]
    if counts.secrets_layer_reason:
        lines.append(f"config_shield: secrets layer degraded: "
                     f"{counts.secrets_layer_reason}")
    if baseline_block is not None:
        lines.append(
            f"config_shield: baseline new={baseline_block['new_count']} "
            f"unchanged={baseline_block['unchanged']} "
            f"resolved={baseline_block['resolved']} "
            f"commit_match={baseline_block['commit_match']}")
    shown = result.findings if baseline_block is None \
        else baseline_block["new_findings"]
    for f in shown:
        guard = " guard" if f.recognized_defense else ""
        lines.append(f"config_shield: FINDING {f.rule_id}{guard} "
                     f"sev={f.severity} cat={f.category} at {f.location} "
                     f"({f.detail or f.title})")
    verdict = "clean" if not shown else f"{len(shown)} finding(s)"
    lines.append(f"config_shield: result: {verdict}")
    return "\n".join(lines)
