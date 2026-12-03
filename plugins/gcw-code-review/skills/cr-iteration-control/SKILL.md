---
name: cr-iteration-control
description: (GCW) Per-cycle critic pass for the code-reviewer loop — deduplicate findings, kill false positives, recalibrate severity, merge cross-category, flag meta-gaps. Pairs with iteration-control (the convergence cap).

user-invocable: false
---

# cr-iteration-control

Adversarial consolidation pass over the merged reviewer findings, executed by
the `GCW: Code Reviewer` orchestrator once per review cycle. Its job is to make
the report **shorter and more trustworthy**: collapse duplicates, kill false
positives, recalibrate severity, merge cross-category overlaps, and flag topics
the reviewers should have caught but didn't.

This skill is the **per-cycle critic procedure**. It is stateful between turns:
the orchestrator holds the iteration history in session context and, after each
pass, applies skill `iteration-control` to decide whether to continue or stop.

## When to apply

Apply during the **Critic phase** (phase 3 of the code-review pipeline), after
the five specialist reviewers (`cr-specialist-reviewer (security)`,
`cr-specialist-reviewer (architecture)`, `cr-specialist-reviewer (quality)`,
`cr-specialist-reviewer (performance)`, `cr-specialist-reviewer (test)`) have all returned their findings
in skill `findings-schema` format, and before synthesis (phase 4).

Do NOT apply earlier — the critic needs a consolidated finding set to
challenge, not an open review. Do NOT apply it to invent findings the reviewers
did not raise (the only exception is `category: meta` gap-flags, see below).

## Procedure

1. **Deduplicate** — collapse any two findings that report the same root cause
   (even if phrased by different reviewers or pointing at different lines of
   the same defect). Keep the most informative one; record the killed ids.
2. **Kill false positives** — challenge any finding whose claimed evidence does
   not hold up when the code is re-read. Every kill MUST carry a one-line
   rationale; a kill without a rationale is suppression (forbidden by
   `lint-and-validate.instructions.md`).
3. **Recalibrate severity** — re-score each surviving finding by its actual
   blast radius, not the reviewer's initial guess. Record every escalation and
   downgrade with `old → new` so the delta is auditable.
4. **Merge cross-category findings** — if architecture + quality (or any two
   categories) touch the same code path, keep the more informative finding and
   note the merge so the dropped category is not lost.
5. **Flag missing topics** — if a whole class of risk (e.g. error handling,
   input validation, secrets hygiene) is absent from every reviewer's output,
   emit one `category: meta` gap-flag per missing topic. These are the ONLY
   new findings this skill may add; everything else must trace back to a
   reviewer finding.
6. **Hand the score to `iteration-control`** — after the consolidated set is
   final, emit the per-cycle record so skill `iteration-control` can evaluate
   the stop conditions (score == 0, cycle budget reached, 2-cycle stall,
   oscillation). This skill does not decide convergence itself.

## Output

The full findings list re-emitted in skill `findings-schema` format, plus three
audit arrays:

```text
killed: [<id>: <one-line rationale>, …]          # false positives and duplicates removed
escalated: [<id>: <old_severity> → <new_severity>]
downgraded: [<id>: <old_severity> → <new_severity>]
```

Plus the per-cycle record for `iteration-control`:

```text
cycle_n: { findings: <count>, score: <total_severity_score>, killed: <count>, added: <count> }
```

## Discipline

- Be ruthless, but explain every kill — no silent drops.
- Never fabricate findings outside what reviewers raised, except `category: meta`
  gap-flags.
- This skill does NOT decide when to stop iterating. That decision belongs to
  skill `iteration-control` (convergence cap: cycle budget, 2-cycle stall,
  oscillation). Confusing the two lets the loop run forever or stop early.
- State is held by the orchestrator in session context across turns; this skill
  is the per-turn procedure, not the cross-turn state owner.

## Anti-patterns

- **Silent kill** — dropping a finding without a one-line rationale. A kill
  with no recorded reason is indistinguishable from suppression.
- **Inventing findings** — adding real (non-meta) findings the reviewers did
  not raise. The critic consolidates; it is not a sixth reviewer.
- **Owning convergence** — calling "stop" or "continue" from inside this skill
  instead of deferring to `iteration-control`. The two skills have distinct
  jobs: this one critiques per cycle, `iteration-control` caps the loop.
- **Padding the report** — keeping a marginal finding alive because it "might
  be useful". If the evidence does not hold on re-read, kill it.
