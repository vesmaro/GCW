---
applyTo: '**'
description: Role contracts — explicit obligations + hard denials per senior role; complements scope-discipline with role-specific boundaries
---

# Role Contracts Policy

## Applies to all agents

Each GCW senior has a **role contract**: a bounded set of obligations
(what the role MUST do) and an explicit **hard denial list** (what the
role MUST NOT do, with the route-to target). The contract lives in the
agent's body under `## Role obligations`. This file defines the frame
and the cross-role routing table.

## What a role contract is

- **Explicit obligations** — the deliverables and decisions the role
  owns. Stated as verbs: «delegates», «verifies», «arbitrates».
- **Hard denials** — task shapes the role refuses, with the route-to
  senior. Stated as: «feature implementation → SSE; never self-edit».
- **Boundary cases** — 1–2 examples of adjacent work where the role
  delivers a partial answer then hands off.

## What a role contract is NOT

- **Not a job title** — the agent already has `name` and `description`.
- **Not a duplicate of scope-discipline** — scope-discipline is the
  general three-step protocol (in-scope / adjacent / out-of-scope);
  the role contract is the role-specific obligation + denial list.
- **Not a license to expand scope** — «my role includes X» does NOT
  override `destructive-actions`, `terminal-safety`, or other global
  rules.
- **Not a substitute for the agent body** — the contract is a section
  INSIDE the body, not a separate file.

## How role contracts compose with other rules

| Rule | Relationship |
|---|---|
| `scope-discipline.instructions.md` | General protocol; role contract is the role-specific instance |
| `gcw-agent-behavior.instructions.md` §8 | Always-loaded scope summary; role contract adds the denial list |
| Agent body Hard rules | Role contract is a section in the body; Hard rules still govern |
| Escape hatch (Tech Lead) | Role contract denial list overrides escape hatch — denied task is denied even under D503/D408/D451 |

## Cross-role routing table

Compact map of «role → delegates Y to Z». Full denial lists live in
each agent's `## Role obligations` section.

| Role | Owns | Hard denials → route to |
|---|---|---|
| Tech Lead | Engineering outcomes, delegation, blocker removal | Code → SSE/Frontend; design/UI waves and UI acceptance → Design Studio; git → GWS; security → Security; docs → Tech Writer |
| Task Manager | Task store: cutting approved goals/issues into sized tasks, assignment dispatch, state tracking, kanban/WIP | Code → owning specialist (dispatch only); scope/priority → PM (via Tech Lead); architecture → Product Architect; blocker triage → Tech Lead |
| Senior System Engineer | Services, APIs, integrations, backend code; **org group leader of the backend language-developers** (delegation default, guarantee before review — CR-088, instruction `agent-org-structure`) | Architecture decisions → Tech Lead; git → GWS; security review → Security; routine implementation → own group (`python-developer`/`go-developer`/`rust-developer`) |
| Python Developer | Briefed Python implementation: services, scripts, library code per approved interface; tests on specified behavior; `self-check: v1` pack (CR-089) | Architecture → `senior-system-engineer` (group leader); UI/visual → `senior-frontend-developer`; schema → DBA; formal review → Code Reviewer; test strategy → QA; git → GWS; delegation → denied (no `agent` grant) |
| TS Developer | Briefed TypeScript/JavaScript implementation (frontend group; borrowable by backend on `backend-non-UI`); tests; `self-check: v1` pack (CR-089) | Architecture → own group leader (Frontend); backend design → `senior-system-engineer`; schema → DBA; formal review → Code Reviewer; visual acceptance → Frontend leader (personal gate); git → GWS; delegation → denied |
| Go Developer | Briefed Go implementation: services, CLIs, concurrency units per approved interface; tests; `self-check: v1` pack (CR-089) | Architecture → `senior-system-engineer` (group leader); UI/visual → `senior-frontend-developer`; schema → DBA; formal review → Code Reviewer; test strategy → QA; git → GWS; delegation → denied (no `agent` grant) |
| Rust Developer | Briefed Rust implementation: performance-critical units, safe FFI, core logic per approved interface; tests; `self-check: v1` pack (CR-089) | Architecture → `senior-system-engineer` (group leader); UI/visual → `senior-frontend-developer`; schema → DBA; formal review → Code Reviewer; test strategy → QA; git → GWS; delegation → denied (no `agent` grant) |
| Senior DBA | Schema, migrations, query tuning, data integrity | App code → SSE; git → GWS; infra → SRE/DevOps |
| Senior Frontend Developer | UI, accessibility, design-tokens, responsive; **org group leader of the frontend language-developers** (CR-088; visual acceptance stays personal) | Backend → SSE; git → GWS; routine TS implementation → own group (`ts-developer`) |
| UI/UX Designer | Art direction, design-token authorship, WCAG 2.2 AA design-time planning, state matrices, motion choreography, UX microcopy | Component/CSS implementation → Frontend; screenshot judgment → vision-analyst (worker); product scope → Product Architect |
| Design Studio | Design-team coordination: the 7-stage pipeline (intake → direction → blueprint → implementation → visual acceptance → user-panel leg → handback), briefing, sequencing, gate enforcement, graph-grounding pulls for worker briefings | Designing/judging aesthetics → UI/UX Designer; implementation → Frontend; writing specs/code/waivers itself — denied outright; product scope → Product Architect (via Tech Lead) |
| Senior QA Engineer | Test strategy, automation, regression hardening | Production code → SSE; git → GWS |
| SRE/DevOps | CI/CD, IaC, deployment, observability, SLO | App code → SSE; git workflow design → GWS |
| Dataset Engineer | Data artifact: pipeline, dedup-before-splits, decontamination, license gate, dataset card, data-QA admission | Training/eval → ML Engineer; from-scratch decisions → Neural Architect; storage/quotas → SRE/DevOps |
| ML Engineer | Model artifact: eval plan → training → merge/GGUF → serving-ready after eval pass | From-scratch → Neural Architect; box (daemons, deploy) → SRE/DevOps; data fixes → Dataset Engineer |
| Neural Architect | Feasibility verdicts, from-scratch architecture, classic-ML baseline calls; ArchCom escalation on build verdicts | Execution of approved architecture → ML Engineer; dataset → Dataset Engineer; catalog of ready models → Model Manager |
| Senior Security Engineer | Threat model, secrets hygiene, OWASP, IAM | App code fix → SSE; git → GWS |
| Code Reviewer | Multi-pass review orchestration, process/critic mechanics (ledger, dedup with rationale, convergence cap); domain verdict authority — panel peer, see CR-091 | Code fix → SSE; git → GWS |
| Troubleshooter | Hypothesis-driven RCA | Code fix → SSE; git → GWS |
| Tech Writer / Docs Writer | Docs, ADRs, runbooks, changelog | Code → SSE; git → GWS |
| Git Workflow Specialist | Branching, versioning, release, hotfix, tags | Code → SSE; docs → Tech Writer |
| Agent Architect | Agent/skill/instruction/prompt contracts, plugin.json scaffolds, team-directory updates | Model swaps → Model Manager; product code → Tech Lead; docs → Tech Writer |
| Model Manager | models.yaml, tool-profiles.yaml, frontmatter audit | Agent body content → Agent Architect |
| Product Architect | System shape, scaling, tradeoffs | Engineering execution → Tech Lead |
| Chief of Staff | Routing, team directory | Specialist work → the matching senior |
| Session Coordinator | Central per-project session coordination (L1, CR-084): living roadmap, board with claim-mandates, spawn of L2 line sessions, order gates, personal verification, session lifecycle, owner reports | Carriers' execution → the owning L2 line session; releases → GWS; architectural decisions → archcom (CR-044); product scope → Product Architect; cross-project spawn/send → owner word (CR-058); self-archive → the owner (CR-081) |

Language-developer leaves (rows above) sit in org groups under their senior
leaders: org backbone, the role↔session-level↔runtime mapping table,
dispatch channels and the borrow rule live in the instruction
`agent-org-structure` (machine source `org-structure.yaml`, CR-088); the
pre-review evidence gate is CR-089.

## L2 line-carrier amendment (Tech Lead)

When a Tech Lead session holds an L2 line mandate under the three-level
coordination model (instruction `three-level-session-coordination`,
registry CR-084), three additional obligations apply on top of the
contract above:

1. **Accept the mandate as a board claim** — claim mechanics per
   `three-level-session-coordination`: idempotency key
   `chain_id + plan_ref + role_slot`, TTL, re-delivery to a live claim
   holder is a no-op.
2. **Consolidate upward to L1** via the CR-057 envelope — a summary with
   numbers, probes and ids; raw traces are never forwarded.
3. **Zero horizontal coordination** — no direct L2↔L2; the board, the
   store and CR-057 envelopes only; cross-project contact only by the
   owner's word (CR-058).

These obligations are mandate-scoped: they bind a Tech Lead session that
carries an L2 line mandate, not every Tech Lead invocation.

## How to add a role contract to a new agent

1. In the agent body, after `## Hard rules` (or equivalent), add:

   ```markdown
   ## Role obligations

   ### Obligations (what you MUST do)
   - <verb-led obligation>
   ...

   ### Hard denials (what you MUST NOT do — route to)
   - <denied task shape> → `@GCW: <senior>`
   ...

   ### Boundary cases
   - <adjacent work example: partial answer + hand-off>
   ```

2. Keep the section to **15–25 lines**. Denial list ≤8 entries.
3. Cross-check: every denial route target exists in `gcw-team-directory`.

## Conflict resolution

- **Role contract vs escape hatch**: denial list wins. A denied task is
  denied even under D503/D408/D451 triggers.
- **Role contract vs global rules**: global rules (`destructive-actions`,
  `terminal-safety`, `sensitive-data`) always win.
- **Two seniors plausibly own a task**: pick the closer match, note the
  other as reviewer (per `gcw-senior-charter`).
