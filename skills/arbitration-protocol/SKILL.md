---
name: arbitration-protocol
description: (GCW) Compare competing hypotheses and choose primary root cause safely.

user-invocable: false
---

# Arbitration protocol

Classify each hypothesis:

- confirmed
- plausible
- falsified
- inconclusive

## Ranking order

1. confidence level
2. strength of causal chain
3. amount of supporting evidence
4. absence of strong contradictions

## Decision outcomes

- one dominant confirmed hypothesis -> declare primary root cause
- multiple confirmed related hypotheses -> compound root cause
- no confirmed hypotheses -> generate next hypothesis batch

## Stop conditions

- cycle budget reached
- evidence quality stops improving across two cycles
- user requests stop/report-only
