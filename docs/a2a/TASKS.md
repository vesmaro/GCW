# A2A Implementation Tasks

> **Audience**: Project owner + each task's owning senior
> **Goal**: Distribute the A2A routing protocol work as concrete, owner-assigned tasks

## Как пользоваться этим файлом

1. **Ты** (project owner) создаёшь новую сессию
2. Выбираешь агента (например, `GCW: SRE/DevOps`)
3. Говоришь ему: «Открой `docs/a2a/TASKS.md` и найди свои задачи (помечены твоим тегом `[OWNER: ...]`). Возьми в работу, начни с первой.»
4. Агент читает свои задачи и реализует их

## Статусы

- `[ ]` — не начато
- `[~]` — в работе
- `[x]` — завершено
- `[!]` — заблокировано (нужно решение owner'а)

---

## Phase 1: Contract (this PR — GCW 0.6.0)

Контракт, схемы, генератор, тесты. **Уже сделано** в текущей ветке `feat/0.5-handoff-fallback` (будет PR #2 после merge PR #1).

| # | Task | Owner | Status | Файл |
|---|---|---|---|---|
| 1.1 | A2A протокол (спека + схемы) | [OWNER: GCW: Agent Architect] | `[x]` | `docs/a2a/{README,architecture,protocol-spec,vesma-requirements,integration-guide}.md` |
| 1.2 | JSON Schema для Agent Card | [OWNER: GCW: Agent Architect] | `[x]` | `docs/a2a/schemas/agent-card.schema.json` |
| 1.3 | JSON Schema для A2A message | [OWNER: GCW: Agent Architect] | `[x]` | `docs/a2a/schemas/a2a-message.schema.json` |
| 1.4 | Generator `scripts/generate_a2a_cards.py` | [OWNER: GCW: Agent Architect] | `[x]` | `scripts/generate_a2a_cards.py` |
| 1.5 | Тесты schema + consistency | [OWNER: GCW: Agent Architect] | `[x]` | `tests/test_a2a_cards.py` |
| 1.6 | RFC-0001 с обоснованием | [OWNER: GCW: Agent Architect] | `[x]` | `docs/rfcs/0001-a2a-routing.md` |
| 1.7 | Routing protocol update (en + ru) | [OWNER: GCW: Docs Writer] | `[ ]` | `docs/{en,ru}/routing-protocol.md` |
| 1.8 | CHANGELOG v0.6.0 | [OWNER: GCW: Agent Architect] | `[ ]` | `CHANGELOG.md` |
| 1.9 | **Universal A2A repo** (создать отдельный git) | [OWNER: Project Owner] | `[!]` | внешний репо `<universal-a2a-repo>` |

---

## Phase 2: MCP Server (PR #3)

Реализация `gcw-orchestrator` MCP-сервера. **Нужен SRE/DevOps**.

| # | Task | Owner | Status | Файл |
|---|---|---|---|---|
| 2.1 | Создать Python-пакет `mcp/gcw-orchestrator/` | [OWNER: GCW: SRE/DevOps] | `[x]` | `mcp-servers/gcw-orchestrator/` (relocated to sibling workspace `<user-home>/<sibling-workspaces>/`) |
| 2.2 | Реализовать тулзу `send_a2a(target, reason, summary, ...)` | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/server.py` |
| 2.3 | Loop controller (depth ≤ 3, dedup по chain) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/loop.py` (см. `routing.py`) |
| 2.4 | Budget enforcer (3 calls/conversation) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/budget.py` (см. `routing.py`) |
| 2.5 | Destructive action gate (intent == "destructive-action-request" → user consent) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/destructive.py` |
| 2.6 | In-memory + file-based fallback (`~/.gcw/a2a-messages.jsonl`) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/persistence.py` |
| 2.7 | `mcp/mcp.json` обновлён с новым сервером | [OWNER: GCW: SRE/DevOps] | `[x]` | `mcp/mcp.json` (точка входа) |
| 2.8 | Unit-тесты для каждой проверки (R1-R5) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/tests/` |
| 2.9 | E2E тест: senior A → senior B (с mock'ом VS Code) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp-servers/gcw-orchestrator/tests/e2e/` |
| 2.10 | Деплой + smoke test в рабочем VS Code | [OWNER: GCW: SRE/DevOps] | `[ ]` | n/a |

**Definition of done**:

- [ ] `make install-all` поднимает MCP-сервер
- [ ] Из VS Code Chat можно вызвать `send_a2a` через тулзу
- [ ] Loop detection: 4-hop цепочка REJECT'ится
- [ ] Budget: 4-й A2A-вызов REJECT'ится
- [ ] File-based fallback работает (если in-memory отключен)

---

## Phase 3: 3-senior PoC (PR #4)

Интеграция MCP-тулзы в 3 senior'ов. **Нужен Agent Architect + Tech Lead**.

| # | Task | Owner | Status | Файл |
|---|---|---|---|---|
| 3.1 | Выбрать 3 senior'а для PoC: SSE, DBA, QA | [OWNER: GCW: Tech Lead] | `[ ]` | n/a |
| 3.2 | Добавить в `*.agent.md` блок "A2A usage: if not mine, call send_a2a" | [OWNER: GCW: Agent Architect] | `[ ]` | `plugins/gcw-engineering/agents/senior-system-engineer.agent.md` + DBA + QA |
| 3.3 | Расширить `tool_profile` для этих 3 senior'ов (добавить MCP-тулзу) | [OWNER: GCW: Agent Architect] | `[ ]` | `tool-profiles.yaml` |
| 3.4 | Реальный end-to-end test (без mock'ов) | [OWNER: GCW: Tech Lead] | `[ ]` | `tests/test_a2a_e2e.py` |

---

## Phase 4: All 21 seniors (PR #5)

Расширение на всех senior'ов. **Agent Architect**.

| # | Task | Owner | Status | Файл |
|---|---|---|---|---|
| 4.1 | Добавить A2A Step в каждый из 21 `*.agent.md` | [OWNER: GCW: Agent Architect] | `[ ]` | `plugins/*/agents/*.agent.md` |
| 4.2 | Routing keyword coverage check (если senior без keywords — fallback на Chief of Staff) | [OWNER: GCW: Agent Architect] | `[ ]` | `tests/test_a2a_routing_coverage.py` |
| 4.3 | Проверить, что каждый senior имеет хоть какие-то routing_keywords | [OWNER: GCW: Agent Architect] | `[ ]` | `a2a/agents/*.json` (ручная правка) |

---

## Phase 5: Vesma Integration (PR #6)

Подключение Vesma к MCP. **SRE/DevOps + Vesma team**.

| # | Task | Owner | Status | Файл |
|---|---|---|---|---|
| 5.1 | Vesma team реализует 5 endpoint'ов | [OWNER: Vesma team] | `[!]` | `<project-root>` |
| 5.2 | MCP подключается к Vesma REST API | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp/gcw-orchestrator/vesma_client.py` |
| 5.3 | File-based fallback остаётся (если Vesma down) | [OWNER: GCW: SRE/DevOps] | `[ ]` | `mcp/gcw-orchestrator/persistence.py` |
| 5.4 | Cross-session search (bonus endpoint `/v1/search`) | [OWNER: GCW: SRE/DevOps] | `[ ]` | n/a |
| 5.5 | `tests/test_vesma_integration.py` — round-trip с настоящим Vesma | [OWNER: GCW: SRE/DevOps] | `[ ]` | `tests/` |
| 5.6 | Документация для Vesma team — контракт уже в `docs/a2a/vesma-requirements.md` | [OWNER: GCW: Docs Writer] | `[ ]` | `docs/a2a/vesma-requirements.md` (cross-link) |

---

## Phase 6: Other Runtimes (по запросу)

CLI, web, external agents. **SRE/DevOps**.

| # | Task | Owner | Status |
|---|---|---|---|
| 6.1 | CLI-обёртка вокруг MCP | [OWNER: GCW: SRE/DevOps] | `[ ]` |
| 6.2 | Web-обёртка (FastAPI + WebSocket) | [OWNER: GCW: SRE/DevOps] | `[ ]` |
| 6.3 | External agent registration flow (signing + agent_card validation) | [OWNER: GCW: Senior Security Engineer] | `[ ]` |

---

## Сводный план по времени

| Phase | Зависит от | Трудозатраты | Кто делает |
|---|---|---|---|
| **1: Contract** | — | 1 неделя | Agent Architect (уже сделано) |
| **2: MCP MVP** | Phase 1 | 1-2 недели | SRE/DevOps |
| **3: 3-senior PoC** | Phase 2 | 1 неделя | Agent Architect + Tech Lead |
| **4: All seniors** | Phase 3 | 1 неделя | Agent Architect |
| **5: Vesma** | Phase 2 | 1-2 недели | SRE/DevOps + Vesma team |
| **6: Other runtimes** | Phase 5 | по запросу | SRE/DevOps |

**Итого до production-ready multi-agent**: 5-7 недель.

---

## Cross-references

- [RFC-0001: A2A Routing Protocol](../rfcs/0001-a2a-routing.md) — основной RFC
- [architecture.md](architecture.md) — Mermaid-диаграммы всех сценариев
- [protocol-spec.md](protocol-spec.md) — формальная спека
- [vesma-requirements.md](vesma-requirements.md) — контракт с Vesma
- [integration-guide.md](integration-guide.md) — как подключить нового senior'а

---

## Tracking

- PR #1 (GCW 0.5.0 — handoffs + minimax-m3 + tool profiles): **open, awaiting review**
- PR #2 (GCW 0.6.0 — A2A contract + generator): **this PR**
- PR #3 (MCP server): not yet
- PR #4-6: not yet
