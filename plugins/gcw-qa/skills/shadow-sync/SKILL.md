---
name: shadow-sync
description: (GCW) Post-change shadow documentation sync workflow — every senior agent that edits files MUST apply this skill after an implementation slice to keep docs in sync continuously. Cross-cutting; lives in canonical and is propagated to every senior plugin.
user-invocable: false
---

# Shadow sync

Use this skill after each implementation slice to synchronize
documentation continuously — before declaring the slice complete.

This is the operational protocol that backs the
`docs-sync-runtime.instructions.md` completion gate. The gate states
that a slice touching code, configuration, or architecture is NOT
complete until docs are synced. This skill is HOW an agent fulfils
that obligation without invoking `GCW: Docs Writer` for every small
change.

## When to apply

Apply this skill **at the end of every slice** that touched any of:

- production code (services, libraries, modules)
- agent / skill / instruction files (`*.agent.md`, `SKILL.md`,
  `*.instructions.md`)
- infrastructure / configuration (`*.yaml`, `*.tf`, Helm charts,
  Dockerfiles)
- scripts (`scripts/*.py`, `scripts/*.sh`)
- schemas / API contracts
- ADR-worthy decisions

Skip the skill if the change is purely cosmetic (typo fix, whitespace)
or if the user explicitly opted out for the session.

## Flow

1. **Detect** — list the docs impacted by the change you just made.
   Categories: README / getting-started, API reference, architecture /
   ADR, runbooks / ops docs, changelog `[Unreleased]` section.
2. **Update** — for each impacted doc, add or revise the section with:
  - what changed
  - why
  - how to use / verify
  - risks / limitations
3. **Sensitive-data guard** — pre-scan every doc you touch for secret
   patterns (tokens, keys, passwords). Redact before persisting. See
   `sensitive-data.instructions.md`.
4. **Markdown lint** — every Markdown file you touched must pass the
   project's markdown lint (no duplicate headings, fenced code with
   language, table formatting, no trailing whitespace).
5. **Cite in Output** — your `Output:` field lists the docs you
   updated, with one line per file + what changed. Example:
   `README.md: added v0.15.1 install step`.

## Completion gate

The implementation slice is **not complete** until:

1. Impacted docs are updated (or explicitly marked N/A with reason).
2. Sensitive-data scan is clean.
3. Markdown lint is green.
4. Output cites the docs touched.

Reporting `✅ Done` without running shadow-sync on a docs-relevant
slice is the same class of violation as reporting `✅ Done` without
running `make verify` — both fabricate completion
(see `gcw-agent-behavior.instructions.md` §11 Honest reporting).

## User control

If the user explicitly says to disable shadow sync for the current
session ("skip docs sync", "no docs this session"), skip this flow
and continue execution. The opt-out is per-session only — it does
NOT carry over, and it does NOT apply to releases (a release ALWAYS
triggers shadow-sync, no exceptions).

## Delegation vs inline

Two modes:

- **Inline** — for small, mechanical doc updates (changelog bullet,
  README install step), apply the change yourself. Faster, no
  round-trip.
- **Delegation** — for larger doc work (new guide, ADR, full README
  rewrite), delegate to `GCW: Docs Writer` via `runSubagent` with
  the docs-sync request template (see skill `docs-core` in
  `gcw-docs` plugin). Apply skill `feedback-report` for the
  delegation prompt.

Pick inline for changes ≤ ~30 lines of doc diff; delegate above.

## Anti-patterns

- **Skipping on small changes** — "it's just a one-line fix" still
  impacts docs if it changes a public API, install command, or
  behaviour. Run the detection step.
- **Bulk-rewriting docs** — shadow sync is *continuous* sync, not
  a docs rewrite. Update the impacted section, not the whole file.
- **Marking everything N/A** — if you mark all categories N/A, you
  have not actually detected; you have rubber-stamped. Detection
  is the work; list the categories you considered.
