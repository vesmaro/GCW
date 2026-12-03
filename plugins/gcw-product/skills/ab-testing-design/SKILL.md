---
name: ab-testing-design
description: (GCW Product) Design and analyse A/B tests that produce decisions, not arguments.

user-invocable: false
---

# ab-testing-design

Used by `data-analyst` to run experiments that actually inform
product decisions.

## Pre-test checklist

- **Hypothesis** stated as: "Changing X for users in segment Y will

  move metric M by ≥ δ within window W."

- **Primary metric** chosen up front (not picked after results).
- **Guardrail metrics** — what we forbid degrading.
- **Power calculation** — sample size needed to detect δ at α = 0.05,

  power 0.8. If MDE is larger than the realistic effect, do not run.

- **Randomisation unit** — user / session / device. Match the unit of

  decision.

- **Exposure** — when a user is officially in the experiment (e.g. when

  they hit the changed code path), not at random assignment.

- **Duration** — at least one full weekly cycle; longer if seasonality.

## Running

- Lock the design before launch; changes restart the experiment.
- Monitor SRM (Sample Ratio Mismatch) daily; SRM is a kill condition.
- Do **not** peek-then-stop unless using a sequential design (mSPRT,

  always-valid).

## Analysis

- Primary: pre-registered metric, pre-registered method.
- Decompose by major segments **as a check**, not to fish for wins.
- Report effect size with CI, not just p-value.
- Negative or null is a result — record and stop.

## Decision matrix

| Primary moves | Guardrail moves | Decision | | --------------------- | ------------------------ | ----------------- | | ≥ MDE, sig. | none degraded | ship | | ≥ MDE, sig. | guardrail degraded | iterate | | null/neg | irrelevant | do not ship | | inconclusive | — | extend or kill |

## Hard rules

- No HARKing (Hypothesizing After Results are Known).
- No re-running until significant.
- No A/A check forgotten — run one when SRM is suspicious.
- Document the decision and the data behind it; archive permanently.
