---
name: ts-handoff-format
description: "(GCW) Consolidates verified troubleshooting evidence into two reports: short user brief + compact handoff report for downstream agent execution."

user-invocable: false
---

# ts-handoff-format

Consolidate verified arbitration results and evidence packages into two
reports: a short user brief and a compact system handoff report. Used by
the Troubleshooter after the arbitration phase to produce the two-output
deliverable that the `debug-report-contract` skill defines.

## When to apply

Apply at the report-generation phase of a troubleshooting workflow, after
arbitration has classified hypotheses as `confirmed | plausible |
falsified | inconclusive`. Do not apply earlier — the reports need a
verdict to summarise, not an open question.

## Procedure

1. Collect the arbitration verdicts and the evidence packages (confirming
   and contradicting) for the leading theory.
2. Author the **user brief** — short, plain language, no jargon without
   expansion. Fields: issue (1 line), likely root cause (1–2 lines),
   confidence, impact, next best action.
3. Author the **handoff report** — compact and machine-scannable, in the
   schema from skill `debug-report-contract`. Include both confirming and
   contradicting evidence for the leading theory; never publish a verdict
   with only supporting evidence.
4. Cite every claim to its evidence (file:line, command output, log /
   timestamp, or test result). A claim without a citation is dropped, not
   kept on trust.

## Output

Two artefacts:

```text
# 1) User brief (short)
Issue: <1 line>
Likely root cause: <1-2 lines>
Confidence:
Impact:
Next best action:
```

```bash
# 2) Handoff report (compact, dense) — schema from skill debug-report-contract
# Troubleshoot Handoff
## Problem statement
## Root cause verdict
## Evidence (confirming + contradicting)
## Hypothesis matrix
## Reproduction and validation
## Recommendations (immediate mitigation / proper fix / risks)
## Delegation (suggested agent / rationale / execution hints)
```

## Constraints

- **No new claims beyond provided evidence.** This skill formats and
  consolidates; it does not invent findings the reviewers did not raise.
- **Include both supporting and contradicting evidence** for the leading
  theory. Hiding contradicting evidence is a trust violation.
- **Keep the handoff report dense and machine-scannable** — a downstream
  agent (executor, code-reviewer, specialist) must be able to extract the
  verdict and the next action without reading prose.

## Anti-patterns

- Producing one report instead of two — the user brief and the handoff
  report have different audiences (human vs downstream agent) and must
  not be merged.
- Dropping contradicting evidence to make the verdict look cleaner.
- Padding the user brief with technical detail that belongs in the
  handoff report.
