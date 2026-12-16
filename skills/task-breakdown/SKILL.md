---
name: task-breakdown
description: (GCW Engineering) Break a feature or initiative into independent, estimable, testable engineering tasks.

user-invocable: false
---

# Task breakdown

Used by `GCW: Tech Lead` (and Product Architect when delegating) to turn an
intent ("ship the new billing flow") into a backlog of concrete, ordered
engineering tasks.

## Contract

A task in the backlog is a unit of work that:

- Has **one owner role** (sys-eng / dba / frontend / qa / ops / sec / docs).
- Can be **finished and reviewed independently** of other in-progress tasks.
- Has an **explicit acceptance criterion** (a sentence stating "done when …").
- Has an **estimated size** in T-shirt sizes: XS / S / M / L. Anything ≥ L must

  be split again before it enters the queue.

- Has a **priority**: P0 blocker → P1 must-have → P2 should-have → P3 nice.
- Declares **dependencies** by referencing other task IDs.

## Task-writing standard

Field-quality rules for every task this skill drafts. Register follows the
project-wide prose standard (`response-style.instructions.md` § "Prose
quality standard": terminology welcome, jargon banned) — referenced, not
restated. A violation is a defect: fix at drafting; `task-tracking`
re-checks the same rules at creation.

- **title** — imperative verb phrase naming the DELIVERABLE, ≤80 chars
  ("Add viewport clamping to the camera rig"), never a process ("think
  about / investigate / handle X" — a process is not a deliverable). One
  deliverable per task — an "and" in the title means split (Procedure
  step 5). No ticket-prefix jargon in the phrase itself.
- **acceptance** — 1-3 observable conditions, each "done when <a
  verifiable state holds>": command output, file existence, test result,
  or visible behavior; cite the verification command where one exists
  (the test that must pass). Unverifiable adverbs — "works correctly /
  properly / as appropriate" — are a defect.
- **why** — REQUIRED (XS tasks may collapse `why` + `out_of_scope` into
  one line; they may not omit the why entirely — even a one-line reason
  must state the defect or need): 1-3 sentences naming the defect or
  need this task serves, with the evidence pointer where one exists
  (issue id, vesma id, incident reference). No task without a why — a
  task whose reason cannot be stated is not cut. S+ carries both as
  separate fields.
- **out_of_scope** — required when the boundary is non-obvious: explicit
  "does NOT touch" lines. Empty only for a genuinely self-contained
  task; making the executor guess the boundary is a defect.
- **references** — optional, normalized: a YAML list of issue ids
  (`issue #N`), vesma ids (32-char hex), and file paths the executor
  must read before starting — one field instead of burying them in
  prose.
- **where** — optional; default is the project repo root. Set only for
  cross-repo work (sibling repo, worktree, deployment directory).
- **plan_ref** — REQUIRED when tasks are sliced out of a roadmap slice
  (the mechanized traceability of spec stage 4, CR-049): the parent
  slice ID `<PROJECT>/[E<n>/]F<n>/S<n>` (canon CR-065). A task that
  cannot name its slice is not cut — it is either a deviation candidate
  (its `D<n>` request goes first, canon CR-066) or off-plan.
- **meta** — `owner` is exactly one specialist slug (never "team" /
  "someone"); `size` and `priority` from the enums above;
  `depends_on` / `blocked_by` reference existing task IDs only — a
  dangling reference is a defect, the same class the repo verifier
  rejects in `agents:` allowlists (issue #50). Tags follow the
  `task-tracking` storage contract.
- **language** — one language per task, never mixed. English by default
  (`instruction-authoring.instructions.md` § "New canon is English-only");
  a task may be written in the project's working
  language when that project itself works in it — tasks are artefacts
  the owner reads.

Example (research-project style):

- BAD: title `Починить вьюпорт`, acceptance `работает корректно`, no why.
- GOOD: title `Fix viewport height recalculation on the compare page`;
  acceptance `done when tests/ui/test_viewport.py passes and the compare
  page renders the full 21:9 layout at 1440x900 without clipping`;
  why `compare page clips the 21:9 layout at 1440x900 — heights are
  hardcoded px instead of vh (illustrative example; owner report date
  elided)`;
  out_of_scope `does NOT touch the gallery page layout or the
  responsive breakpoints table`; references `issue <ID>,
  tests/ui/test_viewport.py`.

## Procedure

1. Read the source intent. If it is a multi-paragraph description, summarise

   it into 1-2 sentences as the **goal**. If the goal isn't clear, apply
   `clarifying-questions` before continuing.

1. List **risk areas** explicitly (security, data-loss, perf, UX). Each

   high-risk area becomes either its own task or an explicit acceptance
   criterion on a related task.

1. Draft tasks bottom-up: schema → infra → backend → API → frontend → tests

   → docs → rollout. Skip layers that don't apply.

1. For each task, write: `id` (e.g. `BIL-04`), `title`, `owner role`,
   `acceptance`, `why`, `out_of_scope` (separate fields from S up; one
   collapsed line allowed at XS), `size`, `priority`, `depends_on`,
   `plan_ref` — each field per the task-writing standard above.

1. Sanity check: are any tasks ≥ L? Split. Any task that says "and …" in

   its title? Split.

1. Emit as the structured block below.

## Output format

```yaml
goal:
risks:

tasks:
  - id:
    title:
    owner:
    acceptance:
    why:
    out_of_scope:
    references: []
    where:
    size: XS | S | M | L
    priority: P0 | P1 | P2 | P3
    depends_on: [<id>, ...]
```

Hand this block to `task-assignment` and `task-tracking`.
