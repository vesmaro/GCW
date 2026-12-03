---
name: iteration-control
description: (GCW) Convergence detection and hard limits for the code-reviewer critic loop.

user-invocable: false
---

# Iteration control

Caps the number of review cycles. Stops when findings stop improving.

## Mode budgets

| Mode | Max critic cycles | Re-review after refactor | | --- | --- | --- | | `quick`| 1 | no | |`standard`| 2 | optional (1 extra cycle) | |`deep` | 5 | yes |

## Convergence metric

`total*severity*score = 8*critical + 4*high + 2*medium + 1*low`

Compute after each critic pass. Track history.

## Stop conditions (any one)

1. `total*severity*score == 0`.
2. Mode's cycle budget reached.
3. **Stall**: `total*severity*score` did not decrease for 2 consecutive cycles.
4. **Oscillation**: same finding ids re-appear after being killed in a prior cycle — pin them as `confirmed` and stop

debating.

## Outputs to record

Per cycle: `cycle_n: {findings: , score: , killed: , added: }`. Include this table in
`.cr/REPORT.md`.

## Discipline

- Don't keep iterating to "improve" a score by 1.
- A higher cycle count is not a quality signal — record it but don't optimise for it.
