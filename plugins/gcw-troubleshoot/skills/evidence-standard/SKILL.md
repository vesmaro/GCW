---
name: evidence-standard
description: (GCW) Evidence quality contract for troubleshooting claims.

user-invocable: false
---

# Evidence standard

Every claim must include at least one evidence artifact:

- code citation: `path:line`
- command output excerpt
- test result
- log/trace timestamp

## Required sections in verifier reports

- confirming evidence
- contradicting evidence
- confidence
- causal chain

## Rules

- Contradicting evidence is mandatory if present.
- Confidence must match evidence strength.
- No evidence -> no confirmation.
- Mark assumptions explicitly.

## Confidence guidance

- high: direct deterministic evidence, repeatable
- medium: partial deterministic evidence with some gaps
- low: mostly indirect/correlative evidence
