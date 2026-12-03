# Prompts vs Skills vs Agents vs Instructions

> **GCW**=**G**ithub **C**opilot **W**orkflow

Quick reference for the customization layers used in this repository.

## Layers

| Layer | File format | Purpose | Used in GCW | | --- | --- | --- | --- | | Prompts | `.prompt.md`| User-invoked workflow entry points | Yes | | Skills |`SKILL.md`| Reusable capability/workflow units | Yes | | Agents |`.agent.md`| Tool-aware role definitions + delegation | Yes | | Instructions |`.instructions.md`with`applyTo` | Always/path-scoped behavior constraints | Yes |

## How GCW uses them

- Prompts: global slash entry points (`/gcw-*`) for explicit workflow start.
- Skills: atomic and umbrella workflows packaged by plugin.
- Agents: orchestrators and workers with model/tool policy.
- Instructions: global and scoped behavior rules, validated from `.github/instructions/`.

## Decision tree

Need a user-visible command shortcut?
  -> Prompt (`.prompt.md`)

Need reusable task logic?
  -> Skill (`SKILL.md`)

Need role orchestration with tools/subagents?
  -> Agent (`.agent.md`)

Need always-on or path-scoped constraints?
  -> Instruction (`.instructions.md`+`applyTo`)

## Notes

Legacy `.github/rules/`and agent`rules:` frontmatter are no longer used in GCW.
