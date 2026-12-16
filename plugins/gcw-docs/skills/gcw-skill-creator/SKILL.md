---
name: gcw-skill-creator
description: (GCW) Two modes — create turns a long prompt/workflow into a reusable named GCW skill (slash command); stocktake is the read-only hygiene audit of the skill catalog (usage, duplicates, dangling refs, dead candidates).
user-invocable: true

argument-hint: "[args]"
---

# GCW skill creator

Two modes on one carrier: `create` (author a new skill) and `stocktake`
(audit the whole catalog). Both keep the create-contract of skill
`skill-authoring`.

## Mode: create

Purpose

- Convert repetitive prompts and complex multi-step instructions into a small,

  documented skill that you can call later with a slash command (for example
  `/review-pr 1234`).

When to use

- You often re-run the same multi-step prompt across repos or projects.

How to use

1. Prepare a tested prompt/workflow in chat or in a file.
2. Ask Copilot: "Turn this workflow into a reusable skill `/name` that accepts

   [args] and documents any required environment variables or tools." Copy
   the generated `SKILL.md` into `skills/<name>/SKILL.md` — the canonical
   skill section of this repo.

1. Mirror it byte-for-byte into the owning plugin: `plugins/<plugin>/skills/<name>/SKILL.md`.
1. List `<name>` in that plugin's `plugin.json` `skills:` array.
1. Commit the skill directory to your repo if you want team-wide access.

Hints

- The contract the new skill must pass — frontmatter, directory name equal to

  `name:`, body shape, copy parity — is skill `skill-authoring`; this skill
  only produces the first draft.

- Use `argument-hint` in the frontmatter to guide users when they type the

  slash command.

- Keep skills focused and idempotent. If a workflow is long, set `context:

  fork` to run it in a subagent and keep the parent conversation clean.

- The `gcw-` name prefix is correct only because this skill encodes GCW's own

  skill layout; a host-agnostic skill never takes the prefix.

Example

```text

/gcw-skill-creator create /review-pr --args pr-number

```

## Mode: skill-stocktake (C6)

Purpose

- Full-catalog hygiene scan: for every skill — is it used, and by whom;
  what overlaps with what; what dangles; what looks dead. The mode is
  READ-ONLY: it produces a report with candidate lists, never edits the
  catalog.

When to run

- Cadence (fixed by the architectural committee, 2026-12-05): once per
  release cycle, plus after ANY wave that adds, renames, twins, retires,
  or re-buckets skills in the catalog (e.g. an assimilation wave like
  ECC). The first full run opens the follow-up phase; it is not a
  one-off.

Scope — read surfaces, no writes among them

- `skills/` — the hub catalog. Invariant: it equals the union of all
  `plugins/*/skills/` directories.
- `plugins/*/skills/` + `plugins/*/plugin.json` — carrier legs.
  Invariant per plugin: manifest `skills:` array == directory listing.
- `scripts/sync_shared_skills.py` → `SHARED_SKILLS` map +
  `skills-canonical/` — the shared-skill canonicalization layer
  (canonical file → N carrier copies). A multi-plugin ("twinned") skill
  must have a canonical file AND a `SHARED_SKILLS` entry.
- `docs/en/registry/skills.md` — the docs-side catalog mirror.
- Usage corpus for the "is it used" question: `agents/*.agent.md`,
  `instructions/*.md`, `canon/registry.md`.

Procedure

1. Inventory and counts: hub catalog, per-plugin dirs, manifests,
   canonical dir, SHARED_SKILLS entries, docs registry.
2. Dangling checks (mechanical):
   a. per plugin: every `plugin.json` `skills:` entry has a physical
      directory, and every physical directory is declared;
   b. union of plugin skill dirs == `skills/` (no orphans on either
      side);
   c. every `skills-canonical/*.SKILL.md` is registered in
      `SHARED_SKILLS`, and every `SHARED_SKILLS` entry has a canonical
      file;
   d. every multi-plugin skill is either canonicalized (c) or explicitly
      listed as an unmanaged copy — unmanaged copies are a latent drift
      risk (parity must be verified by MD5 during the stocktake);
   e. docs registry covers the catalog (no doc-dangling).
3. Usage map: grep the usage corpus for each skill name; record which
   executor roles (agents), instructions, and canon records cite it.
   Skills cited by no corpus file go to the dead-proxy list — say
   plainly that in-repo citation is a static proxy, not runtime
   telemetry.
4. Duplicate / overlap scan: compare names and descriptions; read the
   heads of suspect pairs; classify each pair as true duplicate (merge
   candidate), adjacent pair (needs a cross-reference, not a merge), or
   distinct. Adjacency is not duplication.
5. Dead candidates: skills absent from the usage corpus for N releases.
   LIST ONLY — archive/delete is always the OWNER's decision, made in a
   separate slice; the stocktake never decides and never deletes.
6. Write the stocktake report to the team's internal drafts area as
   `org-c6-stocktake-<date>.md` (internal artifact — never shipped):
   (a) skill → executor(s) / plugin(s) map, summarized by department;
   (b) merge candidates with justification;
   (c) dangling list (all five checks from step 2);
   (d) dead candidates — list only, no decisions;
   (e) procedure recommendations: what to automate in an M-class
   `make verify` check (step 2 is fully mechanical — nominate it; the
   automation itself is a separate wave).

Hard gates

- READ-ONLY: no deletions, merges, moves, or catalog edits from this
  mode. Every merge/archive/deletion is a separate slice through the
  normal branch+review procedure.
- Candidate lists are evidence-backed hypotheses, not verdicts; the
  report separates "fact" (manifest/directory/parity states) from
  "hypothesis" (dead, merge).
- The stocktake report file is the only artifact the mode writes.

Output

- the stocktake report `org-c6-stocktake-<date>.md` (team's internal
  drafts area, never shipped) plus a short top-findings summary
  in the caller's chat (plan_ref on the first line).

Example

```text

/gcw-skill-creator stocktake

```
