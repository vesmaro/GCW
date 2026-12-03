# Архитектурный комитет — 2026-07-19 — Hermes ↔ VSCode cross-session integration

## Решение

**Статус (обновлён 2026-07-30):** ПРИНЯТО (Phase 0 разблокирован). Базовый блокер — готовность кросс-памяти — снят: mnemos v2.12.1 в main (federation Phase 0 + hardening B1-B4 + CR#1-8 + AuthMiddleware fix), cross-host roundtrip end-to-end протестирован 2026-07-27, образы 2.12.0/2.12.1 в GHCR, mnemos chart merged (PR #1/#2/#3 в платформу агентов). `workflow_status` (#96), `mnemos_tags` pilot (#97), P0-1 per-agent auth — остаются OPEN в mnemos repo, но это **внешние зависимости Phase 1** (не Phase 0), переведены в task:queue project-mnemos (mnemos id 03c3ff9b / 62fe83c7 / 7d864c91).

Принять вариант B (MCP server `hermes-bridge-mcp`) как Phase 0 интеграции Hermes↔VSCode, с канонической идентичностью сессии через `mnemos:session` id; Telegram-бот остаётся равноправным каналом (вариант D — параллельный fallback, не заменитель). Варианты A (VSCode extension) и C (web dashboard) отложены: A — на Phase 2 после стабилизации session-контракта, C — отвергнут (нет IDE-context). Real-time SSE/webhook — Phase 1, блокируется на `workflow_status` (#96), `mnemos_tags` (#97) и P0-1 per-agent auth (все три в task:queue project-mnemos). Контракт: см. `2026-07-19-hermes-vscode-integration-contract.md`. ADR: `docs/adr/0016-hermes-vscode-integration.md` (обновлён 2026-07-30). Mnemos: см. ниже.

### Update 2026-07-30 — разблокировка Phase 0

Владелец 2026-07-30 подтвердил готовность кросс-памяти для Phase 0 и подтвердил разделение проектов (задачи memory-platform #96/#97/P0-1 — отдельная сессия <memory-project>, не платформа агентов). Сверка фактов через `GH_CLASSIC_TOKEN` (scopes repo+write:packages):

- mnemos #96 workflow_status — OPEN (Phase 1 гейт, не Phase 0)
- mnemos #97 mnemos_tags pilot — OPEN (Phase 1 опционально)
- mnemos P0-1 per-agent auth — нет issue, Phase 2 backlog (Phase 1 гейт)
- mnemos v2.12.1 latest release, federation end-to-end протестирована 2026-07-27
- agent-platform PRs #1/#2/#3 merged (chart + image bump + agentctl ensure-token)
- GHCR образы 2.12.0/2.12.1 существуют (бывший блокер ImagePullBackOff снят)

## Участники

- `@GCW: Tech Lead` — chair, engineering owner, вызвал решение
- `@GCW: Product Architect` — системная форма, продуктовая стратегия (mandatory)
- `@GCW: Product Analyst` — пользовательское влияние, JTBD, MVP scope (mandatory, product-affecting)
- `@GCW: Senior Security Engineer` — threat model, risk acceptance (mandatory, security-affecting)
- `@GCW: Senior System Engineer` — техническая реализуемость, стоимость (optional, по вызову chair)

## Повестка

Разработчик работает над проектами в VSCode на ноутбуке. Когда физически отсутствует, хочет управлять сессиями через Telegram→Hermes: видеть сессии друг друга, ставить задачи, отслеживать выполнение, получать актуальные данные по сессии, вносить корректировки real-time. Предложен интеграционный слой через 4 компонента (VSCode extension/MCP, session bridge, Telegram-канал, real-time sync). Блокер: готовность кросс-памяти mnemos — снят (PR #99 смержен, federation Phase 0 готова).

## Позиции участников

### Product Architect

**Position:** conditional — рекомендую MVP на варианте B (MCP server) при условии, что комитет сначала зафиксирует mnemos session id как каноническую идентичность сессии; без этого интеграция превратится в четыре разрозненных канала.

Обоснование: интеграция вписывается в платформу агентов как расширение MVP в сторону cross-device continuity. Варианты C и D отвергнуты — убирают IDE-context. Попарная синхронизация каналов отвергнута — дублирует mnemos federation Phase 0 и плодит дрейф идентичности. Условие: mnemos session id = canonical session identity (контракт), workflow_status (#96) поднимается из roadmap в предусловие, Telegram-бот остаётся равноправным каналом.

### Product Analyst

**Position:** conditional — рекомендую MVP на альтернативе B (MCP-сервер), откладывая VSCode-extension (A) и real-time SSE до тех пор, пока не landed `workflow_status` (#96); иначе мост к сессии строится поверх несуществующего фундамента.

Обоснование: реальный пользователь — соло-разработчик (single-operator repo из recall). Работа — continuity/steering мобилью, не «видеть сессии друг друга» (в соло-режиме «друг друга» нет). Telegram-бот уже shipped (внутренний бот управления, 2026-07-19) — канал управления есть, недостаёт общей идентичности сессии. ROI extension отрицателен при такой аудитории. Метрика успеха (фальсифицируемая): доля мобильных прерываний, завершённых полезным steering-действием, растёт с baseline ≤10% до ≥50% за 4 недели. Главный продуктовый риск — over-building (4 компонента для соло-MVP перегруженный scope).

### Senior Security Engineer

**Position:** conditional — интеграция реализуема, но только после закрытия P0-1 (per-agent auth в mnemos workflow_status) и введения явной model-to-device привязки; в текущем виде (Phase 1 weak identity) реалтайм-синхронизация через Telegram создаёт неприемлемый риск утечки исходного кода и истории чата.

Обоснование: предложение смешивает три trust boundaries (IDE-контекст, Hermes-сессия, mnemos-хранилище). STRIDE-анализ: S — spoofing через скомпрометированный Telegram (MFA + device-binding); I — disclosure code snippets через SSE (reuse mnemos moderation, opt-in per-session); E — elevation через weak identity (REJECT до P0-1); T — tampering webhook без подписи (HMAC); R — repudiation без единого session_id (immutable audit log); D — DoS checkpoint storm (rate-limit). ACCEPT: Telegram-канал при MFA + single-user allowFrom; code snippets при opt-in + moderation; SSE при HMAC. REJECT: интеграция до P0-1; проброс session_id без device-binding; webhook без подписи. Предпочитает B (меньше attack surface, нет отдельного extension-процесса с FS-доступом).

### Senior System Engineer

**Position:** recommend (conditional) — стартовать с варианта B (MCP server) на Phase 0, потому что он переиспользует готовый mnemos MCP surface и Telegram-бот Hermes; нативное VSCode-расширение (A) отложить на Phase 2 после стабилизации session-bridge.

Обоснование: компонентный разбор — B = новый MCP-сервер `hermes-bridge-mcp` (~4-6 tools, S–M, 1-2 спринта), переиспользует mnemos MCP (19 tools), Hermes API :<api-port>, federation sync CLI. A = L (3-4 спринта, WebView + auth + IPC с нуля). C — отвергнуть (нет IDE-context). D — S, Phase 0 параллельно с B как fallback-канал. Фазирование: Phase 0 = MCP + session-bridge через `mnemos:session` id + Telegram `/session <id>` команды; Phase 1 = real-time webhook :<webhook-port> + SSE + `workflow_status` (#96); Phase 2 = нативное расширение. Главный технический блокер: `workflow_status` (#96) не реализован — Phase 0 строить на чекпойнтах (read-only «что произошло»), Phase 1 блокировать на #96 (real-time «что сейчас»). Что строить с нуля: `hermes-bridge-mcp` (~300-500 строк Python), auth layer VSCode↔Telegram↔Hermes, webhook adapter включение + moderation-хук. Spike: Hermes API sessions endpoint (0.5 спринта) для подтверждения Phase 0 контракта.

## Challenge phase

**Product Architect ↔ Senior System Engineer** — расхождение по `workflow_status` (#96) как предусловию. Architect ставит #96 в предусловие MVP; System Engineer разделяет: Phase 0 — на чекпойнтах (достаточно read-only), Phase 1 — на #96 (real-time). Chair принимает позицию System Engineer: #96 — Phase 1 гейт, не Phase 0. Architect's условие «нечем отдавать актуальные данные» верно для real-time, но Phase 0 read-only bridge отдаёт последний checkpoint — это покрывает базовый use-case «увидеть, что произошло».

**Senior Security Engineer ↔ остальные** — расхождение по P0-1 (per-agent auth Phase 2). Security требует P0-1 как Phase 0 гейт. Chair частично отклоняет: Phase 0 bridge односторонний read-only (IDE → mnemos recall, без записи из Telegram в IDE-сессию) — spoofing/elevation surface не расширяется, потому что Telegram не пишет в IDE-сессию до Phase 1. P0-1 остаётся Phase 1 гейтом (real-time bidirectional sync). Security's REJECT «интеграция до P0-1» переформулирован как «bidirectional real-time sync до P0-1» — это сужение, не ослабление. Dissent зафиксирован: Security предпочитал жёсткий гейт, chair принял компромисс с явным разделением фаз.

**Product Analyst ↔ Product Architect** — расхождение по «друг друга» (множественные сессии). Analyst: реальный пользователь соло, «видеть сессии друг друга» не релевантно. Architect: формулировка предложения смешивает два продукта. Chair: принимаю формулировку Analyst — MVP scope = соло-разработчик, cross-session видимость между разными проектами одного пользователя (не между разными пользователями). Это сужает scope и убирает over-building risk.

**Все участники** — консенсус по варианту B (MCP server) как Phase 0. Расхождений нет. C и D-as-replacement отвергнуты единогласно; D как параллельный fallback-канал принят.

## Альтернативы отвергнуты

- **A — VSCode extension (native rich UI):** отложен на Phase 2. Причина: L-усилие (3-4 спринта), отрицательный ROI для соло-разработчика (Product Analyst), WebView+auth+IPC с нуля (System Engineer), расширяет attack surface без соразмерной пользы (Security). Реализуется только после стабилизации session-контракта на Phase 0/1.
- **C — Web dashboard расширение:** отвергнут. Причина: нет IDE-context — основная цель интеграции (управление из IDE + real-time корректировки) не достигается. Единогласно.
- **D — Telegram-only как замена:** отвергнут как заменитель. Причина: нет IDE-context. Принят как параллельный fallback-канал (вариант D-as-fallback) — Telegram-бот уже shipped, расширяется командами `/session <id>`, `/task` поверх существующего бота.
- **Попарная синхронизация каналов (N×N мостов):** отвергнута. Причина: дублирует mnemos federation Phase 0, плодит дрейф идентичности, 6 мостов при 4 каналах. Единый canonical id через mnemos — архитектурно чище (Product Architect).

## Следующие шаги

- Chair: записать архитектурный контракт (этот же ход) → `2026-07-19-hermes-vscode-integration-contract.md`
- Chair: делегировать `@GCW: Tech Writer` авторство ADR `docs/en/adr/0016-hermes-vscode-integration.md` (после записи mnemos decision)
- Chair: записать mnemos decision (этот же ход)
- Tech Lead: нарезка задач в backlog (Phase 0: `hermes-bridge-mcp` spike + реализация, Telegram `/session` команды, session id контракт)
- Spike (до Phase 0): Hermes API sessions endpoint — подтвердить, что conversation id = session id, 0.5 спринта, делегировать `@GCW: Senior System Engineer`

## Mnemos reference

- memory record id: `<memory-record-id>` (proposal, open-question)
- mnemos_add id: <запишется ниже> (decision, mnemos:decision + committee)
- Architectural contract: 2026-07-19-hermes-vscode-integration-contract.md
- ADR: docs/en/adr/0016-hermes-vscode-integration.md (после авторства Tech Writer)
