---
name: fine-tuning-playbook
description: "(GCW ML) Train a ready model on CPU — any model kind, not only LLMs: the HF stack (transformers 5.x, peft, trl, bitsandbytes), messages[] data formats with assistant_only_loss, LoRA/QLoRA defaults, preference ladder (DPO/KTO/ORPO), non-LLM charters (vision, tabular, audio, classic), pre-launch run checklist, JSON+sqlite tracking, and the finishing line merge-to-GGUF-to-Ollama-smoke. Facts pinned from live fetches 2026-10-04."

user-invocable: false
---

# fine-tuning-playbook

Used by `GCW: ML Engineer` for every training charter — any model
kind, not only LLMs. Scale reality on this machine (CPU-only, 16
cores, ~30 GB RAM): LoRA/QLoRA on 0.5–3B models — hours for
smoke/educational runs; QLoRA stretches to 7–8B in ~6–10 GB RAM but
slowly; full fine-tune is out; GRPO/RLVR are out of CPU reality —
never promise them.

## When to apply

- A ready open-weights model must learn a style, format, or domain.
- A preference pass must shape responses (DPO/KTO/ORPO).
- A non-LLM model must be trained — vision, tabular, audio, classic
  ML — under the SAME eval-first gates (non-LLM block in §1).
- A trained artifact must be finished to serving-ready (merge → GGUF →
  smoke).

Not for: teaching facts (RAG first — see ladder), building an
architecture from scratch (Neural Architect), GPU-scale runs.

## Procedure

### 1. Choose the method (decision ladder)

| The ask is... | The answer is |
|---|---|
| "Know these facts / docs" | **RAG**, not fine-tuning |
| "Answer in our style/format/domain tone" | LoRA-SFT |
| "Refuse/shape responses the right way" | Preference tuning (after SFT) |
| "Better quality than full FT" | DoRA (slower than LoRA) or full FT (off-CPU-scale) |

Then the adapter family: **LoRA** (default), **QLoRA** (4-bit NF4 base
when RAM-bound; double quant, paged optimizers), **rsLoRA** scaling
α/√r at rank ≥64, **LoRA+** (separate A/B learning rates, cheap +1–2%).

Non-LLM charters (any-models scope — same discipline, no exceptions):

- **Vision**: timm-finetune of a small pretrained backbone; from-scratch
  CNN only on a Neural Architect verdict.
- **Audio/speech**: Whisper-finetune — not from-scratch encoders.
- **Tabular**: boosting pipeline (XGBoost/LightGBM/CatBoost); the
  classic baseline IS the deliverable, not a stepping stone to a
  neural net.
- **Time-series / RL / recommenders**: no pinned recipe in the digest —
  run them only off a Neural Architect verdict with Researcher-verified
  recipes, never improvised defaults.
- The eval plan, baseline, pre-launch checklist (§5), tracking (§6),
  and the serving-ready eval gate apply IDENTICALLY to every kind; the
  finishing line (§7) is the LLM path — other kinds finish to their
  native serving artifact under the same eval pass.

### 2. Stack (CPU canon)

| Tool | Version | License | Note |
|---|---|---|---|
| transformers | 5.18.0 | Apache-2.0 | MAJOR v5 — 4.x tutorials are stale; trust the v5 docs |
| peft | 0.21.2 | Apache-2.0 | LoRA/DoRA/merge |
| trl | 1.14.1 | Apache-2.0 | SFT/DPO/KTO/ORPO trainers |
| datasets / accelerate | 5.0.1 / 1.15.0 | Apache-2.0 | streaming / device handling |
| bitsandbytes | 0.50.2 | MIT | NF4/QLoRA; CPU backends official — **verify on this box before promising** |

Neighbors, explicitly NOT canon here: axolotl 0.20.0 (NVIDIA
Ampere+/AMD GPU only), unsloth 2026.9.14 (GPU acceleration primary; the
README's CPU/Vulkan claims are unverified — optional, flagged),
llamafactory 0.9.5 (partial CPU, slow, WebUI/YAML).

### 3. Data formats (TRL 1.14.1 canon)

Conversational — the default:

```json
{"messages": [{"role": "user", "content": "..."},
              {"role": "assistant", "content": "..."}]}
```

Prompt-completion: `{"prompt": "...", "completion": "..."}`.
TRL applies the chat template itself; loss lands only where it belongs —
`completion_only_loss` for prompt-completion, `assistant_only_loss` for
conversations (closes the "model learns to generate the prompt" bug).

Preference shapes: DPO `prompt/chosen/rejected`; KTO
`prompt/completion/label` (binary, no pairs needed).

Discipline:

- Chat template must MATCH between train and inference — jinja lives in
  the tokenizer (`apply_chat_template`); a mismatch is silent
  degradation, not an error. Check the target runtime's template
  (ChatML `<|im_start|>`, Mistral `[INST]…[/INST]`, zephyr) before
  building data.
- Legacy Alpaca/ShareGPT formats are pre-2024; convert, don't adopt.
- Annotation failure modes to reject at QA: chosen/rejected correlated
  by length or style; system prompt present in some samples only;
  "rejected = broken" instead of "worse"; truncation cutting labels
  (check token lengths, don't assume).

### 4. Hyperparameter defaults (start here, record deviations)

| Knob | Default | Notes |
|---|---|---|
| LoRA rank r | 16 (range 8–64) | lower rank for <1k samples |
| LoRA alpha | 2r (16–32) | rsLoRA α/√r when r ≥ 64 |
| LoRA dropout | 0.05 | |
| Targets | all linear layers | |
| LR LoRA-SFT | 1e-4…2e-4 | QLoRA paper range; TRL adapter default ≈1e-4 |
| LR full FT | 1–2e-5 | (off-scale locally) |
| LR DPO | 5e-7…5e-6 | β≈0.1; raise to 0.3–0.5 only on instability |
| Epochs | 2–5 for <1k samples | WITH an eval gate each epoch |
| Batch | micro 1–2 + grad-accum → 16–32 | bf16 + gradient checkpointing are TRL SFTConfig defaults |

Preference ladder: **DPO** (pairs, no reward model) → **KTO** (binary
signal, no pairs) → **ORPO** (single stage, no reference model — saves
memory). GRPO/RLVR: out of CPU scope, do not plan them. Distillation:
SFT on a LOCAL teacher's outputs (SmolLM2/SmolTalk pattern); paid
teachers are out of canon.

### 5. Pre-launch checklist (a run without this is not accepted)

- [ ] Splits leak-free (dedup ran before splits — dataset-engineering).
- [ ] Eval plan + baseline numbers exist and are committed.
- [ ] Seed fixed in the config; config committed.
- [ ] One step's wall-clock measured and extrapolated to the full run —
      the total fits the sanctioned duration budget (mobile chip).
- [ ] Peak RAM and disk budgeted (weights + optimizer + checkpoints);
      RAM overrun is a STOP condition.
- [ ] Resume path decided: checkpoints carry optimizer state.
- [ ] The finishing path (§7) is decided BEFORE the run starts.

### 6. Run discipline

- Tracking: **JSON + sqlite locally** (tensorboard optional). **wandb is
  banned** — no cloud experiment telemetry.
- Checkpoints: resumable, with optimizer state; each carries the config
  path + git SHA.
- CUDA-optional code: `device` auto-detected with an explicit override
  flag — a review gate.
- Checkpoints/datasets outside the repo; git carries configs, seeds,
  metrics, samples <10 MB.

### 7. Finishing line (serving-ready artifact)

1. Merge adapters: `merge_and_unload()` (PEFT) → full HF checkpoint.
2. Convert: `convert_hf_to_gguf.py` (llama.cpp) → F16/F32 GGUF.
3. Quantize: `llama-quantize` → **Q4_K_M** (community default balance;
  K-quants family; i-quants IQ* for tighter budgets).
4. Inference config: tokenizer/template match, context length, sampler
  settings — the same chat template the training used.
5. One local smoke: Ollama `Modelfile` (`FROM ./model.gguf` +
   `TEMPLATE`/`SYSTEM`/`PARAMETER`) → `ollama create` → one real
  inference.
6. Eval pass per the eval plan (ml-evaluation) — serving-ready is
  declared only after it.

License note: base-model license obligations INHERIT through merge and
quantization into the artifact — record the chain in the model card.

### 8. Failure modes and counters

| Symptom | Likely cause | Counter |
|---|---|---|
| Catastrophic forgetting | too-aggressive tuning | LoRA not full FT, lower LR, mix general data, early stop |
| Overfit on small data | <1k samples, high rank | low rank, ≤3–5 epochs, watch val loss |
| Great train loss, bad outputs | template mismatch | verify train vs inference template |
| Model "answers the prompt" | loss on prompt tokens | `assistant_only_loss` / `completion_only_loss` |
| Silent quality drop at eval | leakage/contamination | re-run decontamination, rotate leaks |

## Output

Per run: the config (committed), the seed, loss curve + eval table
(before/after vs baseline), peak RAM/wall-clock actuals vs estimates,
and the artifact chain (adapter → merged → GGUF hash) or an explicit
`unverified-on-hardware` label. Smoke training scale for done-credit:
0.5B, 100–500 steps, with loss curve and eval.

## Anti-patterns

- "Fine-tune it on our docs" for a facts ask — that is RAG; say so
  first.
- Training before the eval plan and baseline exist — bonfire, not
  experiment.
- Full fine-tune "for quality" without written numbers justifying it.
- GPU-ecosystem defaults (axolotl configs, GRPO stories) copied into a
  CPU plan.
- Trusting a 4.x tutorial against transformers 5.x — verify against the
  installed version's docs.
- Declaring done from train loss alone — the eval table is the done
  gate.

## Version pin block (fetches 2026-10-04)

transformers 5.18.0 · peft 0.21.2 · trl 1.14.1 · datasets 5.0.1 ·
accelerate 1.15.0 · bitsandbytes 0.50.2 (licenses in §2). llama.cpp
(MIT) and Ollama (MIT) for the finishing line. Re-verify every version
before a real run; a transformers major means this playbook gets a
revisit.
