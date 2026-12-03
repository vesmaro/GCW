# MCP Servers — Краткое руководство

[English](../en/mcp_servers.md) | **Русский**

<!-- NAVIGATION: START -->

## Навигация / Navigation

- Документация
  - [Быстрый старт — одностраничное руководство](getting-started.md)
  - [Agent Skills — краткий справочник](agent_skills.md)
  - [Custom Agents — справочник](custom_agents.md)
  - [MCP Servers — краткое руководство](mcp_servers.md)
  - [Claude Integration — заметки](claude_integration.md)

<!-- NAVIGATION: END -->

## Что такое MCP-сервер

- MCP-серверы (Model Context Protocol) предоставляют инструменты, ресурсы,

  промпты и интерактивные приложения, которые чат/агент может вызывать.
  Они настраиваются через `mcp.json` и могут работать локально или удалённо.

## Конфигурация рабочей области

- `mcp.json`рабочей области:`.vscode/mcp.json` — можно хранить в системе

  контроля версий.

- Конфигурация пользовательского профиля: управляется отдельно для каждого

  профиля VS Code.

## Базовая схема `mcp.json`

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

## Безопасность и песочница

- При запуске сервера VS Code запрашивает подтверждение доверия.

  Запускайте только доверенные серверы.

- На macOS/Linux можно включить песочницу (`sandboxEnabled: true`), чтобы

  ограничить доступ к файловой системе и сети для локальных stdio-серверов.

## Полезные ссылки

- MCP docs (VS Code): <https://code.visualstudio.com/docs/copilot/customization/mcp-servers>
- Model Context Protocol: <https://modelcontextprotocol.io/>
