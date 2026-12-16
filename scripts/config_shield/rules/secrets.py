"""Secret rule: value-shape candidates classified against the
fingerprint store (primary) and vendor patterns (fallback), plus
mandatory listing of secret-infrastructure mentions in policy files
(contract §3.8). Values never reach a finding — only fingerprints,
labels and locations."""
from __future__ import annotations

from ..model import Finding
from ..secretlayer import candidates_from_line, infra_mentions
from ..surface import KIND_AGENT, KIND_INSTRUCTION, KIND_SKILL


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []

    for item in ctx.files:
        if item.read_issue:
            continue  # fail-closed already reported by the structure rule
        # secrets hide anywhere on the surface: every file, every line
        for lineno, line in enumerate(item.lines, start=1):
            for candidate in candidates_from_line(line):
                hit = ctx.secrets.classify(candidate)
                if hit is None:
                    continue  # keyed/pem shape without store confirmation
                detail = f"fp={hit.sha} label={hit.label}"
                if hit.key_name:
                    detail += f" key={hit.key_name}"
                findings.append(Finding(
                    rule_id="GCW-SEC-001", category="secrets",
                    severity=hit.severity,
                    title="Registered secret value on the config surface"
                    if hit.severity == "critical" else
                    "Secret-shaped value on the config surface",
                    path=item.relpath, line=lineno, detail=detail,
                    structural_key=f"secret:{hit.sha}"))

    # mandatory listing: secret-infrastructure mentions in policy files
    for item in ctx.md_files(KIND_AGENT, KIND_SKILL, KIND_INSTRUCTION):
        emitted: set[str] = set()
        for lineno, line in enumerate(item.lines, start=1):
            for label in infra_mentions(line):
                if label in emitted:
                    continue
                emitted.add(label)
                findings.append(Finding(
                    rule_id="GCW-INF-001", category="secrets_infra", severity="info",
                    title="Mention of secret infrastructure in a policy file",
                    path=item.relpath, line=lineno,
                    detail=f"mention={label}",
                    structural_key=f"infra:{label}"))
    return findings
