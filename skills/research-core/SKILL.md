---
name: research-core
description: Umbrella workflow skill for the Research plugin — decomposes a research question, dispatches specialist
 ## workers (web-scout, fact-checker, summarizer, analyzer) and produces a synthesised final report

---

# Research workflow (umbrella)

Entry point for the `gcw-research` plugin.

## Pipeline

1. **Decompose** the question into subquestions (`query-decomposition`).
2. **Clarify** ambiguous scope before dispatch (`clarifying-questions`).
3. **Dispatch** workers in parallel:
  - `research-web-scout` — breadth-first source gathering.
  - `research-summarizer` — long-document compression.
  - `research-fact-checker` — claim verification.
  - `research-analyzer` — structured comparison / tradeoffs.
1. **Score** sources with `source-quality` (recency, primary vs secondary,

   independence).

1. **Synthesise** into a report using `research-synthesis`.
2. **Route** each step through `model-routing` (cheap-tier for summary/scout,

   premium for analyzer/orchestrator).

## Output contract

Final reports include: question, methodology, key findings with citations,
confidence per claim, and open questions.
