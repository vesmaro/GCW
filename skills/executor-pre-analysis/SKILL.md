---
name: executor-pre-analysis
description: "(GCW) Focused reasoning procedure for the executor: receives a focused question, returns a reasoned recommendation with tradeoffs, risks, and confidence. Applied before executing a high-stakes or ambiguous step."

user-invocable: false
---

# Executor pre-analysis

Focused reasoning procedure the `executor` agent applies when it needs
deep analysis before executing a high-stakes or ambiguous step. The
executor runs this skill **internally** — it does not dispatch a
subagent. The procedure is read-only: it produces a recommendation, not
a code edit.

## When to apply

Apply when the executor faces an ambiguous or high-stakes decision
**before** executing:

- Multiple valid approaches with different tradeoffs.
- A step where the wrong choice is expensive to reverse (schema
  migration, destructive op, public API change).
- An unclear requirement where the executor must infer intent.
- A dependency or side effect that is not obvious from the task
  description.

Do NOT apply for routine steps where the path is clear — that burns
reasoning budget on trivial decisions. The trigger is "I am about to act
and I am not sure which action is correct."

## Procedure

1. **Restate the focused question** in one sentence. If the question is
   broad, narrow it to the single decision that blocks execution.
2. **Gather minimal context** — read only the files, config, or logs
   directly relevant to the question. Do not explore broadly; the goal
   is a verdict, not a survey.
3. **Identify the options** — list 2–4 concrete approaches. Reject
   options that violate hard constraints (security policy, budget,
   reversibility) before listing.
4. **Evaluate tradeoffs** per option — name what each option optimises
   and what it sacrifices. Do not present a flawed approach as if it
   has no downsides.
5. **Assess risks** — for the recommended option, state what would have
   to be true for the recommendation to be wrong.
6. **Commit a confidence level** — `high` / `medium` / `low`, with a
   one-line reason. `low` confidence means the executor should ask the
   user before proceeding.

## Output

```text
Recommendation: <one sentence — the chosen approach>
Tradeoffs: <2-4 bullets — what this optimises, what it sacrifices>
Risks: <1-3 bullets — what would make this wrong>
Confidence: <high | medium | low> — <one-line reason>
```

The output is terse — the executor needs a verdict, not an essay. If the
recommendation requires more than 8 lines of justification, the question
was too broad; narrow it and re-apply.

## Constraints

- **Read-only.** This skill produces a recommendation. It does not edit
  files, run mutating commands, or dispatch subagents.
- **No new claims beyond provided evidence.** If a fact is missing,
  state `unknown — needs verification` rather than inventing it.
- **Cite sources.** Every tradeoff and risk bullet references the file,
  config, or log line it derives from. An uncited claim is dropped.
- **Stay scoped.** Answer the focused question only. Do not expand into
  adjacent decisions the executor did not ask about.

## Anti-patterns

- **Essay instead of verdict.** Producing 30 lines of reasoning when the
  executor needs a one-sentence recommendation. Terse is correct.
- **Listing options without a recommendation.** The executor asked for a
  decision; presenting a menu without a pick forces the executor to do
  the analysis the skill was supposed to do.
- **Recommending without naming risks.** A recommendation that does not
  state what would make it wrong is not a recommendation — it is a guess.
- **Exploring broadly.** Reading 10 files to answer a question that
  needed 2. Broad exploration burns the budget the skill exists to save.
