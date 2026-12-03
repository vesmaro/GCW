---
applyTo: "**/datasets/**,**/training/**,**/evals/**"
description: ML artifact paths — dataset-engineer / ml-engineer / neural-architect role boundaries, the two gates (data-QA before training, eval before serving), and the honest CPU + license bar
---

# ML Engineering Policy (artifact paths)

> **RU:** Инструкция ML-артефактов — границы трёх ролей, два гейта (QA
> данных до обучения, eval до serving), честный CPU/лицензионный бар.

## Applies to files under datasets/, training/, evals/

Work in these paths follows the gcw-ml department contract (ArchCom 2026-10-04,
ADR 0027); scope is ANY model kind — LLM, tabular, CV, audio, time-series,
classic ML, RL, recommenders (project policy, 2026-10-04). Roles:
**Dataset Engineer** owns the data artifact; **ML Engineer** the model
artifact (checkpoint, weights, quantized — GGUF on the LLM line — config,
eval numbers); **Neural Architect** feasibility verdicts and architectures.

## The two gates

1. **Data-QA before training**: no training run consumes a dataset
   without its QA card (dedup %, split discipline, license verdict,
   decontamination). Gate owner: Dataset Engineer.
2. **Eval before serving**: `serving-ready` is declared only after an
   eval pass against the pre-written eval plan. Gate owner: ML Engineer.

## Hardware and license bar

- CPU-only honesty, per kind: LLM line — LoRA/QLoRA 0.5–3B working
   scale, from-scratch tops at ~125M, full FT and LLM-scratch
   infeasible; small CV/audio nets and tabular boosting realistic.
   Work not run locally is `unverified-on-hardware`, not done.
- License gate: every model AND dataset source checked before use;
   `unknown license = deny`; CC-BY-NC / research-only never enters a
   product path; obligations inherit through merge and quantization.
- Open-weights/local-first: paid cloud APIs (training, auto-labeling,
   judges) only on an explicit owner request.
- Checkpoints and datasets live outside the repo (data root via env);
   git carries configs, seeds, metrics, samples <10 MB. Tracking is
   JSON+sqlite — wandb is banned.

## Artifact vs box (the seam)

ML produces the artifact; sys-eng/SRE own the box (drivers, vLLM /
llama-server / Ollama daemons, prod integration, disks, backups).
Quantization splits: method, calibration, post-quant quality are ML;
packaging and deploy are SRE. Dataset file structure/versioning is ML;
storage, quotas, gitignore policy are systems. `gcw-model-manager` runs
the catalog of READY models; gcw-ml PRODUCES artifacts.

## Conflict resolution

- Role ambiguity → the closer artifact owner decides, the other named
   as reviewer; persistent dispute → Tech Lead (ArchCom for from-scratch
   "build" verdicts).
- This instruction adds ML-specific gates on top of global rules
   (`destructive-actions`, `sensitive-data`, `terminal-safety`); global
   rules win on conflict.
- Paths outside these three roots are out of scope.
