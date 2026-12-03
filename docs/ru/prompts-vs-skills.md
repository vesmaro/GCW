# Prompts, Skills, Agents и Instructions

> **GCW**=**G**ithub **C**opilot **W**orkflow

Краткий справочник по слоям кастомизации, которые используются в этом репозитории.

## Слои

| Слой | Формат файла | Назначение | Используется в GCW | | --- | --- | --- | --- | | Prompts | `.prompt.md`| Пользовательские точки входа в workflow | Да | | Skills |`SKILL.md`| Переиспользуемые capability/workflow блоки | Да | | Agents |`.agent.md`| Роли с инструментами и делегированием | Да | | Instructions |`.instructions.md`с`applyTo` | Глобальные/путь-специфичные ограничения поведения | Да |

## Как это использует GCW

- Prompts: глобальные slash-точки входа (`/gcw-*`) для явного запуска workflow.
- Skills: атомарные и umbrella workflow внутри плагинов.
- Agents: orchestrator/worker роли с политикой tools/model.
- Instructions: глобальные и scoped правила поведения из `.github/instructions/`.

## Быстрый выбор

Нужен пользовательский shortcut-командой?
  -> Prompt (`.prompt.md`)

Нужна переиспользуемая логика задачи?
  -> Skill (`SKILL.md`)

Нужна оркестрация роли с tools/subagents?
  -> Agent (`.agent.md`)

Нужны always-on или path-scoped ограничения?
  -> Instruction (`.instructions.md`+`applyTo`)

## Примечание

Legacy `.github/rules/`и поле`rules:` в frontmatter агентов в GCW больше не используются.
