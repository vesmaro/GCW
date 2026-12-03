# Agent Skills — Quick Reference

**English** | [Русский](../ru/agent_skills.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — one-page quick start](getting-started.md)
  - [Agent Skills — quick reference](agent_skills.md)
  - [Custom Agents — reference](custom_agents.md)
  - [MCP Servers — quick guide](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)

<!-- NAVIGATION: END -->

## Overview

- Agent Skills are portable capability bundles that include a `SKILL.md` file

  plus optional scripts/resources. They let Copilot (and other agents) load
  task-specific instructions only when relevant.

## Key points

- File: `SKILL.md` — a Markdown file with YAML frontmatter (see example below).
- Discovery: VS Code discovers skills in workspace and user locations and via

  installed plugins.

- Loading: VS Code reads `name`and`description` first and loads details on demand.
- Forked context: set `context: fork` to run large skills in a separate subagent.

Common SKILL.md frontmatter fields

```yaml

---
name: webapp-testing
description: Run integration tests and summarize results
user-invocable: true
argument-hint: "[test-file]"
disable-model-invocation: false

## context: inline

```

## Storage locations (default)

- Workspace: `.github/skills/`,`.claude/skills/`,`.agents/skills/`
- User: `~/.copilot/skills/`,`~/.claude/skills/`,`~/.agents/skills/`
- You can add *additional, non-standard* locations via the `chat.agentSkillsLocations` setting. The default user and workspace paths listed above are auto-discovered and do not need to be added.

## Packaging and extensions

- To ship skills inside a VS Code extension, include them under

  `extension-root/skills/<name>/SKILL.md`and add a`contributes.chatSkills`
  entry in `package.json`pointing to the`SKILL.md` path.

## Authoritative links

- Agent Skills (VS Code): <https://code.visualstudio.com/docs/copilot/customization/agent-skills>
- Agent Skills spec: <https://agentskills.io/>
