---
applyTo: '**'
description: >
  Token efficiency directly affects output quality — concrete economics
  for why agents must recall/search/extract, not re-read/re-decide/dump
---

# Token Economics Policy

## Applies to all agents

Token efficiency is not a style preference — it directly affects output quality.
An agent that burns 15K tokens reconstructing state has less budget for reasoning.

## The economics

| Operation | Token cost | Alternative | Savings |
|-----------|-----------|-------------|---------|
| Re-read project state from files | ~15 000 | `vesma_recall_context` | ~500 (30×) |
| Read entire 2000-line file | ~8 000 | `grep` + read 50-line range | ~200 (40×) |
| Full test output (500 lines) | ~3 000 | `grep` + `tail -30` | ~150 (20×) |
| Forward raw subagent output | ~2 000 | Structured 5-bullet summary | ~200 (10×) |
| Re-decide settled question | ~1 000 | `vesma_search` first | ~100 (10×) |

## Measured evidence (ECC, MIT)

An external measured datapoint backing the same economics — paraphrased
here; the numbers are quoted as evidence from the donor document, not
measurements of ours.

Source: affaan-m/ECC, `docs/token-optimization.md` (MIT license), as
captured 2026-12-05 — the live donor has since been rewritten and no
longer carries these numbers. The settings below are the donor's
reported measurements on agent sessions:

| Lever (donor setting) | Reported effect | Reading |
|-----------------------|-----------------|---------|
| `MAX_THINKING_TOKENS` 31999 → 10000 | ≈ −70% hidden token cost | Overhead knobs dominate the invisible bill: the default thinking budget burns most tokens invisibly, before any visible output exists |
| Subagents dispatched on a junior model | ≈ −80% token spend for bulk work | Delegating bounded reader/verifier work to a cheaper tier is the single largest saving |
| Session hygiene (`/clear`, `/compact`, `/cost`) | cost stays visible, dead context pruned | Unchecked context accretes; visibility plus periodic reset keeps the burn measurable |

The same levers are formalized on our side by the model-tier policy in
`models.yaml` (flagship / strong / fast / cheap): bulk readers and
verifiers run on `fast`/`cheap`, decisions on `strong`/`flagship` — the
donor's ≈ −80% subagent saving is the measured argument for that split.
The hygiene row is the operational sibling of the memory gates G1–G4 and
of rule 6 above: visible cost, extract instead of dump, checkpoint before
compaction.

## Rules

1. **Recall before reading.** `vesma_recall_context` before reading project files.
2. **Search before deciding.** `vesma_search` before architectural decisions.
3. **Search before asking.** `vesma_search` before asking the user for a fact you lack, or before writing "I don't know" / "I can't find X" (G4).
4. **Extract, don't dump.** `grep`/`head`/`tail` for large outputs, not full reads.
5. **Summarise, don't forward.** 5-bullet summary from subagents, not raw traces.
6. **Checkpoint before compaction.** `vesma_save_context` when context feels heavy.

## Why this matters

More context budget left for actual work = better quality output.
An agent at 150K+ tokens attention "smears" — misses details, confuses sections.
Every 1K tokens saved = 1K tokens available for reasoning, code, verification.

## Relationship to other instructions

- the Vesma pack memory canon (`vesma integration setup`) — G1/G2/G3/G4 gates + search/add mechanics (the obligation + the how)
- `context-hygiene` — context rot/pollution prevention (the patterns)
- This instruction — the economics (the why)

## Conflict resolution

This instruction complements `context-hygiene.instructions.md`. That one governs
context hygiene patterns; this one argues the economics. They do not conflict —
they compose.
