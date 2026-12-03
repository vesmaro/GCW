---
name: troubleshoot-core
description: Umbrella workflow skill for the Troubleshoot plugin — generates and verifies competing falsifiable
 ## hypotheses, correlates observability data, and emits a compact handoff report

---

# Troubleshooting workflow (umbrella)

Entry point for the `gcw-troubleshoot` plugin.

## Modes

- `quick` — top hypothesis only, reproduce, report.
- `standard` (default) — 3–5 hypotheses, parallel verification, arbitration.
- `deep` — adds observability correlation and iteration until evidence

  threshold met.

## Pipeline

1. `ts-hypothesis-generator` produces ranked, falsifiable hypotheses

   (`hypothesis-framework`).

1. `ts-hypothesis-verifier` workers verify in parallel, each bounded to one

   hypothesis (`evidence-standard`).

1. `ts-repro-tester` runs minimal repro commands/tests when verification

   needs confirmation.

1. `ts-observability-correlator` correlates logs/traces/metrics

   (`observability-correlation`).

1. Conflicts resolved via `arbitration-protocol`.
2. `ts-handoff-format` skill emits user brief + system handoff

   (`debug-report-contract`).

1. If unresolved, escalate per `escalation-routing`.

All steps go through `model-routing` (cheap workers, premium orchestrator).

## Hard rule — positive control before any "does not work"

Never report "X does not work" (to the user, or as a hypothesis verdict)
without a demonstrably-working control that ran NEXT TO the failing case
in the same session: same tools, same environment, one operation known to
succeed (e.g. a `curl` to a known-good endpoint before the failing one; a
known-good query before the suspect one; a passing unit test before the
failing integration run). Without the control, "it doesn't work" is
indistinguishable from "the harness/environment is broken" — the verdict
then says nothing about X. A failed X plus a green control isolates the
failure to X; a failed X plus a failed control stops the X-diagnosis and
escalates the environment (`escalation-routing`). The control run is
cited in the handoff report (`evidence-standard`).

## Optional fix mode

When `fix=suggest`or`fix=optional`, hand off to`gcw-code-review` for
patch generation rather than applying changes directly.
