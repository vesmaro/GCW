---
name: slo-sli-design
description: (GCW Ops) Define meaningful SLIs/SLOs and error budgets for a service.

user-invocable: false
---

# slo-sli-design

Used by `GCW: SRE/DevOps` to make reliability a number, not a vibe.

## Definitions

- **SLI** (Service Level Indicator) — measurable signal of user experience:

  e.g. proportion of HTTP requests served < 300 ms.

- **SLO** (Service Level Objective) — target value/range for the SLI over a

  window: e.g. 99.9 % of requests in 28 days.

- **Error budget** — `100 % − SLO`; the amount of unreliability allowed.
- **SLA** — external contract; usually looser than the internal SLO.

## Good SLI properties

- **User-facing**: reflects what users actually experience (success of a

  meaningful operation, not CPU usage).

- **Numerator/denominator** structure: `good*events / valid*events`.
- **Reliable instrumentation**: measured close to the user (load balancer,

  client-side beacon), not deep inside the stack.

## Canonical SLI families

- **Availability**: `successful*requests / total*valid_requests`.
- **Latency**: `requests with duration < threshold / total`.
- **Quality** / correctness: `non-error responses / total` (for systems

  where partial degradation matters).

- **Freshness** (data pipelines): `outputs produced within T / total`.
- **Throughput** (batch): `jobs completed within window / scheduled`.

## SLO procedure

1. Identify the critical user journey.
2. Pick 1-3 SLIs that capture it.
3. Set initial SLO from current performance (don't over-promise).
4. Define window (rolling 28d typical) and alerting (burn-rate alerts at

   2 %/1 h and 5 %/6 h windows).

1. Document where budget goes when exceeded (slow releases, focus on

   reliability work).

## Hard rules

- No more than 3-5 SLOs per service — anything more is noise.
- Never set SLO at 100 % — leaves no room for change.
- Burn-rate alerts, not threshold alerts on raw error count.
