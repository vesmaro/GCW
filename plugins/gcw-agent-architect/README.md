# Agent Architect plugin

Owner of GCW agent / skill / instruction / prompt design.

Single user-invocable senior: **`GCW: Agent Architect`**.

## When to invoke

- Add a new agent to the GCW team.
- Edit an existing agent's behaviour, frontmatter, or scope.
- Add a global rule (`.github/instructions/*.instructions.md`).
- Add a per-agent rule (edit the agent body or write a scoped

  instruction file — skill `path-scoped-rules`).

- Refactor a plugin (rename / split / merge agents and skills).
- Audit the agent/skill/instruction surface for blockers and drift.

## Why a dedicated agent

The frontmatter contract (`model*tier`,`tool*profile`,`user-invocable`,
`applyTo`,`name` conventions, subagent cross-references) is small but
unforgiving — one missing field and VS Code silently fails to load the
artefact. Centralising the authoring discipline in one flagship-tier
senior removes the need for the user to repeat conventions in every
chat session, and removes the drift caused by edits done ad-hoc from
other contexts.

## Routing out

- Model catalog changes (`models.yaml`,`tool-profiles.yaml`) →

  `GCW: Model Manager`.

- Strategy / product decisions → `GCW: Product Architect`.
- User-facing documentation about the agent system → `GCW: Tech Writer`.
- Implementation of features in the project itself → relevant engineering

  senior.
