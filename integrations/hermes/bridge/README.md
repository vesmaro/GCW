# hermes-bridge-mcp — Phase 0 PROTOTYPE

**Статус: PROTOTYPE (Phase 0 Spike, 01.12).** Каркас для ревью. Не подключён
ни к какому рантайму, не зарегистрирован ни в каком MCP-конфиге, никаких
записей не делает. Production-решение о месте жизни моста (internal project repo,
`services/hermes-bridge-mcp/`) — за АрхКомом (`contract.md` §1); этот каркас —
доказательство реализуемости и носитель спайк-вердиктов.

## Surface

Ровно один read-only tool:

```text
hermes_recall_project(project_slug: str, query: str = "", limit: int = 5) -> dict
```

- `query` задан → гибридный поиск `vesma_search`, **published-only**
  (raw/processing записи через мост не выходят);
- `query` пуст → `vesma_recall_context` (последний checkpoint-контекст проекта);
- любой сбой → `{"ok": false, "error": {"kind": ..., "message": ...}}`
  (упрощение против канонической MCP isError-семантики — на ревью MVP).

Read-only гарантируется в коде: белый список `ALLOWED_VESMA_TOOLS`
(`vesma_search`, `vesma_recall_context`); write-инструменты vesma из моста
недостижимы (тесты проверяют отказ до spawn'а бэкенда). Это соответствует
принятому в `contract.md` §5 residual risk «Phase 0 read-only не расширяет
spoofing surface».

## Архитектура

```text
MCP-клиент (IDE) ──stdio──> hermes-bridge-mcp ──spawn stdio──> vesma mcp-server ──> стор vesma
                            (этот каркас)                      (per-call lifecycle)
```

Бэкенд поднимается как child-процесс на каждый вызов и закрывается в том же
task. Это осознанный трейд-офф: MCP stdio-транспорт — anyio task-group CM,
который обязан входить/выходить в одном task; persistent-соединение, входящее
в одном `tools/call`-handler'е и закрываемое из другого, падает с
`Attempted to exit a cancel scope...` и убивает бэкенд (воспроизведено живьём
в спайке 01.12). Persistent worker-task — оптимизация MVP, для infrequent
read-only recall цена spawn ~1–2 с приемлема.

## Вердикт спайка по контракту session_id (Phase 0 gate)

**Скорректирован.** Формула `contract.md` §3 «`session_id` = id записи
памяти в хранилище = Hermes conversation id» неточна (что и предсказывал
open question §6.1 контракта).

Каноническая идентичность сессии Hermes — **нативный `session_id`**:

- формат `YYYYMMDD_HHMMSS_<8hex>` (например `20260729_064622_4c638e98`),
  персистентный, SQLite SessionDB, с `parent_session_id` (fork-lineage),
  `end_reason`, `title`, token-счётчиками;
- `session_key` (`agent:main:<platform>:<chat_type>:<chat_id>`) — это
  **routing-ключ**, не идентичность: не стабилен между ресетами;
- OpenAI-compat `/v1/chat/completions` stateless по умолчанию; continuity —
  opt-in через заголовок `X-Hermes-Session-Id`, scoping памяти —
  `X-Hermes-Session-Key`;
- native sessions API на :<api-port> (Bearer `API_SERVER_KEY`): `GET /api/sessions`
  (`?limit/&offset/&source`), `GET /api/sessions/{id}/messages`,
  `POST /api/sessions/{id}/fork`, machine-readable `GET /v1/capabilities`
  (`session_continuity_header=X-Hermes-Session-Id`);
- join с памятью: vesma-плагин Hermes уже пишет
  `metadata.session_id` = Hermes session_id — мост джойнится по нему,
  а не по id записи памяти.

Доказательства (две независимые живые пробы, зафиксированные в памяти):
30.07 — под релизом `<internal-project>-hermes` (NousResearch/hermes-agent, ns `<cluster-namespace>`),
память `4000ca25`; 10.10 — `GET /api/sessions` (27 живых сессий),
`GET /api/sessions/:id/messages` (полный транскрипт), память `785504b5`.

**Ограничение честности:** из окружения спайка 01.12 кластер недостижим
(слушателей <api-port>/<webhook-port>/<dashboard-port> нет — кластер в pod-сети `<cluster-namespace>`), живая
ре-проба не выполнялась. Вердикт опирается на задокументированные пробы
30.07/10.10 и помечает **«ожидает повторной живой пробы»** перед гейтом
Phase 0 MVP (проба из среды с сетевой досягаемостью кластера: доска/борд-под,
не ноутбучная песочница).

## Запуск (прототипно, без регистрации)

```bash
cd integrations/hermes/bridge
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'   # или: mcp pytest
.venv/bin/python -m pytest          # 18 контрактных тестов
```

Ручной stdio-сервер (клиентской сессии, НЕ в mcp-config):

```bash
.venv/bin/python -m hermes_bridge_mcp
```

Бэкенд настраивается через env `HERMES_BRIDGE_VESMA_CMD`
(по умолчанию `vesma mcp-server`; shlex-парсинг).

## Gotcha среды (distrobox): store fork-refusal

Голый spawn `vesma mcp-server` из песочницы distrobox отклоняется
`LegacyStoreForkRefused` (ADR-0044 gate 5 «no silent store split»): `$HOME`
внутри distrobox — fresh `.vesma` при существующем legacy-каталоге
хранилища пре-6.0.
Рабочий вариант для прототипа — пин среды child-процесса на host-HOME,
где лежит канонический стор:

```bash
HOME=<user-home> \
HERMES_BRIDGE_VESMA_CMD="vesma mcp-server --config <user-home>/.vesma/config.yaml" \
  .venv/bin/python -m hermes_bridge_mcp
```

Это **пин среды, не миграция данных**; правильное долгосрочное решение —
операторский `vesma migrate-store` (ADR-0044), вне скоупа спайка. Для MVP:
bridgе должен пинить стор явно, никогда не полагаясь на неявный `$HOME`-резолв.

## Живое подтверждение (smoke 01.12)

Из песочницы, против локального стора vesma (host-HOME пин):

- `{"project_slug": "<internal-project>", "query": "hermes session api", "limit": 2}`
  → `ok:true`, реальные published-записи проекта;
- `{"project_slug": "BAD SLUG!!"}` → `{"ok": false, "kind": "invalid_arguments"}`;
- `{"project_slug": "gcw"}` (без query) → `ok:true`, checkpoint-контекст проекта.

## Границы и что НЕ сделано (честно)

- Нет `hermes_list_sessions` / `hermes_get_session`: из этого окружения
  :<api-port> недостижим — фейковать их нечем; это Phase 0 MVP после живой пробы.
- Нет transport-level интеграционных тестов в pytest (per-call spawn против
  живого стора сделан ручным smoke'ом); автотест с мок-stdio-бэкендом — MVP.
- Нет персистентного соединения (см. Архитектуру), нет ретраев/таймаутов
  на вызов (сырой прототип), нет метрик — одна структурная log-строка на
  вызов в stderr.
- Пакет не публикуется, в install-пайплайн GCW не встраивается.
