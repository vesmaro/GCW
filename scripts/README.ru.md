# Скрипты управления кастомизациями (GCW)

> **GCW**=**G**ithub **C**opilot **W**orkflow

[English](README.md) | **Русский**

<!-- NAVIGATION: START -->
**Навигация / Navigation**

- Проект
  - [Обзор проекта — Быстрый старт](../README.ru.md)
- Документация
  - [Быстрый старт — одностраничное руководство](../docs/ru/getting-started.md)
- Скрипты
  - [manage_customizations — установка/удаление](README.ru.md)

<!-- NAVIGATION: END -->

Этот файл описывает `manage_customizations.py` — утилиту для установки,
удаления и перечисления скилов и агентов из этого репозитория.

Основные возможности

- Показать доступные скилы и агенты: `list`
- Установить один скилл: `install-skill`(в`--target global` или в workspace)
- Установить один агент: `install-agent`
- Установить всё: `install-all`
- Удалить всё: `uninstall-all`

Быстрые примеры

```bash

# Показать содержимое репозитория (скилы и агенты)

python3 scripts/manage_customizations.py list

# Установить конкретный скилл глобально

python3 scripts/manage_customizations.py install-skill discovery-interview --target global

# Установить все примеры в пользовательскую папку

python3 scripts/manage_customizations.py install-all

# Запустить интерактивный режим (выбор из списка)

python3 scripts/manage_customizations.py interactive

# Через Makefile (в корне проекта)

make install-all

```

Настройки VS Code

Персональные скиллы в `~/.copilot/skills/<name>/SKILL.md` и агенты в
`~/.copilot/agents/.agent.md` обнаруживаются VS Code Copilot автоматически.
Менять `settings.json` для глобальной установки не требуется.

Файлы

- `manage_customizations.py` — основной скрипт
- `README.md` — англ. версия (оригинал)
- `README.ru.md` — этот файл (рус.)
