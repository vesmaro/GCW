# Быстрый старт (GCW)

> **GCW**=**G**eneral **C**oding **W**orkflow

[English](../en/getting-started.md) | **Русский**

<!-- NAVIGATION: START -->

## Навигация / Navigation

- Документация
  - [Быстрый старт - одностраничное руководство](getting-started.md)
  - [Agent Skills - краткий справочник](agent_skills.md)
  - [Custom Agents - справочник](custom_agents.md)
  - [Организация агентов - департаменты, отделы, группы](org-structure.md)
  - [MCP Servers - краткое руководство](mcp_servers.md)
  - [Claude Integration - заметки](claude_integration.md)

<!-- NAVIGATION: END -->

Краткое руководство по использованию кастомизаций **GCW**.

---

## Что это

Репозиторий с plugin-first моделью кастомизаций для кодинг-харнесов
(VS Code Copilot, zcode, pi).
Плагины GCW объединяют skills, agents и опционально prompts/templates/instructions.

---

## Быстрый старт (рекомендуется)

Установить все плагины GCW и глобальные инструкции в пользовательский профиль:

```bash

make install-all
make install-instructions

```

Или установить один плагин:

```bash

make install-plugin PLUGIN=gcw-docs

```

Эквивалент через Python:

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target global

```

---

## Основные плагины

- `gcw-executor` - дисциплинированный workflow выполнения
- `gcw-research` - workflow исследования с опорой на доказательства
- `gcw-code-review` - многопроходный workflow code review
- `gcw-troubleshoot` - диагностика по гипотезам
- `gcw-docs` - workflow документации и синхронизации
- `gcw-vesma` - скиллы работы с контекстом памяти (compaction/compression); агенты-кураторы возит Vesma integration pack (`vesma integration setup`)
- `gcw-session` - lifecycle сессий (bootstrap/checkpoint/handoff)

---

## Что ставится глобально

| Компонент | Путь | | --- | --- | | Skills | `~/.copilot/skills/<name>/`| | Agents |`~/.copilot/agents/`| | Глобальные инструкции |`~/.copilot/instructions/`| | Вспомогательные файлы плагинов |`~/.copilot/plugins/<plugin>/...`| | Prompt-файлы плагинов |`~/.copilot/prompts/*.prompt.md`| | Реестр установленных плагинов |`~/.copilot/installed-plugins/_local/<plugin>/plugin.json` |

## Повседневные команды

```bash

make list
make list-installed
make verify

```

Установка:

```bash

make install-plugin PLUGIN=gcw-session
make install-skill SKILL=webapp-testing
make install-agent AGENT=docs-writer
make install-instructions

```

---

## Установка в workspace

Чтобы устанавливать в репозиторий, а не в пользовательский профиль:

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs \
  --target workspace --workspace-path /path/to/repo

```

---

## Опциональный профиль проекта

Для более точного stack-aware роутинга создайте файл в корне:

```bash

cp templates/PROJECT*PROFILE.template.md PROJECT*PROFILE.md

```

Поддерживайте файл кратким и обновляйте при изменении архитектуры или delivery-ограничений.

---

## Шпаргалка по Makefile

| Цель | Назначение | | --- | --- | | `make install-all`| Установить все skills + agents | |`make install-instructions`| Установить глобальные инструкции | |`make install-plugin PLUGIN=name`| Установить один плагин | |`make uninstall-plugin PLUGIN=name`| Удалить один плагин | |`make verify`| Проверить целостность репозитория | |`make test`| Запустить тесты | |`make verify-log`| Сохранить verify-лог в`artifacts/verify.txt`| |`make test-log`| Сохранить test-лог в`artifacts/test.txt` |

## Решение проблем

## VS Code не видит skills/agents

Перезагрузите окно VS Code и проверьте содержимое `~/.copilot/`.

## При установке плагина ошибка missing skill/agent

Запустите `make verify` для валидации nested-структуры и plugin manifests.

## Где смотреть логи verify/test

Используйте `make verify-log`и`make test-log`. Логи сохраняются в`artifacts/`.

## Авторитетные источники

- [Обзор кастомизации VS Code](https://code.visualstudio.com/docs/copilot/customization/overview)
- [Agent skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills)
- [Custom agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
- [Custom instructions](https://code.visualstudio.com/docs/copilot/customization/custom-instructions)
- [MCP-серверы](https://code.visualstudio.com/docs/copilot/customization/mcp-servers)
- [Документация GitHub Copilot](https://docs.github.com/en/copilot)
- [Repository instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions) · [Personal](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-personal-instructions) · [Organization](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-organization-instructions)
