# ADR 0027: ML department plugin (gcw-ml) — three seniors under an honest CPU charter

**Date:** 2026-10-04
**Status:** Accepted (lands with the `feat/ml-department` wave)
**Decided by:** Architectural Committee 2026-10-04 — Tech Lead (chair),
Product Architect, Agent Architect, Model Manager, Senior System
Engineer; verdict accepted with every participant's conditions adopted;
owner mandate names all three ML domains

## Context

The GCW team (40 agents, 20 plugins) has no ML engineering direction.
Requests like "fine-tune a model for X", "build a dataset from Y", or
"create a neural network from scratch" had no addressee — intake routed
them nowhere. The owner mandated the direction on 2026-10-04, naming
all three domains verbatim — «работе, обучению, дообучению моделей
нейросетей, созданию нейросетей с нуля, работе с датасетами» — and
demanded deep, detailed charters, instructions, and skills, worked out
with the Architectural Committee first.

Three constraints framed every option:

- **Honest hardware.** The owner's machine has no NVIDIA GPU: 16 CPU
  cores, 30 GB RAM, and an 804 GB disk at 99% full (12 GB free —
  verified live by the Senior System Engineer during the session). A
  charter that promises full local training on this box is fiction.
- **Entity-cost discipline.** v4 collapsed model tiers into two
  classes; 26 tool profiles already exist. A new department must reuse
  the catalog, not inflate it, and must not tax the always-on canon of
  the other 40 agents.
- **Adoption over activity.** The Product Architect's rule: the
  direction is measured by ML artifacts accepted by real products, not
  by experiment counts — work for work's sake is banned.

The committee cut the department **by artifact** — data → checkpoint →
architecture — matching the existing department precedents.

## Decision

Adopt a new department plugin **`gcw-ml`**: three senior agents, four
skills, one path-scoped instruction, zero new catalog entities.
`models.yaml` bumps v4→v5; everything else reuses what exists.

### 1. Agents

| Agent | Mission | model_tier | tool_profile |
|---|---|---|---|
| `gcw-dataset-engineer` | prepares the data a model learns from | `strong-coding` | `implementer-backend` |
| `gcw-ml-engineer` | trains a ready model and brings it to use | `strong-coding` | `implementer` |
| `gcw-neural-architect` | builds a model when ready ones don't suffice | `flagship-reasoning` | `implementer` |

Bodies ≤120 lines with a Role obligations section (5 obligations /
3 denials / 2 boundary cases) and an `argument-hint`; full charters
land in phase 1. The load-bearing gates:

- **dataset-engineer**: pipeline assemble → clean → dedup (before
  splits) → decontaminate against eval sets → formats → dataset card;
  a data-QA gate before any training admission (dedup percentages,
  split discipline, source license); streaming/sharding for corpora
  that would blow the 30 GB RAM; license gate `unknown license = deny`,
  CC-BY-NC / research-only data never ships into a product.
- **ml-engineer**: eval plan BEFORE training — the first step of every
  charter; methods SFT, LoRA/QLoRA, preference (DPO default → KTO →
  ORPO; GRPO/RLVR are outside CPU reality — never promised); the
  invariant **serving-ready only after an eval pass** lives in Role
  obligations, not in a skill; experiment discipline — a run without a
  config is not accepted, seeds fixed, resumable checkpoints with
  optimizer state, tracking JSON+sqlite (wandb banned), time and peak
  memory estimated BEFORE launch, RAM overrun is a stop condition;
  finishing: adapter merge → GGUF (Q4_K_M default) → inference config
  + local smoke.
- **neural-architect**: feasibility verdict first — "from scratch vs
  fine-tune a ready model" with expected numbers (data, parameters,
  compute) BEFORE any start; the seat is **gate-activated** by a real
  charter, recorded in the roadmap (the Product Architect's
  condition); from scratch on CPU is honest up to ~125M parameters,
  ≥300M is infeasible with justification; an LLM from scratch is
  declared infeasible on this hardware, with justification; non-LLM
  verdicts (tabular → boosting) are his too; on a "build" verdict he
  escalates to ArchCom with `gcw-researcher`.

### 2. Skills (all in `plugins/gcw-ml/skills/`)

| Skill | Kind | Core |
|---|---|---|
| `dataset-engineering` | procedural playbook | FineWeb-pattern pipeline; datatrove + text-dedup; dedup before splits; Label Studio / doccano annotation; DVC versioning; dataset card; QA gates |
| `fine-tuning-playbook` | procedural playbook | HF stack: transformers 5.x (major — 4.x tutorials stale), peft, trl, datasets, bitsandbytes (CPU backends official — verify before promising); `messages[]` conversational format; LoRA/QLoRA default hyperparameters; run checklist (time/memory/seed/config); axolotl not canon, unsloth optional with a note |
| `ml-evaluation` | procedural playbook | lm-evaluation-harness as the primary CPU tool; judge biases (position/self-preference) accounted; held-out domain sets; eval plan before training; "better to the eye" is not a result |
| `neural-from-scratch` | decision tree + skeleton | nanoGPT deprecated → nanochat; modded-nanogpt and SmolLM2 recipes; ~125M CPU ceiling; tabular → XGBoost; scale→data→compute table |

Depth lives in the skills — paid on use — not in the always-on canon.
Versions are pinned from the research digest (45+ live fetches,
2026-10-04) with the fetch date recorded and a re-verify rule before
runs.

### 3. Instruction and routing

`ml-engineering.instructions.md` is **path-scoped**: `applyTo`
limited to artifact paths (`**/datasets/**`, `**/training/**`,
`**/evals/**`, `**/models/**` — final list fixed by the Agent
Architect), body ≤60 lines: role boundaries, the two gates (data-QA
before training, eval before serving), the hardware/license bar,
conflict resolution. **Zero `applyTo: '**'`.** The 5–6 routing lines
go into the existing global routing canon (concierge /
scope-discipline), not into a new global file.

### 4. Catalog: v5 bump, zero new entities

`models.yaml` v4→v5: three `role_defaults` rows plus updated
`Agents:` comments on the two tiers (else the comments start lying).
No new tiers — v4 collapsed tiers into two model classes, and the
convention is senior-engineer = `strong-coding`, flagship =
architectural meta-roles and deep reasoning (the architect's
`flagship-reasoning` follows it). `tool-profiles.yaml` stays v3: the
26 existing profiles suffice — "the profile follows the body". The
manifest grows 40→43 (today 39 agents via `model_tier` + 1 explicit
pin); deploy is dry-run diff → install to both ZCODE_HOME → manifest
= 43 on both boxes, existing 40 agents untouched or stop.

### 5. Honest CPU charter — the done-definition

CPU reality on this hardware: inference up to ~7B Q4 GGUF (comfortable
0.5–3B); LoRA/QLoRA on 0.5–3B means hours for smoke runs; full
fine-tune is out; from scratch tops at ~125M parameters; run durations
are capped (mobile chip). An ML task is **done** only with mandatory
local runs:

1. dataset pipeline end-to-end on a real small corpus, with QA
   numbers;
2. smoke training (0.5B, 100–500 steps) with a loss curve and eval;
3. GGUF conversion plus one local inference.

Everything not run locally is `unverified-on-hardware` — not done.
Full training is delivered as **runnable artifacts** (scripts,
configs, seeds, Dockerfile) for GPU/cloud execution under explicit
owner sanction. Default stack: python+uv, CPU PyTorch build,
transformers/datasets/PEFT/TRL, llama.cpp/GGUF, Ollama for smoke;
CUDA-optional scripts are a review gate. Checkpoints and datasets live
outside the repo (data root via an environment variable); git carries
only configs, seeds, metrics, and samples <10 MB. Open-weights /
local-first: paid cloud APIs (training, auto-labeling, judges) only on
an explicit owner request.

### 6. Boundaries — the artifact vs the box

ML owns the **model artifact**: data → weights → quantized artifact +
inference config + eval numbers. The **box** — drivers,
vLLM/llama-server/Ollama daemons, production integration, disks,
backups — stays with sys-eng/sre-devops. Quantization splits cleanly:
method, calibration, and post-quantization quality are ML; packaging
and deploy are SRE. Dataset file structure, formats, and versioning
are ML; storage, quotas, and repo `.gitignore` policy are systems. The
seam with `gcw-model-manager`: he runs the **catalog of ready models**
and harness providers; `gcw-ml` **produces** artifacts.

```mermaid
flowchart LR
  subgraph ML["plugin gcw-ml"]
    DS[dataset-engineer<br/>data → QA gate]
    TR[ml-engineer<br/>training → eval gate → serving-ready]
    NA[neural-architect<br/>feasibility → architecture → MVP model]
  end
  TL[Tech Lead] -->|routing| DS & TR & NA
  DS -->|dataset with QA card| TR
  TR -->|eval numbers + GGUF + config| SYS[sys-eng / sre-devops<br/>the box: daemons, prod, disks]
  NA -->|"build" verdict| AC[ArchCom + gcw-researcher]
  MM[gcw-model-manager<br/>catalog of ready models] -.->|seam: catalog vs production| ML
```

Explicitly **not** doing: an ML-pipeline orchestrator (revisit after
2–3 real pipelines), an own MLOps stack or model registry, auto-labeling
via paid APIs, promises of full local training beyond smoke scale.

### 7. Direction metric — adoption

Success = **at least one ML artifact accepted by a real product in the
first quarter**. Guards: the share of experiments without a consuming
product stays low; zero eval-regression incidents from decontamination
failures. Intake: "fine-tune" → ml-engineer; "build a dataset" →
dataset-engineer; "do we need our own model" → feasibility gate →
ArchCom.

Implementation runs in four gated phases (specs → authoring → wiring +
`make verify` + MODEL-DRIFT/PROFILE-DRIFT audits → independently
scored e2e probes + Tech Lead re-runs the suite); the phase table and
residual-risk register live in the committee contract.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| One generalist `gcw-ml-engineer` | **Rejected.** One body cannot hold three disciplines with different quality gates; blending dilutes accountability for data-QA. |
| Extend `gcw-senior-system-engineer` with ML competence | **Rejected (unanimous).** A different craft; dilutes the role-contract. |
| Three seniors + an ML-pipeline orchestrator (design-studio precedent) | **Rejected.** No task flow to orchestrate; routing already sits with the Tech Lead / task-manager. Revisit trigger: after 2–3 real pipelines. |
| More than three roles (separate eval-engineer, annotation workers) | **Rejected.** Eval is a gate inside ml-engineer; annotation is a pipeline skill of dataset-engineer; ranks without their own task flow are work for work's sake. |
| Two seats now, defer neural-architect to the first real charter (Product Architect's dissent) | **Rejected by chair.** The owner mandated all three domains verbatim — a mandate, not a hypothesis. The PA's conditions were adopted in full: gate activation of the architect, roadmap entry, orchestrator into Not-doing. |
| Always-on `ml-engineering.md` with `applyTo: '**'` | **Rejected.** A context tax paid by every agent in every project. Replaced by the path-scoped instruction. |
| New model tier / new tool profile | **Rejected.** v4 collapsed tiers into two model classes; the existing 26 profiles suffice ("the profile follows the body"); a future need lands as its own changeset under the same-change rule. |
| `data-analyst` profile for dataset-engineer | **Rejected.** Notebook/python-env grants are redundant for scripted wrangling; `implementer-backend` follows the body. |

## Consequences

- **Positive.** The gap closes: "fine-tune for X" / "build a dataset
  from Y" requests now have an addressee, with a defined intake and a
  feasibility gate before anyone trains anything.
- **Positive.** The adoption metric (≥1 artifact accepted by a real
  product per first quarter) holds the direction against work for
  work's sake; the guards catch artifact production without a
  consumer.
- **Positive.** Depth lives in skills paid on use; zero new
  always-on canon, zero new catalog entities — the other 40 agents
  pay nothing until they dispatch into ML work.
- **Negative.** The disk blocker gates the first real ML task: 12 GB
  free of 804 GB is not enough for the HF cache, datasets, and
  checkpoints. Authoring is not gated; execution waits for the
  owner's decision (~100–200 GB). Until then every "done" beyond
  authoring is structurally `unverified-on-hardware`.
- **Negative.** transformers 5.x is a major version: 4.x tutorials
  are stale, and the skills' pinned versions age — they carry the
  fetch date and a re-verify rule, and a future major means a skill
  revisit.
- **Negative.** The bitsandbytes CPU path is officially claimed but
  unverified on this hardware — "verify before promising" is written
  into the playbook; the smoke run in the done-definition is the
  enforcement.
- **Operational.** `models.yaml` v5 + deploy to both ZCODE_HOME
  (dry-run diff first, manifest = 43, existing 40 untouched);
  wandb banned in favor of JSON+sqlite tracking; checkpoints and
  datasets outside the repo; paid cloud APIs only on explicit owner
  request.

## Open questions

- **Owner disk decision (~100–200 GB)** for the HF cache, datasets,
  and checkpoints — the gate for the first real ML task, not for the
  authoring wave.
- **ML-pipeline orchestrator** — revisit after 2–3 real
  dataset → training → eval pipelines exist.
- Model-array failover stays out of scope (existing experiment card
  `gcw-model-array-failover-experiment`).

## References

- Architectural Committee protocol 2026-10-04 (team-local, not
  committed) — verdict, participant positions, critique phase;
  mnemos decision `<decision-record-id>`; the
  research digest path is recorded there
- Architectural contract of the same date (team-local, not committed)
  — charters, skill contents, phase table, residual-risk register;
  mnemos `<decision-record-id>`
- Owner mandate 2026-10-04 — the three ML domains, verbatim (see
  Context)
- Kanban task `gcw-ml-department` (P1/L, in_progress)
- To land with the phase-3 wiring: `models.yaml` v5,
  `role-contracts.instructions.md` (three rows + cross-routing),
  concierge routing, A2A cards per `docs/rfcs/0001-a2a-routing.md`,
  `plugins/gcw-ml/plugin.json`
