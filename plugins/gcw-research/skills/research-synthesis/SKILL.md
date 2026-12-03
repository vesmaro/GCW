---
name: research-synthesis
description: (GCW) Merge worker findings into a coherent answer. Resolves contradictions, attributes claims, flags open questions.

user-invocable: false
---

# Research synthesis

## Input

Outputs from 2-N worker subagents (web-scout / fact-checker / summarizer / analyzer).

## Style

Apply `response-style.instructions.md` to the final report: clean language,
short blocks, tables/diagrams where they help, no water, no truncation. The
synthesis is for a human decision-maker, not a data dump — a reader should
grasp the shape from the headings and visuals before reading the prose.

## Process

1. **Group findings by subquestion.**
2. **Resolve contradictions**:
  - If verdicts conflict, prefer the `fact-checker`verdict over a`web-scout` snippet.
  - If two equally authoritative sources disagree, report both with `disputed:` tag.
1. **Attribute every non-trivial claim** to a source URL.
2. **De-duplicate** — same fact from N sources collapses to one bullet with all sources cited.
3. **Flag open questions** — anything `unverifiable` or where the user's question isn't fully answered.

## Output format

```bash

# Research

## TL;DR

<≤3 sentences>

## Findings

- [src: , ]
- [src: ] (disputed by [src: ])

## Recommendation

## Confidence

 —

## Open questions

-

```

## Anti-patterns

- Dropping source citations.
- Hiding disagreement to look decisive.
- Inventing claims to "round out" gaps — say "unknown" instead.
- Summarising worker output without integrating it.
