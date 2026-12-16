# Model Tiers

Every GCW agent declares a `model_tier:` in its frontmatter instead of a raw `model:` value. At install time the
installer (`_resolve_model_tier_in_text` in `scripts/manage_customizations.py`) reads `models.yaml` at repo root and
substitutes the named tier with a concrete **scalar** `model:` string — the tier's **primary**.

The fallback chain recorded in `models.yaml` is consumed by GCW tooling (model-manager swap/promote, audits) — see
[Failover semantics](#failover-semantics-what-vs-code-actually-does) for what VS Code does and does not do with it.

This keeps the model catalog in one place and makes provider swaps a single-file edit.

## Current policy — GLM-5.3 cloud rebase (models.yaml v4, 2026-10-03)

Owner verdict (2026-10-03, verbatim): *"старшая модель — glm-5.3, все остальные — glm-5.3-flash (провайдеры —
ollama-cloud, z.ai. Использовать тот провайдер, где квоты есть, если упирается в квоты — переключаться на
второго.. и так по кругу)"*.

Concretely:

- `flagship` and `flagship-reasoning` → **GLM 5.3** (primary `ollama-cloud`, fallback `z`).
- Every other tier → **GLM 5.3 Flash** (primary `ollama-cloud`, fallback `z`).
- Fallback chains encode the owner's provider cycle `ollama-cloud ↔ z`. The flagship's deeper stops degrade to
  flash (same model family) instead of switching to a foreign family.

Model strings are VS Code **qualified names** `Name (vendor)` and must match the live picker display names verbatim.
Source of truth: picker snapshot 2026-10-02 (`chat.cachedLanguageModels.v2`, 116 models):

| Provider (vendor) | Live id | Display name | Notes |
| --- | --- | --- | --- |
| ollama-cloud (private provider) | `ollama-cloud/ollama-cloud/glm-5.3` | `GLM 5.3` | senior primary |
| ollama-cloud | `ollama-cloud/ollama-cloud/glm-5.3-flash` | `GLM 5.3 Flash` | everyone-else primary |
| z (selfagency.z-models-vscode) | `z/glm-5.3` | `Glm 5.3` | senior fallback (note lowercase "lm") |
| z | `z/glm-5.3-flash` | `Glm 5.3 Flash` | everyone-else fallback |
| z | `z/glm-5.3-flashx` | `Glm 5.3 Flashx` | **separate model, not an alias** of flash; unused in catalog |

Removed as dead (no such vendor/models in the live snapshot): all six `(copilot)` entries (Auto, Claude Opus 4.7,
Claude Sonnet 4.6, Claude Haiku 4.5, GPT-5, GPT-5 mini) and all local `(ollama)` stops (minimax-m3, kimi-k2.6,
kimi-k2-thinking, qwen3-vl:235b-instruct, devstral-2:123b, gemma4:31b, ministral-3:14b). Some of those model names
still exist **on the ollama-cloud vendor** (e.g. `MiniMax M3`, `Kimi K2.6` — see `scripts/model_manager_known_models.json`)
and can be re-added as live fallbacks if ever needed.

## Why seven tiers

The tier name encodes **two axes** at once:

- **Capability strength** — flagship → strong → fast → cheap.
- **Specialization** — generalist (default) / reasoning / coding / writing.

Since the GLM-5.3 rebase, specialization no longer changes the MODEL (everything is GLM 5.3 or GLM 5.3 Flash); it
survives as an assignment axis — which agent class gets the senior model and how the catalog routes future model
changes.

## The tier catalog

| Tier | Model | Strength | Specialization | When to use |
| --- | --- | --- | --- | --- |
| `flagship` | GLM 5.3 | top | generalist | Architectural meta-decisions, agent system design |
| `flagship-reasoning` | GLM 5.3 | top | deep thinking | Security threat-model, hypothesis generation, root cause |
| `strong` | GLM 5.3 Flash | high | generalist | Senior product / research / analysis daily-driver |
| `strong-coding` | GLM 5.3 Flash | high | code-aware | Engineering seniors that write or review code |
| `strong-writing` | GLM 5.3 Flash | high | prose quality | Documentation seniors that produce long-form output |
| `fast` | GLM 5.3 Flash | mid | bounded | Subagents, orchestrator-callable workers, simple routers |
| `cheap` | GLM 5.3 Flash | low | bulk | Pure throughput — summarizing, formatting, classifying |

## Failover semantics — what VS Code actually does

Honest accounting (verified against VS Code docs, 2026-10; do not promise more than this):

1. VS Code docs allow `model:` as a scalar **or** a "prioritized list of models (array)"; for arrays the docs promise
   *"the system tries each model in order until an available one is found"*. That is availability failover at
   selection time. Mid-request quota errors are **not** documented to trigger a switch.
2. The GCW installer deliberately injects **only the primary as a scalar** — an earlier VS Code build rejected arrays
   with `Expected string, received array` (the reason is recorded in `_resolve_model_tier_in_text`). With a scalar
   there is **no automatic switch** on quota exhaustion.
3. Therefore the owner's "switch to the other provider when quotas run out, and cycle" is achieved today by:
   - manual model pick in the VS Code model picker, or
   - `python3 scripts/model_manager.py swap --tier <tier> --model "<Name> (<vendor>)"` + reinstall — the
     catalog-side cycle is already encoded (`GLM 5.3 (ollama-cloud)` → `Glm 5.3 (z)` → `GLM 5.3 Flash
     (ollama-cloud)` → `Glm 5.3 Flash (z)` for seniors; provider pair for all other tiers).
4. If a fresh VS Code behavior test confirms array support, flipping the installer to array injection makes the
   recorded chains live failover. That is a one-line change in `_resolve_model_tier_in_text`, gated on a decision by
   the Tech Lead — until then the chains are authoritative for tooling and audits only.

### Fallback depth rule (revised)

The old "every tier needs ≥ 1 primary + 3 fallbacks" rule assumed a wide cloud-peer landscape that no longer exists.
The revised floor: **every tier must list at least one fallback on the second provider (`z`)** — quota exhaustion on
the primary provider must always have a cross-provider escape. `flagship`/`flagship-reasoning` additionally degrade
to flash (model-level redundancy). Adding more stops requires live models only — no dead strings.

## Frontmatter contract

Preferred form:

```yaml
---
name: "GCW: Senior System Engineer"
model_tier: strong-coding
---
```

After install, the resolver writes (scalar — exactly this):

```yaml
model: GLM 5.3 Flash (ollama-cloud)
```

Escape hatch — explicit pinning always wins:

```yaml
---
name: <agent>
model: "<model>" # explicit pin: <reason>
---
```

Use the escape hatch only when an agent genuinely needs a non-default model — and document why in a one-line comment
(the audit flags undocumented pins). Historical note: vision-analyst carried such a raw pin until 2026-12; it now
declares `model_tier: fast` — the fast tier resolves to the same multimodal Flash model, and the vision-capability
requirement lives in the agent body as a MODEL-DRIFT audit contract (`@GCW: Model Manager`), not in frontmatter.

## Agent → tier assignment

| Agents | Tier |
| --- | --- |
| Agent Architect, Design Studio | `flagship` |
| Senior Security Engineer, Code Reviewer, Troubleshooter, ts-hypothesis-generator | `flagship-reasoning` |
| Analytics Lead, Data Analyst, Product Architect, Product Manager, Researcher, Target User Group, Task Manager, UI/UX Designer, User Advocate | `strong` |
| Git Workflow Specialist, Senior DBA, Senior Frontend Developer, Senior QA Engineer, Senior System Engineer, SRE/DevOps, Tech Lead | `strong-coding` |
| Docs Writer, Tech Writer | `strong-writing` |
| Concierge, cr-refactorer, cr-specialist-reviewer, executor, Model Manager, vesma-curator, vesma-processor, research-analyzer, research-fact-checker, research-web-scout, Session Operator, ts-hypothesis-verifier, ts-observability-correlator, ts-repro-tester, vision-analyst | `fast` |
| research-summarizer | `cheap` |

## Choosing a tier — decision tree

1. **Designs other agents / meta-architecture?** → `flagship`.
2. **Wrong answer = security/data damage or hypothesis generation needed?** → `flagship-reasoning`.
3. **Writes or reviews code, IaC, SQL, tests?** → `strong-coding`.
4. **Produces long-form prose as primary output?** → `strong-writing`.
5. **Senior generalist (product, research, analysis)?** → `strong`.
6. **Bounded subagent / worker?** → `fast`.
7. **Pure throughput (summarize, format, classify)?** → `cheap`.

## Editing the catalog

`models.yaml` at repo root is the source of truth. If you change a tier:

1. Edit `models.yaml` (bump `version:`).
2. Run `make verify` — YAML parse + generated-docs drift checks.
3. Regenerate docs: `make docs-regen` (registry, profile matrix, per-agent docs EN+RU).
4. Dry-run the deploy diff, then reinstall: `make install-all OVERWRITE=1` (deploy itself is a Tech Lead command).

## See also

- [Tool Profiles](tool-profiles.md) — how `tool_profile:` works symmetrically.
- `models.yaml` — the catalog itself (header comment carries the failover accounting).
- `model-tier-resolver` skill — the 7-tier system and resolution rules.
- `model-routing` skill — in-agent guidance for tier selection at authoring time.
- `agent-authoring` skill — one-line rule: agents declare `model_tier:`, not raw `model:` values.
