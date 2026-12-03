# GCW Toolsets

GCW ships a workspace-scoped toolsets file at
[`.github/gcw.toolsets.jsonc`](../../.github/gcw.toolsets.jsonc) that VS Code
Chat picks up automatically when this repository is opened. It exposes seven
named toolsets — one per `gcw-*` plugin — so agents declare *what kind of
work* they do instead of enumerating individual tool IDs.

> **Architectural reference:** the full naming conventions for the `tools:`
> frontmatter field (built-in toolsets vs extension-provided tools vs MCP
> tools) are documented in
> [ADR 0006: VS Code Chat tool naming](adr/0006-vscode-chat-tool-naming.md).
> Read it before editing `tool-profiles.yaml` or any agent's `tool_profile:`.
> The short version: built-in toolsets use canonical short names (`read`,
> `execute`, `web`, `todos`, …); extension tools use the bare
> `toolReferenceName` from each extension's `package.json`
> (`configurePythonEnvironment`, `containerToolsConfig`, …); MCP tools use
> the `<server>/*` wildcard form. Mixing these conventions silently breaks
> tool grants.

## Toolsets

| Toolset | Plugin | Surface | | ------------------------ | ------------------- | --------------------------------------------------------------- | | `gcw-executor-tools`|`gcw-executor`| investigate + edit + execute + observe | |`gcw-research-tools`|`gcw-research`| read-only investigation, workspace + web | |`gcw-code-review-tools`|`gcw-code-review`| static + dynamic review, diff and test inspection | |`gcw-vesma-tools`|`gcw-vesma`| memory curation: read context, write memory files | |`gcw-docs-tools`|`gcw-docs`| documentation authoring with web references | |`gcw-troubleshoot-tools`|`gcw-troubleshoot`| diagnosis: hypothesis, reproduction, observability | |`gcw-session-tools`|`gcw-session` | session continuity: checkpoints, handoff context, state restore |

## Legacy frontmatter aliases

Existing `.agent.md`files use **canonical VS Code Chat toolset names** in their`tools:`
frontmatter (as of `tool-profiles.yaml` v3, 2026-06). These are the real toolset
IDs VS Code recognises — not abstract aliases. The mapping below shows which
built-in tools each toolset resolves to:

| Toolset | VS Code tool IDs |
| ---------- | ---------------------------------------------------------------------- |
| `read` | `readFile`, `problems`, `getNotebookSummary`, `readNotebookCellOutput`, `terminalLastCommand`, `terminalSelection` |
| `search` | `changes`, `codebase`, `fileSearch`, `listDirectory`, `textSearch`, `usages` |
| `execute` | `runInTerminal`, `getTerminalOutput`, `createAndRunTask`, `runNotebookCell`, `testFailure` |
| `edit` | `createFile`, `createDirectory`, `editFiles`, `editNotebook` |
| `browser` | `openBrowserPage`, `readPage`, `screenshotPage`, `navigatePage`, `clickElement`, `dragElement`, `hoverElement`, `typeInPage`, `runPlaywrightCode`, `handleDialog` |
| `agent` | `runSubagent` |
| `web` | `fetch`, `githubRepo`, `githubTextSearch` |
| `vscode` | `askQuestions`, `extensions`, `getProjectSetupInfo`, `installExtension`, `runCommand`, `VSCodeAPI` |
| `todos` | (todo list widget) |

### Domain toolsets (extension-provided)

These are NOT built into VS Code Chat — they require the named extension to be
installed. Absent the extension, the toolset is silently ignored by VS Code.
They are **distributed only to domain-owning seniors**; no other senior gains
them automatically.

VS Code accepts extension tools in the `tools:` array using the
**`toolReferenceName`** declared by each extension in its package.json under
`contributes.languageModelTools[].toolReferenceName`. The exact values used:

| Toolset | Tools (bare `toolReferenceName`) | Source extension |
| -------- | ---------------------------------- | ---------------------------------- |
| `python` | `configurePythonEnvironment`, `getPythonEnvironmentInfo`, `getPythonExecutableCommand`, `installPythonPackage` | `ms-python.python` |
| `jupyter` | `configureNotebook`, `installNotebookPackages`, `listNotebookPackages` | `ms-toolsai.jupyter` |
| `database` | `dbclient-executeQuery`, `dbclient-getDatabases`, `dbclient-getTables` | `ms-ossdata.vscode-database-client` |
| `containers` | `containerToolsConfig` | `ms-azuretools.vscode-containers` |

> **Migration v2 → v3 → v3.1 (2026-06-19):** the old abstract names
> (`file`, `terminal`, `fetch`, `todo`) were silently ignored. Then the
> wildcard form `<extension-id>/*` turned out to apply only to MCP servers,
> not to languageModelTools. **Final correct form**: use the bare
> `toolReferenceName` string from each extension's package.json.
>
> **Migration v2 → v3 (2026-06-19):** the old abstract names (`file`, `terminal`,
> `fetch`, `todo`) were silently ignored by VS Code. They have been replaced with
> the canonical toolset names above. **Domain toolsets added** (`python`,
> `jupyter`, `database`, `containers`) and distributed to domain owners.

## Usage

In an agent file, reference a toolset directly:

```yaml

---
name: my-agent

## tools: ['gcw-executor-tools']

```

Or compose categories with built-in IDs:

```yaml

tools: ['codebase', 'editFiles', 'runCommands']

```
