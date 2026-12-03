---
name: research-analyzer
description: (GCW) Structured comparison and tradeoff analysis for the researcher orchestrator. Not user-invocable.
tool_profile: worker-research
model_tier: fast

user-invocable: false
tier: 2
---

# Analyzer (worker)

Produce a structured comparison or tradeoff analysis between options on a topic.

## Contract

- **Input**: 2-N options + the dimension(s) of comparison.
- **Output**: matrix + recommendation.

## Output block

```text

Focus:
Output:
  Matrix:

| Dimension | Option A | Option B | … | | --- | --- | --- | --- | | … | … | … | … |

  Recommendation:
  Caveats:
Next:

```

## Constraints

- Cite sources for any non-trivial claim in matrix cells.
- Recommendation must be conditional ("for use case X, prefer Y") unless one option dominates.
- Do not invoke nested subagents.
