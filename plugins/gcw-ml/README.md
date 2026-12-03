# 🧠 gcw-ml

ML department of the GCW IT team — three seniors under an honest CPU
charter (ArchCom verdict 2026-10-04, ADR 0027). The owner's machine is
CPU-only (16 cores, ~30 GB RAM): the charter promises what that hardware
can deliver, and everything else ships as runnable artifacts under
explicit owner sanction.

## Agents

| Agent | Role | Tier | Profile |
| --- | --- | --- | --- |
| **GCW: Dataset Engineer** | The data a model learns from: assemble → clean → dedup (before splits) → decontaminate → split → card → version. Owns the data-QA admission gate and the data license gate (`unknown = deny`). | `strong-coding` | `implementer-backend` |
| **GCW: ML Engineer** | Trains a ready model and brings it to use: eval plan BEFORE training, SFT/LoRA/QLoRA + preference tuning (DPO→KTO→ORPO), experiment discipline (config+seed+resumable checkpoints, JSON+sqlite tracking, wandb banned), merge → GGUF (Q4_K_M) → local smoke. **serving-ready only after an eval pass.** | `strong-coding` | `implementer` |
| **GCW: Neural Architect** | Builds a model when ready ones don't suffice: feasibility verdict with numbers first (from-scratch honest to ~125M params on CPU; LLM-from-scratch infeasible here), proven recipes (nanochat, modded-nanogpt defaults, SmolLM2 data pattern), non-LLM verdicts (tabular → boosting), ArchCom escalation on a "build" verdict. Gate-activated by a real charter. | `flagship-reasoning` | `implementer` |

## Skills

- `dataset-engineering` — FineWeb-pattern pipeline, datatrove /
  text-dedup, Label Studio / doccano annotation, DVC versioning,
  dataset card, QA gates, license gate table.
- `fine-tuning-playbook` — HF stack (transformers 5.x / peft / trl /
  bitsandbytes), `messages[]` formats with `assistant_only_loss`,
  LoRA/QLoRA defaults, pre-launch run checklist, finishing line
  merge → GGUF → Ollama smoke.
- `ml-evaluation` — eval-plan-first rule, lm-evaluation-harness as the
  primary CPU tool, judge-bias mitigations, held-out domain sets,
  contamination control, before/after reporting.
- `neural-from-scratch` — build-vs-finetune decision tree, feasibility
  memo template, recipes, scale→data→compute table, classic-baseline
  mandate.
- `ml-methodology-committee` — convene the ML Methodology Committee
  (MLC): five fixed triggers, written fast-lane, ML-STD canonization
  (`docs/ml/standards/`), mandatory post-mortems after every
  REJECT/ABORT gate outcome. Charter:
  `.github/instructions/ml-methodology-committee.instructions.md`.
  Charter enters canon via its own release after the founder-session
  trial (branch `feat/ml-methodology-committee-charter`).

## Boundaries

ML owns the **model artifact** (data → weights → quantized artifact +
inference config + eval numbers). The **box** — drivers, serving
daemons, production integration, disks — is sys-eng/SRE.
`gcw-model-manager` runs the catalog of ready models; this department
produces artifacts. Intake: "fine-tune" → ML Engineer; "build a
dataset" → Dataset Engineer; "do we need our own model" → feasibility
gate → ArchCom.

## Status

Active (department landed 2026-10-04 on `feat/ml-department`). The
first real ML task is gated on the owner's disk decision (~100–200 GB
for HF cache / datasets / checkpoints); authoring is not gated.
