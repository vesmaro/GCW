# Архитектурный контракт — agent-platform — Hermes ↔ VSCode cross-session integration

**Дата:** 2026-07-19
**Статус:** deferred — ожидание готовности кросс-памяти (mnemos federation → main release + workflow_status #96)
**Owner реализации:** `@GCW: Senior System Engineer`
**Chair комитета:** `@GCW: Tech Lead`
**Протокол:** 2026-07-19-hermes-vscode-integration.md

## 1. Executive summary

Принять вариант B — новый MCP-сервер `hermes-bridge-mcp` — как Phase 0 интеграции Hermes↔VSCode. Каноническая идентичность сессии — `mnemos:session` id, общий для всех каналов (VSCode Copilot Chat, Hermes Telegram-бот, dashboard). Telegram-бот остаётся равноправным каналом (расширяется командами `/session`, `/task`), не fallback-заменителем. Real-time bidirectional sync (Phase 1) блокируется на `workflow_status` (#96) и P0-1 per-agent auth. Нативное VSCode-расширение (вариант A) — Phase 2, после стабилизации session-контракта. Обоснование: максимальный reuse готового mnemos MCP (19 tools) + federation sync (PR #99) + Hermes Telegram-бота при минимальном новом коде (~S–M).

## 2. Участники комитета

| Роль | Домен | Позиция по контракту |
|---|---|---|
| `@GCW: Tech Lead` | chair, engineering owner | Принял вариант B как Phase 0, разделил блокеры на Phase 0/1 гейты |
| `@GCW: Product Architect` | продуктовая стратегия | Условно «за» при фиксации mnemos session id как canonical identity |
| `@GCW: Product Analyst` | пользовательское влияние, JTBD | Условно «за» — сузил scope до соло-разработчика, метрика ≥50% steering |
| `@GCW: Senior Security Engineer` | threat model | Условно «за» — P0-1 и device-binding как Phase 1 гейт (chair смягчил с Phase 0) |
| `@GCW: Senior System Engineer` | техническая реализуемость | «За» — B как Phase 0 read-only на чекпойнтах, #96 как Phase 1 гейт |

## 3. Архитектура

```mermaid
flowchart TB
    subgraph Laptop ["Ноутбук разработчика"]
        VSCode[VSCode Copilot Chat]
        MCPClient[MCP client в Copilot]
    end

    subgraph Cluster ["k3s cluster: <cluster-name>"]
        Hermes[Hermes Agent<br/>API :<api-port> / dashboard :<dashboard-port><br/>Telegram-бот]
        Mnemos[Mnemos Memory Server :8787<br/>19 MCP tools + federation sync]
        Bridge[hermes-bridge-mcp<br/>NEW — Phase 0]
        Webhook[webhook adapter :<webhook-port><br/>Phase 1 — закрыт сейчас]
    end

    subgraph Phone ["Телефон"]
        TG[Telegram клиент]
    end

    VSCode -->|MCP protocol| MCPClient
    MCPClient -->|HTTP/MCP| Bridge
    Bridge -->|recall/search| Mnemos
    Bridge -->|list sessions, push task| Hermes
    TG -->|bot commands /session /task| Hermes
    Hermes -->|checkpoints per turn| Mnemos
    Mnemos -.->|federation sync CLI| Mnemos
    Bridge -.->|Phase 1: SSE watch_session| MCPClient
    Webhook -.->|Phase 1: turn events| Bridge
```

### Каноническая идентичность сессии

- `session_id` = mnemos `mnemos:session` id = Hermes conversation id (одно пространство имён).
- Все каналы (VSCode, Telegram, dashboard) — peers, синхронизируются через mnemos, не попарно.
- Контракт: session_id стабилен как идентификатор (не реализация mnemos). Если mnemos меняет формат id, bridge адаптируется через тонкий adapter-слой.

### Компоненты

| Компонент | Статус | Что делает |
|---|---|---|
| `hermes-bridge-mcp` | NEW Phase 0 | MCP-сервер, ~4-6 tools: `hermes_list_sessions`, `hermes_get_session`, `hermes_push_task`, `hermes_recall_project`, `hermes_set_checkpoint` |
| mnemos MCP | exists (19 tools) | recall_context, search, save_context, add — bridge переиспользует напрямую |
| mnemos federation sync | exists (PR #99) | sync CLI, compact format, moderation — cross-node state |
| Hermes API :<api-port> | exists | OpenAI-compat, conversation id = session id (требует spike-подтверждения) |
| Hermes Telegram-бот | exists (shipped 2026-07-19) | расширяется командами `/session <id>`, `/task <id> <text>` |
| webhook adapter :<webhook-port> | exists, закрыт | Phase 1: включить, moderation-хук на входящие |
| auth layer VSCode↔Telegram↔Hermes | NEW | единый identity token, device-binding (Phase 1) |

## 4. Фазы

Легенда сложности: S = малая (≤1 спринт), M = средняя (1-2 спринта), L = крупная (3-4 спринта).

| Фаза | Что | Сложность | Срок | Гейт |
|---|---|---|---|---|
| **Phase 0 — Spike** | Подтвердить Hermes API sessions endpoint (conversation id = session id?), прототип `hermes-bridge-mcp` с 1 tool (`hermes_recall_project`) | S | 0.5 спринта | Spike report: контракт session_id подтверждён или скорректирован |
| **Phase 0 — MVP** | `hermes-bridge-mcp` 4-6 tools (read-only: list/get sessions, recall, push task в очередь Hermes); Telegram `/session <id>`, `/task` команды; session_id контракт зафиксирован | S–M | 1-2 спринта | Из IDE видны Hermes-сессии через mnemos recall; из Telegram — та же сессия по session_id |
| **Phase 1 — Real-time** | Включить webhook adapter :<webhook-port>; SSE-стрим `hermes_watch_session` в MCP; `workflow_status` (#96) реализован; P0-1 per-agent auth (mnemos Phase 2); device-binding Telegram↔IDE; HMAC-подпись webhook/SSE | M | 2-3 спринта | Real-time bidirectional sync; Telegram пишет в активную IDE-сессию |
| **Phase 2 — Native extension** | Нативное VSCode-расширение поверх стабилизированного MCP-контракта; rich UI (дерево сессий, inline-правки) | L | 3-4 спринта | Только если Phase 0/1 докажут ценность по метрике ≥50% steering |

## 5. Принятые residual risks

| Risk | Mitigation | Acceptance rationale |
|---|---|---|
| Phase 0 read-only bridge не даёт real-time «что сейчас» | Phase 0 отдаёт последний checkpoint («что произошло»); real-time — Phase 1 | Базовый use-case «увидеть состояние» покрывается checkpoint'ом; real-time — отдельная фаза с явным гейтом |
| Spoofing через скомпрометированный Telegram (Phase 1) | MFA на Telegram + device-binding подпись; allowFrom остаётся single-user | Blast radius ограничен одним разработчиком; MFA — стандартная гигиена |
| Code snippets в Telegram (Information disclosure) | opt-in per-session + reuse mnemos federation moderation (secrets detector, PII scrubber, refuse threshold 0.8 из PR #99) | Разработчик явно понимает риск; moderation pipeline уже production-ready |
| mnemos workflow_status Phase 1 weak identity (Elevation of privilege) | P0-1 per-agent auth — Phase 1 гейт (real-time bidirectional sync); Phase 0 read-only не расширяет spoofing surface | Chair принял компромисс: Phase 0 односторонний (IDE→recall, без записи из Telegram), spoofing не применим; Security Engineer dissent зафиксирован (предпочитал жёсткий Phase 0 гейт) |
| Webhook/SSE tampering (Phase 1) | HMAC-подпись, verification в extension, отказ от unsigned events | Стандартная практика подписанных webhook'ов |
| Дрейф идентичности при попарной синхронизации | Отвергнута попарная модель; единый canonical id через mnemos | Архитектурное решение комитета (Product Architect) |

## 6. Open questions

1. **Hermes API sessions endpoint** — подтверждает ли spike, что conversation id = session id? Если нет — какой формат session id принимает bridge? Owner: `@GCW: Senior System Engineer` (spike Phase 0).
2. **mnemos session id стабильность** — подтверждает ли mnemos-owner, что `mnemos:session` id стабилен как контракт (не реализация)? Owner: `@GCW: Tech Lead` → mnemos-owner.
3. **`workflow_status` (#96) готовность** — когда #96 landed? Блокирует Phase 1, не Phase 0. Owner: mnemos repo (GitHub issue #96).
4. **Метрика успеха** — зафиксировать baseline «доля мобильных прерываний, завершённых полезным steering-действием» до старта Phase 0 MVP. Owner: `@GCW: Product Analyst`.

## 7. Связанные артефакты

- Протокол: 2026-07-19-hermes-vscode-integration.md
- ADR: docs/en/adr/0016-hermes-vscode-integration.md (после авторства Tech Writer)
- Memory platform: `<memory-record-id>` (proposal), `<decision-record-id>` (decision)
- Related issues: memory-platform tickets #96 (workflow_status), #97 (pilot tags), agent-platform integration matrix (docs/en/integrations.md Tier 2.1 Telegram bot gateway)
