# MCP Servers — Quick Guide

**English** | [Русский](../ru/mcp_servers.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — one-page quick start](getting-started.md)
  - [Agent Skills — quick reference](agent_skills.md)
  - [Custom Agents — reference](custom_agents.md)
  - [MCP Servers — quick guide](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)

<!-- NAVIGATION: END -->

## What is an MCP server

- MCP (Model Context Protocol) servers expose tools, resources, prompts, and

  interactive apps that a chat/agent can call. They are configured via
  `mcp.json` and can run locally or remotely.

## Workspace configuration

- Workspace `mcp.json`:`.vscode/mcp.json` — shareable via source control.
- User profile configuration: managed per VS Code profile for per-machine servers.

## Basic `mcp.json` schema

```json

{
  "servers": {
    "playwright": {
      "command": "npx",
      "args": ["-y", "@microsoft/mcp-server-playwright"]
    }
  }
}

```

## Security and sandboxing

- When starting a server, VS Code asks you to confirm trust. Only start

  servers you trust.

- On macOS/Linux you can enable sandboxing (`sandboxEnabled: true`) to limit

  filesystem and network access for local stdio servers.

## Useful links

- MCP docs (VS Code): <https://code.visualstudio.com/docs/copilot/customization/mcp-servers>
- Model Context Protocol: <https://modelcontextprotocol.io/>
