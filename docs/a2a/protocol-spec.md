# A2A Protocol Specification (v0.6.0)

> **Status**: Draft
> **Schema pin**: `0.6.0` (see [`schemas/a2a-message.schema.json`](schemas/a2a-message.schema.json))
> **Card schema pin**: `0.6.0` (see [`schemas/agent-card.schema.json`](schemas/agent-card.schema.json))

## 1. Назначение

Определить **формат сообщений** между GCW senior-агентами, при котором:

- Senior может передать управление другому senior **без полной передачи чата**
- Сообщение содержит **сжатое summary + явный intent + payload**
- MCP-сервер может выполнить **5 проверок безопасности** (routing, loop, depth, budget, destructive)
- Любой runtime (VS Code, CLI, web, внешний агент) может быть **отправителем или получателем**

## 2. Agent Card

### Что это

JSON-описание одного senior'а. Хранится в `a2a/agents/<senior-id>.json`.
**Генерируется** из `*.agent.md` скриптом `scripts/generate_a2a_cards.py`,
**ручные правки** (routing_keywords, tags) сохраняются при повторной генерации.

### Структура (минимум)

```json
{
  "id": "gcw-senior-dba",
  "name": "GCW: Senior DBA",
  "version": "0.6.0",
  "plugin": "gcw-engineering",
  "agent_file": "agents/senior-dba.agent.md",
  "description": "Senior database engineer. Designs schemas, writes migrations...",
  "model_tier": "strong-coding",
  "tool_profile": "implementer",
  "capabilities": ["schema-design", "migration-review", "query-optimization"],
  "routing": {
    "accepts_routes_from": ["gcw-tech-lead", "gcw-senior-system-engineer"],
    "routing_keywords": ["database", "sql", "migration", "schema", "index", "foreign key"]
  },
  "tags": ["postgres", "mysql", "sqlite", "performance"]
}
```

### Как генерируется

| Поле `*.agent.md` | → | Поле Agent Card |
|---|---|---|
| `name:` | → | `name` |
| `description:` (1-я строка) | → | `description` |
| `model_tier:` | → | `model_tier` |
| `tool_profile:` | → | `tool_profile` |
| (из `description:` keywords) | → | `capabilities` (hand-mapped) |
| `handoffs:[].agent` | → | `routing.accepts_routes_from` |
| (hand-written или inferred) | → | `routing.routing_keywords` |
| (hand-written) | → | `tags` |

`routing_keywords` **не** выводится автоматически — это **ручное** поле, потому что
кто-то должен решить, какие слова клиента матчат этому senior'у.

### Версионирование

| Поле | Когда бампить |
|---|---|
| `version` senior'а (например `0.6.0`) | На любое изменение capabilities или routing |
| `schema_version` A2A-сообщения | При несовместимом изменении wire format |

## 3. A2A Message

### Что это

Сообщение, которое отправляет senior A senior'у B. Содержит:

- **Кто кому** (from, to)
- **Зачем** (intent, reason)
- **Что уже сделано** (payload.summary, payload.key_decisions)
- **Что нужно решить** (payload.open_questions)
- **Куда смотреть** (payload.artifacts)
- **Состояние цепочки** (routing_meta.chain, depth, calls_remaining)

### Структура (минимум)

```json
{
  "schema_version": "0.6.0",
  "message_id": "msg-a1b2c3d4",
  "session_id": "conv-2026-06-15-abc",
  "from": "gcw-senior-system-engineer",
  "to": "gcw-senior-dba",
  "intent": "handoff",
  "reason": "Order schema needs an 'archived_at' column. User asked for migration; this is DBA territory.",
  "payload": {
    "summary": "User requested adding 'archived_at' to orders table. Current schema lacks the column. I confirmed no app-level workaround exists.",
    "key_decisions": [
      "Adding column, not a new table",
      "NULL allowed initially (backfill later)"
    ],
    "open_questions": [
      "Should 'archived_at' be indexed?",
      "Backfill strategy: cron or one-shot?"
    ],
    "artifacts": [
      {"kind": "file", "pointer": "src/orders/models.py"},
      {"kind": "memory-turn", "pointer": "memory://conv-2026-06-15-abc#step-1"}
    ]
  },
  "routing_meta": {
    "chain": ["gcw-senior-system-engineer"],
    "depth": 0,
    "calls_remaining": 3,
    "parent_message_id": null
  }
}
```

### Wire format

JSON over MCP tool call:

```python
# Tool signature (MCP gcw-orchestrator)
def send_a2a(
    target: str,            # A2A id, validated against accepts_routes_from
    reason: str,            # 10-500 chars, human-readable
    summary: str,           # 20-2000 chars
    key_decisions: list[str] = [],
    open_questions: list[str] = [],
    artifacts: list[dict] = [],
    intent: str = "handoff",
) -> dict:
    """Returns {ok: bool, reason: str, next_senior: str, message_id: str}"""
```

## 4. Routing rules (что MCP проверяет)

| Правило | Что проверяет | Что если нарушено |
|---|---|---|
| **R1: Whitelist** | `to` входит в `routing.accepts_routes_from` отправителя | REJECTED: "Senior X is not authorized to route to Y" |
| **R2: Loop** | `to` ещё не появлялся в `routing_meta.chain` | REJECTED: "Loop detected: Y is already upstream of you" |
| **R3: Depth** | `routing_meta.depth < 3` | REJECTED: "Chain too deep (3 hops max)" |
| **R4: Budget** | `routing_meta.calls_remaining > 0` | REJECTED: "Budget exhausted (3 A2A calls per conversation)" |
| **R5: Destructive** | Если `intent == "destructive-action-request"`, требуется user consent | REJECTED: "User consent required for destructive actions" |

**Порядок проверок**: R1 → R2 → R3 → R4 → R5 (быстрые в первую очередь).

## 5. Loop & Budget semantics

### Depth counter

```text
chain[0] = отправитель
chain[1] = ...
chain[depth] = текущий senior
depth = len(chain) - 1
```

Когда `depth == 3`, MCP REJECT'ит любой send_a2a (даже если R2 пройдёт).

### Budget counter

```text
calls_remaining = 3 - depth
```

Когда `calls_remaining == 0`, MCP REJECT'ит send_a2a с сообщением "Budget exhausted".

### Как стартует цепочка

Когда senior A (depth=0) вызывает `send_a2a(B)`:

- `chain = ["gcw-senior-a"]` (включает отправителя)
- depth будущего получателя B = 1
- calls_remaining для B = 2

### Стек вызовов (для UI и дебага)

MCP хранит in-memory стек per session:

```python
session_chain = ["gcw-senior-a", "gcw-senior-b", "gcw-senior-c"]
session_depth = 2
session_budget_remaining = 1
```

При REJECT показывает в UI «last 3 hops» для дебага.

## 6. Message persistence (Vesma contract)

Каждое A2A-сообщение (и успешное, и REJECTED) пишется в Vesma.

```text
POST /v1/sessions/{id}/turns
body: {
  "role": "a2a_message",
  "from": "...",
  "to": "...",
  "message_id": "msg-...",
  "content": "<full A2A message JSON>",
  "outcome": "delivered" | "rejected" | "budget-exhausted" | "loop-detected",
  "rejection_reason": "..." (only for rejected)
}
```

Lazy load для получателя:

```bash
GET /v1/sessions/{id}/turns?range=from..to&mode=summary
# дефолт: mode=summary (Vesma сам выбирает что важно)
# mode=full — полный текст
```

## 7. Versioning

| Изменение | Как бампить |
|---|---|
| Добавили поле в Agent Card (optional) | `card_schema` minor bump |
| Добавили поле в A2A message (required) | `schema_version` major bump + migration |
| Добавили intent enum value | `schema_version` minor bump |
| Изменили routing rule | `protocol-spec.md` major bump |
| Изменили routing_keywords senior'а | `version` senior'а patch bump |

## 8. Backward compatibility

- v0.6.0 — первая версия, backward compat обещается **начиная с v0.7.0**
- Старые senior'ы (без A2A capability) **продолжают работать** — кнопка `handoffs:` остаётся
- При чтении старого Agent Card без `version` — MCP использует default `0.5.0` (no A2A, handoffs only)
- При чтении старого A2A message со старым `schema_version` — MCP отказывает (просит обновить)

## 9. Examples

### Минимальный (senior A → senior B, handoff)

```json
{
  "schema_version": "0.6.0",
  "message_id": "msg-x7y8z9",
  "session_id": "conv-001",
  "from": "gcw-senior-system-engineer",
  "to": "gcw-senior-dba",
  "intent": "handoff",
  "reason": "Schema change required.",
  "payload": {
    "summary": "Need to add archived_at column to orders table."
  },
  "routing_meta": {
    "chain": ["gcw-senior-system-engineer"],
    "depth": 0,
    "calls_remaining": 3
  }
}
```

### С артефактами и решениями (3-hop chain)

```json
{
  "schema_version": "0.6.0",
  "message_id": "msg-q1w2e3",
  "session_id": "conv-001",
  "from": "gcw-senior-dba",
  "to": "gcw-senior-qa-engineer",
  "intent": "request-review",
  "reason": "Migration written, need regression test before deploy.",
  "payload": {
    "summary": "Created migration 0042_add_archived_at.py. Adds nullable column. Backfill deferred to ops.",
    "key_decisions": [
      "Nullable column (not default) to avoid table rewrite",
      "Index added (archived_at) since 80% queries filter on it"
    ],
    "open_questions": [
      "Should we test backfill on a 10M-row table?"
    ],
    "artifacts": [
      {"kind": "file", "pointer": "migrations/versions/0042_add_archived_at.py"},
      {"kind": "diff", "pointer": "memory://conv-001#step-3"}
    ]
  },
  "routing_meta": {
    "chain": ["gcw-senior-system-engineer", "gcw-senior-dba"],
    "depth": 1,
    "calls_remaining": 2,
    "parent_message_id": "msg-a1b2c3d4"
  }
}
```

### Destructive (требует user consent)

```json
{
  "schema_version": "0.6.0",
  "message_id": "msg-d3st",
  "session_id": "conv-002",
  "from": "gcw-senior-dba",
  "to": "gcw-sre-devops",
  "intent": "destructive-action-request",
  "reason": "Need to drop unused index on prod. Estimated 2 min lock.",
  "payload": {
    "summary": "Index 'idx_orders_old_date' is unused (0 scans in 30d). Drop is safe.",
    "key_decisions": ["Confirmed via pg_stat_user_indexes", "Off-peak window chosen"],
    "open_questions": ["User must confirm prod deploy window"]
  },
  "routing_meta": {
    "chain": ["gcw-senior-dba"],
    "depth": 0,
    "calls_remaining": 3
  }
}
```

MCP на R5 проверяет intent == destructive, запрашивает user consent.

## 10. См. также

- [architecture.md](architecture.md) — диаграммы сценариев
- [integration-guide.md](integration-guide.md) — как подключить нового senior'а
- [vesma-requirements.md](vesma-requirements.md) — контракт с Vesma
- [../rfcs/0001-a2a-routing.md](../rfcs/0001-a2a-routing.md) — основной RFC
- [schemas/agent-card.schema.json](schemas/agent-card.schema.json), [schemas/a2a-message.schema.json](schemas/a2a-message.schema.json) — формальные схемы
