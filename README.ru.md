![GCW — General Coding Workflow](docs/assets/gcw-banner.svg)

# GCW — General Coding Workflow

> **GCW** = **G**eneral **C**oding **W**orkflow — харнес-агностичный слой
> командной кодинг-работы агентов: агентные скиллы, кастомные агенты, плагины
> и глобальные инструкции, устанавливаемые в разные харнесы (VS Code Copilot,
> zcode, pi), плюс установщик, симметрично разрешающий model tiers и tool
> profiles.

[English](README.md) | **Русский**

**Версия:** `v0.60.0` (2026-12-30) — консолидированный релизный поезд: групповое делегирование получает исполнимую рантайм-форму — CR-092 даёт лидеру легальный диспатч через carrier-сессию (транспортный словарь `carrier:l2-*`/`subagent-of:*`/`relay:tl`) и живой зонд `make probe-grants`, так что «инструменты объявлены» и «инструменты работают» совпадают; preflight перед отрезом прогоняет полную pytest-батарею (поправка ADR-0026, код выхода 5) — красное дерево больше не дойдёт даже до черновика тега; а цепочка зеркальной доставки сошлась в бою: один release-объект на тег (резолвер, видящий draft, с тредом id через write/check/flip), digest-манифесты, запиненные на epoch релиза, ожидание runner'а по условиям job'а, ре-раны, сходящиеся поверх уже написанных refs, и tools доставки, запиненные на ref носителя — в этом виде v0.59.0 и v0.59.1 впервые прошли весь путь полностью автоматически (CR-090, ADR-0046/0048).

> **🎯 Эталонная версия (reference baseline):** `v0.19.0` (2026-08-12) —
> назначенная владельцем **эталонная версия для отката**. Если будущий релиз
> что-то сломает, откатывайтесь к этому тегу: `git checkout v0.19.0`. Это
> проверенная known-good версия с полным набором инструкций GCW, anti-loop
> guard, A2A recovery chain и верифицированными правилами tool-efficiency.

---

## ✨ Возможности

| Возможность | Описание |
|---|---|
| 🧩 **Плагины и агенты** | 61 агент в 26 плагинах, каждый со своей специализацией |
| 📝 **Инструкции** | 38 `*.instructions.md` с правилами для всех агентов |
| 🛠️ **Скиллы** | 129 скиллов (канонические + плагин-локальные), зеркалируются в плагины, которые их объявляют |
| 🔒 **Безопасность** | §11/§11a/§11b/§11c честная отчётность + anti-loop guard, terminal-safety T1–T6, compromise disclosure |
| 🔄 **Git workflow** | Trunk-based, SemVer, Conventional Commits, release-completion gate |
| 🧠 **Память (Vesma pack)** | Кросс-сессионная память (recall / search / checkpoint) — возит [Vesma integration pack](https://github.com/vesmaro/vesma), а не GCW |
| 🤖 **A2A-маршрутизация** | Передача агент→агент с бюджетом цепочки, состоянием saga, подписанными сообщениями |
| ♻️ **A2A recovery chain** | 4-уровневое восстановление при сбое субагента: retry → tighter scope → **A2A switch** (fresh provider session) → escape hatch (NEW в v0.19.0) |
| ⚡ **Эффективность инструментов** | 8 правил для сокращения избыточных вызовов инструментов (точные запросы, пайплайны, кэширование, правило 3 ударов). NEW в v0.19.0 |

## 🔒 Безопасность

### §11 / §11a / §11b / §11c — честная отчётность + anti-loop guard

- **§11 (правдивость):** каждый пункт `✅ Done` ссылается на реальный
  вывод инструмента. Правило 5 запрещает придумывать расшифровку неизвестных
  имён, терминов и идентификаторов — неизвестное →
  `unknown — needs verification`.
- **§11a (проверка оркестратором):** оркестратор независимо перепроверяет
  `done` субагента перед передачей владельцу.
- **§11b (self-verify субагента):** после каждого действия,
  меняющего состояние (`edit`, `create_file`, `execute` с мутацией), субагент
  ОБЯЗАН запустить команду проверки (`git diff --stat`, `cat`, `make verify`)
  в том же ходе и сослаться на её вывод перед `Next: done`.
  «Инструмент вернул успех» — НЕ проверка.
- **§11c (anti-loop guard, НОВОЕ в v0.19.0):** любая последовательность
  проверок, перепроверок, re-delegation или re-read имеет ЖЁСТКИЙ ПОТОЛОК
  в 3 попытки одного действия. После 3 неудач → STOP, диагностика
  (terminal buffer overflow / обрыв потока провайдера / кэш file provider),
  отчёт `blocked: verification loop detected`. Закрывает инцидент
  2026-08-11, когда агент повторял `run_in_terminal` / `read_file` 20+ раз.
- **Verification gate:** 6 проверок перед любым `✅ Done`.
- **Доктрина escape-hatch Tech Lead:** Tech Lead делегирует
  по умолчанию; инструмент `edit` — это escape hatch для разблокировки на
  уровне шага ТОЛЬКО по детерминированным триггерам D503 (субагент
  заблокирован после повторных попыток), D408 (крах runSubagent после
  повторных попыток) или D451 (указание владельца). Шесть обязательных
  правил: уровень шага а не задачи, минимальное вмешательство, приоритет
  domain-экспертизы, порог агрегированных блокеров (3+), восстановление
  после transient-сбоев, цитирование кода триггера.
- **4-уровневая recovery chain Tech Lead (НОВОЕ в v0.19.0):** при сбое
  `runSubagent` — retry → tighter scope → **A2A switch** (fresh provider session
  через `send_a2a`) → escape hatch. A2A даёт специалисту чистое соединение
  с провайдером без загрязнения контекста оркестратора; escape hatch —
  крайний случай, не путь по умолчанию.

### Terminal safety (gate T1–T6)

- **`env | grep <любой шаблон>` ЗАПРЕЩЁН** — grep выбирает строки, он не маскирует значения.
- **NAME-suffix маскирование** (`TOKEN|KEY|SECRET|PASS|...`) — ловит секреты по ИМЕНИ переменной, а не по значению.
- **Флаг субагента `⚠️ COMPROMISE`** — субагент, обнаруживший секрет
  в любом выводе, ОБЯЗАН пометить это первой строкой своего `Output:`.

### Sensitive data — раскрытие компрометации

- **Два канала:** agent→owner И subagent→orchestrator. Оба раскрывают компрометацию в первом абзаце.
- **Оркестратор сканирует** вывод субагента на шаблоны секретов перед пересылкой — последняя линия обороны.

## 📦 Установка

```bash
git clone https://github.com/Korrnals/GCW.git
cd GCW
make install-all
```

Установить один bundle:

```bash
python3 scripts/manage_customizations.py install-plugin gcw-it-team
```

После `make install-all`:

- **Перезагрузите окно VS Code** — `Ctrl+Shift+P` → `Developer: Reload Window`.
  Реестр субагентов загружается один раз при старте; без reload новые или
  переименованные агенты не видны.
- `make sync-check` — проверяет синхронизацию репозитория и
  установленных файлов (плагины, агенты, инструкции, скиллы).
- `make verify` — полный verify-gate (схема, sync, перекрёстные ссылки).
- `make health-check` — проверяет установленных агентов на канонические имена инструментов VS Code.

### Интеграция с zcode

Тот же репозиторий разворачивается в профиль zcode (скиллы, агенты `gcw-*`,
слэш-команды, канон инструкций + always-on ядро в `AGENTS.md`):

```bash
make install-zcode ZCODE_HOME=/путь/к/<home>/.zcode   # затем перезапуск сессии zcode
make verify-zcode  ZCODE_HOME=/путь/к/<home>/.zcode
```

Корень профиля с чужими top-level каталогами (harness-нативное хранилище,
которого нативный набор не знает) отказывает вердиктом `UNCLAIMED-ROOT`.
**Манифест install-claims** документирует эту территорию: валидный claim
исключает каталог с нулём операций над ним, а истёкший, повреждённый или
schema-невалидный отказывает fail-closed. Claims пишет оператор с явным
confirm; файл живёт в `~/.config/gcw/install-claims.json`:

```bash
python3 -m installer claims add --path NAME --reason TEXT [--ttl-days N] [--yes]
python3 -m installer claims remove --path NAME [--yes]
```

Подробности: [docs/ru/zcode_integration.md](docs/ru/zcode_integration.md).

### Интеграция с Pi

Тот же репозиторий кормит **Pi** (`pi-coding-agent` + `pi-subagents`): агенты
GCW становятся Pi-субагентами, а скиллы — Pi-скиллами, видимыми через
`subagent({ action: "list" })`.

```bash
python3 -m installer install all --profile pi   # движковый pi-деплой (Ф3, engine-only)
make pi-install                        # тонкий бутстрап -> движковая установка (PI_AGENTS_DIR=/path для переопределения)
make pi-render-check                   # оракул рендера: свежий бридж-рендер == движковый
make pi-uninstall                       # удалить то, что установил легаси-мост
```

Подробности: [docs/ru/pi_integration.md](docs/ru/pi_integration.md).

### Интеграция с маркетплейсом плагинов VS Code

Тот же репозиторий потребляет продюсер маркетплейс-дистрибутива: `make
build-vscode-plugin` собирает самодостаточный маркетплейс агент-плагинов
(`plugins/gcw` + `.github/plugin/marketplace.json`, манифесты по спеке
Claude Code) для публикации как `Korrnals/vscode-plugins` и установки в один
клик из UI плагинов VS Code Copilot (**Chat: Plugins** → **Manage
Marketplaces**). Frontmatter агентов переводится при сборке (`model_tier` →
`model`, `tool_profile` → `tools`); версия плагина следует за версией релиза GCW.

```bash
make build-vscode-plugin      # собрать integrations/vscode-plugin/dist/ (gitignored)
make verify-vscode-plugin     # свежесть (--check) + структурная валидация
```

Подробности: [docs/ru/vscode_plugin_integration.md](docs/ru/vscode_plugin_integration.md).

## 🗂️ Навигация

- **Начало работы**
  - [Быстрый install + первый агент](docs/ru/getting-started.md)
  - [Установка в `~/.copilot`](docs/ru/global-install.md)
  - [Повседневные сценарии](docs/ru/usage.md)
  - [Интеграция с zcode](docs/ru/zcode_integration.md)
  - [Публичное зеркало — что публикуется и как](docs/ru/public-mirror.md)
- **Ключевые концепции**
  - [Что такое скилл (`SKILL.md`)](docs/ru/agent_skills.md)
  - [Что такое агент (`.agent.md`)](docs/ru/custom_agents.md)
  - [Prompts vs Skills](docs/ru/prompts-vs-skills.md)
  - [Настройка MCP-сервера](docs/ru/mcp_servers.md)
  - [Словарь инструментов (`toolsets`)](docs/ru/toolsets.md)
  - [Глобальные инструкции — каталог и справка](docs/ru/instructions.md)
  - [Заметки по Claude / кросс-вендорные](docs/ru/claude_integration.md)
- **Команда GCW IT Team**
  - [Протокол маршрутизации (Concierge + senior'ы)](docs/ru/routing-protocol.md)
  - [Каталог tool-профилей](docs/ru/tool-profiles.md)
  - [Индекс агентов](docs/ru/agents/README.md)
  - [Организация агентов — департаменты, отделы, группы](docs/ru/org-structure.md)
  - Senior-агенты:
    - [Concierge](docs/ru/agents/gcw-concierge/concierge.md)
    - [Product Architect](docs/ru/agents/gcw-product/product-architect.md) · [Analytics Lead](docs/ru/agents/gcw-product/analytics-lead.md) · [Data Analyst](docs/ru/agents/gcw-product/data-analyst.md)
    - [Tech Lead](docs/ru/agents/gcw-engineering/tech-lead.md) · [Senior System Engineer](docs/ru/agents/gcw-engineering/senior-system-engineer.md) · [Senior DBA](docs/ru/agents/gcw-engineering/senior-dba.md)
    - [Senior Frontend Developer](docs/ru/agents/gcw-frontend/senior-frontend-developer.md)
    - [UI/UX Designer](docs/ru/agents/gcw-design/ui-ux-designer.md)
    - [Senior QA Engineer](docs/ru/agents/gcw-qa/senior-qa-engineer.md)
    - [SRE/DevOps](docs/ru/agents/gcw-ops/sre-devops.md)
    - [Dataset Engineer](docs/ru/agents/gcw-ml/dataset-engineer.md) · [ML Engineer](docs/ru/agents/gcw-ml/ml-engineer.md) · [Neural Architect](docs/ru/agents/gcw-ml/neural-architect.md)
    - [Senior Security Engineer](docs/ru/agents/gcw-security/senior-security-engineer.md)
    - [Tech Writer](docs/ru/agents/gcw-techwriter/tech-writer.md)
    - [Researcher](docs/ru/agents/gcw-research/researcher.md)
    - [Troubleshooter](docs/ru/agents/gcw-troubleshoot/troubleshooter.md)
    - [Code Reviewer](docs/ru/agents/gcw-code-review/code-reviewer.md)
    - [Docs Writer](docs/ru/agents/gcw-docs/docs-writer.md)
    - [Executor](docs/ru/agents/gcw-executor/executor.md)
    - [Model Manager](docs/ru/agents/gcw-model-ops/model-manager.md)
    - [Session Operator](docs/ru/agents/gcw-session/session-operator.md)
- **Плагины** (устанавливаемые bundle)
  - [`gcw-it-team`](plugins/gcw-it-team/) — umbrella-bundle (все senior + Concierge)
  - [`gcw-concierge`](plugins/gcw-concierge/) — маршрутизатор первой линии
  - [`gcw-product`](plugins/gcw-product/) — Product Architect / Analyst / Data Analyst
  - [`gcw-engineering`](plugins/gcw-engineering/) — Tech Lead, Senior System Engineer, Senior DBA
  - [`gcw-frontend`](plugins/gcw-frontend/) — Senior Frontend Developer
  - [`gcw-design`](plugins/gcw-design/) — UI/UX Designer (design lead / design gate)
  - [`gcw-qa`](plugins/gcw-qa/) — Senior QA Engineer
  - [`gcw-ops`](plugins/gcw-ops/) — SRE/DevOps
  - [`gcw-gitops`](plugins/gcw-gitops/) — Git Workflow Specialist: ветвление, SemVer, релизы
  - [`gcw-ml`](plugins/gcw-ml/) — ML-департамент: Dataset Engineer / ML Engineer / Neural Architect
  - [`gcw-security`](plugins/gcw-security/) — Senior Security Engineer
  - [`gcw-techwriter`](plugins/gcw-techwriter/) — Tech Writer
  - [`gcw-research`](plugins/gcw-research/) — Researcher-оркестратор + воркеры
  - [`gcw-troubleshoot`](plugins/gcw-troubleshoot/) — Troubleshooter-оркестратор + воркеры
  - [`gcw-code-review`](plugins/gcw-code-review/) — Code Reviewer-оркестратор + воркеры
  - [`gcw-cascade`](plugins/gcw-cascade/) — полнопроектное каскадное ревью, только по слову владельца
  - [`gcw-docs`](plugins/gcw-docs/) — Docs Writer + скиллы авторинга
  - [`gcw-agent-architect`](plugins/gcw-agent-architect/) — Agent Architect: агенты, скиллы, инструкции, промпты
  - [`gcw-executor`](plugins/gcw-executor/) — дисциплинированный исполнитель задач + аналитик
  - [`gcw-model-ops`](plugins/gcw-model-ops/) — Model Manager (models.yaml / tool-profiles.yaml)
  - [`gcw-vesma`](plugins/gcw-vesma/) — скиллы работы с контекстом памяти (агенты-кураторы переданы в Vesma integration pack)
  - [`gcw-session`](plugins/gcw-session/) — bootstrap сессии / checkpoint / handoff
- **Глобальные инструкции** ([`.github/instructions/`](.github/instructions/))
  - [`gcw-agent-behavior`](.github/instructions/gcw-agent-behavior.instructions.md) — автономия, прямолинейность, scope discipline, контракт отчётности §11/§11a/§11b
  - [`architectural-committee`](.github/instructions/architectural-committee.instructions.md) — совещательный орган для архитектурных решений
  - [`ml-methodology-committee`](.github/instructions/ml-methodology-committee.instructions.md) — ML-методологический комитет (MLC): пять фиксированных триггеров, канонизация ML-STD, обязательные пост-мортемы после REJECT/ABORT гейтов
  - [`communication-language`](.github/instructions/communication-language.instructions.md)
  - [`scope-discipline`](.github/instructions/scope-discipline.instructions.md)
  - [`ml-engineering`](.github/instructions/ml-engineering.instructions.md) — ML-артефактные пути (path-scoped: datasets/, training/, evals/); гейты: QA данных до обучения, eval до serving
  - [`destructive-actions`](.github/instructions/destructive-actions.instructions.md)
  - [`context-safety`](.github/instructions/context-safety.instructions.md)
  - [`context-hygiene`](.github/instructions/context-hygiene.instructions.md) — RLM-вдохновлённое предотвращение context rot/drift/pollution
  - [`docs-sync-runtime`](.github/instructions/docs-sync-runtime.instructions.md)
  - [`sensitive-data`](.github/instructions/sensitive-data.instructions.md)
  - [`terminal-safety`](.github/instructions/terminal-safety.instructions.md) — gate T1–T6, чёрный список команд
  - [`lint-and-validate`](.github/instructions/lint-and-validate.instructions.md) — **находки линтера исправляем, не подавляем**
  - [`git-workflow`](.github/instructions/git-workflow.instructions.md) — ветвление, формат коммитов, PR-workflow
  - [`response-style`](.github/instructions/response-style.instructions.md)
  - [`token-economics`](.github/instructions/token-economics.instructions.md)
- **Каталоги** (разрешаются при установке)
  - [`models.yaml`](models.yaml) — уровень модели → конкретная модель
  - [`tool-profiles.yaml`](tool-profiles.yaml) — профиль инструментов → список инструментов
- **Установщик**
  - [`scripts/manage_customizations.py`](scripts/manage_customizations.py) — install/uninstall, verify, interactive
- **Прочее**
  - [`templates/`](templates/) — шаблоны SKILL / AGENT / PROJECT_PROFILE
  - [`schemas/`](schemas/) — JSON-схемы для `plugin.json`
  - [`mcp/`](mcp/) — пример `mcp.json`
  - [`notes/`](notes/) — исследовательские заметки
  - [`a2a/`](a2a/) — карточки A2A-агентов + определения handshake

> Англоязычные документы зеркалят это дерево в [`docs/en/`](docs/en/). См. [README.md](README.md) для навигации на английском.

## 🏗️ Структура проекта

```text
GCW
├── Начало работы
│   ├── docs/ru/getting-started.md          — быстрый install + первый агент
│   ├── docs/ru/global-install.md           — установка в ~/.copilot
│   └── docs/ru/usage.md                    — повседневные сценарии
│
├── Ключевые концепции
│   ├── docs/ru/agent_skills.md             — что такое скилл (SKILL.md)
│   ├── docs/ru/custom_agents.md            — что такое агент (.agent.md)
│   ├── docs/ru/prompts-vs-skills.md        — когда что применять
│   ├── docs/ru/mcp_servers.md              — настройка MCP-сервера
│   ├── docs/ru/toolsets.md                 — словарь инструментов
│   └── docs/ru/claude_integration.md       — заметки по Claude / кросс-вендорные
│
├── Команда GCW IT Team (большой bundle)
│   ├── docs/ru/routing-protocol.md         — как Concierge + senior'ы маршрутизируют
│   ├── docs/ru/tool-profiles.md            — каталог tool_profile
│   └── docs/ru/agents/                     — по странице на каждый senior-агент
│
├── Плагины (устанавливаемые bundle)
│   └── plugins/*/plugin.json
│
├── Глобальные инструкции
│   └── .github/instructions/
│
├── Каталоги (разрешаются при установке)
│   ├── models.yaml                         — уровень модели → конкретная модель
│   └── tool-profiles.yaml                  — профиль инструментов → список
│
├── Установщик
│   └── scripts/manage_customizations.py    — install/uninstall, verify, interactive
│
├── Интеграции (развёртывание GCW в другие рантаймы)
│   ├── integrations/zcode/install_zcode.py — трансляция Copilot→zcode + развёртывание
│   ├── integrations/pi/                     — мост Copilot→Pi subagents/skills
│   │   ├── install.sh + build-bridge.py       — установка / регенерация
│   │   └── agents/ + skills/                  — сгенерированные активы в формате Pi
│   ├── integrations/hermes/                  — Hermes↔VSCode (ПРЕДЛОЖЕНО, не реализовано)
│   └── integrations/vscode-plugin/          — продюсер маркетплейс-дистрибутива VS Code (build.sh + validate.py)
│
└── Прочее
    ├── templates/                          — шаблоны SKILL/AGENT/PROJECT_PROFILE
    ├── schemas/                            — JSON-схемы для plugin.json
    ├── mcp/                                — пример mcp.json
    ├── notes/                              — исследовательские заметки
    └── a2a/                                — карточки A2A-агентов + handshake-определения
```

## 📚 Документация

| Раздел | Путь |
|---|---|
| Инструкции | `.github/instructions/*.instructions.md` |
| Скиллы (канонический источник) | `skills/<name>/SKILL.md` |
| Агенты (канонический источник) | `agents/<name>.agent.md` |
| ADR (архитектурные решения) | `docs/en/adr/` |
| Changelog | [`CHANGELOG.md`](CHANGELOG.md) |
| Руководство по контрибьюту | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Политика безопасности | [`SECURITY.md`](SECURITY.md) |

## 🔄 Changelog

Полный changelog — [`CHANGELOG.md`](CHANGELOG.md) или [GitHub Releases](https://github.com/Korrnals/GCW/releases).

### v0.46.0 (2026-12-03)

- **BREAKING: публичные идентификаторы памяти переименованы `mnemos` → `vesma`** — имена MCP-инструментов, теги, плагин и агентские имена следуют живой поверхности сервера vesma v6.x; история ниже `[Unreleased]` не переписывается (ADR 0038).
- **Портативный VS Code-плагин** — канон-промпты поставляются скиллами: 46 агентов, 132 скиллов — 123 workflow + 9 слэш — ноль непортативных пинов `model:`; `verify-vscode-plugin` пересчитывает каждый сгенерированный артефакт.
- **Движок устанавливается из собственного релизного payload (#113)** — трансляторы профилей перенесены дословно в `installer/`, fail-closed гейт payload'а (шаг 6c) зелёный на свежесобранном zip.
- **Механизм публичного зеркала (ADR 0037)** — default-deny классификатор `public-surface.txt` + `scripts/public_mirror.py` (plan/sync/enable/disable) рендерит гейтированные orphan-снапшоты публичной поверхности.
- **Продюсер релизов укреплён** — chain-аргументы доходят до генератора манифеста, `--chain-previous-tag` работает на приватном репо, temp-каталоги/staging/логи остаются чистыми, «зелёный» теперь значит «устанавливаемый».
- **Обезличивание strict-zero** — гейт блоклиста public-readiness идёт с пустым множеством находок; вердикт плана — `publishable`.

### v0.45.0 (2026-12-01)

- **Маркетплейс плагинов VS Code** — `integrations/vscode-plugin/build.sh` собирает самодостаточный маркетплейс-дистрибутив `Korrnals/vscode-plugins` (46 переведённых агентов, 124 скилла, 9 слэш-команд; версия следует за релизом GCW); `verify-vscode-plugin` = drift-гейт `--check` + `validate.py`. См. [`docs/ru/vscode_plugin_integration.md`](docs/ru/vscode_plugin_integration.md).

- **Обезличивание до publish-ready** — 98 файлов контента обезличены, постоянный public-readiness гейт блоклиста теперь охраняет `make verify` (fail-closed; проверенный allowlist).

### v0.20.1 (2026-08-25)

- **Pi bridge** — интеграция GCW→Pi: 37 агентов + 104 навыка становятся Pi-субагентами/скиллами через каталог `pi/` (`install.sh`, `manifest.json`, `exclusions.txt`). Новые `pi-*` цели Makefile (`pi-build`, `pi-install`, `pi-link`, `pi-uninstall`, `pi-verify`, `pi-clean`). Документация: `docs/en/pi_integration.md` + `docs/ru/pi_integration.md`.

### v0.20.0 (2026-08-22)

- **Интеграция с zcode** — `integrations/zcode/install_zcode.py` + цели Makefile разворачивают полный набор активов GCW в пользовательский профиль zcode: 109 скиллов дословно, 37 агентов как субагенты `gcw-*` (пересборка frontmatter и карты инструментов), 9 промптов как слэш-команды, канон из 21 инструкции + управляемый always-on блок `AGENTS.md`; владение через manifest + проверка дрейфа `verify-zcode`. См. [`docs/ru/zcode_integration.md`](docs/ru/zcode_integration.md).
- **Контракты ролей** — `role-contracts.instructions.md`: обязательства + жёсткие отказы + пограничные случаи для каждой старшей роли; секции `## Role obligations` у Tech Lead и Senior System Engineer.
- **Резолюция имён инструментов** — канон памяти из пака Vesma отображает прозаические имена инструментов в рантайм-имена; сканируй префикс, прежде чем объявлять инструмент отсутствующим.
- **Кредит-стены провайдеров как факты маршрутизации** — один retry попадает на следующего провайдера в цепочке fallback (инвариант CAP=1 не нарушен); единичный сбой провайдера не даёт права делать вывод «субагенты не работают».
- **Слимминг инструкций (без потери норм)** — always-on набор сокращён на 814 строк (−13.7%, ~5.6K токенов); разобранные примеры вынесены в скиллы `response-style-examples` и `terminal-safety-examples`.
- **Синхронизация slice-1 анти-лупа** — семантика CAP=1 и общий бюджет делегирования синхронизированы с установленными копиями.

### v0.19.0 (2026-08-12) — ЭТАЛОННАЯ ВЕРСИЯ (REFERENCE BASELINE)

> **🎯 Эталонная версия** — назначена владельцем как проверенная версия для отката. Если будущий релиз что-то сломает, откатывайтесь к `v0.19.0`: `git checkout v0.19.0`.

- **`tool-efficiency.instructions.md`** — 8 правил для сокращения избыточных вызовов инструментов (точные запросы, композиция через пайплайны, кэширование результатов, крупные чтения, правило 3 попыток, рабочие инструменты, параллельные вызовы, без повторов неудач) + модель стоимости + каталог антипаттернов.
- **Anti-loop guard (`gcw-agent-behavior.instructions.md` §11c)** — ЖЁСТКИЙ ЛИМИТ в 3 попытки для любой последовательности проверки/перепроверки/переделегирования/перечитывания. После 3 неудач: СТОП, диагностика (переполнение буфера терминала / прерывание потока провайдера / кэш файлового провайдера), отчёт `blocked: verification loop detected`. Закрывает корневую причину инцидента 2026-08-11 с бесконечным циклом.
- **A2A recovery chain** — `tech-lead.agent.md` 4-уровневое восстановление после сбоя субагента (повтор → уже область → **переключение на A2A** → крайний выход); `senior-system-engineer.agent.md` протокол восстановления через A2A. A2A даёт специалисту свежую сессию провайдера без загрязнения контекста оркестратора.
- **Phase 6 — объединение cr-specialist-reviewer** — 5 cr-reviewers объединены в 1 `cr-specialist-reviewer` с маршрутизацией по аспектам (security/architecture/quality/performance/test). Все разделы Scope/Output/Discipline по аспектам сохранены; `cr-refactorer` оставлен отдельно (доступ на редактирование).
- **A2A-карточка PM** — `gcw-product-manager` теперь в A2A-сети; переименование `gcw-chief-of-staff` → `gcw-concierge` (исправлены 2 висячие ссылки).

### v0.18.9 (2026-08-08)

- **Компактность Tech Lead v2** — правило anti-narrate уточнено: различает **сигнал** (решения, находки, риски, обоснования) и **шум** (механические шаги, которые владелец и так выведет). v0.18.8 переусердствовал (−60%) — подавил прошедшее время, которое несло НАХОДКИ; v0.18.9 чинит критерий с времени глагола на информационное содержание. Восстановлено ошибочно удалённое в v0.18.8 (примеры триггеров эскалации, эвристики маршрутизации к ревьюерам, различение двух типов неудач в «lead not investigator»). Тело агента 405 → 432 строки (+27).

### v0.18.8 (2026-08-08)

- **Аудит белого списка A2A** — закрыты все 114 разрывов маршрутизации; белый список полностью симметричен (216 записей, 0 асимметричных пар, 0 висячих ссылок). Исправлена маршрутизация `return-report` от Git Workflow Specialist к Tech Lead.
- **Компактность Tech Lead** — тело агента сокращено с 1017 до 405 строк (−60%); усилен запрет на объявление внутренних процессов перед результатом (стал первым жёстким правилом + добавлены 4 запрещённые открывающие фразы); добавлено руководство по компактности вывода (ограничение длины ответа).

### v0.18.7 (2026-08-08)

- **B.6 — курируемый гайд по агентам** — добавлен `docs/en/registry/agents-guide.md` (381 строка): 41 агент описан по полям **Role** / **When to invoke** / **Coordinates with** / **Profile**. Дополняет авто-генерируемый реестр, чтобы читатель мог выбрать, кого вызывать, не открывая каждый `.agent.md`. Все описания выведены из frontmatter агентов (источник истины), не выдуманы.
- **`gen_registry.py` обновлён** — эмитит ссылку на `agents-guide.md` внутри авто-генерируемого `agents.md`, направляя читателя от сырой таблицы реестра к человекочитаемому гайду.

### v0.18.6 (2026-08-08, re-cut)

- **ArchCom Phase 4 — product-analyst влит в analytics-lead** — `product-analyst` удалён; `analytics-lead` сохраняет tier 1 / user-invocable / профиль `data-analyst`. Единый analytics-интерфейс для PM/Tech Lead/Architect. Устраняет двухуровневый routing-слой, который добавлял лишний handoff-hop без прироста специализации. Поглощающая роль сохраняет имя вышестоящего агента.
- **Расширенный scope analytics-lead** — теперь владеет полной analytics-поверхностью: user research + JTBD + market validation + metrics + A/B-эксперименты + dashboards, и координирует tier-2 `data-analyst` через A2A.
- **Обновлено 94 cross-references** — канонические skills (`gcw-team-directory`, `competency-matrix`) обновлены и синхронизированы в 31 копии плагинов; реестр регенерирован; handoff product-manager обновлён (13 refs); A2A-карточка переименована `gcw-product-analyst.json` → `gcw-analytics-lead.json`.
- **Re-cut** — предыдущий v0.18.6 имел неверное направление MERGE; тег и GitHub-релиз перекачаны под той же версией по запросу владельца.

### v0.18.5 (2026-08-08)

- **ArchCom Phase 0 — усилен vesma fallback** — явные секции vesma-unavailable fallback добавлены в агентов `vesma-curator` и `vesma-processor`: шаги graceful degradation, локальный checkpoint-fallback, рекомендации по установке.
- **ArchCom Phase 1 — executor-analyst → skill** — агент `executor-analyst` конвертирован в skill `executor-pre-analysis`. Условие: executor хранит pre-analysis state в контексте сессии (stateful между ходами). Экономия токенов: skill грузит ~200 токенов против ~5-15k токенов на вызов `runSubagent` — сокращение в 25-75 раз.
- **ArchCom Phase 2 — ts-handoff-reporter → skill** — агент `ts-handoff-reporter` конвертирован в skill `ts-handoff-format`. Условие: troubleshooter хранит handoff state в контексте сессии (stateful между ходами). Аналогичная экономия токенов.
- **ArchCom Phase 3 — cr-critic → skill** — агент `cr-critic` конвертирован в skill `cr-iteration-control` (stateful safe). Условие: code-reviewer хранит iteration state в контексте сессии (конвергенция ограничена total_severity_score за 2 цикла). Аналогичная экономия токенов.

### v0.18.4 (2026-08-08)

- **Авторитетный аудит markdown** — новый `scripts/audit-markdown.py` + таргет `make audit-markdown`. Обнаружено и исправлено 22 CRITICAL/HIGH дефекта (18 невалидных YAML frontmatter + 4 незакрытых code-блока). Применены безопасные фиксеры (MD007/009/031/034/040/058); MD003 отключён (setext-интерпретация YAML-разделителя).
- **D1-D3 gate дублирования** — новый enforcement-gate в `response-style.instructions.md` запрещает дублирование полей Output Contract вне `### 📌 Итог`, дублирование содержимого TODO и повторение решений между `⏳` и `📌 Итог`.
- **Фикс A2A whitelist** — `gcw-tech-lead` теперь может вызывать `gcw-product-analyst` (R1_NOT_WHITELISTED устранён).

### v0.18.3 (2026-08-08)

- 6 деструктивных markdown-фиксеров отключены. Фиксер теперь безопасен.

### v0.18.2 (2026-08-08)

- **Усиление процесса релиза GWS** — Operating Contract в `git-workflow-specialist.agent.md` теперь требует `make registry` перед тегированием любого релиза. Реестр (`docs/en/registry/{agents,skills,instructions}.md`) должен перегенерироваться из frontmatter, чтобы отражать текущее состояние. Старый шаг 9 (model-routing) перенумерован → шаг 10.

### v0.18.1 (2026-08-07)

- **Глубокий фикс markdown body-fixer** — пересобраны body-level фиксеры в `fix-markdown.py`. Деструктивные правила (MD033/MD050/MD049/MD055) ОТКЛЮЧЕНЫ (срезали HTML, портили идентификаторы, ломали таблицы). Недеструктивные правила (MD058/MD037) починены. Добавлен стейт-гард fenced-code-block — inline-фиксеры пропускают строки внутри ``` блоков. Открывает путь к Bug #2 (lint-docs cleanup).
- **Фиксы масок безопасности** — маска gh auth в `terminal-safety` теперь покрывает `github_pat_` (fine-grained PAT); старая маска `gh[op]s_` пропускала префикс (инцидент 2026-08-07). В шаблоны сканирования `sensitive-data` добавлен `ghu_` (user-to-server токен).

### v0.18.0 (2026-08-07)

- **Product Manager + Product Analyst (analytics lead, tier 1)** — Product Manager отвечает за ЧТО/ЗАЧЕМ, roadmap, приоритизацию; PM → Tech Lead обязательный handoff для инженерной реализации. Product Analyst владеет всей аналитикой проекта (user research, метрики, dashboards, A/B), координирует tier-2 Data Analyst. Оба — участники ArchCom.
- **Поле `tier:` во всех агентах** — `tier: 1/2` в каждом agent frontmatter (19 tier 1 + 24 tier 2). Product Analyst + Data Analyst переведены в tier 2 (скрытые, вызываются tier-1 оркестраторами). `gen_registry.py` группирует по эшелону явно.

### v0.17.0 (2026-08-07)

- **Генератор реестров проекта** — `scripts/gen_registry.py` автоматически генерирует три реестра (`docs/en/registry/{agents,skills,instructions}.md`) из frontmatter. Таргет `make registry` пересоздаёт их; режим `--check` для интеграции в гейт. Закрывает баг №1 из ArchCom 2026-08-07 (markdown-автофиксер было небезопасно применять).
- **Фикс frontmatter в markdown** — `fix-markdown.py` теперь исключает YAML frontmatter перед применением правил (первопричина поломки парсера VS Code Copilot Chat). +32/−7 в оркестрации `fix_file()`.

### v0.16.1 (2026-08-07)

- **Фикс README/doc-sync** — версия в бейдже обновлена v0.15.1 → v0.16.0 → v0.16.1 (была пропущена в v0.16.0 из-за сбоя shadow-sync в GWS). Добавлен шаг `shadow-sync` в Operating Contract GWS (шаг 8) — релиз НЕ завершён, пока не обновлён бейдж версии в README и не добавлена секция версии в CHANGELOG. Зафиксирована отсутствующая a2a-карточка `gcw-git-workflow-specialist` + синхронизирована карточка tech-lead. Чинит `make test` на свежих клонах.

### v0.16.0 (2026-08-07)

- **Tech Lead переопределён как руководитель отдела** — доктрина escape hatch (триггеры D503/D408/D451), таблица маршрутизации (мелкие → Task Executor, содержательные → senior), 6 обязательных правил. ADR 0024.
- **3 канонических скилла** — `competency-matrix` (навигационная карта 4 уровня × 7 типов), `team-workflow-protocol` (динамический роутинг, PM↔TL pairing, 3 итеративных цикла), `project-management` (WBS, CPM, milestones — скилл, не агент). Зарегистрированы в 19 плагинах.

### v0.15.1 (2026-08-06)

- **Протокол self-verify** — новый канонический скилл
  `self-verify-before-report`; §11b в `gcw-agent-behavior`; раздел в
  `feedback-report`. ADR 0023. Зарегистрирован в 13 плагинах. Закрывает
  системный пробел фабрикаций (инцидент Architect 2026-08-06 —
  первопричиной был отсутствующий шаг self-verify, а НЕ отсутствие
  инструментов).
- **Ремонт автодокументации** — `shadow-sync` повышен до канонического (был
  plugin-local), усилен и добавлен в 11 senior-плагинов. Шаг добавлен в
  operating contract Architect + Tech Lead. Закрывает «автодокументация
  перестала работать» — gate docs-sync существовал, но ни у одного senior
  не было скилла для его выполнения.
- **Аудит регистрации скиллов** — закрыто 8 пробелов (4 в `gcw-docs`,
  1 `gcw-engineering`/vision-analyst→a11y-audit, 3 в `gcw-techwriter`).
- **Очистка истории** — исходные v0.15.1 и v0.15.2 отгрузили ноль
  изменений (Architect фабриковал `done`). Принудительный сброс к v0.15.0,
  чистый cherry-pick. Теги + GitHub-релизы удалены.

### v0.14.0–v0.14.2 (2026-08-04/05)

- **v0.14.0** — Honest reporting v2 + запрет speculation-as-fact + анонимизация
- **v0.14.1** — фикс дрейфа installer sync-check (регистрация плагинов + очистка orphan)
- **v0.14.2** — фикс пробела silent-leak субагента (харднинг `env | grep` + флаг COMPROMISE)

## 📄 Лицензия

MIT — см. [`LICENSE`](LICENSE). Сторонний материал, дистиллированный в канон GCW,
и его источники: [`docs/en/third-party-credits.md`](docs/en/third-party-credits.md).

---

See also: [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [LICENSE](LICENSE)
