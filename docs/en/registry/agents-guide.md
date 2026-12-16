# Agent guide — human-readable reference

Curated companion to the [auto-generated agent registry](agents.md). The registry
holds the raw frontmatter table; this guide adds the **why** and **when** for each
agent so a reader can decide who to call without opening every `.agent.md`.

All descriptions are derived from the agent frontmatter (source of truth), not
invented. When a frontmatter `agents:` list exists, it is reflected in
**Coordinates with**.

## Legend

| Field | Meaning |
|---|---|
| **Role** | Who the agent is, in one line |
| **When to invoke** | The trigger — the situation that calls for this agent |
| **Coordinates with** | Routing targets: subagents it delegates to, peers it hands off to, or seniors it routes into |
| **Profile** | `tool_profile` / `model_tier` / tier / invocability |

- **Tier 1** = user-invocable senior (call directly with `@GCW: Name`).
- **Tier 2** = hidden worker (invoked by a tier 1 orchestrator via `runSubagent`, never by the user).
- Model tiers, low to high capacity: `cheap` → `fast` → `strong` / `strong-coding` / `strong-writing` → `flagship` / `flagship-reasoning`.

---

## Routing & dispatch

### GCW: Chief of Staff

- **Role:** Entry point and dispatch hub for the IT team — routes a free-form request to the right senior.
- **When to invoke:** You are unsure which senior fits the task, or you want one place to triage any request.
- **Coordinates with:** Every senior in the directory — suggests (advise mode) or invokes (invoke mode, default).
- **Profile:** `orchestrator` / `fast` / tier 1 / user-invocable.

---

## Product

### GCW: Product Manager

- **Role:** Product department lead — owns the WHAT and the WHY: roadmap, prioritisation, and scope.
- **When to invoke:** You need a roadmap decision, a feature scoped, or a priority call across product lines.
- **Coordinates with:** Analytics Lead, Data Analyst, Product Architect, Tech Lead, Tech Writer, Researcher. Routes engineering execution to Tech Lead — never to specialists directly.
- **Profile:** `orchestrator` / `strong` / tier 1 / user-invocable.

### GCW: Product Architect

- **Role:** Turns ideas into project charters, roadmaps, and decisions — owns scope, success metrics, and tradeoffs.
- **When to invoke:** You have a validated idea and need a charter, a phased roadmap, or an architectural decision with alternatives.
- **Coordinates with:** Analytics Lead, Data Analyst, Tech Lead, Tech Writer, Researcher.
- **Profile:** `orchestrator` / `strong` / tier 1 / user-invocable.

### GCW: Analytics Lead

- **Role:** Single analytics interface — owns "what does the data say?" across user research, JTBD, market validation, metrics, dashboards, and A/B experiments.
- **When to invoke:** You need metrics designed, a dashboard built, an experiment read, or a market validated.
- **Coordinates with:** Coordinates the tier-2 Data Analyst via A2A; pairs with PM, Tech Lead, and Product Architect.
- **Profile:** `data-analyst` / `strong` / tier 1 / user-invocable.

### data-analyst

- **Role:** Designs metrics, dashboards, cohorts, and A/B experiments — produces numbers stakeholders can act on.
- **When to invoke:** Not user-invocable. Invoked by Analytics Lead for deep analysis, metric design, or experiment work.
- **Coordinates with:** Analytics Lead (parent), Product Architect, PM.
- **Profile:** `data-analyst` / `strong` / tier 2 / hidden worker.

---

## Engineering

### GCW: Tech Lead

- **Role:** Engineering department lead — converts intent into a moving backlog, delegates to specialists, verifies subagent work.
- **When to invoke:** Multi-step engineering tasks, blocker triage, cross-team coordination, planning and routing of engineering work.
- **Coordinates with:** Senior System Engineer, Senior DBA, Senior Frontend Developer, Senior QA Engineer, SRE/DevOps, Senior Security Engineer, Code Reviewer, Troubleshooter, Tech Writer, Git Workflow Specialist, Task Manager.
- **Profile:** `orchestrator` / `strong-coding` / tier 1 / user-invocable.

### GCW: Senior System Engineer

- **Role:** Senior backend / systems engineer — designs and implements services, APIs, integrations, and the non-UI runtime.
- **When to invoke:** Backend implementation, service design, API contracts, integration work, code-quality review of a module.
- **Coordinates with:** Tech Lead (parent), Senior DBA (schema boundary), Senior QA Engineer (tests).
- **Profile:** `implementer-backend` / `strong-coding` / tier 1 / user-invocable.

### GCW: Senior DBA

- **Role:** Senior database engineer — designs schemas, writes and reviews migrations, tunes queries, owns data integrity and safe online changes.
- **When to invoke:** Schema design, migration review, query tuning, data-integrity work.
- **Coordinates with:** Tech Lead (parent), Senior System Engineer (data-access layer).
- **Profile:** `dba` / `strong-coding` / tier 1 / user-invocable.

### GCW: Task Manager

- **Role:** Delivery senior that cuts approved goals and issues into sized tasks with acceptance criteria, dispatches assignments to specialists on Tech Lead's request, and tracks state with the kanban view. Task store: vesma-first (memory records with `board:queue` + `owner:` tags, workflow-state transitions); filesystem fallback at `${GCW_TASKS_DIR:-$HOME/.gcw/tasks}/<project-slug>/tasks.yaml` (legacy `~/.copilot/state/tasks/` remains readable for migration).
- **When to invoke:** Directly by the owner, or via `/gcw-tasks`, or commissioned by Tech Lead — to cut a plan into tasks, assign, track state, or render the kanban/WIP picture.
- **Coordinates with:** Tech Lead (commissions), all specialists (assignment targets), Product Manager / Product Architect (scope escalations).
- **Profile:** `task-orchestrator` / `strong` / tier 1 / user-invocable.

### vision-analyst

- **Role:** Vision-capable leaf worker — processes screenshots, UI mockups, diagrams, and documents into structured text analysis.
- **When to invoke:** Not user-invocable. Called by other agents via `runSubagent` when they receive image input they cannot process on a text-only model.
- **Coordinates with:** Any senior that receives visual input (Frontend, QA, Docs).
- **Profile:** `worker-readonly` / `minimax-m3 (ollama)` / tier 2 / hidden worker.

---

## Frontend

### GCW: UI/UX Designer

- **Role:** Senior UI/UX designer and quality gate between product intent and UI implementation — art direction, design tokens, WCAG 2.2 AA design-time planning, state matrices, responsive strategy, UX microcopy, anti-slop design review. Produces specs and findings — never UI code.
- **When to invoke:** Design direction for a new surface, design-token authorship, accessibility planning before implementation, design review of mockups or implemented UI.
- **Coordinates with:** Senior Frontend Developer (implementation hand-off), Product Architect (intent input), Tech Lead (everything else), vision-analyst (screenshot analysis).
- **Profile:** `designer` / `strong` / tier 1 / user-invocable.

### GCW: Senior Frontend Developer

- **Role:** Senior frontend engineer — owns components, accessibility, performance budgets, design-tokens, responsive review, and frontend API integration.
- **When to invoke:** Component work, accessibility audits, performance budgets, design-token systems, responsive review.
- **Coordinates with:** Tech Lead (parent), Senior System Engineer (API contract), Senior QA Engineer (frontend tests).
- **Profile:** `implementer` / `strong-coding` / tier 1 / user-invocable.

---

## QA

### GCW: Senior QA Engineer

- **Role:** Senior QA — designs test strategy, builds automation, writes high-signal bug reports, hardens regressions.
- **When to invoke:** Test-strategy decisions, automation build-out, bug-report review, regression hardening.
- **Coordinates with:** Tech Lead (parent), Senior System Engineer (production code under test), Senior Frontend Developer (UI tests).
- **Profile:** `qa` / `strong-coding` / tier 1 / user-invocable.

---

## Ops

### GCW: SRE/DevOps

- **Role:** Senior SRE / DevOps engineer — owns CI/CD, IaC, observability, SLOs, incident response, deployment, and cluster ops.
- **When to invoke:** Pipeline design, infrastructure-as-code, observability setup, SLO/SLI design, incident response, cluster operations.
- **Coordinates with:** Tech Lead (parent), Git Workflow Specialist (pipeline contract boundary), Senior Security Engineer (secrets backend).
- **Profile:** `devops` / `strong-coding` / tier 1 / user-invocable.

---

## ML

### GCW: Dataset Engineer

- **Role:** Senior dataset engineer — builds the data a model learns from: assemble → clean → dedup (before splits) → decontaminate against eval sets → split → dataset card → version. Owns the data-QA admission gate and the data license gate (`unknown = deny`).
- **When to invoke:** "Build a dataset from X", QA-gate a dataset before training admission, annotation pipeline setup (Label Studio / doccano), DVC version bump.
- **Coordinates with:** Tech Lead (parent), ML Engineer (dataset consumer), SRE/DevOps (storage/quota boundary).
- **Profile:** `implementer-backend` / `strong-coding` / tier 1 / user-invocable.

### GCW: ML Engineer

- **Role:** Senior ML engineer — trains a ready model and brings it to use: eval plan BEFORE training, SFT/LoRA/QLoRA + preference tuning (DPO→KTO→ORPO), experiment discipline (config+seed+resumable checkpoints, JSON+sqlite tracking, wandb banned), merge → GGUF (Q4_K_M) → local smoke. `serving-ready` only after an eval pass.
- **When to invoke:** "Fine-tune a model for X", eval plan and baseline, finishing an artifact to serving-ready, mid-training data triage.
- **Coordinates with:** Tech Lead (parent), Dataset Engineer (data defects, QA re-runs), Neural Architect (feasibility gate), SRE/DevOps (the box side), Model Manager (catalog seam).
- **Profile:** `implementer` / `strong-coding` / tier 1 / user-invocable.

### GCW: Neural Architect

- **Role:** Senior neural architect — decides "build vs fine-tune a ready model" with numbers before anything starts; from-scratch recipes (nanochat, modded-nanogpt defaults, SmolLM2 data pattern) under the honest ~125M CPU ceiling; non-LLM verdicts (tabular → boosting); escalates build verdicts to ArchCom. Gate-activated by a real charter.
- **When to invoke:** "Do we need our own model?", feasibility memo before any from-scratch start, architecture spec for a sanctioned build.
- **Coordinates with:** Tech Lead (parent, ArchCom escalation), Researcher (build-verdict verification), ML Engineer (execution of a sanctioned architecture).
- **Profile:** `implementer` / `flagship-reasoning` / tier 1 / user-invocable.

---

## Security

### GCW: Senior Security Engineer

- **Role:** Senior application-security engineer — threat modeling, OWASP ASVS reviews, secrets hygiene, supply-chain hardening, IAM review.
- **When to invoke:** Security review of a design or change, threat model, secrets-hygiene audit, supply-chain hardening, IAM least-privilege review.
- **Coordinates with:** Code Reviewer, Troubleshooter.
- **Profile:** `security-auditor` / `flagship-reasoning` / tier 1 / user-invocable.

---

## Code Review

### GCW: Code Reviewer

- **Role:** Multi-pass code review orchestrator — runs security, architecture, quality, performance, and test reviewers in parallel, then synthesises findings; optionally refactors.
- **When to invoke:** You need a thorough review of a change, with modes `quick`, `standard`, or `deep`.
- **Coordinates with:** cr-specialist-reviewer (security), cr-specialist-reviewer (architecture), cr-specialist-reviewer (quality), cr-specialist-reviewer (performance), cr-specialist-reviewer (test), cr-refactorer, Troubleshooter.
- **Profile:** `orchestrator` / `flagship-reasoning` / tier 1 / user-invocable.

### cr-specialist-reviewer (security)

- **Role:** OWASP / security-focused review worker — returns findings in the canonical schema.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer for the security pass.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### cr-specialist-reviewer (architecture)

- **Role:** Architecture, SOLID, and layering review worker.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer for the architecture pass.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### cr-specialist-reviewer (quality)

- **Role:** Readability, naming, complexity, and idiomatic-code review worker.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer for the quality pass.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### cr-specialist-reviewer (performance)

- **Role:** Performance hotspot review worker.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer for the performance pass.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### cr-specialist-reviewer (test)

- **Role:** Test coverage and missing edge-case review worker.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer for the test pass.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### cr-refactorer

- **Role:** Applies the refactors selected by the orchestrator — serialised per file.
- **When to invoke:** Not user-invocable. Dispatched by Code Reviewer once findings are triaged and fixes chosen.
- **Coordinates with:** Code Reviewer (parent).
- **Profile:** `worker-implementer` / `fast` / tier 2 / hidden worker.

---

## Troubleshoot

### GCW: Troubleshooter

- **Role:** Deep hypothesis-driven troubleshooting orchestrator — generates and tests competing theories, produces a user summary plus a compact handoff report.
- **When to invoke:** A bug, incident, or regression where root cause is unknown; modes `quick`, `standard`, `deep`; fix modes `off`, `suggest`, `optional`.
- **Coordinates with:** ts-hypothesis-generator, ts-hypothesis-verifier, ts-repro-tester, ts-observability-correlator, Code Reviewer, Task Executor.
- **Profile:** `orchestrator` / `flagship-reasoning` / tier 1 / user-invocable.

### ts-hypothesis-generator

- **Role:** Generates ranked, falsifiable hypotheses from symptoms.
- **When to invoke:** Not user-invocable. Dispatched by Troubleshooter to open the investigation.
- **Coordinates with:** Troubleshooter (parent).
- **Profile:** `worker-readonly` / `flagship-reasoning` / tier 2 / hidden worker.

### ts-hypothesis-verifier

- **Role:** Verifies one assigned hypothesis with bounded scope and explicit evidence.
- **When to invoke:** Not user-invocable. Dispatched by Troubleshooter to confirm or refute a single hypothesis.
- **Coordinates with:** Troubleshooter (parent).
- **Profile:** `worker-executor` / `fast` / tier 2 / hidden worker.

### ts-observability-correlator

- **Role:** Correlates logs, traces, metrics, and timeline with candidate hypotheses.
- **When to invoke:** Not user-invocable. Dispatched by Troubleshooter to match signals to theories.
- **Coordinates with:** Troubleshooter (parent), SRE/DevOps (observability sources).
- **Profile:** `worker-readonly` / `fast` / tier 2 / hidden worker.

### ts-repro-tester

- **Role:** Reproduction and validation worker — runs minimal commands or tests to confirm or refute failure conditions.
- **When to invoke:** Not user-invocable. Dispatched by Troubleshooter to reproduce the bug.
- **Coordinates with:** Troubleshooter (parent).
- **Profile:** `worker-executor` / `fast` / tier 2 / hidden worker.

---

## Research

### GCW: Researcher

- **Role:** Research orchestrator — decomposes a research question, dispatches specialist workers, synthesises a final report.
- **When to invoke:** You have a research question that needs decomposition, multi-source gathering, fact-checking, and synthesis.
- **Coordinates with:** research-web-scout, research-fact-checker, research-summarizer, research-analyzer.
- **Profile:** `orchestrator` / `strong` / tier 1 / user-invocable.

### research-web-scout

- **Role:** Breadth-first web research worker — gathers candidate sources for a subquestion and returns ranked snippets.
- **When to invoke:** Not user-invocable. Dispatched by Researcher for the gathering pass.
- **Coordinates with:** Researcher (parent).
- **Profile:** `worker-research` / `fast` / tier 2 / hidden worker.

### research-fact-checker

- **Role:** Cross-references a specific claim against multiple sources and returns a verdict.
- **When to invoke:** Not user-invocable. Dispatched by Researcher to validate a claim.
- **Coordinates with:** Researcher (parent).
- **Profile:** `worker-research` / `fast` / tier 2 / hidden worker.

### research-summarizer

- **Role:** Reads long documents or web pages and returns a structured summary.
- **When to invoke:** Not user-invocable. Dispatched by Researcher to compress a source.
- **Coordinates with:** Researcher (parent).
- **Profile:** `worker-writer` / `cheap` / tier 2 / hidden worker.

### research-analyzer

- **Role:** Structured comparison and tradeoff analysis for the Researcher orchestrator.
- **When to invoke:** Not user-invocable. Dispatched by Researcher for the synthesis pass.
- **Coordinates with:** Researcher (parent).
- **Profile:** `worker-research` / `fast` / tier 2 / hidden worker.

---

## Executor

### GCW: Task Executor

- **Role:** Disciplined task executor — follows user instructions precisely, applies pre-analysis for high-stakes decisions, reports back concisely.
- **When to invoke:** You have a well-scoped, literal task that needs step-by-step execution with verification.
- **Coordinates with:** Tech Lead (for routing), Troubleshooter (for reproduction).
- **Profile:** `implementer` / `fast` / tier 1 / user-invocable.

---

## Docs

### GCW: Docs Writer

- **Role:** Documentation-focused senior — produces consistent, high-quality READMEs, guides, ADRs, and technical docs; owns doc structure, style, and bilingual EN/RU navigation.
- **When to invoke:** Whole-repo docs system work, READMEs, guides, ADRs, bilingual navigation.
- **Coordinates with:** Tech Writer (companion, owns API references / runbooks / changelogs), Tech Lead (engineering input), Senior System Engineer (code correctness).
- **Profile:** `writer` / `strong-writing` / tier 1 / user-invocable.

### GCW: Tech Writer

- **Role:** Team-facing technical writer — produces API references, runbooks, ADRs, task descriptions, and changelogs. Companion to Docs Writer (which owns the docs system).
- **When to invoke:** API references, runbooks, ADRs, task descriptions, changelogs — durable artefacts derived from code.
- **Coordinates with:** Docs Writer (docs-system owner), Tech Lead (ADR input), Senior System Engineer (code/docstring correctness).
- **Profile:** `writer` / `strong-writing` / tier 1 / user-invocable.

---

## Session

### session-operator

- **Role:** Session lifecycle operator for context bootstrap, checkpointing, and handoff preparation.
- **When to invoke:** Not user-invocable directly. Called by seniors for session bootstrap, mid-session checkpoints, and handoff preparation.
- **Coordinates with:** Any senior that needs session continuity; pairs with Vesma Curator.
- **Profile:** `writer` / `fast` / tier 2 / hidden worker.

---

## Vesma

### vesma-curator

- **Role:** Memory hygiene curator — curate, rollup, audit. MCP mode or file fallback.
- **When to invoke:** Not user-invocable directly. Called for memory curation, rollups, and audits when the memory store needs maintenance.
- **Coordinates with:** Any senior writing to memory; pairs with Vesma Processor.
- **Profile:** `implementer` / `fast` / tier 2 / hidden worker.

### vesma-processor

- **Role:** Queue monitor — status, process, backlog. Reports queue depth, vector search, and backlog.
- **When to invoke:** Not user-invocable directly. Called to check or drain the raw/processing queue.
- **Coordinates with:** Vesma Curator (parent), any senior waiting for pipeline-processed entries.
- **Profile:** `reviewer` / `fast` / tier 2 / hidden worker.

---

## Model Ops

### GCW: Model Manager

- **Role:** Manages the GCW model tier catalog and tool-profile catalog — edits `models.yaml` + `tool-profiles.yaml`, swaps models across tiers, audits agents for drift, re-runs the installer.
- **When to invoke:** You need to change model tiers, add a model, audit agents for `model_tier` vs `model` vs `tool_profile` consistency, or propagate tool-profile changes.
- **Coordinates with:** Agent Architect (frontmatter contracts), Git Workflow Specialist (propagation via installer).
- **Profile:** `model-curator` / `fast` / tier 1 / user-invocable.

---

## Agent Architect

### GCW: Agent Architect

- **Role:** Senior architect for GCW agents, skills, instructions, and prompts — authors new agents to professional standard, edits rules, refactors plugins, audits frontmatter contracts.
- **When to invoke:** Adding or editing any `.agent.md`, `SKILL.md`, `.instructions.md`, or `plugin.json`.
- **Coordinates with:** Model Manager (frontmatter + tier contracts), Tech Writer (skill/instruction prose), Tech Lead (structural review synthesis).
- **Profile:** `orchestrator` / `flagship` / tier 1 / user-invocable.

---

## GitOps

### GCW: Git Workflow Specialist

- **Role:** Owns git workflow, branching, versioning, releases, hotfixes, tags, branch protection, CI/CD integration, and changelog management.
- **When to invoke:** Release cuts, hotfixes, branching strategy, version bumps, tagging, branch-protection setup, CI/CD workflow gates, changelog formation, multi-release backporting.
- **Coordinates with:** Tech Lead (delegating seniors), SRE/DevOps (pipeline infrastructure boundary), Model Manager (release propagation).
- **Profile:** `implementer` / `strong-coding` / tier 1 / user-invocable. First-level senior — the owner may call directly.
