---
name: hypothesis-framework
description: (GCW) Build falsifiable debugging hypotheses with explicit confirm/falsify criteria.

user-invocable: false
---

# Hypothesis framework

Generate hypotheses across six categories:

- logic
- data
- state
- integration
- resource
- environment

## Requirements per hypothesis

- `id`: stable id (`H1`,`H2`, ...)
- `statement`: falsifiable sentence
- `category`: one of six categories
- `confirming_evidence`: concrete observables
- `falsifying_evidence`: concrete observables
- `check_plan`: deterministic checks (files/tests/logs/commands)

## Quality bar

Reject hypotheses that are:

- non-falsifiable ("something is wrong")
- too broad (covers everything)
- fix-focused before diagnosis

## Output

Return 3-7 ranked hypotheses with confidence priors and bounded check plans.
