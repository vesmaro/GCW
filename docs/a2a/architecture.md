# A2A Architecture — 4 Layers

> Companion to RFC-0001. Read this first for the high-level picture.

## 4-слойная архитектура

```mermaid
flowchart TB
    subgraph L4["Layer 4: User Interface"]
        UI_VSCode["VS Code Copilot Chat"]
        UI_CLI["CLI runtime (future)"]
        UI_Web["Web frontend (future)"]
        UI_Ext["External UIs (Slack, etc.)"]
    end

    subgraph L3["Layer 3: Agent Runtime"]
        RT_SSE["Senior System Engineer"]
        RT_DBA["Senior DBA"]
        RT_QA["Senior QA Engineer"]
        RT_TL["Tech Lead"]
        RT_PA["Product Architect"]
        RT_Concierge["Chief of Staff"]
        RT_Other["...17 more seniors"]
    end

    subgraph L2["Layer 2: A2A Protocol (Contract)"]
        P_Contract["docs/a2a/protocol-spec.md"]
        P_Schemas["JSON Schemas:<br/>agent-card.schema.json<br/>a2a-message.schema.json"]
        P_Registry["Agent Registry:<br/>a2a/agents/*.json"]
    end

    subgraph L1["Layer 1: MCP Transport (Code)"]
        MCP_Orch["MCP gcw-orchestrator"]
        MCP_Loop["Loop controller<br/>(depth ≤ 3)"]
        MCP_Budget["Budget enforcer<br/>(3 calls/conversation)"]
        MCP_Log["Structured logger"]
    end

    subgraph L0["Layer 0: Memory Backend"]
        M_API["Vesma REST API<br/>(5 endpoints)"]
        M_Storage["SQLite / Postgres<br/>+ FTS5 search"]
    end

    L4 -->|"user input / display answer"| L3
    L3 -->|"send_a2a(target, reason)<br/>load_context(pointer)"| L1
    L1 -->|"reads/writes A2A messages"| L0
    L3 -.->|"discovers peers via"| L2
    L1 -.->|"validates against"| L2
    L2 -.->|"versioned by"| P_Contract

    style L4 fill:#e1f5ff
    style L3 fill:#fff4e1
    style L2 fill:#f0e1ff
    style L1 fill:#e1ffe1
    style L0 fill:#ffe1e1
```

### Кто что делает

| Слой | Что содержит | Кто пишет | Кто читает |
|---|---|---|---|
| **L4 UI** | VS Code, CLI, web | Разработчики UI | Senior'ы (получают ввод, отдают ответ) |
| **L3 Runtime** | 21 senior + 18 worker'ов | Agent Architect + senior'ы | VS Code (запускает) |
| **L2 Protocol** | Спека + JSON Schema + Registry | Agent Architect | MCP-сервер, External agents |
| **L1 MCP** | Код сервера, loop, budget, log | SRE/DevOps | Senior'ы (через тулзы) |
| **L0 Memory** | Vesma API + storage | Vesma team | MCP-сервер (через REST) |

## End-to-end сценарий: «напиши миграцию для orders»

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant VS as VS Code Chat
    participant SSE as Senior System Engineer
    participant MCP as MCP gcw-orchestrator
    participant M as Vesma
    participant DBA as Senior DBA
    participant QA as Senior QA Engineer

    U->>VS: "напиши миграцию для orders"
    VS->>SSE: question + system prompt
    SSE->>SSE: думает: "миграция = DBA"
    SSE->>SSE: ставит метку <a2a:target>gcw-senior-dba</a2a:target>
    SSE->>MCP: send_a2a(target="gcw-senior-dba", reason="orders add column")
    MCP->>MCP: loop: depth=0, budget=3 → ok
    MCP->>M: POST /v1/sessions/{id}/turns (a2a_message from SSE to DBA)
    M-->>MCP: 201 Created, turn_id=42
    MCP->>MCP: returns "switch to gcw-senior-dba" hint
    MCP-->>VS: route switch signal
    VS->>DBA: system prompt (5k tokens) + A2A msg (~200 tokens)
    Note over DBA: НЕ получает всю историю чата
    DBA->>DBA: пишет миграцию, тесты
    DBA->>MCP: send_a2a(target="gcw-senior-qa-engineer", reason="regression test")
    MCP->>MCP: loop: depth=1, budget=2 → ok
    MCP->>M: POST /v1/sessions/{id}/turns (a2a_message from DBA to QA)
    MCP-->>VS: route switch signal
    VS->>QA: system prompt + A2A msg from DBA
    QA->>QA: пишет регрессионный тест
    QA->>VS: финальный ответ пользователю
    VS->>U: показывает результат (миграция + тест)
```

**Токены**:

- Senior SSE → DBA: 200 токенов (метка + reason)
- Senior DBA → QA: 200 токенов
- Итого передано между агентами: **400 токенов**
- Без A2A (history ping-pong): **~12-18к токенов**
- **Экономия: ~30-45×**

## Сценарий с зацикливанием (loop detection)

```mermaid
sequenceDiagram
    participant A as Senior A
    participant MCP as gcw-orchestrator
    participant B as Senior B

    A->>MCP: send_a2a(target="B", reason="X")
    MCP->>MCP: depth=0, budget=3 → ok
    MCP-->>A: switch to B
    A->>B: A2A message

    B->>MCP: send_a2a(target="A", reason="Y")
    MCP->>MCP: depth=1, budget=2 → ok (A был, B → A допустимо)
    MCP-->>B: switch to A

    A->>MCP: send_a2a(target="B", reason="Z")
    MCP->>MCP: depth=2, budget=1 → проверка стека
    Note over MCP: стек = [A, B, A]<br/>B уже был в стеке<br/>loop detected
    MCP-->>A: REJECTED: "B is upstream of you in this chain. Ask user."

    A->>VS: пишет ответ пользователю: "Я и Senior B не смогли решить. Нужно ваше решение."
```

## Сценарий с budget exhaustion

```mermaid
sequenceDiagram
    participant A as Senior A
    participant MCP as gcw-orchestrator
    participant B as Senior B
    participant C as Senior C
    participant D as Senior D

    A->>MCP: send_a2a(B) — budget: 3→2
    B->>MCP: send_a2a(C) — budget: 2→1
    C->>MCP: send_a2a(D) — budget: 1→0
    D->>MCP: send_a2a(A) — budget: 0 → REJECTED
    MCP-->>D: "Budget exhausted (3 calls used). Answer the user."

    D->>VS: пишет ответ пользователю
```

## Альтернативный runtime: CLI / Web

Тот же MCP-сервер, та же A2A-схема, те же Agent Card'ы. Разница только в UI:

```mermaid
flowchart LR
    A[UI Layer] --> B[MCP gcw-orchestrator]
    C[CLI runtime] --> B
    D[Web frontend] --> B
    E[External agent<br/>speaks A2A] --> B
    B --> F[Vesma]

    style B fill:#90EE90
```

Любой runtime, который умеет вызывать MCP-тулзы (или говорить по A2A напрямую),
может подключиться к той же инфраструктуре.

## Безопасность

```mermaid
flowchart TB
    subgraph S1["Senior (источник)"]
        A1[старит метку]
    end
    subgraph S2["MCP gate"]
        V1{Target входит в<br/>accepts_routes_from?}
        V2{Loop detection:<br/>target уже в стеке?}
        V3{Budget:<br/>calls_used < 3?}
        V4{User consent:<br/>если A2A трогает<br/>destructive action?}
    end
    subgraph S3["Senior (получатель)"]
        B1[получает A2A-msg]
    end
    S1 --> V1
    V1 -->|да| V2
    V1 -->|нет| R1[REJECTED:<br/>A не может звать X]
    V2 -->|нет| V3
    V2 -->|да| R2[REJECTED:<br/>loop detected]
    V3 -->|да| V4
    V3 -->|нет| R3[REJECTED:<br/>budget exhausted]
    V4 -->|ok / n/a| B1
    V4 -->|требуется| R4[REJECTED:<br/>ask user first]
```

**5 проверок на каждое A2A-сообщение**:

1. Routing: target входит в whitelist отправителя
2. Loop: target ещё не вызывался вверх по стеку
3. Depth: depth < 3
4. Budget: calls_used < 3
5. Destructive: если A2A триггерит удаление/деплой — спросить пользователя

Все REJECTED-ответы возвращаются senior'у-отправителю как обычный ответ MCP,
и senior решает, что делать (чаще всего — ответить пользователю сам).
