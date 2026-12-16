# Глобальные инструкции — справочник и каталог

[English](../en/instructions.md) | **Русский**

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Документация
  - [Быстрый старт — установка за одну страницу](getting-started.md)
  - [Skills агентов — краткий справочник](agent_skills.md)
  - [Кастомные агенты — справочник](custom_agents.md)
  - [MCP-серверы — краткий гайд](mcp_servers.md)
  - [Протокол маршрутизации](routing-protocol.md)
  - [Профили инструментов](tool-profiles.md)
  - [Уровни моделей](model-tiers.md)
  - **[Глобальные инструкции — эта страница](instructions.md)**

<!-- NAVIGATION: END -->

---

## Что такое глобальные инструкции?

Глобальные инструкции (файлы `.instructions.md` в `.github/instructions/` или
`~/.copilot/instructions/`) — это **always-loaded правила**, которые применяются
к каждому агенту в каждой сессии. В отличие от skills (загружаются по требованию)
и body агента (загружается per-agent), инструкции — это **базовый поведенческий
контракт**: правила, которым агент следует ещё до чтения своего body или skill.

### Инструкция vs Skill vs Body агента

| Слой | Область | Когда загружается | Пример |
|---|---|---|---|
| **Глобальная инструкция** (`*.instructions.md`) | Все агенты, все сессии | Всегда (если `applyTo: '**'`) | `destructive-actions.instructions.md` — не удалять без подтверждения |
| **Body агента** (`.agent.md`) | Один агент | Per-agent, при вызове | `tech-lead.agent.md` — routing table, делегирование |
| **Skill** (`SKILL.md`) | Одна capability, по требованию | Когда агент на неё ссылается | `clarifying-questions` — максимум 2 вопроса с дефолтами |

### Контракт frontmatter

Каждый файл инструкции имеет YAML frontmatter:

```yaml
---
applyTo: '**'              # glob-паттерн — '**' = все файлы/агенты
description: однострочное описание для списка инструкций
---
```

- `applyTo: '**'` — применяется ко всем файлам во всех сессиях (частый кейс).
- `applyTo: 'src/**/*.py'` — ограничивает инструкцию Python-файлами.
- `description` виден в picker'е инструкций VS Code.

---

## Каталог — 34 инструкции, сгруппированных по домену

### 🧭 Поведение и автономия

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`gcw-agent-behavior`](../../.github/instructions/gcw-agent-behavior.instructions.md) | Базовый поведенческий контракт: прямолинейность, автономия, критическое мышление, scope discipline, output contract | Рекомендация первой фразой, обоснование вторым — не прятать «но» через три абзаца |
| [`gcw-agent-behavior`](../../.github/instructions/gcw-agent-behavior.instructions.md) | Поведенческое ядро senior-агентов (always-loaded компаньон к skill `gcw-senior-charter`) | Senior может задавать неограниченные уточняющие вопросы — но только по существенным осям |
| [`scope-discipline`](../../.github/instructions/scope-discipline.instructions.md) | Оставайся в своей специализации; вне scope — маршрутизируй, не импровизируй | Три шага: in-scope / adjacent / out-of-scope → routing block |

### 💬 Коммуникация и стиль

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`communication-language`](../../.github/instructions/communication-language.instructions.md) | На каком языке отвечать, коммитить, комментировать | Отвечать на языке пользователя; коммиты на английском; TODO в конце ответа |
| [`response-style`](../../.github/instructions/response-style.instructions.md) | Как формируется prose: чистый язык, короткие блоки, таблицы/диаграммы, без воды, без усечения | Conclusion-first; визуальный layout `## ✅ / ⏳ / 🎯 / 📌 Итог` обязателен для user-facing работы |
| [`inter-session-communication`](../../.github/instructions/inter-session-communication.instructions.md) | Сообщения между app-сессиями одной машины: адресация discovery-first, конверт `[from→to \| kind]`, семантика доставки, внутрипроектное застолбление, жизненный цикл заспавненных, само-ротация, кросс-проектный гейт | Одно сообщение = одно решение, доказательства ссылками; дубликаты запрещены — сначала хвост ReadSession; кросс-проектная отправка только по слову владельца либо после его подтверждения (CR-058); само-ротация по измеримым бэндам CR-062, вставка владельцем = фоллбек |

### 🛡️ Безопасность и деструктивные операции

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`destructive-actions`](../../.github/instructions/destructive-actions.instructions.md) | Явное подтверждение для необратимых изменений состояния | Остановись до выполнения; предложи безопасную альтернативу; залогируй после |
| [`sensitive-data`](../../.github/instructions/sensitive-data.instructions.md) | Предотвратить утечку секретов в код, доки, коммиты, логи | Никогда не echo секреты; заменяй на `<REDACTED>`; предлагай ротацию |
| [`secrets-in-text`](../../.github/instructions/secrets-in-text.instructions.md) | Работа с секретами, уже попавшими в текст: цитаты, ссылки, сверка, маркеры маскирования, триаж утечек | Ссылка вместо значения; сверка по отпечатку; маркер `[MASKED]` не восстанавливать; стоп → локализация → доклад |
| [`context-safety`](../../.github/instructions/context-safety.instructions.md) | Защитить память и контекст между сессиями; проактивная компакция | Не удалять память без разрешения; компакция при ~80-85% нагрузки |

### 📝 Качество и валидация

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`lint-and-validate`](../../.github/instructions/lint-and-validate.instructions.md) | Находки линтеров/форматтеров/type-checkers нужно ИСПРАВЛЯТЬ, не подавлять | Подавление — только для подтверждённого false positive с комментарием + issue-ссылкой |
| [`ml-engineering`](../../.github/instructions/ml-engineering.instructions.md) | ML-артефактные пути (**path-scoped**: `datasets/`, `training/`, `evals/` — первая инструкция в репо без `applyTo: '**'`) | Два гейта: QA данных до обучения, eval до serving; unknown license = deny |
| [`git-workflow`](../../.github/instructions/git-workflow.instructions.md) | Ветвление, версионирование, релизы, хотфиксы, теги, branch protection | Ничего не попадает в `main` без reviewed PR; Conventional Commits на английском |

### 🧠 Контекст и память

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`context-hygiene`](../../.github/instructions/context-hygiene.instructions.md) | RLM-вдохновлено: предотвращение context rot, goal drift, context pollution | Не читать файлы >500 строк; переформулировать цель каждый шаг; только структурированные результаты |
| [`token-economics`](../../.github/instructions/token-economics.instructions.md) | Почему token efficiency важна — конкретная экономика | Recall перед чтением; search перед решением; extract, не dump |

### 🏛️ Управление и процесс

| Инструкция | Назначение | Ключевое правило |
|---|---|---|
| [`architectural-committee`](../../.github/instructions/architectural-committee.instructions.md) | Совещательный орган для архитектурных решений; производит protocol + contract + ADR | Созывать для переписываний ядра, новых подсистем безопасности, кросс-репозиторных контрактов — не для рутины |
| [`ml-methodology-committee`](../../.github/instructions/ml-methodology-committee.instructions.md) | ML-методологический комитет (MLC) — высший совет направления ML по методологиям, данным, тестам, метрикам; канонизирует стандарты ML-STD | Созывать ТОЛЬКО по пяти фиксированным триггерам (eval-поверхность, метрика/допуск, рецепт данных, прег/методология, пост-мортем после каждого REJECT/ABORT) — ратифицированные пороги задним числом не переписывает |
| [`docs-sync-runtime`](../../.github/instructions/docs-sync-runtime.instructions.md) | Автоматическая пост-slice синхронизация документации через docs-writer | Slice завершён только если доки обновлены + sensitive-data check прошёл |

---

## Приоритет правил — когда инструкции конфликтуют

Инструкции композируют; они редко конфликтуют. Когда два кажутся
конфликтующими, **более специфичное правило выигрывает в своём домене**:

```mermaid
flowchart TD
    A[Прямолинейность / критическое мышление<br/>безопасность + качество первыми] --> B[Деструктивные действия<br/>подтверждение для необратимых ops]
    B --> C[Автономное исполнение<br/>действуй когда уверен]
    C --> D[Scope discipline<br/>оставайся в своей lane]
    D --> E[Структурированный отчёт<br/>прозрачность]
    E --> F[Непрерывное улучшение<br/>оптимизация после исполнения]
```

| Приоритет | Правило | Источник |
|---|---|---|
| 1 (высший) | Безопасность и качество | `destructive-actions`, `sensitive-data`, `secrets-in-text`, `lint-and-validate` |
| 2 | Подтверждение необратимых действий | `destructive-actions` §"Required behavior" |
| 3 | Автономное исполнение | `gcw-agent-behavior` #2 |
| 4 | Scope discipline | `scope-discipline`, `gcw-agent-behavior` #8 |
| 5 | Структурированный отчёт | `response-style`, `gcw-agent-behavior` #10 |
| 6 | Непрерывное улучшение | `gcw-agent-behavior` #9 |

### Переопределения per-domain

Более специфичная инструкция (per-plugin, per-skill, per-agent) переопределяет
глобальный дефолт **в своём домене**. Пример: если skill docs-sync требует
русские доки, это выигрывает у `communication-language` «отвечать на языке
пользователя» в домене доков — но не в других местах.

---

## Авторинг инструкций

Для создания/редактирования файла инструкции применяй skill
`instruction-authoring`. Ключевые правила:

- **Frontmatter**: `applyTo` (glob) + `description` (одна строка, ≤1024 символа).
- **Body**: билингвная структура (RU intro + EN body, или наоборот) с
  `> **RU:**` / `> **EN:**` blockquote-саммари.
- **Scope**: `applyTo: '**'` = все файлы; `applyTo: 'src/**/*.py'` = scoped.
- **Без динамического контента**: без `{{date}}`, `{{session_id}}` в body —
  инструкции должны быть prefix-stable для KV-кэша (per `context-hygiene` §6).

### Включение / отключение инструкции

- **Отключить**: переименовать в `*.instructions.md.disabled` — VS Code пропустит.
- **Включить обратно**: убрать суффикс `.disabled`.
- **Сузить scope**: объявить более специфичную инструкцию с более узким
  `applyTo` glob — более специфичная выигрывает в своём домене.

---

## Установка

Глобальные инструкции живут в `.github/instructions/` (repo-level) и
`~/.copilot/instructions/` (user-level, устанавливаются через
`manage_customizations.py`).

```bash
# Установить все инструкции + агенты + skills в ~/.copilot/
python scripts/manage_customizations.py install-all

# Верифицировать все инструкции
python scripts/manage_customizations.py verify
```

После установки — reload VS Code (`Ctrl+Shift+P → Reload Window`), чтобы
picker инструкций подхватил изменения.

---

## Смотрите также

- [Skills агентов](agent_skills.md) — on-demand capability bundles
- [Кастомные агенты](custom_agents.md) — body агентов (`.agent.md`)
- [Протокол маршрутизации](routing-protocol.md) — как агенты делегируют друг другу
- [Профили инструментов](tool-profiles.md) — как `tool_profile:` разрешается в tools list
- [Уровни моделей](model-tiers.md) — как `model_tier:` разрешается в model array
