# Vesma Requirements (from GCW A2A perspective)

> **Audience**: Vesma team / project owner
> **Goal**: 5 endpoint'ов, которые нужны GCW для работы A2A routing в v0.6.0+
> **Status**: Draft — to be reviewed by Vesma owner

## Зачем GCW нужен Vesma

GCW A2A routing **не обязан** использовать Vesma — есть in-memory fallback (MCP
хранит state сам). Но для **production-grade** multi-step chains, **persistent
context** между сессиями и **cross-conversation search** нужен persistent backend.

Эти требования описывают **минимальный** API, который устроит GCW. Расширения
(векторный поиск, auto-summary, multi-tenant) — в следующих итерациях.

## 5 endpoint'ов (минимум)

### 1. `POST /v1/sessions` — создать conversation

```http
POST /v1/sessions
Content-Type: application/json

{
  "user_id": "<user-id>",
  "metadata": {
    "started_by": "vscode",
    "workspace": "<project-root>"
  }
}
```

**Response 201**:

```json
{
  "session_id": "conv-2026-06-15-abc",
  "created_at": "2026-06-15T14:23:01Z",
  "metadata": {...}
}
```

**Зачем**: GCW создаёт session при первом A2A-сообщении в conversation.

### 2. `GET /v1/sessions/{id}` — прочитать метаданные

```http
GET /v1/sessions/conv-2026-06-15-abc
```

**Response 200**:

```json
{
  "session_id": "conv-2026-06-15-abc",
  "user_id": "<user-id>",
  "created_at": "2026-06-15T14:23:01Z",
  "turns_count": 7,
  "metadata": {...}
}
```

**Зачем**: GCW проверяет существование session перед записью turn.

### 3. `POST /v1/sessions/{id}/turns` — записать ход

```http
POST /v1/sessions/conv-2026-06-15-abc/turns
Content-Type: application/json

{
  "role": "a2a_message",
  "from": "gcw-senior-system-engineer",
  "to": "gcw-senior-dba",
  "message_id": "msg-x7y8z9",
  "content": "<full A2A message JSON, see docs/a2a/protocol-spec.md>",
  "outcome": "delivered",
  "tags": ["migration", "schema", "orders"]
}
```

**Response 201**:

```json
{
  "turn_id": "turn-42",
  "context_pointer": "memory://conv-2026-06-15-abc#step-2",
  "created_at": "2026-06-15T14:23:05Z"
}
```

**Role enum**: `"user"`, `"agent"`, `"a2a_message"`, `"system"`.

**Outcome enum (для `a2a_message`)**: `"delivered"`, `"rejected"`, `"budget-exhausted"`, `"loop-detected"`.

**Зачем**: GCW пишет каждое A2A-сообщение (и успешное, и REJECTED) для трассировки.

### 4. `GET /v1/sessions/{id}/turns/{turn_id}` — lazy load одного turn

```http
GET /v1/sessions/conv-2026-06-15-abc/turns/turn-42?mode=summary
```

**Query params**:

- `mode`: `"summary"` (default) или `"full"`

**Response 200 (mode=summary)**:

```json
{
  "turn_id": "turn-42",
  "role": "a2a_message",
  "from": "gcw-senior-system-engineer",
  "to": "gcw-senior-dba",
  "summary": "Need migration for orders.archived_at column.",
  "key_decisions": ["add column, not table"],
  "context_pointer": "memory://conv-2026-06-15-abc#step-2",
  "tags": ["migration", "orders"]
}
```

**Response 200 (mode=full)**: то же + полный `content`.

**Зачем**: target senior загружает контекст по `context_pointer` без передачи полной истории.

### 5. `POST /v1/sessions/{id}/turns/range` — диапазон turn'ов

```http
POST /v1/sessions/conv-2026-06-15-abc/turns/range
Content-Type: application/json

{
  "from_step": 1,
  "to_step": 5,
  "mode": "summary"
}
```

**Response 200**:

```json
{
  "turns": [
    {"turn_id": "turn-40", "summary": "..."},
    {"turn_id": "turn-41", "summary": "..."},
    ...
  ],
  "total": 5
}
```

**Зачем**: senior B загружает «последние 5 ходов» целиком (например, чтобы понять полный контекст задачи).

### Bonus (для будущих версий, не v0.6.0)

| Endpoint | Зачем |
|---|---|
| `POST /v1/search` | Поиск turn'ов по тегам/полнотексту across all sessions |
| `POST /v1/sessions/{id}/summarize` | Vesma сам делает summary цепочки (senior-у не надо) |
| `WebSocket /v1/sessions/{id}/stream` | Real-time обновления (для UI) |

## Требования к реализации

| Требование | Зачем | Приоритет |
|---|---|---|
| **Атомарная запись turn** (write-then-commit) | Чтобы GCW не прочитал half-written state при crash | **Must** |
| **`mode=summary` дефолт** | Без явного `mode=full` возвращается summary — экономия bandwidth | **Must** |
| **Idempotency key** (опционально, через `message_id`) | Если MCP retries — Vesma не дублирует | Should |
| **TTL на сессии** (опционально, дефолт = бесконечно) | Старые conversation можно чистить | Could |
| **Streaming для больших turn** (будущее) | Сейчас не нужно, но schema должна быть extensible | Won't (this version) |
| **Auth (опционально)** | Multi-user, если Vesma шарится | Could |

## Storage backend (рекомендация)

- **MVP / single-user**: SQLite + FTS5 (как у Vesma сейчас в STUB)
- **Production / multi-user**: Postgres + pgvector (когда понадобится semantic search)
- **Backup**: должен быть простой экспорт всех session'ов в JSON (для disaster recovery)

## Failure modes (как GCW обрабатывает)

| Сбой Vesma | Как GCW реагирует |
|---|---|
| Vesma полностью недоступен | MCP переключается на **file-based fallback** (`~/.gcw/a2a-messages.jsonl`) |
| Vesma медленно отвечает (>2 сек) | MCP логирует warning, продолжает работу, пишет turn позже (async) |
| Vesma возвращает 5xx | MCP retry 3 раза с backoff, потом fallback на file-based |
| Vesma возвращает 4xx (validation error) | MCP логирует error, не пишет turn (GCW продолжает работать без persistence) |

**Vesma НЕ является single point of failure** для GCW. Если он упал — система работает,
просто теряет cross-session persistence.

## Что Vesma **НЕ** должен делать (out of scope)

- ❌ Не запускает агентов сам
- ❌ Не делает routing (это работа MCP gcw-orchestrator)
- ❌ Не хранит файлы артефактов (только **указатели** на них)
- ❌ Не реализует A2A-протокол (только хранит turn'ы)
- ❌ Не предоставляет UI

## Минимум, что нужно от Vesma для запуска GCW v0.6.0

- ✅ 5 endpoint'ов выше
- ✅ SQLite backend
- ✅ FTS5 для full-text search (для bonus endpoint /v1/search)
- ✅ Атомарная запись
- ✅ mode=summary дефолт

**Оценка трудозатрат** (для Vesma team): 1-2 недели senior'а.

## Контакт

Вопросы по этому контракту — к GCW Agent Architect. Вопросы по реализации
Vesma — к Vesma team.
