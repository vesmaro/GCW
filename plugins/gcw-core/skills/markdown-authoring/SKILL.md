---
name: markdown-authoring
description: (GCW Docs) Author CommonMark/GFM-compliant Markdown with consistent heading hierarchy, code fences,
 ## callouts, tables, and cross-references. Use before drafting any .md file

---

# Markdown Authoring

## When to use

Drafting or editing any Markdown document: READMEs, guides, ADRs, runbooks, changelogs.

> **See also:** `.github/instructions/response-style.instructions.md` governs
> the prose quality (clean language, short blocks, right-sized explanation,
> visual aids). This skill governs the Markdown mechanics. The two compose.

## Hard rules

1. **Single H1 per document**, matching the document title. All other headings are H2+.
2. **No skipped heading levels** (H2 → H4 is wrong).
3. **Fenced code blocks always have a language tag**: ` ```bash `, ` ```python `, ` ```yaml `, ` ```text `.
4. **Lists**: use `-`for unordered (uniform across the doc),`1.` for ordered. Indent nested items by 2 spaces.
5. **Links**: prefer `[text](url)` over reference-style. For internal links, use repo-root-relative paths.
6. **Tables**: align with pipes and dashes. Empty cells use a single space, not nothing.
7. **Front-matter** (when used by the consumer, e.g. VS Code skills): YAML, required fields validated before commit.
8. **Blank line around every block** — one blank line before and after
   every list, table, blockquote, code fence. Inside a blockquote, blank
   `>` lines separate sub-blocks. Whitespace is a perceptual boundary;
   without it, the eye runs items together and grouping collapses.
9. **Nesting depth ≤3** — beyond three list/table levels the reader
   loses context. Flatten or split into separate sections.
10. **Emoji as anchors, not decoration** — one emoji per H2/H3 heading
    or callout block. Never mid-sentence. See `response-style.instructions.md`
    § "Evidence base and compactness guardrails" for the full pattern table.

## Pre-flight checks

- Linter: `markdownlint` clean (or repo's configured rules).
- Links: all internal links resolve.
- Render: preview in target renderer (GitHub, VS Code, MkDocs) when output is non-trivial.

## Output contract

Return Markdown text only. No commentary, no triple backticks wrapping the whole document, no "Here is the Markdown:"
preamble.
