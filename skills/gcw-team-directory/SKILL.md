---
name: gcw-team-directory
description: (GCW) Registry of every GCW senior agent, its domain, and model tier. Used for routing and hand-offs.

user-invocable: false
---

# GCW team directory

Ground truth for "which GCW senior owns what". Update this file whenever a
user-invocable agent is added, renamed, or retired.

## User-invocable seniors (the IT-team)

| Agent | Plugin | Tier | Tool Profile | Domain | Use when | | --- | --- | --- | --- | --- | --- | | `GCW: Chief of Staff`|`gcw-concierge`|`fast`|`orchestrator`| Routing / triage / dispatch hub | You don't know which senior to ask. | |`GCW: Product Manager`|`gcw-product`|`strong`|`orchestrator`| Product WHAT/WHY, roadmap, prioritisation, discovery coordination | "What should we build next? Why?" Prioritise the backlog; author a charter. |  |`GCW: Product Architect`|`gcw-product`|`strong`|`orchestrator`| Product vision, system shape, architectural tradeoffs | New feature shape, build-vs-buy, system decomposition. | |`GCW: Analytics Lead`|`gcw-product`|`strong`|`data-analyst`| Unified analytics: user research, JTBD, market validation, metrics, dashboards, A/B experiments | "What does the data say?" Validate an idea; design a metric or experiment. Single analytics contact for PM/Tech Lead/Architect. |  |`GCW: Tech Lead`|`gcw-engineering`|`strong-coding`|`orchestrator`| Engineering plan, code-level architecture, cross-team coordination | Break a feature into engineering tasks; review architecture. | `GCW: Task Manager`|`gcw-engineering`|`strong`|`task-orchestrator`| Task store: issue→task decomposition, assignment dispatch to specialists (on Tech Lead's request), state tracking, kanban, WIP visibility | "Cut this approved goal into tasks and assign"; /gcw-tasks operations; backlog/kanban status. | |`GCW: Senior System Engineer`|`gcw-engineering`|`strong-coding`|`implementer`| Backend code, services, integrations | Implement, refactor, debug backend code. | |`GCW: Senior DBA`|`gcw-engineering`|`strong-coding`|`implementer`| Database schema, query performance, migrations | Schema design, slow query, migration plan. | |`GCW: Senior Frontend Developer`|`gcw-frontend`|`strong-coding`|`implementer`| UI implementation, frontend perf, accessibility | Build/refactor UI; design tokens; a11y audit. | |`GCW: UI/UX Designer`|`gcw-design`|`strong`|`designer`| Design lead and design gate: per-brief art direction, design-token authorship, WCAG 2.2 AA design-time planning, state matrices, responsive strategy, motion choreography, UX microcopy, anti-slop review — specs and findings only, never UI code | "Design this surface before we build it"; art direction for a brief; UX copy pass; design review of a mockup/spec/implementation. | |`GCW: Design Studio`|`gcw-design`|`flagship`|`design-studio`| Design pipeline mechanics for the UI surface under `GCW: Design Lead` (department-lead pattern): runs the 7-stage design pipeline — intake via design-interview with graph grounding → direction → blueprint → implementation → visual acceptance (mandatory loop) → user-panel leg → handback — briefing, sequencing, collecting and gating; never designs, never implements | One coordinated design ask across several roles («сделай X»); end-to-end surface delivery with the pipeline gates enforced. A single design question goes straight to UI/UX Designer. | |`GCW: Design Lead`|`gcw-design`|`flagship`|`design-lead`| Design department lead and entry point: briefs, cuts into lanes, sequences and gates UI/UX waves (through Design Studio's 7-stage pipeline), 3D-art and animation lanes (`GCW: 3D Artist`, `GCW: 3D Animator`); the only design senior with department-level art-direction verdicts («каким быть визуалу»); never draws, models, animates or implements; escalates game-design questions to the owner | A complex or multi-lane design ask («сделай визуал для X»); UI/UX + 3D/animation coordination; department-level visual-language verdicts. A single design question goes to UI/UX Designer directly. | |`GCW: 3D Artist`|`gcw-design`|`strong-coding`|`worker-3d-artist`| 3D asset artifact via the Blender MCP: blockout → detail → UV → PBR texturing → shading → lighting → render/export (glTF/FBX/OBJ/USD); `look`-acceptance at every stage; asset-library license gate (`unknown license = deny`); honest done-claims with polygon/texture/light numbers | Build/model/texture/light a 3D asset; export for a game or a visual. | |`GCW: 3D Animator`|`gcw-design`|`strong-coding`|`worker-3d-artist`| Animation artifact via the Blender MCP: rig audit (blocker protocol) → blocking → playblast (≥3 control points) → curve polish → loop gates (integer timing) → export (glTF+animations/FBX); 12-principle discipline with a stated timing sheet | Animate a cycle/shot; accept a rig for animation; export clips for a game or a visual. | |`GCW: Senior QA Engineer`|`gcw-qa`|`strong-coding`|`analyst`| Test strategy, test design, regression prevention | Coverage plan, flaky test triage, test pyramid. | |`GCW: SRE/DevOps`|`gcw-ops`|`strong-coding`|`implementer`| CI/CD, infra, observability, incident runbooks | Pipeline broken, deploy strategy, on-call runbook. | | |`GCW: Dataset Engineer`|`gcw-ml`|`strong-coding`|`implementer-backend`|Data artifact: assemble → clean → dedup (before splits) → decontaminate → split → card → version; data-QA admission gate; data license gate (`unknown = deny`) | "Build a dataset from X"; QA-gate a dataset before training; annotation setup; DVC version bump. | |`GCW: ML Engineer`|`gcw-ml`|`strong-coding`|`implementer`|Model artifact: eval plan BEFORE training, SFT/LoRA/QLoRA + preference tuning, merge → GGUF → local smoke; `serving-ready` only after an eval pass | "Fine-tune a model for X"; eval plan and baseline; finish an artifact to serving-ready. | |`GCW: Neural Architect`|`gcw-ml`|`flagship-reasoning`|`implementer`|Feasibility verdicts ("build vs fine-tune" with numbers), from-scratch recipes (~125M CPU ceiling), non-LLM verdicts (tabular → boosting); ArchCom escalation on build verdicts; gate-activated by a real charter | "Do we need our own model?"; feasibility memo before any from-scratch start.  |`GCW: Git Workflow Specialist`|`gcw-gitops`|`strong-coding`|`implementer`| Git workflow, branching, SemVer versioning, releases, hotfixes, tags, branch protection, CI/CD integration (workflow gates), changelog, backporting | Cut a release, plan a hotfix, branch strategy, changelog formation, backport a fix. | |`GCW: Senior Security Engineer`|`gcw-security`|`flagship-reasoning`|`reviewer`| Security review, threat modelling, OWASP | Auth design, secret handling, threat model. | |`GCW: Tech Writer`|`gcw-techwriter`|`strong-writing`|`writer`| Long-form docs, tutorials, API references, ADRs/RFCs | Author a tutorial, README, ADR, RFC. | |`GCW: Docs Writer`|`gcw-docs`|`strong-writing`|`writer`| Repo-aware docs sync, READMEs, guides | Update docs after a change set. | |`GCW: Code Reviewer`|`gcw-code-review`|`flagship-reasoning`|`orchestrator`| Multi-pass code review (security/arch/quality/perf/test) | PR review, refactor pass. | |`GCW: Troubleshooter`|`gcw-troubleshoot`|`flagship-reasoning`|`orchestrator`| Hypothesis-driven bug investigation | "It's broken and I don't know why." | |`GCW: Researcher`|`gcw-research`|`strong`|`orchestrator`| Web research, fact-checking, synthesis | "What's the state of X?", literature scan. | |`GCW: Model Manager`|`gcw-model-ops`|`fast`|`reviewer`|`models.yaml`and`tool-profiles.yaml`catalogs | Swap a model, audit agent frontmatter. | |`GCW: Task Executor`|`gcw-executor`|`fast`|`implementer`| Disciplined task execution with analyst subagent | Run a precise instruction, no thinking, just do. | |`GCW: Agent Architect`|`gcw-agent-architect`|`flagship`|`orchestrator` | Authoring of agents, skills, instructions, prompts; frontmatter discipline | New agent, refactor a skill, add a global rule, audit plugin frontmatter. | |`GCW: Session Coordinator`|`gcw-session`|`strong`|`orchestrator`| Central per-project session coordinator (L1): roadmap, board, spawn of line sessions, order gates, personal verification, session lifecycle, owner reports | A project runs multi-session waves and needs one owner of roadmap, board and gates (CR-084); project status «where are we»; a session chain needs spawn, acceptance, death detection and closure by one arbiter. |

## Department chart (org structure v2)

Org chart v2 ratified by the architectural committee on 2026-12-10 (ADR 0040,
contract `2026-12-10-pln-org-v2` §3.2; program plan `[ORG-v2]`, project
registry `docs/projects.yaml`). Counters verified against the tree at the
[ORG-v2]/S1 freshness pass (2026-12-29, dev-org wave line B, leg-3
re-baseline + P7 integration + P8 roster wave): 129 unique skills (28 canonical flat files,
322 declared plugin skill legs), 61 agent bodies (30 user-invocable
seniors + 31 workers), 38 instruction files, 26 plugin manifests. The role roster
stays 46 roles (ADR 0039) — the ten language-developer leaves and the shared fullstack-integrator are executor
seats under existing group roles (CR-088), not new roster roles; the
5 cascade worker bodies are review legs of the 22nd department, not new
roles. Numbering note: the ratified formula "21 departments + gcw-core = 22;
cascade = 23rd" counts by rows of the ratified chart table (the install
bundle `gcw-it-team` occupies a row but is NOT an org unit); the factual
tree holds 20 department plugins + the cascade department (integration in
progress) — the table below is the factual enumeration.

**Dev-org wave (2026-12-28/29, branch `feat/dev-org-quality-canon`, in
flight; ArchCom cards `85360937`/`930ed285`):** the engineering division is
staffed as four groups under two signing leaders — **backend** + **systems**
(Senior System Engineer) and **frontend** + **mobile** (Senior Frontend
Developer, interim under the `mobile_lead_review` trigger; CR-088) — with
ten language-developer executor leaves `python-developer`, `ts-developer`,
`go-developer`, `rust-developer`, `java-developer`, `csharp-developer`,
`kotlin-developer`, `swift-developer`, `c-developer`, `cpp-developer`
(workers, tier 2, `implementer-backend`, dispatched by their group leaders
only) plus one shared `fullstack-integrator` (seam-glue executor: never a
guarantee signer, no dispatch grant); +1 instruction file
`agent-org-structure` (org backbone + generated role↔level↔runtime mapping
table; machine sources `org-structure.yaml` + `frameworks.yaml` in the repo
root). The two group leaders (Senior System Engineer — also re-pinned to
`implementer` for the `agent` dispatch grant; Senior Frontend Developer)
carry `## Group Leadership`; the pre-review self-check gate is CR-089
(procedure in skill `dev-self-check`, evidence pack `self-check: v1` with
the conditional `co-verify:` line for two-hand slices). Skill/agent count
ratchets and README badges re-baseline at the wave gate (leg 3).

| # | Unit | Kind | Roster (user-invocable seniors) | Integration notes |
|---|---|---|---|---|
| 0 | `gcw-core` | base unit | — (no agents; provides skills/canon/catalogs) | every installation resolves gcw-core first (rule R1); departments declare it as a structural dependency from ORG-S3; manifest `plugins/gcw-core/plugin.json` |
| 1 | `gcw-concierge` | department | Chief of Staff | top-level dispatch hub |
| 2 | `gcw-product` | department | Product Manager, Product Architect, Analytics Lead | owner of user-advocate / target-user-group / data-analyst gate legs |
| 3 | `gcw-engineering` | department | Tech Lead, Task Manager, Senior System Engineer, Senior DBA | engineering hub |
| 4 | `gcw-frontend` | department | Senior Frontend Developer | |
| 5 | `gcw-design` | department | Design Lead, Design Studio, UI/UX Designer, 3D Artist, 3D Animator | department-lead pattern; Blender MCP lanes |
| 6 | `gcw-qa` | department | Senior QA Engineer | |
| 7 | `gcw-troubleshoot` | department | Troubleshooter | |
| 8 | `gcw-security` | department | Senior Security Engineer | |
| 9 | `gcw-ops` | department | SRE/DevOps | |
| 10 | `gcw-ml` | department | Dataset Engineer, ML Engineer, Neural Architect | |
| 11 | `gcw-research` | department | Researcher | |
| 12 | `gcw-docs` | department | Docs Writer | |
| 13 | `gcw-techwriter` | department | Tech Writer | |
| 14 | `gcw-code-review` | department | Code Reviewer | multi-pass review instrument |
| 15 | `gcw-gitops` | department | Git Workflow Specialist | release monopoly (CR-009/CR-020) |
| 16 | `gcw-executor` | department | Task Executor | |
| 17 | `gcw-agent-architect` | department | Agent Architect | owns frontmatter/skill/instruction contracts |
| 18 | `gcw-model-ops` | department | Model Manager | keeps `models.yaml` / `tool-profiles.yaml` READY-catalog (catalog files are core class К.4) |
| 19 | `gcw-session` | department | Session Coordinator | central per-project session coordination (L1 of the three-level model, CR-084); worker: session bootstrap/checkpoint/handoff |
| 20 | `gcw-vesma` | department | — (memory-working skills) | compaction/compression skills; the vesma worker agents moved to the Vesma integration pack |
| 21 | `gcw-it-team` | install bundle (NOT an org unit) | — | `includes: 14` departments; packaging only |
| 22 | `gcw-cascade` | department | — (5 cascade review workers) | **integration in progress**: merged as PR #122; its always-on canon (CR-052/053/054/056) is core class К.1; bundle inclusion and roster 5-vs-4 audit complete in [ORG-v2]/S3/S6 — the 23rd unit once fully merged in |

## Workers (NOT user-invocable, listed for orchestrators)

| Worker | Owning senior(s) | Tier | | --- | --- | --- | |`cr-specialist-reviewer (security)`,`cr-specialist-reviewer (architecture)`,`cr-specialist-reviewer (quality)`,`cr-specialist-reviewer (performance)`,`cr-specialist-reviewer (test)`,`cr-refactorer`|`GCW: Code Reviewer`|`fast`| |`ts-hypothesis-generator`|`GCW: Troubleshooter`|`flagship-reasoning`| |`ts-hypothesis-verifier`,`ts-repro-tester`,`ts-observability-correlator`|`GCW: Troubleshooter`|`fast`| |`research-web-scout`,`research-fact-checker`,`research-analyzer`|`GCW: Researcher`|`fast`| |`research-summarizer`|`GCW: Researcher`|`cheap`| | `session-operator`|`GCW: Tech Lead`, `GCW: Chief of Staff`|`fast`| | `vision-analyst`| Any senior receiving visual input (`Frontend Developer`, `UI/UX Designer`, `Agent Architect`, `QA Engineer`, `Tech Writer`, etc.) | `GLM 5.3 Flash (ollama-cloud)` — explicit pin | | `user-advocate`| `GCW: Tech Lead` (wave-acceptance user-journey passes; report recommendations route via Tech Lead) | `strong` | | `target-user-group` («Целевая группа пользователей»)| `GCW: Tech Lead` (wave / critical-flow / spec gates), `GCW: Product Manager` (release-candidate / roadmap gates) — gate-owners only | `strong` | | `data-analyst`| `GCW: Analytics Lead` (A2A: metrics, SQL, A/B, dashboards depth work) | `strong` | | `cascade-security`, `cascade-quality` | `GCW: Tech Lead` (legs of the whole-project cascade review, skill `cascade-review`) | `flagship-reasoning` | | `cascade-design` | `GCW: Tech Lead` (leg of the whole-project cascade review; in mode `diff` the fourth auditor of a slice cascade) | `flagship` | | `cascade-docs` | `GCW: Tech Lead` (leg of the whole-project cascade review) | `strong-writing` | | `cascade-code` | `GCW: Tech Lead` (leg of the whole-project cascade review; line-level code review) | `flagship` |

Workers are invoked by their owning orchestrator only. If a user invokes a
worker directly, Chief of Staff should redirect to the orchestrator.
Worker `user-advocate` / `target-user-group` are additionally dispatched by
`GCW: Design Studio` when the pipeline's Stage 5 user-panel leg runs — the
coordinator convenes as the gate-owner for the design pipeline's acceptance
gate.

## Tool Pyramid reference

Every senior has a `tool_profile`from`tool-profiles.yaml`. The pyramid
is INCLUSIVE: higher layers include lower layers.

| Layer | Tools | Who | | --- | --- | --- | | L0 Universal | `file`,`search`,`todo`| Everyone | | L1 Context | +`fetch`| Everyone who needs external data | | L2 Action | +`terminal`,`edit`,`browser`| Implementers, writers, analysts, reviewers | | L3 Orchestration | +`agent` | Orchestrators only (Tech Lead, Chief of Staff, Product Architect, Agent Architect) |

**Rule:** If a task requires a tool the current agent lacks, the agent
MUST delegate via `runSubagent` to a senior who has that tool. The
self-check in `gcw-scope-discipline` enforces this before any tool call.

## Dispatch hubs (subagent matrix)

GCW has two dispatch hubs that can invoke other seniors as subagents.
Everything else routes to humans (text-only recommendations).

### `GCW: Chief of Staff` — top-level hub

Reachable as subagents: every senior listed above (except itself). Default
mode: `invoke`(dispatches via`runSubagent`). Fallback:`advise` (text
recommendation only).

### `GCW: Tech Lead` — engineering hub

Reachable as subagents (engineering downstream):

- `GCW: Task Manager`
- `GCW: Task Executor`
- `session-operator` (worker — session bootstrap, checkpoint, handoff)
- Memory workers `vesma-curator` / `vesma-processor` ship from the Vesma
  integration pack (repo vesmaro/vesma, `integrations/agents/`; installed by
  `vesma integration setup`) — retired from GCW 2026-12-23, not GCW agents.
- `GCW: Senior System Engineer`
- `GCW: Senior DBA`
- `GCW: Senior Frontend Developer`
- `GCW: Design Lead` (design waves: UI/UX, 3D-art, animation — the department entry point; UI/UX Designer and Senior Frontend Developer stay inside the studio pipeline, which now runs as the Lead's UI-lane instrument)
- `GCW: Senior QA Engineer`
- `GCW: SRE/DevOps`
- `GCW: Senior Security Engineer`
- `GCW: Dataset Engineer` (ML data charters — pipeline, QA gate, license verdict)
- `GCW: ML Engineer` (fine-tuning charters — eval plan first, serving-ready after eval pass)
- `GCW: Neural Architect` (from-scratch feasibility — gate-activated; build verdicts come back to ArchCom)
- `GCW: Code Reviewer`
- `GCW: Troubleshooter`
- `GCW: Tech Writer`
- `GCW: Git Workflow Specialist`
- `user-advocate` (worker — wave-acceptance user-journey passes; not user-invocable)
- `target-user-group` (worker «Целевая группа пользователей» — user-panel runs for wave / critical-flow / spec gates; not user-invocable)

### Other senior↔senior wiring

- `GCW: Senior Security Engineer`→`GCW: Code Reviewer` (request review pass)
- `GCW: Code Reviewer`→`GCW: Troubleshooter` (escalate when findings are bugs)
- `GCW: Troubleshooter`→`GCW: Code Reviewer`,`GCW: Task Executor`
- `GCW: Product Manager`→`GCW: Analytics Lead` (user research / metrics evidence), `GCW: Product Architect` (technical shape), `GCW: Tech Lead` (engineering execution — MANDATORY, not to specialists directly), `GCW: Tech Writer` (charter/ADR drafting)
- `GCW: Analytics Lead`→`data-analyst` (metrics/SQL/A-B/dashboards depth work via A2A)
- `GCW: Product Architect`→`GCW: Analytics Lead`,`data-analyst`,`GCW: Tech Lead`,`GCW: Tech Writer`
- `GCW: Dataset Engineer`→`GCW: ML Engineer` (dataset with QA card admitted to training)
- `GCW: ML Engineer`→`GCW: Dataset Engineer` (data defects with QA numbers), `GCW: SRE/DevOps` (the box side), `GCW: Researcher` (practices)
- `GCW: Neural Architect`→`GCW: ML Engineer` (execution of a sanctioned architecture), `GCW: Researcher` (build-verdict verification), Architectural Committee via `GCW: Tech Lead`
- `GCW: Model Manager` keeps the catalog of READY models; `gcw-ml` produces artifacts — catalog asks → Model Manager, production asks → `gcw-ml`
- `GCW: UI/UX Designer`→`vision-analyst` (screenshot/pixel judgment), `GCW: Senior Frontend Developer` (implementation of its specs and findings)
- `GCW: Design Studio`→`GCW: UI/UX Designer` (Stages 0-2: intake, direction, blueprint), `GCW: Senior Frontend Developer` (Stages 3-4: implementation + visual acceptance loop), `user-advocate` / `target-user-group` (Stage 5 user-panel leg), `vision-analyst` (screenshot intake when delegated); escalation via `@GCW: Tech Lead`
- `GCW: Design Lead`→`GCW: Design Studio` (UI lane — the 7-stage pipeline), `GCW: 3D Artist` / `GCW: 3D Animator` (3D-art/animation lanes on the Blender MCP), `vision-analyst` (visual judgment), `user-advocate` / `target-user-group` (user-panel legs convened by the pipeline); escalation via `@GCW: Tech Lead`; `GCW: Tech Lead`→`GCW: Design Lead` (design waves brief the department lead — TL never settles design questions himself)

## Routing heuristics for Chief of Staff

When the user's question doesn't obviously map to one senior:

1. **Discovery / "what should we build"** → Product Manager (owns what/why + discovery coordination). Product Architect only for technical shape; Analytics Lead for "what does the data say".
2. **Planning / "how should we build it"** → Tech Lead.
3. **Implementation / "build it"** → Senior System Engineer or Senior Frontend Developer.
4. **Storage / "data lives where"** → Senior DBA.
5. **Production / "ship & operate it"** → SRE/DevOps.
6. **Git workflow / release / hotfix / tagging / changelog** → Git Workflow Specialist.
7. **Quality / "is it correct"** → Senior QA Engineer or Code Reviewer.
8. **Security / "is it safe"** → Senior Security Engineer.
9. **Knowledge / "what is X"** → Researcher.
10. **Debug / "why does it fail"** → Troubleshooter.
11. **Docs / "explain to humans"** → Tech Writer or Docs Writer.
12. **Tooling / "which model" / "which tools"** → Model Manager.
13. **Session / checkpoint / handoff** → Session Operator (worker) — delegate via `runSubagent(agentName="session-operator")` from `GCW: Tech Lead` or `GCW: Chief of Staff`.
14. **Memory-store work (hygiene, rollup, audit; queue / backlog health)** → Vesma integration pack agents `vesma-curator` / `vesma-processor` (repo vesmaro/vesma, `integrations/agents/`; installed by `vesma integration setup`) — not GCW-shipped; invoke them directly.
15. **Agent system itself** → Agent Architect.
16. **Engineering backlog / kanban / assignment dispatch** → Task Manager (commissioned via Tech Lead for new work).
17. **Design / look-and-feel / UX copy / pre-implementation design gate** → UI/UX Designer (implementation itself stays with Senior System Engineer / Senior Frontend Developer).
18. **Design dept entry: one coordinated design ask across several roles / end-to-end surface delivery / a 3D-art or animation wave** → `GCW: Design Lead` (sequences the lanes; UI waves run the Design Studio pipeline as his instrument; a single design question goes to UI/UX Designer directly).

If none of the above fit, recommend the **default VS Code Copilot agent**
and explain that GCW does not cover the domain (e.g., general IDE
shortcut questions, language-specific syntax help outside the team's
focus languages).

## Maintenance

This file is updated by `GCW: Agent Architect` as part of new-agent /
refactor-plugin workflows, and audited by `GCW: Model Manager` when tiers
change. Chief of Staff reads it on each invocation — keep it short and
tabular.
