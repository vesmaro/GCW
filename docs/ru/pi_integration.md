# Интеграция с Pi

[English](../en/pi_integration.md) | **Русский**

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — быстрый старт](getting-started.md)
  - [Agent Skills — краткая справка](agent_skills.md)
  - [Custom Agents — справочник](custom_agents.md)
  - [MCP Servers — краткое руководство](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)
  - [Интеграция с ZCode](zcode_integration.md)
  - [Интеграция с Pi](pi_integration.md)

<!-- NAVIGATION: END -->

GCW умеет разворачивать полный набор агентов и скиллов в **Pi**
(`pi-coding-agent` + `pi-subagents`) — один канонический репозиторий кормит
VS Code Copilot (`make install-all`), zcode (`make install-zcode`) и Pi
(инсталлятор-движок GCW: `python3 -m installer install all --profile pi`).

Pi обнаруживает пользовательских агентов из `~/.agents/*.md` (рекурсивно;
каталог скиллов исключён), а пользовательские скиллы — из
`~/.agents/skills/<name>/SKILL.md`. Мост GCW → Pi транслирует ассеты
плагинов Copilot в эту раскладку.

## Что разворачивается

| Источник GCW | Цель в Pi | Трансляция |
|---|---|---|
| `plugins/*/agents/*.agent.md` (40) | `~/.agents/gcw-*.md` | frontmatter пересобирается под Pi (`name`, `aliases`, `tools`, `thinking`, `skills`); тело переводится (`@GCW: Senior X`→`gcw-senior-x`, `send_a2a`/`load_context`→`contact_supervisor`); `systemPromptMode: replace` |
| `plugins/<p>/skills/<name>/` (123 зеркалится) | `~/.agents/skills/<name>/` | рендерится на install-шаге pi-профилем движка; записи из `exclusions.txt` пропускаются (нативный скилл Pi приоритетнее) |

Мост **не модифицирует** существующие плагины GCW Copilot — это слой
трансляции/установки рядом с ними. С декоммита Ф3 (hub-architecture)
сгенерированные Pi-копии **не коммитятся**: `integrations/pi/agents/`,
`integrations/pi/skills/` и `manifest.json` удалены из git, а движок
рендерит Pi-форму на install-шаге прямо из источника.
`integrations/pi/build-bridge.py` остаётся в репо как библиотека
трансляций (pi-профиль движка импортирует её функции) и как оракул
свежего рендера.

### Трансляция frontmatter

| GCW (Copilot) | Pi (pi-subagents) | Примечания |
|---|---|---|
| `name: "GCW: X"` | `name: gcw-x` (slug) | отображаемое имя сохраняется как `aliases` |
| `model_tier` | `thinking` | flagship/strong-coding → `high`; fast/cheap → `low`; `model` не задаётся (наследует проектный дефолт Pi) |
| `tool_profile` | `tools` (строгий allowlist) | orchestrator → +`subagent`, `contact_supervisor` |
| `user-invocable: true` | (по умолчанию) | агенты Pi invocable по умолчанию |
| `tier` | — | прямого эквивалента нет |
| тело: `@GCW: Senior X` | `gcw-senior-x` | цели роутинга мапятся на Pi-слаги |
| тело: `send_a2a`/`load_context` | `contact_supervisor` | Copilot A2A MCP → канал супервизора Pi |
| `skills` (plugin.json) | `skills:` frontmatter | скиллы плагина прикрепляются к каждому агенту |

### Трансляция tool-профилей

Значения Copilot `tool_profile` разворачиваются в строгий Pi `tools`
allowlist. Агенты типа orchestrator дополнительно получают `subagent` +
`contact_supervisor` поверх базового набора; агенты типа worker получают
read/edit-инструменты согласно профилю. Copilot-только инструменты без
Pi-эквивалента исключаются из конкретного списка.

## Установка

Поддерживаемый путь — инсталлятор-движок GCW (с декоммита Ф3 pi-деплой
только движковый):

```bash
python3 -m installer install all --profile pi [--agents-dir D] [--agent-dir D] [--dry-run]
# или эквивалентно (install.sh при отсутствии легаси-источников
# бутстрапится к движку):
make pi-install [PI_AGENTS_DIR=dir] [PI_AGENT_DIR=dir]
```

Движок рендерит агентов и скиллы из источника, разворачивает их, ведёт
реестр владения + `gcw.lock` и пишет канон-ядро. Целевой каталог
переопределяется через `PI_AGENTS_DIR=/путь` (env или флаг):

```bash
PI_AGENTS_DIR=/путь/к/.agents python3 -m installer install all --profile pi
```

Легаси-обёртки (`integrations/pi/install.sh` и make-таргеты) доживают до
удаления в Ф4:

```bash
make pi-install                       # тонкий бутстрап -> движок (см. выше)
make pi-uninstall                     # легаси-uninstall (работает по installed.json)
make pi-list                          # легаси-листинг (работает по installed.json)
make pi-connect-project PROJECT=path  # мост AGENTS.md проекта (без изменений)
make pi-render-check                  # [Ф3] оракул рендера: свежий бридж-рендер == движковый
make pi-build / pi-verify / pi-clean / pi-link   # легаси-таргеты, ожидают удаления в Ф4
```

`--link` (режим симлинков) после декоммита отказывает: это легаси-режим
без движкового эквивалента (dev=link появится в Ф4). Легаси
uninstall/list продолжают работать — они оперируют закоммиченной записью
`installed.json` и никогда не трогают рендер-конвейер.

## Проверка в Pi

```text
subagent({ action: "list" })          # GCW-агенты появляются в "User agents" как gcw-*
subagent({ agent: "gcw-git-workflow-specialist", task: "..." })
```

Все 46 `gcw-*` агентов должны появиться в списке `subagent`.

## Известные ограничения

- Скиллы/агенты GCW ссылаются на `.github/instructions/*.instructions.md`
  (файлы инструкций Copilot). Они не пакуются в Pi; ссылки остаются в
  телах агентов как документация, но не автозагружаются в Pi.
- Цепочка A2A-восстановления (`send_a2a`/`load_context`/`get_chain_status`)
  мапится на одноканальную модель `contact_supervisor` Pi. Многохоповые
  A2A-цепочки не сохраняются; таблицы роутинга переписываются на Pi-слаги,
  так что делегирование работает через инструмент `subagent`.
- `model_tier` мапится только на уровень `thinking`; конкретная модель
  наследуется из проектного дефолта Pi (`~/.pi/agent/settings.json`).
- `integrations/pi/exclusions.txt` пуст: после передачи harness-слоя
  памяти (2026-10-01) GCW не поставляет скиллы памяти — канон памяти возит
  Vesma integration pack (`vesma integration setup`). Скилл GCW, имя которого
  конфликтует с установленным нативным скиллом Pi, добавляется в этот файл и
  пропускается; нативный скилл приоритетнее.

## Источник истины

Исходники агентов и скиллов остаются в этом репо (`plugins/`,
`skills-canonical/`). С декоммита Ф3 ничего сгенерированного не
коммитится: движок рендерит Pi-форму на install-шаге, а честность
конвейера доказывает оракул рендера — `make pi-render-check` (и pi-гейт
релизного префлайта) побайтно сверяет СВЕЖИЙ рендер легаси-бриджа с
движковым рендером; любой дрейф — класс finding-A (регресс рендера) и
красит гейт. Докоммитная практика «`integrations/pi/agents/` +
`integrations/pi/skills/` + `manifest.json` коммитятся для ревью»
выведена из употребления — не возвращайте сгенерированные копии в git;
правьте плагины GCW и запускайте движковую установку.
