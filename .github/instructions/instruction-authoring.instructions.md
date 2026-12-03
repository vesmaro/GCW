---
applyTo: '**'
description: Instruction authoring convention — normative prose in English, template blocks in user-language, no bilingual headings
---

# Instruction Authoring Convention

## Applies to all agents

This rule governs how `*.instructions.md`, `*.agent.md`, and `SKILL.md`
files are authored in GCW. It separates **normative prose** (the rules
agents must follow) from **artefact templates** (fill-in blocks agents
copy into user-facing responses) by language. Mixing the two is the
root cause of bilingual-heading pollution and anglicism creep in agent
output.

## Core rule

| Layer | Language | Examples |
| --- | --- | --- |
| **Instruction prose** | English | Rules, triggers, explanations, when-to-apply, conflict resolution, wrong/right behaviour examples |
| **Template blocks** | User's working language (Russian by default for GCW) | Protocols, contracts, position formats, `### 📌 Итог` shapes, `## ✅ Сделано` headers, A2A routing blocks |

Code identifiers (`runSubagent`, `vesma_search`, `applyTo`) stay in
backticks and are never translated.

### New canon is English-only (project policy, 2026-09-15)

Prompts and instructions are written in **English** — the user does not
read them, models parse English more reliably, and English prose is
cheaper in tokens. Rules:

1. **New sections in `*.instructions.md`, `*.agent.md`, and `SKILL.md`
   bodies are English-only.** This includes examples inside those
   sections — illustrate with English or with code identifiers.
2. **Template blocks** (fill-in shapes agents copy into user-facing
   responses) remain the ONE exception and stay in the user's working
   language, labelled per Rule 2 below.
3. **Legacy Cyrillic prose migrates opportunistically** — one file per
   future slice, never a sweeping mass translation. Do not expand
   Cyrillic prose in a file you are editing; replace the fragment you
   touch with English.
4. **Short RU summary quotes** (the `> **RU:**` header lines and verbatim
   owner quotes used as evidence) may stay — they are citations, not
   instruction prose.

## When to apply

- When creating a new `*.instructions.md`, `*.agent.md`, or `SKILL.md`.
- When editing an existing file and adding or modifying a section.
- When migrating a legacy bilingual file (replace `## X / Y` headings
  with single-language headings, split mixed sections).

## Rules

1. **Instruction prose is English.** Rules, triggers, explanations,
   conflict resolution — all English.
2. **Template blocks are user-language.** Mark each template block with
   an H2/H3 heading that names the language: `## Protocol template
   (Russian)`, `## User-facing response template (Russian)`.
3. **Explicit H2 separation.** Instruction prose and template blocks
   live under separate H2 sections. Never embed a Russian template
   inside an English instruction section.
4. **No bilingual headings.** The pattern `## X / Y` (e.g. `## Когда
   созывать / When to convene`) is forbidden. Pick one language per
   heading.
5. **Adaptive tiering for user-facing templates.** Tier 2 (light
   decision) ≤ 30 lines summary. Tier 3 (complex, multi-phase) ≤ 80
   lines user-facing + full protocol in a team-local file. Tier 2
   and Tier 3 templates must carry the language label per Rule 2;
   the tier affects length only, not the labelling requirement.
6. **Legacy bilingual files migrate file-by-file** in dedicated slices,
   not in a sweeping refactor.
7. **Canon describes BEHAVIOR, not product versions.** Instructions,
   agent bodies, and skills bind to observable behavior and contracts
   ("the server accepts `gcw:` tags as aliases", "auto-publish on add",
   "native CCR"), never to product version numbers ("added in v2.6.0",
   "v2.7.6+"). A version pin in canon guarantees drift: the installed
   product moves, the prose stays, and the reader distrusts the whole
   file. Version numbers live in CHANGELOGs and release notes only.
   Migration history compresses to the current behavior + what to do
   with legacy data ("use `vesma:<subtype>` for new writes; legacy
   `gcw:` tags are accepted for reading — do not create new ones"),
   without the when-it-happened. Capability availability is checked by
   probing the environment (tool list scan), not by remembering a
   release number. Examples may cite versions ONLY when the version
   itself is the subject of the rule (e.g. semver policy) — never as a
   gate on when a described capability exists.

## Examples

**Wrong — bilingual heading, mixed section:**

```markdown
## Когда созывать / When to convene

Convene the committee when a proposal is architectural. Шаблон протокола:

# Архитектурный комитет — {{date}} — {{topic}}
## Решение
{{decision}}
```

**Right — separate H2 sections, single-language headings:**

```markdown
## When to convene

Convene the committee when a proposal is architectural — it changes
system shape, runtime stack, data model, or security boundary.

## Protocol template (Russian)

# Архитектурный комитет — {{date}} — {{topic}}
## Решение
{{decision}}
```

## Conflict resolution

- This rule **composes with** `communication-language.instructions.md`
  (which language agents respond in) and `response-style.instructions.md`
  (response shape); this file governs *how artefact files are authored*.
- A more specific rule in a skill body or agent body wins within its
  domain. This file is the default for every authoring task that does
  not declare a more specific convention. For the full authoring
  procedure (frontmatter contract, scoping rules, verifier checks,
  anti-patterns, rubric), load skill `instruction-authoring`.
