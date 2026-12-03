---
name: gcw-skill-creator
description: (GCW) Capture a long prompt or multi-step workflow and turn it into a reusable named GCW skill (slash command).
user-invocable: true

argument-hint: "[args]"
---

# GCW skill creator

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
