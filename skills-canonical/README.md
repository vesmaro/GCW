# Canonical shared skills

Single source of truth for skills that are **byte-identical across multiple
plugins**. Drift between copies caused real bugs (see memory note
`gcw-orchestrator-a2a-smoke-test` / task `dedup-shared-skills`, P2).

## Why this exists

Before this directory, each of the skills below was duplicated into every
plugin that needed it — 10–14 physical copies per skill. Editing one copy
meant manually propagating to the rest, and propagation was sometimes
forgotten. `model-routing` had already drifted into two distinct versions;
`gcw-team-directory` and `gcw-scope-discipline` had each drifted in one
plugin. This directory + `scripts/sync_shared_skills.py` make the canonical
copy explicit and propagation automatic.

## Layout

One flat file per skill, named `<skill-name>.SKILL.md`:

```text

skills-canonical/
  feedback-report.SKILL.md
  clarifying-questions.SKILL.md
  gcw-senior-charter.SKILL.md
  gcw-scope-discipline.SKILL.md
  gcw-team-directory.SKILL.md
  gcw-tool-profiles.SKILL.md
  git-workflow-detailed.SKILL.md
  model-routing.SKILL.md
  response-style-examples.SKILL.md
  terminal-safety-examples.SKILL.md

```

The flat `.SKILL.md` suffix (not a nested `<name>/SKILL.md` tree) keeps the
canonical store visually distinct from a real plugin skill directory and
prevents the installer from picking it up as a source. Each file is the
**entire skill content** — frontmatter + body — exactly as it should appear
in every `plugins/<p>/skills/<name>/SKILL.md`.

## How to edit a shared skill

1. Edit the file in `skills-canonical/` — this is the only edit you make.
2. Run `make sync-shared-skills` to propagate to every plugin that lists the skill in its `plugin.json`.
3. Run `make verify` to confirm all copies are byte-identical again.

**Never edit `plugins/<p>/skills/<shared-skill>/SKILL.md` directly.** The
verifier flags any drift between a plugin copy and the canonical source;
CI will fail until the copy is re-synced.

## How to add a new shared skill

1. Drop the canonical content into `skills-canonical/<name>.SKILL.md`.
2. Add `<name>` to `SHARED_SKILLS` in `scripts/sync_shared_skills.py`.
3. Run `make sync-shared-skills`.
4. Each plugin that wants the skill still lists it in its `plugin.json`
   `skills:` array — the sync script only writes into plugins that already
   declare the skill.

## How to stop sharing a skill

Remove it from `SHARED_SKILLS` and from `skills-canonical/`. Each plugin
keeps its own physical copy and owns it independently going forward. Run
`make verify` to confirm no dangling references.

## Relationship to the dedup-shared-skills task

This implements **option 2** (installer-level dedup) from the task notes:
keep N physical copies for portability (no symlinks, no Windows issues),
add a canonical source + sync mechanism. Option 1 (symlinks) was rejected
because `_resolve_skill_source` in `manage_customizations.py` expects a
real directory per plugin, and symlink-following in VS Code skill discovery
is not verified.
