---
name: release-notes
description: '(GCW) Release-description canon for the Git Workflow Specialist — the GitHub Release body is a curated prose product for users, not a changelog dump. Structure: one-paragraph summary, 3-6 highlighted changes rewritten from the user''s perspective, verification statement with cited gate counts, compatibility/rollback note. Plain professional language; no commit-speak, internal codenames, or unexplained abbreviations.'
user-invocable: false
---

# release-notes — the release-description canon

This skill governs the prose of a GitHub Release body. The Git Workflow
Specialist applies it at the publish step of the release procedure
(`git-workflow-detailed`, Release Process step 11 Path B and hotfix step 9).

Project policy (2026-09-15): release descriptions had become unreadable
strings of symbols and nonsense — they need a quality canon (precedent 2026-09-15). The
structure around releases was fixed earlier (anti-verbosity rules, report
canon), but the CONTENT of release notes was never given a canon. This
skill is that canon. The prose quality standard it implements lives in
`.github/instructions/response-style.instructions.md` § "Prose quality
standard (project-wide)".

## What a release description is

The release description is the user-facing announcement of the release. Its
reader is a user of the project (or the owner) deciding what this release
gives them — not a reviewer reading the diff, not a parser reading commits.

The changelog section for the version is the SOURCE MATERIAL. The release
description is CURATED from it, never pasted from it:

- Start from the `## [X.Y.Z]` section of `CHANGELOG.md`.
- Select the changes that matter to a user of the project.
- Rewrite each selected bullet for the user's perspective.
- Drop the rest (it stays visible in `CHANGELOG.md` — nothing is lost).

A pasted changelog section is a defect even when the changelog itself is
well-formed: the changelog is written for the maintainer walking `git log`;
the release description is written for the user asking "what do I get?".

## Required structure

```markdown

# Release vX.Y.Z — <one-line theme in plain words>

<One paragraph: what a user of this project gains from this release.
 Plain language, no internal names. 2-4 sentences.>

## Highlights

- **<What changed>** — <why it matters to the user>.
- ... (3-6 bullets)

## Verification

<One sentence: the release gates passed, with cited counts — e.g.
 "203 tests passed, 0 failed; lint clean on all files; verify green".>

## Compatibility and rollback

<One short paragraph: breaking changes and how to migrate, or
 "no breaking changes; roll back by redeploying the previous tag vX.(Y-1).Z".>

```

Section rules:

| Section | Rule |
| --- | --- |
| Summary paragraph | Mandatory. One paragraph, what the user gains. No internal names, no commit counts, no file paths. |
| Highlights | 3-6 bullets. Each: what changed + why it matters to the user. Not commit-speak. Ordered by user impact, not by changelog order. |
| Verification | Gates green with cited counts (per the evidence standard). Copy the gate numbers actually measured at cut time — never estimated. |
| Compatibility / rollback | Mandatory even when empty: "no breaking changes" + the rollback tag. A release without a stated rollback path is incomplete. |

## Source discipline

- **No internal SHAs, no branch names.** `9a5abc0`, `release/v0.24.0`,
  `hotfix/*` are maintainer coordinates; the user does not act on them. The
  version tag itself (`vX.Y.Z`) is the only coordinate a user needs.
- **A technical term stays when it IS the user-facing term.** `SBOM`,
  `cosign signature`, `SemVer` — keep them when the user of this project
  operates on them. Drop them when they describe only the internal process.
- **One bullet, one change.** A bullet bundling three changes is three
  bullets — or one bullet about the theme they serve.
- **Numbers the user can act on** (test counts, file counts) stay; internal
  bookkeeping numbers (token counts, md5 hashes of twins, regen statistics)
  go — they belong in the changelog entry, not the announcement.

## Banned in release descriptions

- **Commit-message style** — `feat(x): ...`, `fix(canon): ...` as bullet
  openers. The bullet states the change in a sentence, not a commit subject.
- **Internal codenames without a gloss** — "the conveyor", "ride-along",
  "escape-hatch doctrine", "mechanical shipping", "домерж". If a term names
  something only the session participants know, either gloss it in one line
  or replace it with the plain description.
- **Unexplained abbreviations** — the acronym-first-use rule applies (see
  `response-style.instructions.md` § "Acronyms, shorthand codes").
- **Dense multi-column tables** — the release page renders narrow; a
  6-column table collapses. Prose sentences and short bullets only.
- **Walls of bullets with no narrative** — 20 bullets pasted in changelog
  order is a dump, not an announcement. Select, group, and narrate.

## Worked example — BAD → GOOD (real material, v0.24.0)

❌ BAD — an actual bullet from the v0.24.0 release notes (condensed; the
full original ran three times this length):

> **Cluster release conveyor codified into repo canon as the concrete
> reference instance under the §2a capability-conditional pattern (recovered
> knowledge; frame = PR #72 §2a "enhancement ≠ dependency").** The conveyor
> knowledge was trained into live pi copies on 2026-09-14 and wiped by
> subsequent deploys — it survived only in the pi runtime config's "Release
> policy" section (`~/.pi/agent/AGENTS.md`); the repo never had it. ... Regen:
> skill twins synced (gcw-gitops + gcw-ops, md5-identical) + pi bridge
> regenerated (skill copy + GWS pi agent); registry and agent-docs verified
> fresh (no frontmatter changed).

Why it fails: five unexplained project-internal terms (conveyor, canon,
pi copies, regen, skill twins) in the first two sentences; the reader learns
what the change cost the maintainers, not what it gives the user; process
bookkeeping (regen, md5, frontmatter) occupies the closing lines.

✅ GOOD — the same change, rewritten for the release page:

> **The automated release pipeline is now part of the documented release
> procedure.** Projects using GCW can publish releases through their cluster
> release pipeline when one is configured, and the documented manual
> procedure with plain `git` + `gh` remains the always-working baseline. If
> the pipeline fails mid-release, the procedure falls back to the manual
> path and reports the fallback — a release can no longer be blocked by
> pipeline tooling. Previously this workflow existed only in one
> environment's setup notes; it is now written into the release procedure
> every specialist loads.

The GOOD bullet keeps the two technical terms the user operates on
(`git`, `gh`), names the user-visible property (a release cannot be blocked
by tooling), and moves the recovery history out of the announcement — it is
changelog material, not announcement material.

## Time-constrained minimum

If the release must ship now, the summary paragraph + the highlighted
changes are the MANDATORY minimum. The verification statement and the
compatibility note are still required — they are one sentence each. A
release published with only a pasted changelog section is not compliant
with this skill; fix it in a follow-up within the same working day if truly
blocked (the release-completion gate still applies: the Release object must
exist).

## Where this plugs into the release procedure

- `git-workflow-detailed`, Release Process step 11, Path B (certified manual
  publish): the notes passed to `gh release create --notes-file` are curated
  per this skill, not pasted raw from `CHANGELOG.md`.
- `git-workflow-detailed`, hotfix step 9: the same curation for the patch
  release — a hotfix description still needs the summary paragraph, one or
  two highlights, and the rollback note.
- The Git Workflow Specialist writes the notes himself under this skill, or
  delegates the prose to `@GCW: Tech Writer` — in both cases the artefact
  must satisfy this structure. Boundary: `changelog-writer` (Tech Writer)
  owns the CHANGELOG format; this skill owns the GitHub Release body.

## Provenance

- Project policy 2026-09-15: release descriptions need a quality canon;
  jargon is not appropriate anywhere; project-wide single prose style
  (verbatim quotes in `response-style.instructions.md` § "Prose quality
  standard (project-wide)").
- Evidence: GitHub Release notes v0.22.0–v0.24.0 (machine-assembled dense
  changelog dumps) and GWS brief-body PR descriptions with session-shorthand
  vocabulary.