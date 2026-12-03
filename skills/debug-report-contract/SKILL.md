---
name: debug-report-contract
description: "(GCW) Dual-report schema: concise user summary + compact handoff report."

user-invocable: false
---

# Debug report contract

Produce two outputs.

## 1) User brief (short)

```text

Issue: <1 line>
Likely root cause: <1-2 lines>
Confidence:
Impact:
Next best action:

```

## 2) Handoff report (compact, dense)

```bash

# Troubleshoot Handoff

## Problem statement

- symptom:
- scope:
- impact:

## Root cause verdict

- primary hypothesis:
- status:
- confidence:

## Evidence

## - confirming

## - contradicting

## Hypothesis matrix

| id | category | verdict | confidence | key evidence | | --- | --- | --- | --- | --- |

## Reproduction and validation

- repro commands:
- observed outputs:
- deterministic status:

## Recommendations

- immediate mitigation:
- proper fix:
- risks/tradeoffs:

## Delegation

- suggested agent:
- rationale:
- execution hints:

```

Rules:

- concise wording
- no duplicate prose
- include proof artifacts only
