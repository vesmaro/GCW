# Agent Skills — Краткий справочник

[English](../en/agent_skills.md) | **Русский**

<!-- NAVIGATION: START -->

## Навигация / Navigation

- Документация
  - [Быстрый старт — одностраничное руководство](getting-started.md)
  - [Agent Skills — краткий справочник](agent_skills.md)
  - [Custom Agents — справочник](custom_agents.md)
  - [MCP Servers — краткое руководство](mcp_servers.md)
  - [Claude Integration — заметки](claude_integration.md)

<!-- NAVIGATION: END -->

## Обзор

- Agent Skills — это переносимые пакеты возможностей, включающие файл `SKILL.md`

  и опциональные скрипты/ресурсы. Они позволяют Copilot (и другим агентам)
  загружать инструкции для конкретных задач только когда это нужно.

## Ключевые моменты

- Файл: `SKILL.md` — Markdown-файл с YAML frontmatter (см. пример ниже).
- Обнаружение: VS Code находит скиллы в рабочей области, пользовательских папках

  и через установленные плагины.

- Загрузка: VS Code сначала читает `name`и`description`, детали загружаются

  по требованию.

- Forked context: установите `context: fork`, чтобы запускать большие скиллы

  в отдельном подагенте.

## Распространённые поля frontmatter SKILL.md

```yaml

---
name: webapp-testing
description: Запуск интеграционных тестов и сводка результатов
user-invocable: true
argument-hint: "[test-file]"
disable-model-invocation: false

## context: inline

```

## Расположение (по умолчанию)

- Рабочая область: `.github/skills/`,`.claude/skills/`,`.agents/skills/`
- Пользовательский профиль: `~/.copilot/skills/`,`~/.claude/skills/`,`~/.agents/skills/`
- Можно добавить *дополнительные, нестандартные* пути через настройку `chat.agentSkillsLocations`. Стандартные пути (выше) обнаруживаются автоматически и добавлять их не нужно.

## Упаковка и расширения

- Чтобы поставлять скиллы внутри расширения VS Code, разместите их в

  `extension-root/skills/<name>/SKILL.md`и добавьте`contributes.chatSkills`
  в `package.json`, указывающий на путь`SKILL.md`.

## Полезные ссылки

- Agent Skills (VS Code): <https://code.visualstudio.com/docs/copilot/customization/agent-skills>
- Спецификация Agent Skills: <https://agentskills.io/>
