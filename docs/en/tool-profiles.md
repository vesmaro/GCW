# Tool Profiles

Every senior agent declares a `tool_profile:`in its frontmatter instead of an explicit`tools:` list. At install time,
the installer (`_resolve*tool*profile*in*text`in`scripts/manage_customizations.py`) reads`tool-profiles.yaml` at repo
root and substitutes the named profile with a concrete `tools: [...]` array.

This keeps tool lists consistent across the team and makes it impossible for a `senior-writer` to accidentally end up
with `terminal`access or for a`senior-reviewer` to silently gain mutation power.

> **Architectural reference:** the full naming conventions, forbidden forms,
> and the 2026-06-19 incident that produced them are documented in
> [ADR 0006: VS Code Chat tool naming](adr/0006-vscode-chat-tool-naming.md).
> Read it before editing `tool-profiles.yaml` or any agent's `tool_profile:`.

## Two tool sources, two naming conventions (CRITICAL)

VS Code Chat has **two distinct tool sources**. Each has its own naming
convention. Mixing them silently breaks tool grants — VS Code ignores
unknown names without warning, and the Configure Tools picker ends up with
categories unchecked.

### 1. Built-in toolsets — canonical short names

Use the canonical short name (the `#name` from the cheat sheet, without the
`#`). See the vocabulary table below for the full list.

| Right | Wrong (silently ignored) |
| --- | --- |
| `read` | `file` |
| `execute` | `terminal` |
| `web` | `fetch` |
| `todos` | `todo` |

### 2. Extension-provided tools — bare `toolReferenceName`

Extensions declare tools in `package.json` under
`contributes.languageModelTools[].toolReferenceName`. **Use that string
verbatim** — no prefix, no wildcard. See the "Extension-provided domain
toolsets" section below for the verified list.

| Wrong | Why |
| --- | --- |
| `ms-python.python/*` | Wildcard form is **MCP-only**. Silently dropped for `languageModelTools`. |
| `ms-python.python/configurePythonEnvironment` | Qualified form is silently ignored for `languageModelTools`. |
| `python`, `jupyter`, `database`, `containers` | Bare category names are not registered toolsets. |

### 3. MCP server tools — wildcard form (the only valid `<id>/*`)

```yaml
tools:
  - <mcp-server-name>/*    # grants all tools from the MCP server
  - <mcp-server-name>/<tool>  # grants a single MCP tool
```

This is the **only** place `<id>/*` is valid. Do not generalise it to
extension-provided `languageModelTools`.

## Resolution order

1. **Explicit `tools:`** in frontmatter — always wins. Use as escape hatch with a one-line comment explaining why.
2. **`tool_profile:`** in frontmatter — resolved against`tool-profiles.yaml` at install time.
3. **`role_defaults:`** — **advisory only**. The installer does NOT auto-apply it. If the agent's frontmatter declares `tool_profile:`, that wins; `role_defaults` is used only by `GCW: Model Manager audit` and `GCW: Concierge` to flag unusual picks. **When adding a domain toolset to a senior, you MUST update the agent's frontmatter `tool_profile:` — updating `role_defaults` alone has no runtime effect.**
4. **No tools** — agent installs with no `tools:` field. VS Code may reject it or run with minimal capabilities

depending on whether it declares subagents.

## Vocabulary (VS Code Copilot tools)

These are the **canonical VS Code Chat toolset names** (verified against the
official cheat sheet, 2026-06). Using wrong names (e.g. `file` instead of
`read`, `terminal` instead of `execute`) silently results in the tool being
unavailable — VS Code ignores unknown tool names without warning.

| Tool | Purpose | VS Code toolset ID |
| ------ | --------- | ------------------ |
| `read` | Read files, problems, notebook summaries, terminal state | `#read` (readFile, problems, getNotebookSummary, readNotebookCellOutput, terminalLastCommand, terminalSelection) |
| `search` | Workspace + semantic search | `#search` (changes, codebase, fileSearch, listDirectory, textSearch, usages) |
| `execute` | Run shell commands, tasks, notebooks, get test failures | `#execute` (runInTerminal, getTerminalOutput, createAndRunTask, runNotebookCell, testFailure) |
| `edit` | Create/modify files, directories, notebooks | `#edit` (createFile, createDirectory, editFiles, editNotebook) |
| `browser` | Integrated browser: navigate, read, screenshot, click, type | `#browser` (openBrowserPage, readPage, screenshotPage, navigatePage, clickElement, dragElement, hoverElement, typeInPage, runPlaywrightCode, handleDialog) |
| `agent` | Delegate to subagents | `#agent` (runSubagent) |
| `web` | Fetch web content, search GitHub repos | `#web` (web/fetch, githubRepo, githubTextSearch) |
| `vscode` | VS Code commands, extensions, API docs, ask-questions | `#vscode` (askQuestions, extensions, getProjectSetupInfo, installExtension, runCommand, VSCodeAPI) |
| `todos` | Track implementation progress with a todo list | `#todos` |

### Extension-provided domain toolsets

These are NOT built into VS Code Chat — they require the named extension to be
installed. Absent the extension, the toolset is silently ignored by VS Code.
They are **distributed only to domain-owning seniors**; no other senior gains
them automatically.

| Toolset | VS Code tool IDs | Source extension |
| -------- | ---------------------------------------------------------------------- | ---------------------------------- |
| `python` | `configurePythonEnvironment`, `getPythonEnvironmentInfo`, `getPythonExecutableCommand`, `installPythonPackage` | `ms-python.python` |
| `jupyter` | `configureNotebook`, `installNotebookPackages`, `listNotebookPackages` | `ms-toolsai.jupyter` |
| `database` | `dbclient-executeQuery`, `dbclient-getDatabases`, `dbclient-getTables` | `ms-ossdata.vscode-database-client` |
| `containers` | `containerToolsConfig` | `ms-azuretools.vscode-containers` |

> **Migration v2 → v3 (2026-06-19):** the old abstract names (`file`, `terminal`,
> `fetch`, `todo`) were silently ignored by VS Code. They have been replaced with
> the canonical toolset names above. **Domain toolsets added** (`python`,
> `jupyter`, `database`, `containers`) and distributed to domain owners.

## Profile catalog

### Senior tier

| Profile | Tools | Used by |
| --------- | ------- | --------- |
| `implementer` | read, search, todos, web, execute, edit, browser | Senior Frontend Developer, generic |
| `implementer-backend` | read, search, todos, web, execute, edit | Senior System Engineer (no browser — UI is Frontend's domain) |
| `dba` | read, search, todos, web, execute, edit, browser, **`dbclient-*`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Senior DBA (browser for PgAdmin/Cloud SQL/RDS/Atlas; jupyter for ad-hoc query notebooks) |
| `devops` | read, search, todos, web, execute, edit, browser, **`containerToolsConfig`** | SRE/DevOps (browser for Grafana/Datadog/ArgoCD; containers for Docker/K8s tooling) |
| `data-analyst` | read, search, todos, web, execute, edit, browser, **`dbclient-*`**, **`configure/getPython*`**, **`installPythonPackage`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Data Analyst (full data stack: SQL + Python + notebooks) |
| `qa` | read, search, todos, web, execute, edit, browser, **`configure/getPython*`**, **`installPythonPackage`**, **`configureNotebook`**, **`install/listNotebookPackages`** | Senior QA Engineer (Playwright + Python test automation) |
| `writer` | read, search, todos, web, execute, edit | Tech Writer, Docs Writer, Session Operator |
| `analyst` | read, search, todos, web, execute, edit, browser | Generic analyst (Product Analyst without domain extensions) |
| `reviewer` | read, search, todos, web, browser | (review-mode agents) |
| `model-curator` | read, search, todos, web, execute, edit, agent | Model Manager |
| `orchestrator` | read, search, todos, web, execute, edit, browser, agent, vscode | Chief of Staff, Product Architect, Agent Architect, Code Reviewer, Researcher, Troubleshooter |
| `security-auditor` | read, search, todos, web, edit, agent | Senior Security Engineer |
| `orchestrator-verify` | read, search, todos, web, execute, agent | Tech Lead (orchestrator + quality checks; no `edit`/`browser`) |
| `task-orchestrator` | read, search, todos, web, execute, edit, agent | Task Manager (delivery senior: task-store writes + assignment dispatch; no `browser`) |
| `design-studio` | read, search, todos, web, agent, **`vesma/vesma_project_graph_status`**, **`vesma/vesma_search_graph`**, **`vesma/vesma_get_file_outline`**, **`vesma/vesma_get_code_snippet`**, **`vesma/vesma_check_graph_coverage`**, **`vesma/vesma_list_graph_projects`**, **`vesma/vesma_index_project`**, **`vesma/vesma_trace_path`**, **`vesma/vesma_watch_start`**, **`vesma/vesma_watch_stop`**, **`vesma/vesma_watch_status`**, **`vesma/vesma_stats`** | Design Studio (team entry point: dispatch + briefing orchestration via the 7-stage pipeline; no `execute`/`edit`/`browser`; SELECTIVE read-only vesma) |
| `orchestrator-noedit` | read, search, todos, web, agent | Legacy Tech Lead profile (pre-2026-06-20); use `orchestrator-verify` |

### Worker tier (subagents, not user-invocable)

| Profile | Tools | Used by |
| --------- | ------- | --------- |
| `worker-readonly` | read, search, todos, web | `cr-*` reviewers, `cr-critic`, `research-web-scout`, `research-fact-checker`, `research-analyzer`, `ts-hypothesis-generator`, `ts-observability-correlator` |
| `worker-writer` | read, search, todos, web, edit | `research-summarizer`, `ts-handoff-reporter` |
| `worker-implementer` | read, search, todos, execute, web, edit, agent | `cr-refactorer`, `vesma-curator` |
| `worker-executor` | read, search, todos, execute, web, edit | `ts-hypothesis-verifier`, `ts-repro-tester` |
| `worker-research` | search, web, read, todos | Specialized research workers |
| `worker-browser` | read, search, todos, web, browser | Workers needing browser access |

## Editing the catalog

`tool-profiles.yaml` is checked into the repo and the source of truth. If you change a profile:

1. Edit `tool-profiles.yaml`.
2. Run `make verify` — confirms YAML still parses and existing tests pass.
3. Run `pytest tests/test*tool*profiles.py` — confirms resolver behavior.
4. Reinstall affected plugins (`make install-all --overwrite`) for the new tools to land in`~/.copilot/`.

## See also

- [Routing Protocol](routing-protocol.md) — how specialization is preserved at request time.
- `gcw-tool-profiles` skill — the in-agent guidance that references this catalog.
- `tool-profiles.yaml` — the catalog itself.
- `gcw-tool-profiles` skill — the authoritative profile system and resolution rules.
- `agent-authoring` skill — one-line rule: agents declare `tool_profile:`, not raw `tools:` arrays.
