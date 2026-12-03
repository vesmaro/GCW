# Claude Integration Notes

**English** | [Русский](../ru/claude_integration.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — one-page quick start](getting-started.md)
  - [Agent Skills — quick reference](agent_skills.md)
  - [Custom Agents — reference](custom_agents.md)
  - [MCP Servers — quick guide](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)

<!-- NAVIGATION: END -->

## Compatibility

- VS Code supports Claude-style files in `.claude/skills/` and

  `.claude/agents/` so many Claude Code skill repositories can be used
  with minimal changes.

## Recommendations for using Claude skills with Copilot/VS Code

1. Try dropping the Claude skill folder into `.claude/skills/` in your workspace

   or `~/.claude/skills/` for user-level access.

1. If a skill uses Claude-specific frontmatter or tools, convert fields to the

   Agent Skills standard (`SKILL.md`) or provide an adapter.

1. If the skill depends on a third-party provider, ensure proper API keys and

   any required MCP servers or extension integrations are configured.

## Examples and resources

- Anthropic skills repo: <https://github.com/anthropics/skills>
- Claude sub-agent format: <https://code.claude.com/docs/en/sub-agents>
