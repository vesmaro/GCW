# Claude Integration — Заметки

[English](../en/claude_integration.md) | **Русский**

<!-- NAVIGATION: START -->

## Навигация / Navigation

- Документация
  - [Быстрый старт — одностраничное руководство](getting-started.md)
  - [Agent Skills — краткий справочник](agent_skills.md)
  - [Custom Agents — справочник](custom_agents.md)
  - [MCP Servers — краткое руководство](mcp_servers.md)
  - [Claude Integration — заметки](claude_integration.md)

<!-- NAVIGATION: END -->

## Совместимость

- VS Code поддерживает файлы в стиле Claude в `.claude/skills/` и

  `.claude/agents/`, поэтому многие репозитории скиллов Claude Code можно
  использовать с минимальными изменениями.

## Рекомендации по использованию Claude-скиллов с Copilot/VS Code

1. Попробуйте скопировать папку Claude-скилла в `.claude/skills/` вашей

   рабочей области или `~/.claude/skills/` для доступа на уровне пользователя.

1. Если скилл использует специфичный для Claude frontmatter или инструменты,

   конвертируйте поля в стандарт Agent Skills (`SKILL.md`) или создайте адаптер.

1. Если скилл зависит от стороннего провайдера, убедитесь что API-ключи и

   необходимые MCP-серверы или интеграции расширений настроены.

## Примеры и ресурсы

- Репозиторий скиллов Anthropic: <https://github.com/anthropics/skills>
- Формат sub-agent Claude: <https://code.claude.com/docs/en/sub-agents>
