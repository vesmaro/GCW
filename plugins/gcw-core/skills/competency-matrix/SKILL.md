---
name: competency-matrix
description: (GCW) Two-dimensional competency matrix — decision level (strategic / tactical / operational / analysis) × role type (lead / architect / specialist / worker / analyst / manager / dispatcher). Navigation map for "who to consult on what" — enables dynamic routing without fixed hierarchies.
user-invocable: false
---

# Competency matrix

The matrix is the navigation map of the team. Every agent occupies one
or more cells. Any senior consulting this skill can answer: "who owns
this decision?", "who is deeper in this domain?", "who do I route to?".

## Why this matrix exists

Without a competency map, routing devolves to: (a) always escalate to
the owner, (b) always go to Tech Lead as universal gate, (c) ask Chief
of Staff for every cross-domain question. All three are failure modes.

The matrix gives every senior a **look-up table** for dynamic routing:
the right specialist, the right architect, the right manager — picked
from the question's shape, not from a fixed chain of command.

## Two axes

### Axis 1 — decision level

The level at which an agent makes binding decisions.

| Level | What it decides | Time horizon | Reversibility |
|---|---|---|---|
| **Strategic** | What to build, why, for whom. Product vision, monetisation, market positioning. | Quarters to years | Hard to reverse (product bets) |
| **Tactical** | How to organise the work. Architecture, sequencing, risk acceptance, team assignments. | Weeks to months | Reversible with effort |
| **Operational** | How to implement. Code, configs, tests, migrations, deploys. | Hours to weeks | Reversible (git revert, rollback) |
| **Analysis** | What is true. Research, data, metrics, threat models, root-cause hypotheses. | Per-task | Findings inform other levels — not binding themselves |

### Axis 2 — role type

The function an agent performs in the team.

| Type | Core function | Owns | Does NOT own |
|---|---|---|---|
| **Lead** (department lead) | Owns department outcomes; delegates; escape hatch | Engineering outcomes (Tech Lead) | Implementation |
| **Architect** | Owns system shape; trade-offs; contracts | Form of the system | Daily implementation |
| **Specialist** (senior) | Deep domain expertise; implements | Domain-specific artefacts | Cross-domain decisions |
| **Worker** | Executes a bounded task without context | The task handed to them | Planning, prioritisation |
| **Analyst** | Produces findings; data, research, metrics | The analysis, not the decision | Acting on the findings |
| **Manager** (product/project) | Owns what/why/when; prioritisation | Roadmap, priorities | Engineering execution |
| **Dispatcher** | Routes requests; does not own outcomes | Routing decisions | The work itself |

## The matrix (current team, v0.15.1+)

Each row is an agent. Cells show: **level / type / эшелон**. An agent can occupy
multiple cells when its role spans levels.

**Эшелон (echelon)** is a third dimension: the coordination tier. **Tier 1**
(leads) coordinate tier-2 specialists and own the department outcome;
**Tier 2** (executors/workers) do the depth work delegated to them. A
tier-1 lead is the single interface for a department — requesters go to
one person, not to N specialists. See `gen_registry.py` for the
frontmatter `tier:` field that drives this.

### Strategic level

| Agent | Type | Эшелон | Domain | Consult when |
|---|---|---|---|---|
| `@GCW: Product Manager` | Manager | Tier 1 (lead) | What/why, roadmap, priorities | "What should we build next? Why?" |
| `@GCW: Product Architect` | Architect | Tier 1 (lead) | System shape, trade-offs | "How should this be architected?" |
| Owner | (final authority) | — | Everything | Product bets, legal, budget |

### Tactical level

| Agent | Type | Domain | Consult when |
|---|---|---|---|
| `@GCW: Tech Lead` | Lead | Engineering outcomes, work organisation | "How do we deliver this feature?" |
| `@GCW: Task Manager` | Manager (delivery) | Task cutting, assignment dispatch, state tracking, kanban, WIP | "Cut this approved goal into tasks and assign them" (acts on Tech Lead's request) |
| `@GCW: Product Architect` | Architect | Architecture, contracts | "Is this the right technical shape?" |
| `@GCW: Senior Security Engineer` | Specialist | Threat model, risk | "What's the security implication?" |
| Architectural Committee | (deliberative body) | Cross-cutting architectural decisions | "This changes the system shape" |

### Operational level

| Agent | Type | Domain | Consult when |
|---|---|---|---|
| `@GCW: Senior System Engineer` | Specialist | Backend, services, APIs | "How do we implement this endpoint?" |
| `@GCW: Senior DBA` | Specialist | Schemas, migrations, query tuning | "How do we migrate this table online?" |
| `@GCW: Senior Frontend Developer` | Specialist | UI, accessibility, design tokens | "How do we make this component accessible?" |
| `@GCW: Senior QA Engineer` | Specialist | Test strategy, automation | "What's the right test mix here?" |
| `@GCW: SRE/DevOps` | Specialist | CI/CD, IaC, observability | "How do we deploy this safely?" |
| `@GCW: Tech Writer` | Specialist | API refs, runbooks, ADRs | "How do we document this?" |
| `@GCW: Docs Writer` | Specialist | READMEs, guides, doc system | "How do we structure the docs?" |
| `@GCW: Git Workflow Specialist` | Specialist | Branching, releases, versioning | "How do we cut this release?" |
| `@GCW: Model Manager` | Specialist | models.yaml, tool-profiles | "Which model tier for this agent?" |
| `@GCW: Task Executor` | Worker | Bounded execution task | "Apply this exact change to file F" |
| `@GCW: Code Reviewer` | Architect (tactical) + Specialist | Review findings, refactor triage | "Review this PR for architecture/quality/security" |
| `@GCW: Troubleshooter` | Analyst (operational) | Root-cause hypotheses | "Why is this failing?" |
| `@vesma-curator` | Worker | Memory hygiene | "Curate/rollup the memory store" |

### Analysis level

| Agent | Type | Эшелон | Domain | Consult when |
|---|---|---|---|---|
| `@GCW: Analytics Lead` | Lead (analysis) | Tier 1 (lead) | Unified analytics: user research, JTBD, market validation, metrics, dashboards, A/B experiments; coordinates tier-2 Data Analyst | "What does the data say?" |
| `@GCW: Researcher` | Analyst | Tier 1 | External research, synthesis | "What do other teams do?" |
| `@data-analyst` | Analyst | Tier 2 (executor) | Metrics, SQL, A/B, dashboards | "Did this experiment work?" |
| `@GCW: Researcher` workers | Worker | Tier 2 (worker) | Web-scout, fact-check, summarise | "Find sources for this question" |
| `@GCW: Troubleshooter` workers | Worker | Tier 2 (worker) | Hypothesis verify, repro test | "Test this hypothesis" |

### Dispatcher level

| Agent | Type | Domain | Consult when |
|---|---|---|---|
| `@GCW: Chief of Staff` | Dispatcher | Routing, team directory | "I don't know who handles this" |
| `@GCW: Concierge` | Dispatcher | First-line user routing | "Route me to the right senior" |
| `@session-operator` | Worker | Session lifecycle | "Bootstrap/checkpoint this session" |

## How to use the matrix

### Pattern 1 — direct routing (owner knows the domain)

When the owner knows the domain, go directly to the specialist. The
matrix confirms the routing is correct. Example: owner asks about DB
schema migration → `@GCW: Senior DBA` directly (operational / specialist
/ database).

### Pattern 2 — Tech Lead as router (owner delegates routing)

When the owner does not know who to ask, or wants the Tech Lead to
build the chain, route to `@GCW: Tech Lead`. The Tech Lead consults
the matrix and builds the chain. Example: "add federation between two
systems" → Tech Lead reads matrix → strategic (Product Architect) +
tactical (Senior Security Engineer) + operational (SSE) → orchestrates.

### Pattern 3 — consultation across cells

Any agent may consult another cell for domain depth. The matrix makes
this explicit. Example: Tech Lead (tactical / lead) consults Senior
Security Engineer (tactical / specialist) on a security implication —
no middleware, peer-to-peer consultation.

### Pattern 4 — mandatory bidirectional handoffs

Some handoffs are mandatory by role authority:

| From | To | Why mandatory |
|---|---|---|
| `@GCW: Product Manager` | `@GCW: Tech Lead` | PM does not own engineering execution — must hand off to Tech Lead to assign specialists |
| Any agent | Architectural Committee | Cross-cutting architectural decisions are not a single senior's call |
| Any senior | Owner | Product / legal / budget decisions — only owner has authority |

Optional handoffs (left to the senior's judgment):

| From | To | When |
|---|---|---|
| `@GCW: Tech Lead` | `@GCW: Product Manager` | Engineering task has product implications |
| `@GCW: Tech Lead` | `@GCW: Product Architect` | Engineering task has architectural implications |
| Any specialist | Any peer specialist | Domain overlap, second opinion |

## Maintenance

- **Add a new agent** → place it in the correct cell(s) in this matrix.
- **Add a new role type** → extend Axis 2 + re-categorise affected agents.
- **Promote/demote an agent** → move it across levels (e.g., worker → specialist).
- **Owner of this skill** → `@GCW: Agent Architect`. Structural changes
  to the matrix go through the Architectural Committee.

## Anti-patterns

- **Using the matrix as a chain of command.** The matrix is a navigation
  map, not an org chart. Routing is dynamic — pick the right cell, do
  not climb a fixed ladder.
- **Routing everything through Tech Lead.** Tech Lead is one routing
  option (Pattern 2), not the universal gate. Direct routing (Pattern 1)
  is preferred when the domain is clear.
- **Ignoring the mandatory bidirectional handoffs.** PM → Tech Lead is
  not optional — PM has no engineering authority. Routing PM work
  directly to specialists bypasses the department lead.
- **Treating analysts as decision-makers.** Analysts produce findings;
  they do not make binding decisions. Route analysis requests to them,
  route decisions to leads / architects / managers.

## Relationship to other skills

- **`team-workflow-protocol`** — operationalises this matrix into
  concrete routing rules + iterative loops.
- **`gcw-team-directory`** — lists who exists (registry); this matrix
  maps who does what (competency).
- **`gcw-scope-discipline`** — per-agent scope rules; this matrix is
  the cross-team navigation layer on top.
