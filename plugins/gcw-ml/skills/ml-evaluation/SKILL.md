---
name: ml-evaluation
description: (GCW ML) Evaluate models honestly on CPU — the eval plan BEFORE training, lm-evaluation-harness as the primary tool, local-judge regression protocol with known biases (position, verbosity, self-preference), held-out domain sets, contamination control, and the before/after reporting discipline. Facts pinned from live fetches 2026-10-04.

user-invocable: false
---

# ml-evaluation

Used by `GCW: ML Engineer` for every eval plan, eval run, and
serving-ready verdict — any model kind, not only LLMs. The rule this
skill exists to enforce: **the eval plan is written BEFORE training
starts**, and "better to the eye" is never a result.

## When to apply

- A training charter begins (the plan must exist first — it is the
  charter's first deliverable).
- A trained artifact of ANY kind claims serving-ready — the eval pass
  is the gate; §§2–4 tooling is the LLM canon, other kinds use their
  native metrics under the same plan.
- A regression is suspected between model versions.

## Procedure

### 1. The eval plan (write it before the run, commit it with the config)

For each charter, record:

- **Metrics**: what improves, with numbers — generative models:
  accuracy/exact-match, win-rate vs base, format-following rate
  (perplexity as sanity only); other kinds: the kind's native metrics
  (e.g. precision/recall/F1, RMSE) under the same plan discipline.
- **Held-out sets**: from domain data, never in train, frozen,
  versioned.
- **Baseline**: the untuned model (and the previous artifact, if any)
  measured under the SAME protocol.
- **Thresholds**: what number means success; what means rollback.
- **Criterion**: the sentence that will decide "serving-ready".

### 2. Tool canon (CPU)

| Tool | What it measures | Use |
|---|---|---|
| lm-evaluation-harness 0.4.13 (MIT) | 60+ public benchmarks; drives the HF Leaderboard | PRIMARY local tool — loglikelihood tasks run easily, generation slowly |
| MT-Bench (FastChat, Apache-2.0) | 80 multi-turn questions, judge 1–10 | regression-only with a LOCAL judge |
| AlpacaEval 2.0 | win-rate vs reference; LC controls length | same |
| Arena-Hard v2.0 (Apache-2.0) | 500 real + 250 creative prompts | read/understand; local judge changes validity |

Public benchmarks run locally via lm-eval. The judged leaderboards use
paid GPT-4-class judges — out of canon; locally they are only
regression detectors (below).

### 3. LLM-as-judge — known biases, verified mitigations

Position bias: swapping answer order flips verdicts (66/80 cases at
ChatGPT-judge, MT-Bench paper lineage). Verbosity and
self-enhancement bias. Self-preference: judges favor their own
generations.

Mitigations, in order:

1. Swap positions and average.
2. Length-controlled (LC) metrics where available.
3. Fix the judge version + judge prompts; temp 0.
4. Calibrate against a small human-labeled set.

A local CPU judge (e.g. a Qwen3-8B/13B Q4, ≤9 GB) is realistic **as a
regression detector** — absolute win-rates are not reproducible with
it. Report accordingly; never publish a local-judge win-rate as if it
were an Arena number.

### 4. Held-out domain sets (the real gate)

- Built from the project's own domain data; never overlaps train
  (decontamination ran — dataset-engineering).
- Frozen and versioned; rotation only via a new version tag.
- Metric set: accuracy/exact-match where gradable; win-rate vs the base
  model under the FIXED protocol (judge + prompts + seed under version
  control); format-following rate (schema/regex conformance);
  perplexity as a sanity anchor.

### 5. Contamination control

- n-gram overlap (8–13) between eval and train, plus an embedding
  check for near-copies.
- Leaked items rotate out; the eval version bumps.
- Top-error audit on every eval run: read the worst N failures — this
  is where template mismatches and label bugs surface.

### 6. Reporting discipline

- Every run report carries the **before/after table**: metric, baseline,
  result, delta, verdict — same protocol, same seed policy.
- Done-definitions quote these numbers; the wave report's ML section is
  this table.
- A **negative delta is investigated, not merged**: find the cause
  (data, template, LR, leakage) or roll back.
- The serving-ready verdict cites the eval pass explicitly; without it
  the artifact is a checkpoint, not a deliverable.

## Grader taxonomy (ECC eval-harness, MIT)

A method block by attribution, not a donor copy: the grader taxonomy
and the pass@k / pass^k metrics after the ECC eval-harness (Source:
affaan-m/ECC, MIT license), adapted to our eval surfaces. Every eval
names its grader TYPE before the run — the type decides what the
number is worth:

| Grader type | On our surfaces | Worth |
|---|---|---|
| Code-based | scripted probes (stdout/stderr/rc stand contract), transcript greps, lm-eval loglikelihood tasks, test oracles | reproducible — the only type that can gate a serving verdict alone |
| Model-based | reviewer agents, LLM-as-judge under §3's bias controls | regression detector and review scale; never an absolute number |
| Human | the owner's acceptance (`owner-acceptance`), target-user panel findings | ground truth for "does this help the user"; expensive — spend it where the other two types cannot decide |

Metrics over repeated runs: **pass@k** — at least one of k independent
runs succeeds (the capability claim, generative variance accounted);
**pass^k** — all k of k runs succeed (consistency). Adaptation to our
runs: every capability eval gets THREE independent runs — pass@3 is
the reportable capability number. Safety-critical behavior — the
honesty contract, the «не ломать» anchors, destructive-action guards —
is graded **pass^3**: all three of three; one failure is a fail. In
the user-panel's two-track acceptance this maps directly: defect and
hypothesis findings pass their track gates (human + model-based
graders), while «не ломать» anchors land as code-based graders
(contract lines / test oracles) held to pass^3.

## Output

The eval plan document (pre-training) and per-run: the before/after
table, the held-out set version, the judge protocol (if any) with
version + seed, contamination check result, and the verdict
(serve / rollback / investigate).

## Anti-patterns

- "It feels better" / cherry-picked samples — not a result.
- Eval plan written after training "once we see what improved" — that
  is rationalization, not evaluation.
- One judge pass, one order, no swap — you measured position bias.
- Reusing a test split across iterations without versioning — spend it
  once, then rotate.
- Local-judge win-rate reported as an absolute number — reproducible
  only as a regression signal.
- Skipping perplexity sanity — cheap and catches tokenizer/template
  breakage instantly.

## Version pin block (fetches 2026-10-04)

lm-evaluation-harness 0.4.13 (MIT); FastChat/MT-Bench (Apache-2.0);
Arena-Hard v2.0 (Apache-2.0, 2025-04); AlpacaEval 2.0. Parts of the
public task set are gated — account for that when planning a benchmark
run. Re-verify versions before a real run.
