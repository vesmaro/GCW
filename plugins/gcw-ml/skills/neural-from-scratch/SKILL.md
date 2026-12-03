---
name: neural-from-scratch
description: (GCW ML) Decide and build a model from scratch — the model-kind tree FIRST (LLM / tabular boosting / CV / audio / time-series / classic ML / RL / recommenders), the build-vs-finetune decision ladder, feasibility memo with numbers, proven recipes (nanochat, modded-nanogpt defaults, SmolLM2 data pattern), the scale-to-data-to-compute table with the honest ~125M CPU ceiling, and the reproducibility contract. Facts pinned from live fetches 2026-10-04.

user-invocable: false
---

# neural-from-scratch

Used by `GCW: Neural Architect` for feasibility verdicts and
architecture charters. The first question is always **which model
kind** the task needs — LLM, tabular, CV, audio, time-series, classic
ML, RL, recommender (the §4 tree); only then build vs fine-tune. The
default answer in the open-weights era is **fine-tune a ready
model**; from-scratch is the exception that must argue its case with
numbers before anything starts.

## When to apply

A from-scratch charter is justified ONLY by an explicit criterion in the
ticket:

- New modality/tokenization with no fitting open model (unusual log
  grammars, uncovered language for the tokenizer).
- Hard size/latency budget (e.g. <100M params on an edge).
- Privacy: data may not leave, no suitable local model fits.
- No open model covers the task even after fine-tuning attempts.
- Research/education is the goal itself.

Anything else → the verdict is fine-tuning (ML Engineer) or RAG, and
this skill is how you prove it.

## Procedure

### 1. Feasibility memo (always the first artifact)

The memo answers, with numbers:

- **Kind**: which model kind this task needs — the FIRST question,
  answered by the §4 tree before any verdict is drafted.
- **Verdict**: from-scratch / fine-tune ready model / RAG / classic ML
  (tabular → boosting).
- **Parameters**: expected model size class.
- **Data**: tokens/samples required (see scale table) and what exists.
- **Compute**: expected wall-clock on THIS hardware (16-core CPU,
  ~30 GB RAM), stated in hours/days/weeks.
- **License envelope** for data and any base artifacts.
- **Recommendation** + what would change it.

An **infeasible verdict is a complete deliverable** — with the
arithmetic shown, not asserted.

### 2. Scale → data → compute table (the honesty anchor)

| Scale | Data (~20 tok/param floor) | This CPU |
|---|---|---|
| 1–15M (Shakespeare class) | 1–100 MB | yes — hours |
| 30–125M (GPT-2 class) | 1–10 GB tokens | yes — days–weeks (educational) |
| 300M–1B | 10–100+ GB | effectively no |
| >1B (SmolLM2 class: 11T tokens) | TB corpora | no |

Reading of the table on this hardware: from-scratch is honest up to
~125M params; ≥300M is infeasible (say why); an LLM from scratch is
infeasible — full stop. Chinchilla ≈20 tokens/param is the
compute-optimal FLOOR, not a target: real small models overtrain
deliberately (SmolLM2-1.7B ≈ 6.4k tok/param) — small models trained
longer serve better.

### 3. Recipes (proven starting points — no NIH without ablations)

- **nanochat** (MIT, active) — the successor for a "chat from scratch"
  stack. **nanoGPT is deprecated** — do not start new work on it.
- **modded-nanogpt** (MIT) — the 2025–26 architecture-defaults source:
  rotary embeddings, QK-norm, ReLU², Muon optimizer, FP8 (GPU-side).
  Borrow the defaults, cite the speedrun lineage.
- **SmolLM2** (Apache-2.0) — the data pattern: multi-stage data mixes
  chosen by ablations; "data decides" for small models. Plan the data
  stages before the architecture.

### 4. The model-kind tree (first question, all kinds first-class)

The task shape picks the kind BEFORE scratch-vs-finetune is debated.
Every row is a first-class verdict path — non-LLM kinds are scope,
not a footnote:

| Task shape | Default kind | Honest CPU line (digest-pinned) |
|---|---|---|
| Conversational / text generation | LLM — fine-tune by default; from-scratch only per §1 criteria + §2 ceiling | ~125M scratch ceiling; LoRA/QLoRA 0.5–3B (ML Engineer) |
| Tabular (~10k+ rows, classic features) | Gradient boosting — SOTA against neural nets on typical mid-size data | XGBoost 3.4.1 · LightGBM 4.7.0 · CatBoost 1.2.10 (Apache-2.0 except LightGBM license unverified) |
| Images / video (CV) | Small CNN or timm-finetune of a small pretrained backbone | small nets realistic; from-scratch CNN only for exotic inputs |
| Audio / speech | Whisper-finetune | never from-scratch encoders |
| Classic ML (classification / regression) | Classic baseline FIRST — mandatory before any neural approach | logistic regression / boosting |
| Time-series · RL · recommenders | In scope — same numbers-first verdict, same memo | NO pinned recipe in the digest: verify via `@GCW: Researcher`, never invent |

A classic baseline (boosting, or even logistic regression) is
MANDATORY before any neural approach is sanctioned. Reproducibility
contract for every kind: seeds, deterministic algorithms, version
lock, config + git-SHA in every checkpoint.

### 5. Training skeleton contract (what any MVP must have)

- Seeds fixed; deterministic algorithms where the framework allows.
- Version lock (uv lock / pinned requirements) — bit-reproducible env.
- Every checkpoint carries the config + git SHA.
- Loss curve logged (JSON+sqlite; tensorboard optional; **wandb
  banned**); small-scale loss extrapolation drives the stop/continue
  call (scaling-law read: fit on small, extrapolate, decide).
- Wall-clock budget enforced — mobile CPU: runs are bounded, and
  anything longer is delivered as a runnable artifact for
  owner-sanctioned GPU/cloud execution, not "training locally".

### 6. Escalation

A "build" verdict escalates to the Architectural Committee with
`@GCW: Researcher` attached (recipe verification, literature check).
From-scratch is a hard-to-reverse commitment — ArchCom sanctions it,
then execution routes to ML Engineer.

## Output

The feasibility memo (verdict + numbers + recommendation), or — on a
sanctioned build — the architecture spec (recipe lineage, parameter
budget, data stages, training skeleton, eval plan reference) plus the
escalation record. MVP credit requires the local run per the
done-definition; otherwise the artifact is labeled
`unverified-on-hardware`.

## Anti-patterns

- "A bigger model will fix it" without the compute row of the memo.
- NIH architecture invented in-vacuum — borrow proven defaults, ablate
  deviations, or don't deviate.
- Starting from nanoGPT because the tutorial is famous — it is
  deprecated; nanochat is the successor.
- Chinchilla 20 tok/param applied as a cap — small models overtrain on
  purpose; 20/1 is the floor.
- Neural network proposed for a 50k-row tabular dataset before boosting
  was run — the classic baseline is mandatory and usually wins.
- Time-series/RL/recommender recipe quoted from memory — no digest pin
  means Researcher verification, not improvisation.
- "Training is running" claims for anything beyond smoke scale on this
  machine — deliver runnable artifacts instead.

## Version pin block (fetches 2026-10-04)

nanochat (MIT, active 2026-09) · nanoGPT (MIT, deprecated) ·
modded-nanogpt (MIT) · SmolLM2 (Apache-2.0) · XGBoost 3.4.1
(Apache-2.0) · LightGBM 4.7.0 (license field blank on PyPI at fetch —
verify before product use) · CatBoost 1.2.10 (Apache-2.0). Re-verify
versions and repo liveness before a real run.
