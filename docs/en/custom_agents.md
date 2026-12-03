# Custom Agents — Reference

**English** | [Русский](../ru/custom_agents.md)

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

- Custom agents define reusable personas/roles for chat and agent sessions. A

  custom agent is a Markdown file with YAML frontmatter and is stored as
  `.agent.md` (workspace) or in the user profile.

## Common frontmatter fields

- `name` — optional; if omitted the filename is used.
- `description` — short text shown as input placeholder.
- `tools` — list of tools or tool sets (built-in, extension-provided, or MCP). **Naming conventions differ per source** — see [ADR 0006](adr/0006-vscode-chat-tool-naming.md): built-in toolsets use canonical short names (`read`, `execute`, `web`, `todos`, …); extension tools use the bare `toolReferenceName` from each extension's `package.json` (`configurePythonEnvironment`, `containerToolsConfig`, …); MCP tools use the `<server>/*` wildcard form. Mixing these silently breaks tool grants.
- `agents`— list of subagents allowed (or`*` for all). GCW convention (issue #50): each entry MUST be the target agent's exact `name:` value (e.g. `"GCW: Tech Lead"`) — the runtime matches the invoked `agentName` against `name:`, not the filename stem; a filename slug fails at dispatch with "Requested agent 'X' is not allowed by the current agent".
- `model` — preferred model or prioritized list.
- `user-invocable`/`disable-model-invocation` — control visibility and invocations.
- `mcp-servers` — array of MCP server config names to enable for this agent.
- `handoffs` — suggested next-agent handoffs (label + agent + optional prompt). Optional; as of 0.5.0 no GCW agent declares it (handoff pin buttons removed globally; agents route via `runSubagent` / A2A).

Behavior constraints now come from instruction files (for example,
`.github/instructions/*.instructions.md`) with`applyTo` frontmatter. Legacy
`rules` frontmatter in agent files is unsupported by this repository verifier.

## Locations (default)

- Workspace: `.github/agents/`(VS Code detects`.agent.md` files)
- User: `~/.copilot/agents/` or user profile data folder

## Example frontmatter

```yaml

---
name: planner
description: Generate a structured implementation plan
tools: ['search', 'file']
agents: ['implementation']
model: GPT-5 (copilot)
handoffs:

  - label: Start Implementation

    agent: implementation

## prompt: Now implement the plan above

```

## Known upstream issues (VS Code Copilot Chat)

These are upstream Copilot Chat behaviours, not GCW bugs — GCW works
around them; we cannot fix them:

- **Manual tool toggles reset after every follow-up message.** Official
  documented limitation ("Tool selections reset after each follow-up
  message", Microsoft Learn custom-agents docs). GCW mitigation: every
  agent's `tools:` array is resolved from its `tool_profile:` at install
  time, so the agent always starts with its full toolbox — manual
  per-message toggles should be unnecessary.
- **Selected agent resets.** The picked agent drops on extension
  auto-update and on agent-registry rescans
  (microsoft/vscode-copilot-release#306285, #321819 — the latter reports
  a reset every 10–15 minutes). GCW mitigation: the installer is
  no-churn — `install-all` skips writing files whose content is already
  identical (mtime-stable), so reinstalls do not trigger registry
  rescans, and its orphan purge only removes files GCW itself
  installed (manifest-tracked); foreign agents are reported and left
  untouched.
- **Owner guide while the upstream issues are open:** pin the Copilot
  Chat extension version (Extensions view → gear on the extension →
  "Install Another Version…" / enable "Ignore Updates") and re-pick the
  agent after a deliberate extension update.
- **Need a specialist to get a tool? Request a profile change — do not
  toggle tools by hand.** Hand-toggled tools die on the next message
  (see above); a profile grant in `tool-profiles.yaml` is permanent and
  lands with the consuming agent body in the same change.
- **Dead `model:` ids cause picker stalls.** If an agent frontmatter
  names a model that the picker does not have, VS Code silently falls
  back to the current picker selection. GCW agents declare `model_tier:`
  resolved from `models.yaml`; if a named model disappears from the
  picker (provider lineup changes), fix the catalog via `GCW: Model
  Manager`, not the agent files.

## Reference

- Custom agents (VS Code): <https://code.visualstudio.com/docs/copilot/customization/custom-agents>
