# Troubleshooter plugin

Hypothesis-driven debugging and incident analysis with token-efficient worker delegation.

## What you get

- `troubleshooter` — user-invocable orchestrator.
- Cheap verifier workers:
  - `ts-hypothesis-generator`
  - `ts-hypothesis-verifier`
  - `ts-repro-tester`
  - `ts-observability-correlator`
- `ts-handoff-format` (skill) — compiles final dual-output reports.

## Workflow

1. Generate 3-5 competing hypotheses.
2. Verify in parallel with bounded worker scopes.

1. Arbitrate outcomes (`confirmed | plausible | falsified | inconclusive`).

1. Produce:
  - short user summary
  - compact handoff report for downstream fix agent
1. Recommend escalation to the most suitable agent (`executor`,`code-reviewer`, security/perf/test reviewers).

## Modes

- `quick`: 2-3 hypotheses, one cycle
- `standard`: 3-5 hypotheses, two cycles
- `deep`: 5-7 hypotheses, up to three cycles with observability correlation

## Cost profile

Orchestrator uses strong model for arbitration/report quality, while per-hypothesis verification is delegated to cheap
workers to reduce token cost and context pressure.

## Defaults

- Diagnose-and-report first.
- Auto-fix disabled by default.
- Optional fix only by explicit user request.

Recommends: `gcw-vesma`,`code-reviewer`.
