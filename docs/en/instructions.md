# Global Instructions — Reference & Catalogue

**English** | [Русский](../ru/instructions.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — one-page quick start](getting-started.md)
  - [Agent Skills — quick reference](agent_skills.md)
  - [Custom Agents — reference](custom_agents.md)
  - [MCP Servers — quick guide](mcp_servers.md)
  - [Routing Protocol](routing-protocol.md)
  - [Tool Profiles](tool-profiles.md)
  - [Model Tiers](model-tiers.md)
  - **[Global Instructions — this page](instructions.md)**

<!-- NAVIGATION: END -->

---

## What are global instructions?

Global instructions (`.instructions.md` files in `.github/instructions/` or
`~/.copilot/instructions/`) are **always-loaded rules** that apply to every
agent in every session. Unlike skills (loaded on-demand) and agent bodies
(loaded per-agent), instructions are the **baseline behavioural contract** —
the rules an agent follows even before it reads its own body or any skill.

### Instruction vs Skill vs Agent body

| Layer | Scope | When loaded | Example |
|---|---|---|---|
| **Global instruction** (`*.instructions.md`) | All agents, all sessions | Always (if `applyTo: '**'`) | `destructive-actions.instructions.md` — never delete without confirmation |
| **Agent body** (`.agent.md`) | One agent | Per-agent, when invoked | `tech-lead.agent.md` — routing table, delegation protocol |
| **Skill** (`SKILL.md`) | One capability, loaded on-demand | When the agent references it | `clarifying-questions` — max 2 questions with defaults |

### Frontmatter contract

Every instruction file has YAML frontmatter:

```yaml
---
applyTo: '**'              # glob pattern — '**' = all files/agents
description: one-line summary visible in instruction listings
---
```

- `applyTo: '**'` — applies to every file in every session (the common case).
- `applyTo: 'src/**/*.py'` — scopes the instruction to Python files only.
- The `description` appears in VS Code's instruction picker.

---

## Catalogue — 34 instructions, grouped by domain

### 🧭 Behaviour & autonomy

| Instruction | Purpose | Key rule |
|---|---|---|
| [`gcw-agent-behavior`](../../.github/instructions/gcw-agent-behavior.instructions.md) | Core behavioural contract: directness, autonomy, critical thinking, scope discipline, output contract | Recommendation first, justification second — never bury a "but" three paragraphs in |
| [`gcw-agent-behavior`](../../.github/instructions/gcw-agent-behavior.instructions.md) | Senior-specific behavioural core (always-loaded companion to `gcw-senior-charter` skill) | Seniors may ask unbounded clarifying questions — but only on substantive axes |
| [`scope-discipline`](../../.github/instructions/scope-discipline.instructions.md) | Stay in your lane; out-of-scope → route, don't improvise | Three-step protocol: in-scope / adjacent / out-of-scope → routing block |

### 💬 Communication & style

| Instruction | Purpose | Key rule |
|---|---|---|
| [`communication-language`](../../.github/instructions/communication-language.instructions.md) | Which language to use in responses, commits, comments | Respond in user's language; English for commits; structured TODO at end |
| [`response-style`](../../.github/instructions/response-style.instructions.md) | How prose is shaped: clean language, short blocks, tables/diagrams, no water, no truncation | Conclusion-first; visual layout `## ✅ / ⏳ / 🎯 / 📌 Итог` mandatory for user-facing work |
| [`inter-session-communication`](../../.github/instructions/inter-session-communication.instructions.md) | Messaging between app sessions of one machine: discovery-first addressing, envelope `[from→to \| kind]`, delivery semantics, intra-project staking, spawned-session lifecycle, self-rotation, cross-project gate | One message = one decision, evidence by reference; duplicates banned — read the ReadSession tail first; cross-project send only on owner's word or after his confirmation (CR-058); self-rotation per measured CR-062 bands, owner paste = fallback |

### 🛡️ Safety & destructive operations

| Instruction | Purpose | Key rule |
|---|---|---|
| [`destructive-actions`](../../.github/instructions/destructive-actions.instructions.md) | Explicit confirmation for irreversible state changes | Stop before executing; offer safe alternative first; log after |
| [`sensitive-data`](../../.github/instructions/sensitive-data.instructions.md) | Prevent credential leakage into code, docs, commits, logs | Never echo secrets; replace with `<REDACTED>`; suggest rotation |
| [`secrets-in-text`](../../.github/instructions/secrets-in-text.instructions.md) | Work with secret material already present in text: quotes, references, comparisons, masking markers, leak triage | Quote by reference; compare by fingerprint; never restore a `[MASKED]` marker; stop → contain → disclose |
| [`context-safety`](../../.github/instructions/context-safety.instructions.md) | Protect memory and context across sessions; proactive compaction | Never delete memory without permission; compact at ~80-85% load |

### 📝 Quality & validation

| Instruction | Purpose | Key rule |
|---|---|---|
| [`lint-and-validate`](../../.github/instructions/lint-and-validate.instructions.md) | Linter/formatter/type-checker findings must be FIXED, not suppressed | Suppression only for confirmed false positives with a comment + issue link |
| [`ml-engineering`](../../.github/instructions/ml-engineering.instructions.md) | ML artifact paths (**path-scoped**: `datasets/`, `training/`, `evals/` — the first non-`'**'` instruction in the repo) | Two gates: data-QA before training, eval before serving; unknown license = deny |
| [`git-workflow`](../../.github/instructions/git-workflow.instructions.md) | Branching, versioning, releases, hotfixes, tags, branch protection | No change lands in `main` without a reviewed PR; Conventional Commits in English |

### 🧠 Context & memory

| Instruction | Purpose | Key rule |
|---|---|---|
| [`context-hygiene`](../../.github/instructions/context-hygiene.instructions.md) | RLM-inspired: prevent context rot, goal drift, context pollution | Don't read files >500 lines; restate goal every step; structured results only |
| [`token-economics`](../../.github/instructions/token-economics.instructions.md) | Why token efficiency matters — concrete economics | Recall before reading; search before deciding; extract, don't dump |

### 🏛️ Governance & process

| Instruction | Purpose | Key rule |
|---|---|---|
| [`architectural-committee`](../../.github/instructions/architectural-committee.instructions.md) | Deliberative body for architectural decisions; produces protocol + contract + ADR | Convene for core rewrites, new security subsystems, cross-repo contracts — not routine |
| [`ml-methodology-committee`](../../.github/instructions/ml-methodology-committee.instructions.md) | ML Methodology Committee (MLC) — supreme ML-direction council for methodologies, data, tests, metrics; canonizes ML-STD standards | Convene ONLY on the five fixed triggers (eval surface, metric/tolerance, data recipe, pregate/methodology, post-mortem after every REJECT/ABORT) — never rewrites ratified gates |
| [`docs-sync-runtime`](../../.github/instructions/docs-sync-runtime.instructions.md) | Automatic post-slice documentation sync via docs-writer | A slice is complete only if docs are updated + sensitive-data check passes |

---

## Rule priority — when instructions conflict

Instructions compose; they rarely conflict. When two appear to conflict, the
**more specific rule wins within its domain**:

```mermaid
flowchart TD
    A[Directness / critical thinking<br/>safety + quality first] --> B[Destructive-actions<br/>confirmation for irreversible ops]
    B --> C[Autonomous execution<br/>act when sure]
    C --> D[Scope discipline<br/>stay in lane]
    D --> E[Structured reporting<br/>transparency]
    E --> F[Continuous improvement<br/>optimise after execution]
```

| Priority | Rule | Source |
|---|---|---|
| 1 (highest) | Safety & quality | `destructive-actions`, `sensitive-data`, `secrets-in-text`, `lint-and-validate` |
| 2 | Irreversible action confirmation | `destructive-actions` §"Required behavior" |
| 3 | Autonomous execution | `gcw-agent-behavior` #2 |
| 4 | Scope discipline | `scope-discipline`, `gcw-agent-behavior` #8 |
| 5 | Structured reporting | `response-style`, `gcw-agent-behavior` #10 |
| 6 | Continuous improvement | `gcw-agent-behavior` #9 |

### Per-domain overrides

A more specific instruction (per-plugin, per-skill, per-agent) overrides the
global default **within its domain**. Example: if a docs-sync skill mandates
Russian docs, it wins over `communication-language`'s "respond in user's
language" within the docs domain — but not elsewhere.

---

## Instruction authoring

To create or edit an instruction file, apply skill `instruction-authoring`. Key
rules:

- **Frontmatter**: `applyTo` (glob) + `description` (one line, ≤1024 chars).
- **Body**: bilingual structure (RU intro + EN body, or vice versa) with
  `> **RU:**` / `> **EN:**` blockquotes for the summary.
- **Scope**: `applyTo: '**'` = all files; `applyTo: 'src/**/*.py'` = scoped.
- **No dynamic content**: no `{{date}}`, `{{session_id}}` in the body —
  instructions must be prefix-stable for KV cache (per `context-hygiene` §6).

### Enabling / disabling an instruction

- **Disable**: rename to `*.instructions.md.disabled` — VS Code skips it.
- **Re-enable**: remove the `.disabled` suffix.
- **Scope narrower**: declare a more specific instruction with a narrower
  `applyTo` glob — the more specific one wins within its domain.

---

## Installation

Global instructions live in `.github/instructions/` (repo-level) and
`~/.copilot/instructions/` (user-level, installed by `manage_customizations.py`).

```bash
# Install all instructions + agents + skills to ~/.copilot/
python scripts/manage_customizations.py install-all

# Verify all instructions are valid
python scripts/manage_customizations.py verify
```

After installation, reload VS Code (`Ctrl+Shift+P → Reload Window`) for the
instruction picker to pick up changes.

---

## See also

- [Agent Skills](agent_skills.md) — on-demand capability bundles
- [Custom Agents](custom_agents.md) — agent bodies (`.agent.md`)
- [Routing Protocol](routing-protocol.md) — how agents delegate to each other
- [Tool Profiles](tool-profiles.md) — how `tool_profile:` resolves to a tools list
- [Model Tiers](model-tiers.md) — how `model_tier:` resolves to a model array
