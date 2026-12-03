# Executor plugin

A disciplined task executor for GCW agents. Applies focused pre-analysis
for high-stakes decisions before executing.

## What you get

- **`executor`** — user-invocable. Implements small-scoped tasks with a Focus / Output / Next feedback contract. Routes to cheaper models when adequate (see`model-routing`).

## Skills

- `executor-pre-analysis` — focused reasoning procedure for ambiguous or high-stakes decisions (recommendation + tradeoffs + risks + confidence).
- `follow-instructions` — discipline rules (no scope creep, trust internal code, minimal comments).
- `user-simulation` — self-review checklist before delivering.
- `feedback-report` — Focus / Output / Next block schema.
- `model-routing` — three-tier model selection (Critical / Everyday / Fast).

## Honest caveats

- The analyst is advisory only — it does not write code.
- Model routing is heuristic; the agent can be told to override per task.
- No memory by default — pair with the `gcw-vesma` plugin for continuity.

## Install

Install via the customisations repo's standard mechanism (`scripts/install_plugin.sh executor` or VS Code chat
customisations import).

Recommends: `gcw-vesma` (for session continuity).
