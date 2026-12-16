---
name: observability-correlation
description: (GCW) Correlate logs/traces/metrics with bug hypotheses without over-claiming causality.

user-invocable: false
---

# Observability correlation

## Inputs

- logs
- traces
- metrics
- deployment/config timeline

## Method

1. build timeline of events
2. align anomaly windows with changes
3. map affected components and dependency chain
4. score correlation strength: weak/moderate/strong
5. flag contradictions

## Guardrails

- correlation is not causation
- missing telemetry must be explicit
- do not infer user impact without data
