# Tool Profiles

Каждый senior-агент в frontmatter объявляет `tool_profile:`вместо явного списка`tools:`. При установке инсталлятор
(`_resolve*tool*profile*in*text`в`scripts/manage_customizations.py`) читает`tool-profiles.yaml` в корне репозитория и
подставляет именованный профиль конкретным массивом `tools: [...]`.

Это держит списки инструментов согласованными внутри команды и делает невозможной ситуацию, когда `senior-writer`
случайно получает доступ к `terminal`, а`senior-reviewer` молча обретает право на мутации.

> **Архитектурный референс:** полные конвенции именования, запрещённые формы
> и инцидент 2026-06-19, который их породил, описаны в
> [ADR 0006: VS Code Chat tool naming](../en/adr/0006-vscode-chat-tool-naming.md).
> Читай перед редактированием `tool-profiles.yaml` или `tool_profile:` агента.

## Два источника тулзов, две конвенции именования (КРИТИЧНО)

VS Code Chat имеет **два разных источника тулзов**. У каждого — своя конвенция
именования. Смешивание молча ломает гранты тулзов — VS Code игнорирует
неизвестные имена без предупреждения, и в Configure Tools категории остаются
неотмеченными.

### 1. Встроенные toolset'ы — канонические короткие имена

Используй каноническое короткое имя (`#name` из cheat sheet, без `#`). Полный
список — в таблице словаря ниже.

| Правильно | Неправильно (молча игнорируется) |
| --- | --- |
| `read` | `file` |
| `execute` | `terminal` |
| `web` | `fetch` |
| `todos` | `todo` |

### 2. Тулзы расширений — bare `toolReferenceName`

Расширения декларируют тулзы в `package.json` в
`contributes.languageModelTools[].toolReferenceName`. **Используй эту строку
дословно** — без префикса, без wildcard. Список сверенённых имён — в секции
"Доменные toolsets" ниже.

| Неправильно | Почему |
| --- | --- |
| `ms-python.python/*` | Wildcard-форма работает **только для MCP-серверов**. Молча отбрасывается для `languageModelTools`. |
| `ms-python.python/configurePythonEnvironment` | Qualified-форма молча игнорируется для `languageModelTools`. |
| `python`, `jupyter`, `database`, `containers` | Bare category names не являются зарегистрированными toolset'ами. |

### 3. Тулзы MCP-серверов — wildcard-форма (единственное место для `<id>/*`)

```yaml
tools:
  - <mcp-server-name>/*    # даёт все тулзы MCP-сервера
  - <mcp-server-name>/<tool>  # даёт один MCP-тулз
```

Это **единственное** место, где `<id>/*` валиден. Не обобщай это на
extension-provided `languageModelTools`.

## Порядок разрешения

1. **Явный `tools:`** в frontmatter — всегда выигрывает. Использовать как escape hatch с однострочным комментарием о

причине.

1. **`tool_profile:`** в frontmatter — разрешается против`tool-profiles.yaml` при установке.
2. **`role_defaults:`** — **только advisory**. Инсталлятор НЕ применяет автоматически. Если frontmatter агента декларирует `tool_profile:`, это выигрывает; `role_defaults` используется только `GCW: Model Manager audit` и `GCW: Concierge` для флага необычных выборов. **При добавлении доменного toolset'а senior'у ОБЯЗАТЕЛЬНО обнови `tool_profile:` в frontmatter агента — обновление только `role_defaults` не имеет runtime-эффекта.**
3. **Без инструментов** — агент ставится без поля `tools:`. VS Code может его отклонить или дать минимум.

## Словарь (инструменты VS Code Copilot)

Это **канонические имена toolset'ов VS Code Chat** (сверены с официальным
cheat sheet, 2026-06). Использование неправильных имён (например `file` вместо
`read`, `terminal` вместо `execute`) молча оставляет тулзу недоступной — VS Code
игнорирует неизвестные имена без предупреждения.

| Tool | Назначение | VS Code toolset ID |
| ------ | ------------ | ------------------ |
| `read` | Чтение файлов, проблем, notebook-сводок, состояния терминала | `#read` (readFile, problems, getNotebookSummary, readNotebookCellOutput, terminalLastCommand, terminalSelection) |
| `search` | Поиск в workspace + semantic search | `#search` (changes, codebase, fileSearch, listDirectory, textSearch, usages) |
| `execute` | Выполнение shell-команд, задач, notebook'ов, получение test failures | `#execute` (runInTerminal, getTerminalOutput, createAndRunTask, runNotebookCell, testFailure) |
| `edit` | Создание/изменение файлов, директорий, notebook'ов | `#edit` (createFile, createDirectory, editFiles, editNotebook) |
| `browser` | Интегрированный браузер: навигация, чтение, скриншоты, клики, ввод | `#browser` (openBrowserPage, readPage, screenshotPage, navigatePage, clickElement, dragElement, hoverElement, typeInPage, runPlaywrightCode, handleDialog) |
| `agent` | Делегирование subagent'ам | `#agent` (runSubagent) |
| `web` | Web fetch, поиск по GitHub-репозиториям | `#web` (web/fetch, githubRepo, githubTextSearch) |
| `vscode` | Команды VS Code, расширения, API-документация, ask-questions | `#vscode` (askQuestions, extensions, getProjectSetupInfo, installExtension, runCommand, VSCodeAPI) |
| `todos` | Отслеживание прогресса через todo-список | `#todos` |

### Доменные toolsets (предоставляются расширениями)

Эти toolsets **не встроены** в VS Code Chat — для них нужно установленное расширение.
Без расширения VS Code молча игнорирует. Распределяются **только между владельцами домена** —
остальные senior'ы их автоматически не получают.

| Toolset | VS Code tool IDs | Расширение |
| -------- | ---------------------------------------------------------------------- | ---------------------------------- |
| `python` | `configurePythonEnvironment`, `getPythonEnvironmentInfo`, `getPythonExecutableCommand`, `installPythonPackage` | `ms-python.python` |
| `jupyter` | `configureNotebook`, `installNotebookPackages`, `listNotebookPackages` | `ms-toolsai.jupyter` |
| `database` | `dbclient-executeQuery`, `dbclient-getDatabases`, `dbclient-getTables` | `ms-ossdata.vscode-database-client` |
| `containers` | `containerToolsConfig` | `ms-azuretools.vscode-containers` |

> **Миграция v2 → v3 (2026-06-19):** `file`→`read`, `terminal`→`execute`,
> `fetch`→`web`, `todo`→`todos`. `search`, `edit`, `browser`, `agent` без изменений.
> `vscode` добавлен в профиль `orchestrator`. **Добавлены доменные toolsets**
> (`python`, `jupyter`, `database`, `containers`) и распределены по владельцам.

## Каталог профилей

### Senior tier

| Профиль | Инструменты | Кто использует |
| --------- | ------------- | ---------------- |
| `implementer` | read, search, todos, web, execute, edit, browser | Senior Frontend Developer, generic |
| `implementer-backend` | read, search, todos, web, execute, edit | Senior System Engineer (без browser — UI-домен Frontend) |
| `dba` | read, search, todos, web, execute, edit, browser, **`dbclient-*`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Senior DBA (browser для PgAdmin/Cloud SQL/RDS/Atlas; jupyter для ad-hoc запросов) |
| `devops` | read, search, todos, web, execute, edit, browser, **`containerToolsConfig`** | SRE/DevOps (browser для Grafana/Datadog/ArgoCD; containers для Docker/K8s) |
| `data-analyst` | read, search, todos, web, execute, edit, browser, **`dbclient-*`**, **`configure/getPython*`**, **`installPythonPackage`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Data Analyst (полный стек: SQL + Python + notebook'и) |
| `qa` | read, search, todos, web, execute, edit, browser, **`configure/getPython*`**, **`installPythonPackage`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Senior QA Engineer (Playwright + Python test automation) |
| `writer` | read, search, todos, web, execute, edit | Tech Writer, Docs Writer, Session Operator |
| `analyst` | read, search, todos, web, execute, edit, browser | Generic analyst (Product Analyst без доменных расширений) |
| `reviewer` | read, search, todos, web, browser | (агенты в режиме ревью) |
| `model-curator` | read, search, todos, web, execute, edit, agent | Model Manager |
| `orchestrator` | read, search, todos, web, execute, edit, browser, agent, vscode | Chief of Staff, Product Architect, Agent Architect, Code Reviewer, Researcher, Troubleshooter |
| `security-auditor` | read, search, todos, web, edit, agent | Senior Security Engineer |
| `orchestrator-verify` | read, search, todos, web, execute, agent | Tech Lead (оркестратор + проверки качества; без `edit`/`browser`) |
| `task-orchestrator` | read, search, todos, web, execute, edit, agent | Task Manager (delivery-сеньор: запись task-store + диспетчеризация поручений; без `browser`) |
| `design-studio` | read, search, todos, web, agent, **`vesma/vesma_project_graph_status`**, **`vesma/vesma_search_graph`**, **`vesma/vesma_get_file_outline`**, **`vesma/vesma_get_code_snippet`**, **`vesma/vesma_check_graph_coverage`**, **`vesma/vesma_list_graph_projects`**, **`vesma/vesma_index_project`**, **`vesma/vesma_trace_path`**, **`vesma/vesma_watch_start`**, **`vesma/vesma_watch_stop`**, **`vesma/vesma_watch_status`**, **`vesma/vesma_stats`** | Design Studio (точка входа команды: диспетчеризация + оркестрация брифов через 7-стадийный пайплайн; без `execute`/`edit`/`browser`; выборочный read-only vesma) |
| `orchestrator-noedit` | read, search, todos, web, agent | Устаревший профиль Tech Lead (до 2026-06-20); используйте `orchestrator-verify` |

### Worker tier (subagents, не user-invocable)

| Профиль | Инструменты | Кто использует |
| --------- | ------------- | ---------------- |
| `worker-readonly` | read, search, todos, web | `cr-*` ревьюверы, `cr-critic`, `research-web-scout`, `research-fact-checker`, `research-analyzer`, `ts-hypothesis-generator`, `ts-observability-correlator` |
| `worker-writer` | read, search, todos, web, edit | `research-summarizer`, `ts-handoff-reporter` |
| `worker-implementer` | read, search, todos, execute, web, edit, agent | `cr-refactorer`, `vesma-curator` |
| `worker-executor` | read, search, todos, execute, web, edit | `ts-hypothesis-verifier`, `ts-repro-tester` |
| `worker-research` | search, web, read, todos | Специализированные research-воркеры |
| `worker-browser` | read, search, todos, web, browser | Воркеры, которым нужен браузер |

## Редактирование каталога

`tool-profiles.yaml` лежит в репозитории и является источником истины. При изменении профиля:

1. Правишь `tool-profiles.yaml`.
2. Запускаешь `make verify` — проверяет, что YAML парсится и тесты проходят.
3. Запускаешь `pytest tests/test*tool*profiles.py` — поведение резолвера.
4. Переустанавливаешь затронутые плагины (`make install-all --overwrite`) — чтобы новые инструменты доехали в

`~/.copilot/`.

## См. также

- [Протокол маршрутизации](routing-protocol.md) — как специализация сохраняется при обработке запроса.
- Скилл `gcw-tool-profiles` — внутриагентная подсказка, ссылающаяся на этот каталог.
- `tool-profiles.yaml` — сам каталог.
- скилл `gcw-tool-profiles` — авторитетная система профилей и правила разрешения.
- скилл `agent-authoring` — однострочное правило: агенты объявляют `tool_profile:`, не сырые массивы `tools:`.
