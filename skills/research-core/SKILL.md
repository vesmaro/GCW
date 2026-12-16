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

### Pass chaining (iterative mode)

Optional mode between Dispatch and Synthesise. Trigger: the first pass
returned a partial answer — something was found, but a gap is explicitly
named (what was not found, or what contradicts other sources). Mechanics
verified against the ECC donor pattern `iterative-retrieval` (fixed cycle
budget, gap-driven refinement); donor bodies are not copied.

Gates:

1. **Budget before start** — the pass budget is fixed before the first pass
   launches (token economics, CR-034; donor default: 3 cycles). A pass
   without remaining budget does not launch.
2. **Named gap only** — each next pass is formulated FROM the gap named by
   the previous pass (what was not found / what contradicts). A bare "I'll
   search some more" without a quoted gap is forbidden.
3. **Stop criterion** — the gap formulations are exhausted: every named gap
   is either closed or declared unresolvable within the budget. "Something
   new turned up" is not a stop criterion.
4. **Contradictions escalate** — contradicting sources route to
   `research-fact-checker`; synthesis never smooths them over.
5. **Pass map to synthesiser** — the synthesiser receives the pass map:
   which gap each pass closed, which gaps remain open. Open gaps surface as
   open questions in the output contract.
6. **vesma gates** — G2 (`vesma_search`) before every pass: the answer may
   already be in memory, recall beats repeated retrieval. The final pass map
   goes into the session checkpoint (`vesma_save_context`).

## Output contract

Final reports include: question, methodology, key findings with citations,
confidence per claim, and open questions.
