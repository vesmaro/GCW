# ADR 0007: Context loading architecture — instructions always, skills on-demand

- **Status:** Accepted
- **Date:** 2026-06-20
- **Related:** ADR 0006 (tool naming), `gcw-agent-behavior.instructions.md`

## Context

GCW agents have three sources of behavioural rules:

1. **Agent body** (`*.agent.md`) — the system prompt, loaded **always**.
1. **Instructions** (`.github/instructions/*.instructions.md` with `applyTo: '**'`) —
   loaded **always** into every agent's context (visible as attachments).
1. **Skills** (`~/.copilot/skills/*/SKILL.md`) — loaded **on-demand** by the
   model, based on the skill's `description` field.

The project placed critical behavioural rules — directness, autonomous
execution, scope discipline, escalation discipline, output contract — inside
skills (`gcw-senior-charter`, `gcw-scope-discipline`). Agent bodies reference
these skills with text like "Apply skill `gcw-senior-charter`".

### Problem

VS Code Chat loads skills **progressively** (per the official documentation):

1. **Discovery** — reads `name` + `description` from YAML frontmatter.
1. **Instructions loading** — loads `SKILL.md` body into context **when the
   model decides the skill is relevant**.
1. **Resource access** — loads additional files only when referenced.

The model decides whether to load a skill. "Apply skill X" in the agent body
is **text**, not a tool call. The model may or may not load the skill. If it
doesn't, the behavioural rules never enter the context — and the agent
ignores them.

This was the root cause of the 2026-06-20 incident: Tech Lead and other
senior agents ignored delegation rules, tried to do work themselves, and
complained about missing tools. The rules existed in skills, but the model
didn't load the skills.

## Decision

**Critical behavioural rules belong in instructions, not skills.**

Instructions with `applyTo: '**'` load **unconditionally** into every agent's
context. Skills load **on-demand**. If a rule is too important to leave to
on-demand loading, it must be in an instruction.

### Rule placement matrix

| Rule type | Where it lives | Why |
| --- | --- | --- |
| **Critical behavioural rules** (directness, autonomy, scope discipline, escalation, output contract) | **Instructions** (`applyTo: '**'`) | Must be in context always — too important for on-demand |
| **Domain-specific procedures** (task-breakdown, code-review workflow, troubleshooting steps) | **Skills** | Loaded when relevant — keeps context lean |
| **Agent-specific operating contract** (modes, routing table, hard rules) | **Agent body** | Always loaded as system prompt |
| **Coding standards, style, conventions** | **Instructions** (glob-scoped) | Applied per file type |

### Implementation

Created `gcw-agent-behavior.instructions.md` with `applyTo: '**'` — an
always-loaded summary of the critical rules from `gcw-senior-charter` and
`gcw-scope-discipline` skills. The skills remain the authoritative source; the
instruction is the always-loaded guarantee.

If a skill and this instruction overlap, the more specific rule wins within
its domain. If they conflict, the skill wins (it is more specific). The
instruction exists because skills load on-demand and may not be loaded when
needed — the rules here are too critical to leave to on-demand loading.

### What NOT to put in instructions

- **Large procedural workflows** — these belong in skills (forked context
  keeps the main conversation clean).
- **Domain-specific knowledge** (database tuning, frontend patterns) — skills
  load when relevant.
- **One-off task instructions** — use prompt files, not instructions.

## Consequences

- **Context size increases** — every agent now has the senior-behavior
  instruction in context. This is acceptable: the instruction is ~80 lines,
  and the rules are critical.
- **Skills remain authoritative** — the instruction is a summary, not a
  replacement. Skills still hold the full detail and are loaded when the model
  needs depth.
- **No more "ignored instructions"** — critical rules are guaranteed in
  context, regardless of model skill-loading decisions.
- **Maintenance** — when updating `gcw-senior-charter` or `gcw-scope-discipline`
  skills, also update `gcw-agent-behavior.instructions.md` to keep the summary
  in sync.

## Verification

```bash
# Confirm the instruction is installed and always-loaded
make verify
make health-check
ls ~/.copilot/instructions/gcw-agent-behavior.instructions.md
```

## References

- [VS Code Agent Skills docs](https://code.visualstudio.com/docs/copilot/customization/agent-skills) — progressive loading model
- `gcw-agent-behavior.instructions.md` — the always-loaded summary
- `gcw-senior-charter` skill — authoritative charter
- `gcw-scope-discipline` skill — authoritative scope rules
- ADR 0006 — tool naming (companion ADR)
