# RFC-0001: A2A Routing Protocol

| | |
|---|---|
| **Status** | Draft |
| **Author** | GCW Agent Architect |
| **Created** | 2026-06-15 |
| **Target version** | GCW 0.6.0 |
| **Reviewers** | GCW SRE/DevOps, GCW Tech Lead, GCW Docs Writer |
| **Discussion** | PR #1 in Korrnals/GCW |

## Summary

Вводим **A2A (Agent-to-Agent) routing protocol** в GCW: senior-агенты
**сами** решают, кому передать задачу, и делают это **без полной передачи
контекста**. Реализуется через короткую **метку** (target + reason),
которую парсит новый **MCP-сервер `gcw-orchestrator`**.

## Motivation

### Текущая проблема

Сейчас (GCW 0.5.0) маршрутизация между senior'ами работает только через
**handoffs-кнопки** в VS Code Chat:

1. Senior A отвечает пользователю
2. Пользователь **сам** нажимает кнопку `Document the change`
3. Senior B получает **всю историю чата** (5-15к токенов контекста)
4. Senior B отвечает
5. Если B тоже хочет позвать C — пользователь нажимает ещё одну кнопку

**Измеримые проблемы**:

| Метрика | Сейчас | Хочется |
|---|---|---|
| Токенов на передачу контекста (1 hop) | 5-15к | 200-400 |
| Кликов пользователя (3-hop chain) | 3 | 0 |
| Стоимость цепочки 5 шагов | ~30к токенов | ~1.5к токенов |
| Зацикливание | возможно, пользователь не замечает | контроль в MCP |
| Трассировка | только в chat history | явный A2A log |

### Что предлагаем

- **A2A-message**: короткое структурированное сообщение (~200 токенов) вместо
  полной истории чата
- **MCP-сервер `gcw-orchestrator`**: посредник, который парсит метки,
  проверяет loop/budget, пишет A2A-сообщения в Mnemos
- **Agent Card**: JSON-описание каждого senior'а (capabilities, routing)
  — генерируется из `*.agent.md`, может быть ручной правки
- **5 routing rules** в MCP: whitelist, loop, depth, budget, destructive

## Design

### Архитектура: 4 слоя

```mermaid
flowchart TB
    subgraph L4["Layer 4: User Interface"]
        UI1[VS Code Copilot Chat]
        UI2[CLI runtime (future)]
        UI3[Web frontend (future)]
    end

    subgraph L3["Layer 3: Agent Runtime"]
        A1[Senior System Engineer]
        A2[Senior DBA]
        A3[Senior QA Engineer]
        A4[Tech Lead]
        A5[Product Architect]
        A6[Chief of Staff]
        A7[... 16 more seniors]
    end

    subgraph L2["Layer 2: A2A Protocol (Contract)"]
        P1[protocol-spec.md]
        P2[agent-card.schema.json]
        P3[a2a-message.schema.json]
        P4[Agent Registry: a2a/agents/*.json]
    end

    subgraph L1["Layer 1: MCP Transport (Code)"]
        M1[MCP gcw-orchestrator]
        M2[Loop controller]
        M3[Budget enforcer]
        M4[Structured logger]
    end

    subgraph L0["Layer 0: Memory Backend"]
        MN1[Mnemos REST API]
        MN2[5 endpoints]
        MN3[SQLite/Postgres + FTS5]
    end

    L4 --> L3
    L3 -->|send_a2a / load_context| L1
    L1 -->|read/write A2A messages| L0
    L3 -.->|discovers via| L2
    L1 -.->|validates against| L2
    L2 -.->|versioned by| P1
```

Полные диаграммы сценариев — в [`docs/a2a/architecture.md`](../a2a/architecture.md).

### Agent Card

Минимальный JSON-контракт (полная схема — [`docs/a2a/schemas/agent-card.schema.json`](../a2a/schemas/agent-card.schema.json)):

```json
{
  "id": "gcw-senior-dba",
  "name": "GCW: Senior DBA",
  "version": "0.6.0",
  "plugin": "gcw-engineering",
  "agent_file": "agents/senior-dba.agent.md",
  "capabilities": ["schema-design", "migration-review", "query-optimization"],
  "routing": {
    "accepts_routes_from": ["gcw-tech-lead", "gcw-senior-system-engineer"],
    "routing_keywords": ["database", "sql", "migration", "schema"]
  },
  "tags": ["postgres", "mysql"]
}
```

**Генерируется** из `*.agent.md` скриптом `scripts/generate_a2a_cards.py`.
**Ручные правки** (routing_keywords, tags) **сохраняются** при повторной генерации.

Whitelist-строки ML-департамента (2026-10-04, плагин `gcw-ml`):
`gcw-dataset-engineer` ← `gcw-ml-engineer`, `gcw-tech-lead`;
`gcw-ml-engineer` ← `gcw-dataset-engineer`, `gcw-neural-architect`, `gcw-tech-lead`;
`gcw-neural-architect` ← `gcw-tech-lead`. Полные списки — в карточках
`a2a/agents/gcw-{dataset-engineer,ml-engineer,neural-architect}.json`.

### A2A Message

Минимальный wire format (полная схема — [`docs/a2a/schemas/a2a-message.schema.json`](../a2a/schemas/a2a-message.schema.json)):

```json
{
  "schema_version": "0.6.0",
  "message_id": "msg-...",
  "session_id": "conv-...",
  "from": "gcw-senior-a",
  "to": "gcw-senior-b",
  "intent": "handoff",
  "reason": "<10-500 chars>",
  "payload": {
    "summary": "<20-2000 chars>",
    "key_decisions": [],
    "open_questions": [],
    "artifacts": []
  },
  "routing_meta": {
    "chain": ["gcw-senior-a"],
    "depth": 0,
    "calls_remaining": 3
  }
}
```

### Routing rules (5 проверок MCP)

| Rule | Check | On fail |
|---|---|---|
| R1 Whitelist | `to` ∈ `from_card.routing.accepts_routes_from` | REJECTED |
| R2 Loop | `to` ∉ `routing_meta.chain` | REJECTED |
| R3 Depth | `routing_meta.depth < 3` | REJECTED |
| R4 Budget | `routing_meta.calls_remaining > 0` | REJECTED |
| R5 Destructive | `intent ≠ destructive` или user consent | REJECTED |

### Fallback chain (если MCP / Mnemos недоступны)

```text
senior A ─[send_a2a]→ MCP gcw-orchestrator
                          │
                          ├─[Mnemos OK]──→ POST turn ─→ 201 ─→ switch
                          │
                          └─[Mnemos DOWN]→ file ~/.gcw/a2a-messages.jsonl ─→ switch
                                          (no persistence, but routing works)
```

**Mnemos НЕ является single point of failure.**

## Implementation

### Что входит в v0.6.0 (этот RFC)

| Компонент | Файл | Ответственный | Размер |
|---|---|---|---|
| A2A протокол (спека) | `docs/a2a/protocol-spec.md` | Agent Architect | 1 страница |
| Архитектура (Mermaid) | `docs/a2a/architecture.md` | Agent Architect | 1 страница |
| Agent Card schema | `docs/a2a/schemas/agent-card.schema.json` | Agent Architect | 100 строк |
| A2A message schema | `docs/a2a/schemas/a2a-message.schema.json` | Agent Architect | 100 строк |
| Mnemos requirements | `docs/a2a/mnemos-requirements.md` | Agent Architect | 1 страница |
| Integration guide | `docs/a2a/integration-guide.md` | Agent Architect | 1 страница |
| Generator script | `scripts/generate_a2a_cards.py` | Agent Architect | 200 строк |
| Расширение `make verify` | `Makefile` + `scripts/manage_customizations.py` | Agent Architect | +50 строк |
| Тесты | `tests/test_a2a_cards.py` | Agent Architect | 200 строк |
| Routing protocol update | `docs/en/routing-protocol.md` + `docs/ru/routing-protocol.md` | Agent Architect | +1 раздел |
| CHANGELOG | `CHANGELOG.md` | Agent Architect | +10 строк |

### Что **НЕ** входит в v0.6.0 (отдельные RFC)

| Компонент | Почему отдельно | Следующий шаг |
|---|---|---|
| **MCP-сервер `gcw-orchestrator`** (код) | Это код, не контракт. Требует SRE/DevOps | RFC-0002 |
| **Universal A2A repo** (отдельный git) | Архитектурное решение уровня владельца | Зависит от владельца |
| **Mnemos как сервис** (production) | Отдельный проект, тут только требования | Mnemos team |
| **Векторный поиск** turn'ов | Бонус, не критично для v0.6.0 | Mnemos v0.7.0 |
| **Streaming** для больших turn | Будущее | Mnemos v0.8.0 |
| **A2A для worker'ов** | Worker'ы уже вызываются через runSubagent, не нужно | n/a |

## Drawbacks

| Drawback | Mitigation |
|---|---|
| **Senior должен явно ставить метку** — если забудет, цепочка не запустится | В `*.agent.md` каждого senior'а прописываем Step "если не моё — вызови send_a2a" |
| **Loop-controller режет 4-hop цепочки** (3 max) | Это by design, не баг. Длинные цепочки — признак плохой декомпозиции. Можно поднять до 5 через `max_chain_depth` |
| **Routing_keywords — ручное поле**, легко забыть обновить | `make verify` + docs/a2a/integration-guide.md с чеклистом |
| **Agent Card может drift'нуть от `*.agent.md`** | Скрипт генерации идемпотентный, ручные правки preserve'ятся |
| **Дополнительный слой (MCP) = дополнительная точка отказа** | Fallback на in-memory (без Mnemos persistence) + retry логика |
| **Universal A2A schema в отдельном репо** — мы зависим от чужого темпа | Schema живёт в GCW как fallback. `a2a.lock` фиксирует версию |

## Alternatives considered

### Альтернатива 1: Concierge как единственный роутер

- **Плюсы**: простая модель, нет distributed routing
- **Минусы**:
  - Senior A не может позвать senior B в одном ответе — должен вернуться к Concierge (двойной round-trip)
  - Удваивает токены (Concierge = fast tier, но всё равно +5к токенов system prompt)
- **Решение**: отклонено. Удобство «одного роутера» не стоит удвоения токенов.

### Альтернатива 2: A2A без MCP (прямой вызов agent-to-agent)

- **Плюсы**: минимальный код
- **Минусы**:
  - Нет loop/budget контроля
  - Нет трассировки
  - Senior'ы должны знать друг о друге (tight coupling)
- **Решение**: отклонено. Без контроллера получим зацикливание.

### Альтернатива 3: Universal A2A repo сразу (без GCW-имплементации)

- **Плюсы**: «правильный путь» архитектурно
- **Минусы**:
  - Это новый проект, требует отдельного RFC, ревью, governance
  - GCW не может ждать — нам нужна A2A сейчас для multi-agent
- **Решение**: GCW делает свою имплементацию v0.6.0, синхронизируется с universal repo когда тот появится

### Альтернатива 4: Заменить `handoffs:` кнопки на A2A

- **Плюсы**: единый механизм
- **Минусы**:
  - Ломает текущий UX (кнопки исчезнут)
  - Не работает если MCP/Mnemos упали
- **Решение**: `handoffs:` остаются как fallback. A2A = auto mode, handoffs = manual override

## Open questions

1. **Нужен ли WebSocket-режим** для real-time уведомлений (senior B видит, что к нему идёт A2A-сообщение, до того как VS Code переключил)?
  - **Сейчас**: нет, switch атомарный.
  - **Будущее**: возможно, для UI с индикатором «incoming».

2. **Что делать, если A2A-сообщение отправлено senior'у, который НЕ в user-invocable списке** (например, internal worker)?
  - **Сейчас**: только senior'ы с user-invocable: true могут быть A2A-targets.
  - **Будущее**: возможно, workers тоже, но через отдельный routing namespace.

3. **Как обрабатывать partial success** (target senior ответил частично, потом хочет позвать ещё одного)?
  - **Сейчас**: каждый A2A = новая цепочка с depth=0.
  - **Будущее**: long-lived dialog state (saga pattern).

4. **Auth между senior'ами**: как senior A узнаёт, что senior B — это реально B, а не подделка?
  - **Сейчас**: trust-by-construction (все senior'ы в одном workspace).
  - **Будущее**: signed messages + agent_id verification.

## Adoption plan

### Phase 1: Contract (this RFC) — 1 week

- ✅ Спека + схемы + дока
- ✅ Generator script (auto-генерирует Agent Card из `*.agent.md`)
- ✅ `make verify` расширен проверкой `agent ↔ card` consistency
- ✅ Тесты schema + consistency
- ✅ PR merge → main
- ✅ v0.6.0 release

### Phase 2: MCP MVP (RFC-0002) — 1-2 weeks, GCW SRE/DevOps

- Реализация `mcp/gcw-orchestrator/` (Python-пакет)
- Тулза `send_a2a(target, reason, summary, ...)`
- Loop/budget/destructive контроль
- In-memory fallback (без Mnemos)
- `mcp/mcp.json` обновлён
- E2E тест: senior A → senior B (mock)

### Phase 3: 3-senior PoC — 1 week, GCW Agent Architect + SRE

- Выбираем 3 senior'а (SSE, DBA, QA)
- В `*.agent.md` добавляем блок «A2A usage: if not mine, call send_a2a»
- В `tool_profile` добавляем MCP-тулзу
- Реальный end-to-end test (без mock'ов)

### Phase 4: Все 21 senior — 1 week, GCW Agent Architect

- Генерируем Agent Card для всех (через generator)
- В каждый `*.agent.md` добавляем A2A Step
- Routing keyword coverage check (если senior без keywords — fallback на Chief of Staff)

### Phase 5: Mnemos integration — 1-2 weeks, SRE/DevOps + Mnemos team

- MCP подключается к Mnemos REST API
- File-based fallback остаётся (если Mnemos down)
- Cross-session search работает

### Phase 6: Other runtimes — по запросу

- CLI-обёртка
- Web-обёртка (FastAPI)
- External agent registration

**Итого до production-ready multi-agent**: 5-7 недель.

## Success criteria

- [ ] Все 21 senior имеет валидный Agent Card
- [ ] `make verify` + `pytest tests/test_a2a_cards.py` зелёные
- [ ] E2E демо: 1 user input → 3 senior'а → ответ (без единого клика)
- [ ] Токены на передачу контекста < 500 на hop (vs 5-15к сейчас)
- [ ] Loop detection работает (тест: 4-hop цепочка REJECT'ится на 4-м)
- [ ] Budget exhaustion работает (тест: 4 A2A-вызова REJECT'ит 4-й)
- [ ] Fallback на file-based работает (тест: Mnemos down → routing всё равно работает)

## References

- [docs/a2a/README.md](../a2a/README.md) — введение
- [docs/a2a/architecture.md](../a2a/architecture.md) — диаграммы
- [docs/a2a/protocol-spec.md](../a2a/protocol-spec.md) — формальная спека
- [docs/a2a/integration-guide.md](../a2a/integration-guide.md) — как подключить
- [docs/a2a/mnemos-requirements.md](../a2a/mnemos-requirements.md) — Mnemos contract
- [Google A2A Protocol](https://github.com/google/A2A) — reference для формата
- [Model Context Protocol](https://modelcontextprotocol.io/) — reference для транспорта
- [AutoGen](https://github.com/microsoft/autogen) — reference для multi-agent patterns
