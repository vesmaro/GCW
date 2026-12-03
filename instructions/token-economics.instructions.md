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
