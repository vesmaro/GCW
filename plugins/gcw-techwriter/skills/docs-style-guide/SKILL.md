---
name: docs-style-guide
description: (GCW Docs) Apply consistent voice, tone, terminology, and formatting across project documentation. Resolve
 ## style ambiguity by deferring to the project's PROJECT_PROFILE.md or this default

---

# Documentation Style Guide

> **See also:** `.github/instructions/response-style.instructions.md` is the
> global policy that governs every agent's prose. This skill is the
> docs-specific elaboration — the two compose, with the global policy as
> the floor and this guide as the docs ceiling.

## Voice and tone

- **Direct, active voice.** "Run the migration" beats "the migration should be run".
- **Second person for instructions.** "You'll see X" — not "The user will see X".
- **Third person for reference material.** API docs, schema specs.
- **No hedging filler**: "simply", "just", "easy", "obvious", "of course". Cut them.
- **No marketing fluff**: "powerful", "robust", "world-class", "seamless". Show the property; don't claim it.
- **No water, no truncation.** Cut filler; keep every piece the reader needs.

## Plain-language checklist

Thirteen rules for durable prose: nine universal, three Russian
applications, one English application. Each rule states the principle and
how to apply it. **Provenance:** derived from the structural rules of
ASD-STE100 (Simplified Technical English); only the structure is taken —
the STE approved-word dictionary is NOT reproduced (license CC BY-NC-ND
forbids derivatives). **Enforcement:** the document acceptance checklist of
the `report-forms` canon runs this checklist over consolidated documents —
there is no linter until the first real use demands one (CR-046 boundary).
**Kill rule:** a rule with zero applications over a full usage cycle is a
removal candidate — the checklist shrinks by evidence, not by decree.

**Universal (all languages):**

1. **Active voice.** The doer is the grammatical subject; passive only when
   the doer is genuinely unknown or irrelevant. *Apply:* "Run the migration"
   — not "the migration should be run".
2. **One instruction per sentence.** A procedural step starts with a verb
   in the imperative; two commands never share one sentence. *Apply:* "Edit
   the file and save it" → "Edit the file. Save it."
3. **Sentence budget.** A procedural sentence ≤20 words; elsewhere a
   sentence over 25 words is a warning → split it. *Apply:* if a step needs
   a conjunction to breathe, it is two steps.
4. **One word — one meaning — one part of speech.** One term denotes one
   concept, fixed by the project glossary. *Apply:* "worker" and "agent"
   never alternate for the same concept mid-document.
5. **No synonym variation of a term.** Pick the glossary term once and use
   it everywhere; elegance never wins over lookup. *Apply:* grep the draft
   for the concept's synonyms — each extra variant is an error.
6. **Terms are glossary or expanded.** A term is either in the project
   glossary or expanded at first use; unexplained jargon is banned.
   *Apply:* "Single Sign-On (SSO)" on first use, "SSO" afterwards.
7. **No hedge fillers.** "simply", "just", "easy", "obvious", "of course"
   (RU: «просто», «очевидно», «легко») are cut — they assert the reader's
   experience instead of the system's behavior. *Apply:* delete the word;
   the sentence must survive intact.
8. **One fact — one sentence, no invented facts.** Never add facts absent
   from the source; never pack two facts into one sentence. *Apply:* the
   sentence survives deletion of its second half.
9. **One document — one type (Diátaxis).** A doc is a tutorial, how-to,
   reference, or explanation — never a blend. *Apply:* a how-to containing
   an API listing is two documents; split it.

**Russian applications:**

10. **No bureaucratese (канцелярит).** Nominal chains and
    denominal-noun constructions become verbs. *Apply:* «произвести
    настройку» → «настройте»; «выполнить проверку» → «проверьте».
11. **No doubled intensifiers.** Two near-synonyms reinforcing each other
    («полностью исключить», «достоверно подтвердить») collapse into one
    strong word. *Apply:* «исключить», «подтвердить» — the second word
    added nothing.
12. **No passive future.** «Будет выполнен» becomes an instruction or an
    active statement. *Apply:* «будет выполнен бэкап» → «выполните бэкап»
    (instruction) or «модуль выполняет бэкап» (description).

**English application:**

13. **Nouns are not verbs; articles are mandatory.** *Apply:* "call the
    API" — not "API it"; "run the migration" — not "run migration".

## Language cleanliness

- Write in the target language without mixing English and the native
  language inside one sentence.
- Keep established technical terms as-is (`commit`, `endpoint`, `deploy`,
  `pipeline`, `dashboard`); use the native equivalent when one exists and
  is clear (`файл`, `папка`, `строка`, `функция`, `тест`, `сборка`, `ветка`).
- See `communication-language.instructions.md` for the full term table.

## Terminology

Maintain a per-project glossary in `docs/glossary.md`(or root`GLOSSARY.md`). Rules:

1. **One canonical term per concept.** "Worker" or "agent" — pick one, never mix.
2. **Initialisms** spelled out on first use per document: "Single Sign-On (SSO)".
3. **Brand and product names** capitalised exactly as the owner does: `GitHub`, not`github`;`npm`, not`NPM`.
4. **Avoid jargon** the audience won't know without explanation.

## Structure

- **Title (H1)**: a noun phrase, not a sentence. "Authentication API", not "How authentication works".
- **Intro paragraph** (2-4 lines) directly under H1: who is this for, what will they get.
- **Sections (H2)**: imperative or noun phrases for guides; noun phrases for reference.
- **No skipped heading levels** (H2 → H4 is wrong).
- **One idea per paragraph** (2–5 lines). No walls of text.
- **Split by logic, not by length.** A long guide covering several topics
  becomes several files linked from an index — not one scrolling page.

## Visual aids

- **Tables** for comparisons, mappings, and multi-column relationships.
  Prefer a table over a paragraph when the reader will compare rows.
- **Diagrams** (Mermaid / D2 / PlantUML) for flows, state, and architecture.
  See skill `diagram-authoring`.
- **Lists** for sequences, enumerations, and checklists.
- These are part of the style, not decoration — use them when they make
  complex things easier to grasp.

## Evidence-based formatting patterns

These patterns come from HCI and UX research on how readers scan
structured text — F-pattern reading, working-memory chunking, and
whitespace as a perceptual boundary. They apply to every durable
doc, not only chat replies. Full table with sources lives in
`.github/instructions/response-style.instructions.md` § "Evidence base
and compactness guardrails" — this is the docs-facing summary.

| # | Pattern | Rule for docs |
|---|---|---|
| 1 | **F-pattern scanning** | Front-load the key noun/verb of every line; bold ≤1–2 spans per line as fixation hooks. Prose buried mid-paragraph is skipped. |
| 2 | **Chunk size 3–5** | Bullet lists: 3–5 items. Paragraphs: 2–5 lines, never >7. Split longer lists into sub-lists with H3 headers. |
| 3 | **Blank line around every block** | One blank line before and after every list, table, blockquote, code fence. Inside a blockquote, blank `>` lines separate sub-blocks. |
| 4 | **Emoji as anchors, not decoration** | One emoji per H2/H3 heading or callout block. Never mid-sentence. Never two emoji in one heading. |
| 5 | **Blockquote isolates decisions** | Use `>` to wrap each decision, each caveat, each callout. One decision = one blockquote. |

### Docs-specific guardrails

- **One idea per paragraph.** If a paragraph makes two points, split it.
- **Nesting depth ≤3.** Beyond three list/table levels the reader loses
  context — flatten or split into separate sections.
- **Bold dosage: ≤1–2 spans per line.** Over-bolding cancels the
  fixation-hook signal.
- **No decorative emoji.** `✅`/`⚠️`/`🎯`/`📌` only as section/callout
  anchors. Emoji inside prose (`сделал 🚀 деплой`) is noise.
- **Inconsistent markers break rhythm.** Pick one bullet style (`-` or
  `*`) and stick with it inside a list. Mixing `-`/`*`/`1.` in one
  list collapses the scan lane.
- **Forbidden anti-patterns**: walls of text (>7-line paragraph),
  over-nesting (>3 levels), telegram fragments (`Починен:`, verbless
  cells), decorative emoji in prose, flat `Decision:`/`Why:` keys
  glued to one paragraph.

## Examples

- **Examples**: at least one per non-trivial concept, real-world (no `foo`/`bar` when domain terms exist).

## Code samples

- **Runnable**, copy-pasteable, complete.
- **Comments**explain*why*, not *what*.
- **Output** shown when it clarifies behavior.
- **Errors** shown when the topic is error handling.

## Cross-references

- Internal links use relative paths from repo root.
- External links: prefer canonical URLs over short links.
- "See also" lists at the bottom of long pages.
- **All internal links resolve** — verify before declaring done.

## Audience awareness

- A doc read by admins, developers, and end users should either target one
  audience per file, or clearly mark sections per audience
  ("## For administrators", "## For developers").
- Do not force one audience to read past another's context to reach theirs.

## Localisation (when applicable)

- EN and RU mirror structure (same headings, same example IDs).
- Code samples and command snippets identical across languages.
- Translate prose, not identifiers.

## Conflict resolution

If a more specific style document exists in the project (e.g. `docs/STYLE.md` or a publisher template), that wins. This
skill is the default when nothing else is declared.
