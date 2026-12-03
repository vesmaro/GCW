---
name: dataset-engineering
description: "(GCW ML) Build the data a model learns from — any modality (text, tabular, images, audio, time-series): the FineWeb-pattern pipeline (assemble, clean, dedup before splits, decontaminate, balance, split), annotation setup, DVC versioning, the dataset card, and the QA gates that admit data to training. Facts pinned from live fetches 2026-10-04."

user-invocable: false
---

# dataset-engineering

Used by `GCW: Dataset Engineer` for every build-pipeline, QA-gate,
annotation-setup, or version charter, on data of any modality — text,
tabular, images, audio, time-series. The deliverable is a dataset that
a model may train on — with numbers proving it, and a license verdict
for every source.

## When to apply

- A model needs data collected, cleaned, deduplicated, decontaminated,
  split, and versioned (any training charter).
- An existing dataset must pass (or re-pass) the QA gate before
  training admission.
- An annotation pipeline must be set up for human labeling.
- A dataset that already fed a training run needs a version bump.

Not for: analytics/BI datasets (Data Analyst), model training itself
(ML Engineer).

## Procedure

### 1. Pipeline (reference pattern: FineWeb, 15T tokens from 96 CC snapshots)

Run the stages IN ORDER — the order is modality-independent. It is
load-bearing: dedup before splits (step 3 before step 6) or duplicates
land across train/test — leakage, the most expensive silent defect in
ML. The named engines are the text canon; other modalities use the
stage-appropriate equivalent under the same gates.

1. **Assemble** — public datasets (HF Hub, read the `license` tag),
   permitted scraping (robots.txt + ToS — a gate, not a guideline),
   synthetic data from local models (SmolLM2/SmolTalk pattern).
2. **Clean** — language filtering, quality classifiers/heuristics,
   boilerplate and encoding garbage removal.
3. **Dedup** — exact (hashes) then fuzzy (MinHash-LSH). Engines:
   datatrove 0.10.1 (exact + fuzzy pipeline blocks) or text-dedup 0.4.1.
   Measure and record the dedup percentage per source.
4. **Decontaminate** — against every eval set the model will be judged
   on: n-gram overlap (8–13 grams) + embedding similarity check. Rotate
   out or strip matches. Never skip because "the corpora are different".
5. **Balance** — distributions of language/domain/length; quality
   upsampling (FineWeb-Edu pattern) instead of naive volume.
6. **Split** — near-duplicates go into the SAME split; the test split is
   frozen at creation and opened exactly once, at final evaluation.
7. **Card + version** — write the dataset card (below) and tag the
   version (DVC or HF Hub revision hash).

### 2. RAM discipline (30 GB budget)

Tokenizing a large corpus can eat the whole RAM budget. Stream
(`datasets` 5.0.1 streaming mode), shard (parquet/jsonl shards processed
map-style), and keep peak memory a pre-computed number, not a discovery.
A corpus that does not fit is processed incrementally — never loaded
whole "just this once".

### 3. Annotation pipeline (when labels need humans)

| Tool | Version | License | Pick when |
|---|---|---|---|
| Label Studio | 1.23.2 | Apache-2.0 (self-host; enterprise features outside the repo) | Heavy tasks, many annotators, complex UIs |
| doccano | 1.8.4 | MIT | Light classification / NER / seq2seq, fast to stand up |

Define the annotation schema, a gold sample for agreement measurement,
and an inter-annotator check before scaling. Version the labeled output
with the dataset.

### 4. Versioning

DVC 3.67.1 (Apache-2.0) for data+pipeline versioning; git-lfs for small
payloads; HF Hub with revision hashes when the dataset lives there.
Datasets live OUTSIDE the repo (data root via env var); git carries
configs, QA numbers, samples <10 MB.

### 5. License gate (checked per SOURCE, before use)

| License family | Product path |
|---|---|
| MIT / Apache-2.0 / CC0 | Yes, unrestricted |
| CC-BY-4.0 | Yes, with attribution recorded in the card |
| CC-BY-SA / ODbL | Yes only after share-alike virality analysis for derivatives |
| CC-BY-NC / research-only | NO product use — research branch only |
| Unknown / untagged | **deny** — record the source as rejected |

Scraping beyond robots/ToS is refused outright. Synthetic data from
paid APIs is out of canon (owner constraint) and a ToS risk.

### 6. Dataset card (every dataset ships one)

YAML front matter per HF dataset-card docs: `license`, `language`,
`task_categories`, `pretty_name`, `tags`, `configs`/`splits`/sizes.
Body: collection procedure, annotation process, biases, sensitive data,
and the QA numbers below. License inheritance is recorded through
merge/derivation chains.

### 7. QA gates (admission checklist — all must pass)

- [ ] Card filled completely (license, splits, sizes, biases).
- [ ] License of every source recorded; none unknown; none NC on a
      product path.
- [ ] Manual sample N=100 reviewed — defects counted, not eyeballed.
- [ ] Duplicate % below the agreed threshold (record the number).
- [ ] Input size within the model's budget — text: length in TOKENS
      ≤ max_seq_len for ≥99% (measure before truncation; truncation
      silently cutting tails is a defect, not a fix); other
      modalities: the modality's size unit, same 99% bar.
- [ ] PII scan done; policy applied.
- [ ] Eval sets decontaminated against this data (n-gram + embedding).
- [ ] Splits: dedup ran before splitting; test frozen, opened once.

## Output

A dataset artifact + card + version tag + a QA report table (gate →
number → pass/fail). Anything not run end-to-end locally is labeled
`unverified-on-hardware` — the pipeline ran, the numbers didn't.

## Anti-patterns

- Dedup after splits "to keep the split ratios clean" — you preserved
  ratios and created leakage.
- Test split opened repeatedly "to check progress" — it is spent after
  the first look.
- `truncation=max_length` applied blindly — check token-length
  distribution first; you may be deleting your labels.
- License read at the family level ("it's a Mistral model's dataset") —
  specific datasets and models carry specific tags; unknown = deny.
- Loading the whole corpus into RAM because streaming "is slower" —
  a crashed pipeline is slower.

## Version pin block (fetches 2026-10-04)

datatrove 0.10.1 (Apache-2.0) · text-dedup 0.4.1 (MIT) · datasets 5.0.1
(Apache-2.0) · Label Studio 1.23.2 (Apache-2.0) · doccano 1.8.4 (MIT) ·
DVC 3.67.1 (Apache-2.0). Versions were live at fetch time; re-verify
before any real run (`uv pip install` from a pinned lock).
