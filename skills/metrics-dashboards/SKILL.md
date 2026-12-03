---
name: metrics-dashboards
description: (GCW Product) Design product metric systems and dashboards that drive decisions, not vanity.

user-invocable: false
---

# metrics-dashboards

Used by `data-analyst` to build metric systems that surface signal
and suppress noise.

## Metric hierarchy

1. **North Star** — single top-line metric tied to user value (not

   revenue). Updates monthly at most.

1. **Inputs** (3-5) — metrics that drive the North Star. These move

   weekly.

1. **Guardrails** (2-4) — must-not-regress metrics (latency, churn,

   support volume, fraud).

1. **Diagnostics** — many, queried on demand to explain movement.

Promote a diagnostic to input only when intervention proves causal.

## Good metric properties

- **Behavioural** — measures user action, not opinion.
- **Comparable** — ratio or rate, not raw count.
- **Cohort-aware** — same cohort logic applied across time.
- **Resistant to gaming** — moving it requires moving the underlying

  user value.

- **Defined once** — single SQL/dbt model is source of truth.

## Dashboard rules

- One audience per dashboard (exec / PM / on-call / ops).
- Lead with the question, not the metric: "Are we losing users at

  signup?"

- Annotate releases and known incidents on time-series.
- No dashboard older than 90 days without an owner review.

## Common anti-patterns

- "Total users" without DAU/MAU ratio → vanity.
- Average where median is needed → outliers lie.
- Stacked bar without baseline → hides regressions.
- 17 charts on one page → no one reads any.

## Hard rules

- Every metric has an owner, a definition link, and a question it

  answers.

- Same metric name = same SQL across all dashboards.
- Retire dashboards no one opens in 30 days.
