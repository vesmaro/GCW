---
name: checkpoint-format

description: (GCW Session) Standard format and naming for checkpoint files used for cross-session continuity
---

# Checkpoint format

Use this skill when saving project state snapshots.

## File naming

- `checkpoint-YYYY-MM-DD-.md`
- Keep the slug lowercase kebab-case.
- Update `.github/memories/checkpoint-latest.md` to point to the newest checkpoint.

## Required sections

1. Completed
2. In progress
3. Blockers
4. Next action

## Content rules

- Keep summaries factual and compact.
- Include concrete file paths where relevant.
- Do not include secrets or credentials.
