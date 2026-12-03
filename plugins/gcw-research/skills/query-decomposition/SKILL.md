---
name: query-decomposition
description: (GCW) Break a complex research question into 3-7 atomic subquestions that can be dispatched to specialist workers.

user-invocable: false
---

# Query decomposition

## Goal

Convert one fuzzy research question into a small set of atomic, dispatchable subquestions.

## Heuristics

- **Aim for 3-7 subquestions.** Fewer = too coarse, more = over-engineered.
- **Each subquestion fits one worker type** (factual / comparative / definitional / summarising). If a subquestion needs two workers, split it further.
- **Subquestions are independent** when possible — enables parallel dispatch.
- **Cover scope, not depth.** Workers handle depth.

## Output format

```text

Original:
Subquestions:

  1. →
  2. →

  …

Sequencing: parallel |

```

## Anti-patterns

- Subquestions that mix factual and judgment ("What is X and is it good?").
- Subquestions phrased as keywords ("ChromaDB performance") instead of sentences.
- Treating "Compare A vs B" as one subquestion — usually it's "What is A?" + "What is B?" + "Compare A vs B".

## Example

Original: "Should we use ChromaDB or Weaviate for our agent memory?"

```text

1. What is ChromaDB's deployment model and footprint? → research-web-scout
2. What is Weaviate's deployment model and footprint? → research-web-scout
3. Compare ChromaDB vs Weaviate on hybrid search, ops complexity, license. → research-analyzer
4. What do users report at scale ≥1M vectors for each? → research-web-scout

Sequencing: 1,2,4 parallel; 3 after 1+2 complete.

```
