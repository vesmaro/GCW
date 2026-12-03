---
name: mcp-builder
description: (GCW) Guide and generator for creating Model Context Protocol (MCP) servers to expose your APIs, databases, and tools to agents.
user-invocable: true

argument-hint: "[target system: postgres | notion | stripe]"

---

# MCP Builder

Purpose

- Scaffold a minimal MCP server and example `mcp.json` configuration so agents

  can call your internal APIs, databases, or SaaS services safely and
  reproducibly.

How to use

1. Run: `/mcp-builder create postgres list-users` and answer prompts about

   connection strings and the actions you want exported.

1. The skill returns a scaffold (Node or Python) that implements the requested

   endpoints and an example `mcp.json`entry to add to`.vscode/mcp.json`.

1. Review, secure credentials (use input variables or env files), and start

   the server. Approve trust in VS Code when prompted.

Security

- Never hard-code secrets in generated files. Use input variables and

  environment variables. Enable sandboxing for local stdio servers where
  available.

Example files generated

- `server/` — minimal stdio/http MCP server scaffold
- `.vscode/mcp.json` snippet
