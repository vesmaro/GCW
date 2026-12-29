# Протокол маршрутизации

GCW IT-Команда использует **маршрутизацию через Chief of Staff**, чтобы каждый senior-агент оставался в рамках своей
специализации. Chief of Staff — точка входа по умолчанию: он может либо **invoke** (вызвать нужного специалиста как
subagent и вернуть его отчёт), либо **advise** (просто посоветовать, кого звать). Кроме того, отдельные seniors
делегируют друг другу напрямую, когда работа явно пересекает доменную границу.

## Зачем

Специалист, отвечающий на всё, превращается в дженералиста с неподходящим инструментарием и неверным cascade'ом скиллов.
Ломаются предположения `model*tier`/`tool*profile`:`senior-reviewer`не настроен на модификацию файлов,`senior-writer`
— на `terminal`. Явная маршрутизация удерживает специализацию честной и держит каждый вызов на правильной модели +
наборе инструментов.

## Роли в протоколе

| Роль | Кто | Назначение | | ------ | ----- | ------------ | | **Chief of Staff** | `GCW: Chief of Staff`(`gcw-concierge`) | Hub верхнего уровня.`model*tier: fast`,`tool*profile: senior-reviewer`+ инструмент`agent`. Режим по умолчанию — **invoke**: вызывает выбранного senior'а как subagent и пересылает отчёт. Опциональный режим — **advise**: только рекомендует, кого вызвать. | | **Инженерный hub**|`GCW: Tech Lead`| Hub второго уровня для инженерных задач. Владеет декомпозицией задач и распределяет их между downstream senior'ами (system, frontend, design-studio, dba, qa, security, sre, code-reviewer, troubleshooter, tech-writer, executor).`tool_profile: orchestrator-verify` — без `edit`/`browser`; оркестратор + проверки качества (verify/test/git). | |**Senior-агенты**| User-invocable seniors | Каждый владеет доменом. В рамках scope — полная работа. Вне scope — либо рекомендация через Chief of Staff, либо прямой hand-off к peer'у (см. матрицу ниже). | |**Workers** | Внутренние subagent'ы (`cr-*`,`ts-*`,`research-*`, …) | Не вызываются пользователем напрямую. Только через своего оркестратора. |

## Режимы диспатча

Существует **четыре** режима диспатча. Senior, у которого в руках задача,
выбирает режим по контексту — ни один из них не является всегда правильным.
Полная политика решений живёт в скилле `gcw-scope-discipline` (Шаг 5:
«Политика делегирования: best-judgement»). Краткая сводка:

| Режим | Механизм | Когда | Стоимость | | ----- | ----------- | ----- | ----------- | | **invoke** | `runSubagent` (worker) | Ограниченная машинная работа; пользователю не нужно быть в цикле. | Считается. | | **handoff** | Родная VS Code кнопка `handoffs:` (peer senior) | Out-of-scope кусок в домене peer'а; пользователь в чате подтвердит. | Бесплатно. | | **advise** | Только текстовая рекомендация | Пользователю нужен только следующий senior; выполнения пока не будет. | Бесплатно. | | **a2a** (v0.6.0+) | `mcp__gcw-orchestrator__send_a2a` (peer senior, без клика) | Senior A решает «это для Senior B» и передаёт **автоматически** через 200-токенное A2A-сообщение вместо полной истории чата. Пользователь видит одну бесшовную цепочку. | Минимальная (~200 токенов/хоп). |

Четыре режима — не строгая лестница. Senior может их комбинировать: напр.
диспатчить worker-субагента (invoke) И предложить handoff-кнопку peer'у
для пользовательской части. Решение принимает senior.

### A2A режим — дизайн (v0.6.0+)

Когда senior решает, что не может закончить запрос пользователя, вместо
просьбы кликнуть `handoffs:` кнопку, senior вызывает A2A MCP-тулзу:

```python
mcp__gcw-orchestrator__send_a2a(
    target="gcw-senior-dba",          # A2A id, валидируется по Agent Card
    reason="Нужна миграция orders.", # 10-500 символов, человекочитаемо
    summary="Пользователь попросил archived_at в orders. ...",  # 20-2000 символов
    key_decisions=["добавить колонку, не новую таблицу"],
    open_questions=["стратегия backfill"],
    artifacts=[{"kind": "file", "pointer": "src/orders/models.py"}]
)
```

MCP `gcw-orchestrator` проверяет 5 правил (whitelist, loop, depth,
budget, destructive) и либо маршрутизирует к target senior'у
(A2A-сообщение становится system context), либо REJECT'ит и просит
senior'а ответить пользователю самому.

**Почему это важно**:

| Метрика | handoffs: кнопка (вручную) | A2A (авто) |
|---|---|---|
| Токенов на 1 хоп маршрутизации | 5-15к (вся история чата) | ~200 (A2A-сообщение) |
| Кликов пользователя в цепочке | 1 на хоп | 0 |
| Стоимость 3-хоп цепочки | ~30к токенов | ~1.5к токенов |

См. [A2A Protocol Spec (en)](../a2a/protocol-spec.md), [architecture (en)](../a2a/architecture.md),
[RFC-0001 (en)](../rfcs/0001-a2a-routing.md).

Когда A2A недоступен (MCP упал, сервер памяти упал, peer не в registry),
seniors **откатываются** на `handoffs:` кнопку. A2A — строгое
надмножество кнопочного режима.

### Invoke (по умолчанию для ограниченной работы)

1. Составить сфокусированный prompt для субагента: исходный запрос
   пользователя verbatim плюс уточняющий контекст.
2. Вызвать `runSubagent` с `agentName` = display name воркера.
3. Переслать отчёт пользователю, **дописав сверху строку provenance**:
   `Dispatched to @GCW: <worker>:`.

### Handoff (по умолчанию для out-of-scope кусков)

Пользователь пишет `@GCW: Chief of Staff <запрос>` — или senior уже
получил запрос. Senior эмитит `handoffs:` кнопку (через свой frontmatter);
VS Code рендерит кликабельную «Hand off to @GCW: Peer» в чате. Peer
принимает управление; работа исходного senior'а закончена.

Каждый senior объявляет свой список `handoffs:` во frontmatter — там
лейблы и prompt'ы, которые увидит пользователь. Senior **не** диспатчит
peer'а через `runSubagent` (это был бы invoke, не handoff). Handoff =
пользователь нажимает кнопку, управление передаётся.

> **Примечание:** Начиная с 0.5.0 ни один GCW-агент не объявляет
> `handoffs:` — handoff pin-кнопки убраны глобально. Агенты маршрутизируют
> через `runSubagent` (invoke) и A2A, а не через ручные handoff-кнопки.
> Поле `handoffs:` остаётся поддерживаемым ключом frontmatter; просто
> не используется командой GCW.

### Advise (по умолчанию для дешёвых направляющих запросов)

Когда пользователь спрашивает «кто это должен делать» или явно просит
«только скажи, не запускай», выдать рекомендацию текстом — три формы
ниже — и **не** звать `runSubagent`.

#### Форма A — однозначный single-senior

```text
Route to: @GCW: <Имя>
Why: <одно предложение>
What to ask them: <одно предложение>
```

#### Форма B — нужно несколько senior'ов

```text
This needs more than one senior. Suggested order:
  1. @GCW: Analytics Lead — define what to measure and acceptance criteria.
  2. @GCW: Senior DBA — design the analytics schema.
  3. @GCW: Senior Frontend Developer — build the dashboard UI.
  4. @GCW: Senior QA Engineer — define test coverage.
Start with #1. Come back to me if priorities shift.
```

Максимум 5 хопов. Если нужно больше — сначала к Product Architect для
декомпозиции.

#### Форма C — ни один GCW senior не подходит

```text
GCW does not cover this. Suggested:
  → Use the default VS Code Copilot agent.
What GCW does cover (in case I misread): <one-line list>.
If your question actually fits one of those, say so and I'll route.
```

Форма C обязательна, если запрос:

- общий вопрос по IDE / VS Code;
- язык / фреймворк вне фокуса команды;
- личный productivity-вопрос, не связанный с инженерией;
- всё, что требует выдумать несуществующего senior'а.

## Выбор режима — правила решений

| Сигнал пользователя | Режим | | --- | --- | | «почини баг», «реализуй X», «проверь код», любая императивная задача | **invoke** (или handoff, если out of senior's scope) | | «кто мне поможет с Y», «какой агент...», «подскажи...» | **advise** | | Senior сам не owner'а (out-of-scope кусок, peer покрывает) | **handoff** (эмитить `handoffs:` кнопку) | | Ограниченная машинная работа, которую пользователю не нужно читать (review pass, fact-check, hypothesis verification) | **invoke** (worker-субагент) | | Явное «просто подскажи» / «ничего не запускай» | **advise** | | Всё остальное actionable, default | senior выбирает самый дешёвый из invoke / handoff, дающий правильный ответ |

## Бюджетная политика (практично)

- Выбирай **invoke**, когда важна точность исполнения и работа
  ограниченная, хорошо определённая (review, verification,
  summarisation, search).
- Выбирай **handoff**, когда работа в домене peer'а и пользователь
  выиграет от peer-led ответа. Handoff — **самый частый** правильный
  выбор для out-of-scope куска, у которого есть понятный peer.
- Выбирай **advise** для дешёвых направляющих запросов: «кто это
  должен делать» без немедленного запуска работы.
- Избегай ping-pong цепочек. Если один senior может безопасно закрыть
  задачу, не делай лишний re-dispatch.
- При hand-off передавай только выжимку контекста (цель, ограничения,
  артефакты), а не полный transcript.
- Для жёсткого контроля стоимости: сначала advise, затем invoke только
  после подтверждения пользователя.
- Senior никогда не делает «работу за другого senior'а» в чужом домене
  молча. «Self» — last-resort режим, применимый только когда и invoke,
  и handoff недоступны И работа однозначно in-scope. Полная политика —
  в скилле `gcw-scope-discipline` Шаг 5.

## Контракт форматирования вывода

- Senior (или его субагенты) сохраняет markdown при ретрансляции ответа.
- Заголовки, списки, таблицы, выделение и fenced code blocks не упрощаются.
- Если код пришёл plain text, его нужно обернуть в fenced block для
  читаемости.
- Полные логи не сливаются в чат: оставляй короткие actionable-фрагменты,
  остальное суммируй.

### Senior↔senior делегирование

У некоторых seniors есть встроенный массив `agents:` для прямого hand-off без возврата через Chief of Staff. Текущая
разводка:

| От | К | Когда | | ------ | ---- | ------- | | `GCW: Tech Lead`| system-engineer, frontend-developer, design-studio, senior-dba, qa-engineer, security-engineer, sre-devops, code-reviewer, troubleshooter, tech-writer, executor | Раздача задач из декомпозиции | |`GCW: Code Reviewer`| cr-* workers, troubleshooter | Refactor-проход + подтверждение бага | |`GCW: Troubleshooter`| ts-* workers, code-reviewer, executor | Проверка гипотез + предложение фикса | |`GCW: Senior Security Engineer`| code-reviewer | Security finding → ревью диффа | |`GCW: Product Architect`| analytics-lead, data-analyst, tech-lead, tech-writer | Charter → analytics, метрики, план, документация | |`GCW: Researcher` | research-* workers | Декомпозиция темы |

Out-of-scope запросы, не подпадающие под эту разводку, всегда уходят через Chief of Staff (или пользователь выбирает
вручную).

## Контракт для каждого senior'а

Если senior-агент получает запрос вне своей специализации, он ОБЯЗАН:

1. **Не** начинать работу.
2. Либо передать peer'у из своего массива `agents:`, ЛИБО выдать однопараграфную рекомендацию с указанием целевого

агента и причины.

1. Остановиться. Пользователь (или оркестратор) следует рекомендации.

Канонический шаблон лежит в скилле `gcw-scope-discipline`, который вложен в каждого senior'а.

## Таблица маршрутизации (high-level)

| Форма запроса | Маршрут | | --------------- | --------- | | "построить/объяснить/ревью архитектуры, API-контракт, дизайн системы" | `GCW: Tech Lead`| | "реализовать / изменить код приложения" |`GCW: Senior System Engineer`| | "схема, запрос, миграция, индекс, ORM" |`GCW: Senior DBA`| | "UI / компонент / accessibility / responsive" |`GCW: Senior Frontend Developer`| | "план тестов, недостающее покрытие, flaky-тест" |`GCW: Senior QA Engineer`| | "CI/CD, IaC, инцидент, SLO, деплой" |`GCW: SRE/DevOps`| | "собрать/почистить/дедуплицировать датасет, разметка, data-QA гейт" |`GCW: Dataset Engineer`| | "дообучить модель, eval-план, GGUF-артефакт для serving" |`GCW: ML Engineer`| | "нужна ли своя модель — feasibility с нуля" |`GCW: Neural Architect`| | "threat model, OWASP, IAM, секреты, supply chain" |`GCW: Senior Security Engineer`| | "пользовательская документация, runbook, ADR, changelog" |`GCW: Tech Writer`| | "продуктовая стратегия, charter, JTBD, roadmap" |`GCW: Product Architect`| | "валидация рынка, исследование пользователей" |`GCW: Analytics Lead`| | "метрики, дашборды, дизайн A/B-теста, SQL-анализ" |`data-analyst`| | "открытый исследовательский вопрос с источниками" |`GCW: Researcher`| | "диагностика бага / некорректного поведения" |`GCW: Troubleshooter`| | "ревью диффа / PR / куска кода" |`GCW: Code Reviewer`| | "ревью всего проекта — каждая зона, пять специалистов" | скилл `cascade-review` (плагин `gcw-cascade`), запускает `GCW: Tech Lead` — только по явному слову владельца, никогда по умолчанию | | "структурированная задача документирования" |`GCW: Docs Writer`| | "каталог моделей, политика tier'ов, swap моделей" |`GCW: Model Manager`| | "файл агента / скилла / инструкции / плагина" |`GCW: Agent Architect`| | "session bootstrap, checkpoint, handoff" |`session-operator`| | "гигиена памяти, recall, курирование заметок" | агенты Vesma integration pack `vesma-curator` / `vesma-processor` (репо vesmaro/vesma, не поставляются GCW) | | "выполнить точную механическую задачу" |`GCW: Task Executor` |

Если запрос неоднозначен или покрывает несколько доменов — маршрут на **Chief of Staff**, который запустит цепочку.

## Fallback

Если ни один senior не подходит — Chief of Staff передаёт управление дефолтному GitHub Copilot-агенту. Это явный escape
hatch — никогда молча не расширяй scope senior'а.

## См. также

- `gcw-senior-charter` — общие принципы каждого senior'а.
- `gcw-scope-discipline` — шаблоны рекомендаций по маршрутизации.
- `gcw-team-directory` — канонический список агентов + матрица hubs, используемая Chief of Staff.
- [Tool Profiles](tool-profiles.md) — как считается список инструментов для роли.
- [Model Tiers](model-tiers.md) — как `model_tier:` резолвится в массив моделей.
