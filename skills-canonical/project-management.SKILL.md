---
name: project-management
description: (GCW) Project management toolkit as a skill (not a separate agent). Critical path, milestone planning, resource allocation, dependency tracking, status reporting. Any senior (Tech Lead, PM) applies this when a task needs sequencing across multiple specialists or parallel workstreams.
user-invocable: false
---

# Project management (skill, not a separate agent)

Project management is a **capability**, not a role. Any senior leading
multi-specialist work applies this skill when the task needs: sequencing
across specialists, parallel workstream coordination, dependency
tracking, milestone planning, or structured status reporting.

This is deliberately a skill, not a dedicated Project Manager agent. On
the GCW scale (solo owner + AI team), project management is absorbed by
Tech Lead (engineering sequencing) and Product Manager (product
roadmap). If the team grows to 3+ parallel projects with shared
resources, revisit this decision via Architectural Committee.

## When to apply

Apply this skill when a task exhibits ANY of:

- **Multi-specialist sequencing** — task needs SSE then DBA then QA; order matters.
- **Parallel workstreams** — backend + frontend + infra can proceed concurrently.
- **Dependency chain** — B depends on A; A depends on a decision; decision needs PM input.
- **Milestone-bound** — owner set a deadline; work must fit before it.
- **Resource contention** — two tasks need the same specialist; pick order.
- **Cross-team visibility** — owner needs a status report that shows what is blocked, what is in flight, what is done.

Do NOT apply this skill for:

- Single-specialist bounded tasks (route directly, no sequencing needed).
- Pure research / analysis (no implementation chain).
- Trivial fixes (≤5 lines — route to Task Executor).

## Toolkit

### 1. Work breakdown structure (WBS)

Break the task into independent, estimable, testable units. Each unit
must have:

- **Owner** — the specialist (or worker) who executes it.
- **Acceptance criteria** — what "done" means, verifiable.
- **Dependencies** — which other units must complete first.
- **Estimate** — complexity rating (S/M/L/XL) or time range.

```text
Task: Add user authentication to API
├── 1. Schema migration (Senior DBA, S, no deps)
├── 2. Auth middleware (SSE, M, depends on 1)
├── 3. Login endpoint (SSE, S, depends on 2)
├── 4. Token refresh endpoint (SSE, S, depends on 2)
├── 5. Integration tests (QA, M, depends on 3, 4)
└── 6. Docs update (Tech Writer, S, depends on 3, 4)
```

### 2. Critical path method (CPM)

Identify the longest dependency chain — this is the critical path. Any
slippage on the critical path delays the whole task. Off-critical-path
units have slack and can absorb delays.

For the WBS above:

```text
Critical path: 1 → 2 → 3 → 5  (or 1 → 2 → 4 → 5, whichever is longer)
Slack units: 4 (if 3 is longer), 6 (off path)
```

**Use:** prioritise critical-path units. If a specialist is contested
between a critical-path unit and a slack unit, the critical-path unit
wins. Slack units fill gaps.

### 3. Milestone planning

A milestone is a point where the owner can verify intermediate state.
Milestones are NOT deadlines — they are checkpoints. Each milestone has:

- **Definition** — what is verifiable at this point.
- **Units completed** — which WBS units are done by this milestone.
- **Owner review** — does the owner need to inspect, or is Tech Lead verification enough?

```text
M1: Auth schema landed (unit 1 done) — Tech Lead verifies
M2: Auth works end-to-end (units 1-4 done, integration test green) — Owner reviews
M3: Shipped (all units done, docs updated) — Owner reviews + release
```

### 4. Dependency tracking

Track dependencies explicitly. A blocked unit is a **blocker event** —
record it with:

- **What is blocked** — the WBS unit.
- **What it is waiting on** — the upstream unit, decision, or external input.
- **Who can unblock** — the owner of the upstream item.
- **ETA or escalation** — when does the upstream item land, or when do we escalate.

Dependencies feed back into `board:queue` vesma entries — see
the tag contract lives in the Vesma pack memory canon
(`vesma integration setup`).

### 5. Status reporting

Structured status report for the owner. Use the visual layout from
`response-style.instructions.md`:

```markdown
## 📊 Status — <task name>

- **Critical path:** <units in order> — on track / at risk / blocked
- **Completed:** <units done this cycle>
- **In flight:** <units being worked on, with owner>
- **Blocked:** <units blocked, with blocker + who can unblock>
- **Next milestone:** <M-name> — <definition> — ETA <date>
```

Do NOT write narrative status ("we are making good progress on auth").
The structured report lets the owner scan in 5 seconds.

### 6. Resource allocation

When two tasks need the same specialist, allocate by:

1. **Critical-path priority** — critical-path unit beats slack unit.
2. **Owner priority** — owner-flagged task beats routine work.
3. **Cost of delay** — which task's delay costs more (revenue, trust, deadline)?
4. **Token economy** — cheaper specialist (Task Executor) for trivial units, expensive specialist (SSE) only for substantive.

## How Tech Lead uses this skill

Tech Lead applies this skill WHEN the task shape demands it (see "When
to apply"). For simple tasks, Tech Lead skips this skill and routes
directly. For complex tasks, Tech Lead:

1. Builds WBS (or delegates breakdown to `task-breakdown` skill).
2. Identifies critical path.
3. Sets milestones with owner.
4. Tracks dependencies via vesma `board:queue` entries.
5. Reports status using the structured format.
6. Allocates specialists by the priority rules.

## How Product Manager uses this skill

PM applies this skill for product roadmap sequencing:

1. WBS at the feature level (not implementation unit).
2. Critical path across features (which feature unblocks the next).
3. Milestones aligned to roadmap themes.
4. Dependency tracking on external inputs (user research, market signal).
5. Status reporting to owner on roadmap progress.

PM does NOT do implementation-level WBS — that is Tech Lead's job.
PM's WBS is at the feature/epic level; Tech Lead's WBS is at the
engineering-unit level.

## Anti-patterns

- **Applying this to every task.** Single-specialist bounded tasks do
  not need WBS / CPM / milestones. Route directly.
- **WBS without acceptance criteria.** A unit without criteria cannot
  be verified — it is noise, not a unit.
- **Milestones as deadlines.** Milestones are checkpoints, not hard
  deadlines. Slipping a milestone is information, not failure.
- **Status as narrative.** "We are making progress" is not status.
  Structured report (completed / in flight / blocked / next) is status.
- **PM doing implementation WBS.** PM owns feature-level WBS; Tech Lead
  owns implementation WBS. Mixing them breaks authority boundaries.
- **Tracking dependencies in chat only.** Dependencies go into vesma
  `board:queue` entries — chat vanishes, vesma survives.

## Relationship to other skills

- **`task-breakdown`** — engineering-level WBS generation (used by Tech Lead).
- **`task-tracking`** — persistent backlog (reads/writes tasks.yaml).
- **`competency-matrix`** — owner assignment per WBS unit.
- **`team-workflow-protocol`** — the routing protocol this skill sequences over.
- **`feedback-report`** + **`self-verify-before-report`** — verification
  of completed WBS units.
- **`shadow-sync`** — artefact discipline after each milestone.

## When this skill becomes an agent

If the team grows to 3+ parallel projects with shared resources, the
Architectural Committee should revisit whether a dedicated Project
Manager agent is justified. Signals that the skill is insufficient:

- Tech Lead or PM is spending >30% of turns on sequencing / status reporting.
- Resource conflicts between projects are frequent and unresolved.
- Owner asks for cross-project visibility that no single senior can provide.

Until those signals fire, the skill is sufficient. Do not pre-emptively
proliferate roles.
