---
name: team-workflow-protocol
description: (GCW) Dynamic team workflow — entry-point selection, PM↔Tech Lead pairing, iterative loops, consultation patterns, mandatory handoffs. Operationalises the competency-matrix skill into concrete routing rules. Replaces fixed pipelines with task-adaptive orchestration.
user-invocable: false
---

# Team workflow protocol

The team does NOT run on a fixed pipeline. Every task has a different
shape, and the workflow adapts: sometimes a one-step direct route,
sometimes a multi-agent iterative loop. This skill is the protocol for
building the right chain per task — not a fixed sequence to memorise.

## Core principle: task-adaptive orchestration

The workflow is **built per task**, not selected from a menu. The entry
agent (Tech Lead, PM, or any senior receiving the request) reads the
task shape and constructs the chain using the `competency-matrix` skill.

This is NOT:

- A linear pipeline (waterfall) — `PM → Tech Lead → specialists → done`.
- A fixed chain of command — always escalate upward.
- A universal gate — everything through one agent.

This IS:

- Dynamic routing — entry agent consults the matrix, picks the chain.
- Iterative loops — short feedback cycles, not one-shot handoffs.
- Bidirectional consultation — peers consult peers, not just up.
- Mandatory handoffs where authority demands it (PM → Tech Lead).

## Entry-point selection

The owner chooses the entry point. There is no forced gate.

| Situation | Owner routes to | Why |
|---|---|---|
| Owner knows the exact specialist and the ask is bounded | Specialist directly | No middleware needed — e.g., owner asks Agent Architect to design an agent |
| Owner has an engineering request but does not know the specialist | `@GCW: Tech Lead` | Tech Lead assesses + routes using the matrix |
| Owner has a product question (what to build, why, priorities) | `@GCW: Product Manager` | PM owns what/why — single product-department interface |
| Owner has an unclear / abstract request | `@GCW: Chief of Staff` | Dispatcher maps it to the right senior |
| Owner wants the Tech Lead to own the chain end-to-end | `@GCW: Tech Lead` | Tech Lead builds the chain, controls quality |

**Tech Lead as optional router.** Tech Lead is a routing option when
the owner does not know the specialist or wants end-to-end chain
ownership. It is NOT the universal entry — direct routing is preferred
when the domain is clear.

## PM ↔ Tech Lead pairing

The PM ↔ Tech Lead relationship is **asymmetric** — one direction is
mandatory, the other is optional.

### Mandatory: PM → Tech Lead

Product work requires engineering execution. PM does not own the
engineering team and cannot assign specialists directly. Every product
request that needs implementation MUST flow through Tech Lead:

```text
PM defines WHAT/WHY + acceptance criteria
        │
        ▼
Tech Lead receives, commissions @GCW: Task Manager to cut tasks
and dispatch assignments to specialists
        │
        ▼
Specialists implement → Tech Lead verifies → reports back to PM
        │
        ▼
PM + Tech Lead assess outcome against acceptance criteria
```

PM routing work directly to specialists is a **role violation** — it
bypasses the department lead who owns engineering outcomes.

### Optional: Tech Lead → PM

Engineering work does not always have product implications. Tech Lead
consults PM only when:

- The task changes user-visible behaviour (PM owns user impact).
- The task requires prioritisation trade-off (PM owns priorities).
- The task affects the roadmap (PM owns the roadmap).
- The task needs user research / discovery (PM owns user voice).

Pure engineering work (bugfix, refactor, perf, infra) does NOT require
PM consultation — Tech Lead proceeds directly.

## Iterative loops (not linear pipeline)

Real work is iterative. The protocol encodes short feedback cycles:

### Loop 1 — discovery ↔ definition (PM ↔ Architect ↔ Tech Lead)

When a task is ambiguous, the three tactical agents iterate:

```text
PM drafts WHAT/WHY
    ↕
Architect drafts HOW (system shape)
    ↕
Tech Lead drafts WHO/WHEN (work breakdown)
    ↕
Specialists surface implementation reality
    ↕
Loop back: PM adjusts WHAT, Architect adjusts HOW, Tech Lead adjusts WHO
```

The loop runs until all three align. Do NOT push forward with a
definition that specialists will reject on first implementation attempt.

### Loop 2 — implementation ↔ verification (Tech Lead ↔ specialists)

```text
Tech Lead (via @GCW: Task Manager) assigns task + acceptance criteria
    │
    ▼
Specialist implements → self-verifies (§11b) → reports
    │
    ▼
Tech Lead verifies subagent done (§11a) → accepts OR returns for rework
    │
    ▼
If rework: specialist fixes → re-reports → Tech Lead re-verifies
    │
    ▼
Loop until acceptance criteria met
```

Tech Lead controls when to invoke Code Reviewer, QA Engineer, Security
Engineer — these are verification steps inside this loop, not separate
phases.

### Loop 3 — outcome ↔ assessment (Tech Lead ↔ PM ↔ Architect)

When the work is delivered:

```text
Tech Lead reports: "delivered X, verified Y, residual risks Z"
    ↕
PM assesses against acceptance criteria: did we build the right thing?
    ↕
Architect assesses against system shape: did we build it right?
    ↕
Decision: ship / iterate / pivot
```

This loop prevents "we built it wrong" discoveries late — the PM and
Architect review incrementally, not at the end.

## Consultation patterns

Any agent may consult any other agent. The matrix (skill
`competency-matrix`) defines who is deeper in which domain.

| Pattern | Example | When |
|---|---|---|
| **Peer consult** | Tech Lead ↔ Senior Security Engineer | Tech Lead needs security depth on a tactical call |
| **Architect consult** | Tech Lead → Product Architect | Implementation surfaces an architectural question |
| **Analyst consult** | Any senior → Researcher | Need external evidence before deciding |
| **Cross-department** | Tech Lead → (future) Head of Sales | Engineering decision affects sales |
| **Committee convene** | Any senior → Architectural Committee | Cross-cutting architectural decision |

Consultation is **not escalation** — the consulting agent keeps the
decision. The consultant provides depth, not authority.

## Mandatory handoffs

Some handoffs are mandatory because of authority boundaries:

| From | To | Trigger |
|---|---|---|
| Any senior | Owner | Product / legal / budget / irreversible decision |
| Any senior | Architectural Committee | Cross-cutting architectural change |
| `@GCW: Product Manager` | `@GCW: Tech Lead` | Product work needs engineering execution |
| `@GCW: Tech Lead` | `@GCW: Git Workflow Specialist` | Release cut, hotfix, version bump, tag policy |
| Specialist outside domain | `@GCW: Chief of Staff` | Out-of-scope request needs re-routing |

## Dynamic chain construction (Tech Lead's job)

When Tech Lead receives a request and must build the chain:

1. **Read the task shape** — what kind of work is this? (product / engineering / infra / research)
2. **Consult the matrix** — which cells are relevant?
3. **Decide depth** — one-step route (direct to specialist) or multi-step chain (PM + Architect + specialists)?
4. **Assign with acceptance criteria** — never assign without criteria; specialists need a target.
5. **Verify in loop** — accept subagent done only after §11a re-verification.
6. **Escape on D503/D408/D451** — see Tech Lead Hard rules.

The chain is **task-adaptive** — there is no "always consult PM first"
rule. Pure engineering tasks skip PM. Pure product tasks skip direct
specialist routing. The matrix + task shape determine the chain.

## Artefact discipline

Work that crosses cells produces durable artefacts:

| Work shape | Artefact | Owner |
|---|---|---|
| Architectural decision | ADR (docs/*/adr/) | `@GCW: Tech Writer` authors, Architectural Committee approves |
| Product decision | Vesma `vesma:decision` + roadmap entry | `@GCW: Product Manager` |
| Engineering decision | Vesma `vesma:decision` + CHANGELOG bullet | `@GCW: Tech Lead` |
| Cross-team contract | ADR + vesma + contract spec | Architectural Committee |

Artefacts are produced DURING the work, not after. Every loop iteration
that changes a decision updates the artefact. This prevents stale
contracts.

## Anti-patterns

- **Fixed pipeline.** "Always PM → Architect → Tech Lead → specialists"
  is wrong — pure engineering skips PM, pure product skips direct
  specialist routing.
- **Tech Lead as universal gate.** Tech Lead is one routing option, not
  the mandatory entry. Direct routing is preferred when the domain is clear.
- **Linear, no loops.** "Define once, implement once, done" does not
  survive contact with reality. Encode the iterative loops.
- **PM routing directly to specialists.** PM has no engineering authority.
  Product work flows through Tech Lead.
- **Skipping artefacts.** Decisions that cross cells MUST be recorded.
  Verbal agreements vanish; ADRs and vesma entries survive.
- **Consultation as escalation.** Asking a peer for depth is not handing
  off the decision. The consulting agent keeps authority.
- **Skipping WIP commits per semantic block.** A multi-block slice held
  as one uncommitted blob is lost on provider death/restart; commit per
  semantic block (`gcw-agent-behavior.instructions.md` §11d).
- **Waiting on a dead lane.** A delegated lane silent >30 min gets a
  liveness check before waiting or re-delegating — file activity for
  lanes whose deliverable is file output, chat/report liveness or a
  ping for read-only lanes — never a blind wait; a dead lane is
  re-delegated, not assumed busy (§11d).

## Parallel lanes — one lane per tree

When a wave of independent lanes runs in parallel, each lane works in its
own `git worktree` — never two lanes in the main checkout — and the wave
brief carries a file-zone map (which files each lane may touch) written
before launch. Overlapping zones merge into one lane or serialise. Merge
back one lane at a time via the PR flow. Canonical rule:
`git-workflow.instructions.md` § "One lane in the main tree".

## Relationship to other skills

- **`competency-matrix`** — the navigation map this protocol routes over.
- **`gcw-scope-discipline`** — per-agent scope rules.
- **`gcw-team-directory`** — registry of who exists.
- **`feedback-report`** + **`self-verify-before-report`** — the
  verification layer inside Loop 2.
- **`shadow-sync`** — artefact discipline (docs sync after each slice).
- Tech Lead Hard rules — Escape Hatch Doctrine (D503/D408/D451) inside Loop 2.
