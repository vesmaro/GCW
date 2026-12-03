# Предварительная задача: Интеграция Hermes ↔ VSCode (cross-session steering)

**Статус:** Deferred — ожидает готовности кросс-памяти как функционала (блокер).
**Статус (ревалидировано 01.12):** разблокирован на Phase 0 (Spike) — блокеры §6 сняты в vesma v6.x, revisit-триггеры §7 сработали (борд-карточка `1584b8c1`, ТЛ-проверка 01.12). Спайк-исполнение: `@GCW: Senior System Engineer`, worktree `wt/hermes-phase0-spike`.
**Дата оформления:** 2026-07-19
**Owner:** @GCW: Tech Lead
**Тип:** предварительная архитектурно-структурная спецификация; финализируется после разблокировки.

---

## 1. Проблема

Разработчик работает над проектами в VSCode на ноутбуке. Когда физически отсутствует рядом с ноутбуком, хочет управлять активными coding-сессиями через Telegram→Hermes: видеть состояние сессии, ставить задачи, отслеживать выполнение, получать актуальные данные, вносить real-time корректировки. Сейчас Hermes (кластер) и VSCode (ноутбук) — раздельные миры без общей идентичности сессии; действие с телефона начинает новый контекст, а не продолжает активный.

## 2. Цель

Сквозная continuity сессии между VSCode Copilot Chat и Hermes (Telegram-канал): единое session identity, видимое из обоих каналов; steering с телефона продолжается в тот же контекст, что и работа в IDE.

## 3. Архитектурный набросок (предварительный)

- **Каноническая идентичность сессии:** `mnemos:session` id — общий ключ для всех каналов (VSCode, Hermes Telegram, dashboard). Не попарная синхронизация.
- **Интеграционный слой:** MCP-сервер `hermes-bridge-mcp` (вариант B комитета) — экспозинг Hermes sessions, task queue, mnemos recall в VSCode Copilot Chat. Переиспользует mnemos MCP (19 tools) + federation sync + Hermes OpenAI-compat API :<api-port>.
- **Telegram-бот Hermes:** равноправный канал (расширяется командами `/session <id>`, `/task <id> <text>`), не fallback-заменитель.
- **Real-time sync:** Phase 1, через webhook adapter Hermes (:<webhook-port>, сейчас закрыт) + SSE, с HMAC-подписью и device-binding.

## 4. Варианты (предварительный выбор — B)

| Вариант | Что | Усилие | Статус |
|---|---|---|---|
| A — VSCode extension (native) | WebView + IPC + auth с нуля | L (3-4 спринта) | Phase 2, после стабилизации session-контракта |
| **B — MCP server** | `hermes-bridge-mcp`, reuse mnemos MCP + Hermes API | **S–M (1-2 спринта)** | **Предварительный выбор — Phase 0** |
| C — Web dashboard extension | Расширение dashboard :<dashboard-port> | M | Отклонён (нет IDE-context) |
| D — Telegram-only как замена | Команды поверх существующего бота | S | Отклонён как замена; принят как peer-канал |

Попарная синхронизация каналов (N×N мостов) отвергнута — дублирует mnemos federation Phase 0 и плодит дрейф идентичности.

## 5. Структурное понимание (фазы)

| Фаза | Что | Сложность | Гейт |
|---|---|---|---|
| **Phase 0 — Spike** | Подтвердить Hermes API sessions endpoint (conversation id = session id?), прототип `hermes-bridge-mcp` с 1 tool (`hermes_recall_project`) | S (0.5 спринта) | Spike report: контракт session_id подтверждён или скорректирован |
| **Phase 0 — MVP** | `hermes-bridge-mcp` 4-6 read-only tools; Telegram `/session`, `/task` команды; session_id контракт зафиксирован | S–M (1-2 спринта) | Из IDE видны Hermes-сессии через mnemos recall; из Telegram — та же сессия по session_id |
| **Phase 1 — Real-time** | webhook adapter :<webhook-port> + SSE `hermes_watch_session`; `workflow_status` (memory-platform ticket #96); P0-1 per-agent auth; device-binding; HMAC | M (2-3 спринта) | Bidirectional real-time sync; Telegram пишет в активную IDE-сессию |
| **Phase 2 — Native extension** | Нативное VSCode-расширение поверх стабилизированного MCP-контракта | L (3-4 спринта) | Только если Phase 0/1 докажут ценность по метрике |

## 6. Блокер (почему задача отложена)

Готовность **кросс-памяти как функционала** — не только инфраструктура, а полный end-to-end опыт:

| Компонент | Статус на 2026-07-19 |
|---|---|
| mnemos federation Phase 0 (export/import MCP, sync CLI, compact format, moderation) | **Shipped** — PR #99 merged в `dev-security-federation` |
| `workflow_status` (memory-platform ticket #96) — live session state (active/paused/blocked) | **Не реализован** — нужен для Phase 1 real-time |
| pilot `mnemos_tags` (#97) — verdict по группировке инструментов | **В roadmap**, verdict ожидается |
| P0-1 per-agent auth (mnemos Phase 2) | **Не реализован** — нужен для Phase 1 bidirectional |

Без #96 Phase 0 read-only bridge технически возможен на чекпойнтах, но владелец решил сначала дождаться полной готовности кросс-памяти, затем уточнять архитектуру под неё.

### Ревалидация блокеров — 01.12 (против vesma v6.x)

Примечание: пак mnemos переименован в **vesma** (v6.x); surface-именование `mnemos_*` → `vesma_*`, канонический тег-префикс `vesma:` (legacy `mnemos:` — входной алиас). «mnemos MCP (19 tools)» из §3 в текущей поставке — `vesma mcp-server` (stdio).

| Компонент | Статус 19.07 | Статус 01.12 | Доказательство |
|---|---|---|---|
| mnemos federation Phase 0 | Shipped (PR #99 в `dev-security-federation`) | **Shipped, эволюционировал** | CLI `vesma sync` (federation batch sync export/import), `vesma export/import`; cross-host roundtrip подтверждён 30.07 (record в `integrations/hermes/README.md`) |
| `workflow_status` (#96) | Не реализован | **Shipped** | MCP-tool `vesma_workflow` (set/get/history; статусы open/in-progress/blocked/resolved/done/withdrawn; server-side state machine, lock + stale-lock auto-release, audit log) и CLI `vesma workflow`. Phase 0 не требует, Phase 1 гейт снят |
| pilot `mnemos_tags` (#97) | В roadmap | **Shipped** | MCP `vesma_tags` (rename/remove/add, dry_run по умолчанию) + `vesma_tags_rename`; CLI `vesma tags`; канонический префикс `vesma:` с v6.0 |
| P0-1 per-agent auth | Не реализован | **Shipped (enforced)** | ADR-0050 enforced agent-namespaces; живой отказ при namespace-violation подтверждён 01.12 (ТЛ-проверка). Surface-корроборация: `vesma_save_context(agent=…)` — first-writer-wins binding, mismatch → reject; `vesma_filter` — project mismatch fail-closed; CLI `vesma auth`, `vesma agent-token` |

Вердикт ревалидации: все четыре пункта §6 закрыты shipped-функционалом vesma v6.x (3 shipped, 1 shipped+enforced; частичных/отсутствующих нет). Спайк-отчёт Phase 0 — в `integrations/hermes/bridge/README.md` (прототип) и отчёте волны.

## 7. Revisit triggers (когда вернуться к задаче)

1. `workflow_status` (memory-platform ticket #96) landed в mnemos. — **✅ сработал (ревалидировано 01.12):** `vesma_workflow` shipped (см. §6).
2. pilot `mnemos_tags` (#97) verdict получен. — **✅ сработал (ревалидировано 01.12):** `vesma_tags` shipped, канонический префикс `vesma:` (см. §6).
3. Владелец подтверждает: кросс-память как функционал готова к использованию интеграцией. — **✅ сработал (ревалидировано 01.12):** ТЛ-проверка на борд-карточке `1584b8c1` — «блокеры сняты в vesma v6.x, задача разблокирована на Phase 0».

Итог: все три триггера сработали — по §11 следует переоткрытие задачи (уточнение архитектуры под актуальное состояние vesma, финализация ADR-0016, разблокировка backlog). Phase 0 Spike выполняется 01.12 в worktree `wt/hermes-phase0-spike`.

После срабатывания триггеров — созыв нового АрхКом (или повторное открытие этого) для уточнения архитектуры под актуальное состояние mnemos, финализации ADR, разблокировки backlog.

## 8. Безопасность (предварительно, до уточнения после разблокировки)

- **Spoofing через Telegram** → MFA + device-binding (Phase 1).
- **Code snippets в Telegram (Information disclosure)** → opt-in per-session + reuse mnemos moderation pipeline (PR #99: secrets detector, PII scrubber, refuse threshold 0.8).
- **mnemos weak identity (Elevation of privilege)** → P0-1 per-agent auth как Phase 1 гейт (Phase 0 read-only не расширяет spoofing surface).
- **Webhook/SSE tampering** → HMAC-подпись (Phase 1).

## 9. Метрика успеха (предварительная)

Доля мобильных прерываний, завершённых полезным steering-действием (не «дождусь ноутбука»), растёт с baseline ≤10% до ≥50% за 4 недели использования. Baseline зафиксировать до старта Phase 0 MVP.

## 10. Артефакты (draft, не финализированы — ожидают разблокировки)

| Артефакт | Путь | Статус |
|---|---|---|
| Предварительная задача (этот файл) | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration-task.md` | team-local, зафиксирован |
| Protocol | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration.md` | team-local, draft |
| Architectural contract | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration-contract.md` | team-local, draft |
| ADR | `docs/adr/0016-hermes-vscode-integration.md` | **не закоммичен**, статус «Accepted (conditional)» — должен быть уточнён до «Deferred» или удалён после разблокировки |
| Backlog | `<legacy-state>/tasks/<platform>/tasks.yaml` (platform task ids, draft rows) | draft, заморожен до разблокировки |
| Memory proposal | id `<memory-record-id>` (open-question) | зафиксирован |
| Memory decision (предварительный) | id `<memory-record-id>` (decision) | **статус меняется на deferred** — см. новую open-question ниже |

## 11. Следующее действие после разблокировки

1. Созвать АрхКом (или переоткрыть этот) для уточнения архитектуры под актуальное состояние mnemos (#96, #97, P0-1).
2. Уточнить/перезаписать ADR-0016 (статус → Accepted или Reject) и закоммитить.
3. Разблокировать backlog AN-T001..T007, делегировать spike T001 → Senior System Engineer.
4. Зафиксировать baseline метрики (Product Analyst).
