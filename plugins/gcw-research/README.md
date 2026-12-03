# Researcher plugin

Multi-worker web research orchestrator.

## What you get

- **`researcher`** — user-invocable orchestrator. Decomposes the question, dispatches workers in parallel, synthesises a cited answer.
- **`research-web-scout`** — breadth-first source gathering worker.
- **`research-fact-checker`** — verifies individual claims across ≥2 independent sources.
- **`research-summarizer`** — reads long pages/docs, returns structured summary keyed to the framing question.
- **`research-analyzer`** — comparison / tradeoff matrix worker.

## Skills

- `query-decomposition` — break the question into 3-7 atomic subquestions.
- `source-quality` — authority and recency heuristics.
- `research-synthesis` — merge findings, attribute claims, flag disagreement.
- `clarifying-questions` — ≤2 questions with recommended defaults.
- `model-routing` — model tier selection.

## Output

A Markdown report with TL;DR, Findings (cited), optional Recommendation, Confidence, Open questions.

## Honest caveats

- Search quality is limited by the underlying search/fetch tools.
- "Independent sources" detection is heuristic; vendor blogs cross-citing each other can still fool the fact-checker.
- Synthesis prefers recency-with-authority; for evergreen topics ask the agent to weight authority instead.

Recommends: `gcw-vesma` (to persist `vesma:open-question` items between sessions).
