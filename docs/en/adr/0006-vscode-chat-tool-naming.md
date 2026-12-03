# ADR 0006: VS Code Chat tool naming — built-in toolsets vs extension tools

- **Status:** Accepted
- **Date:** 2026-06-19
- **Supersedes:** the v2 abstract-name convention in `tool-profiles.yaml` (pre-0.5.0)
- **Supersedes:** the v3 `<extension-id>/*` wildcard convention (interim, 2026-06-19)

## Context

GCW agents declare their capabilities via the `tools:` frontmatter field in
`.agent.md` files. The installer (`scripts/manage_customizations.py`) resolves
`tool_profile:` against `tool-profiles.yaml` and injects a concrete `tools:`
array into the installed copy under `~/.copilot/agents/`.

Between v2 (pre-0.5.0) and v3.1 (2026-06-19) the project went through **three**
naming conventions for this field, each broken in a different way:

| Version | Convention | Failure mode |
| --- | --- | --- |
| v2 | Abstract category names: `file`, `terminal`, `fetch`, `todo` | VS Code silently ignored unknown names — agents lost file-read, terminal, web-fetch, todo capabilities even though the YAML declared them |
| v3 (interim) | Wildcard extension IDs: `ms-python.python/*` | Wildcard form applies **only to MCP servers**, not to `languageModelTools`. Extension-provided tools were silently dropped |
| v3.1 (current) | Bare `toolReferenceName` for extension tools; canonical built-in toolset names for built-ins | Works — verified against extension `package.json` files and the VS Code UI |

The recurring symptom was: the YAML looked correct, `make install-all`
reported success, but the Configure Tools picker in VS Code showed the
domain categories (Python, Jupyter, Database Client, Container Tools)
**unchecked** — i.e. the tools were not actually granted to the agent.

## Decision

Adopt **two distinct naming conventions** in `tool-profiles.yaml`, one per
tool source. Never mix them.

### 1. Built-in toolsets — canonical short names

VS Code ships a fixed set of built-in toolsets. Reference them by their
canonical short name (the `#name` from the cheat sheet, without the `#`):

| Name | VS Code toolset ID | Tools granted |
| --- | --- | --- |
| `read` | `#read` | `readFile`, `problems`, `getNotebookSummary`, `readNotebookCellOutput`, `terminalLastCommand`, `terminalSelection` |
| `search` | `#search` | `changes`, `codebase`, `fileSearch`, `listDirectory`, `textSearch`, `usages` |
| `execute` | `#execute` | `runInTerminal`, `getTerminalOutput`, `createAndRunTask`, `runNotebookCell`, `testFailure` |
| `edit` | `#edit` | `createFile`, `createDirectory`, `editFiles`, `editNotebook` |
| `browser` | `#browser` | `openBrowserPage`, `readPage`, `screenshotPage`, `navigatePage`, `clickElement`, `dragElement`, `hoverElement`, `typeInPage`, `runPlaywrightCode`, `handleDialog` |
| `agent` | `#agent` | `runSubagent` |
| `web` | `#web` | `web/fetch`, `githubRepo`, `githubTextSearch` |
| `vscode` | `#vscode` | `askQuestions`, `extensions`, `getProjectSetupInfo`, `installExtension`, `runCommand`, `VSCodeAPI` |
| `todos` | `#todos` | (todo list widget) |

**Forbidden aliases** (silently ignored by VS Code):

| Wrong | Right |
| --- | --- |
| `file` | `read` |
| `terminal` | `execute` |
| `fetch` | `web` |
| `todo` | `todos` |

### 2. Extension-provided tools — bare `toolReferenceName`

Extensions declare tools in `package.json` under
`contributes.languageModelTools[]`. Each entry has a `toolReferenceName`
field. **Use that string verbatim** in `tools:` — no prefix, no wildcard.

Verified names (2026-06-19, from each extension's `main` branch `package.json`):

| Extension | `toolReferenceName` values |
| --- | --- |
| `ms-python.python` | `configurePythonEnvironment`, `getPythonEnvironmentInfo`, `getPythonExecutableCommand`, `installPythonPackage` |
| `ms-toolsai.jupyter` | `configureNotebook`, `installNotebookPackages`, `listNotebookPackages` |
| `ms-azuretools.vscode-containers` | `containerToolsConfig` |
| `ms-ossdata.vscode-database-client` | `dbclient-executeQuery`, `dbclient-getDatabases`, `dbclient-getTables` |

**Forbidden forms** for extension tools:

| Wrong | Why |
| --- | --- |
| `ms-python.python/*` | Wildcard form is **MCP-only**. VS Code silently drops it for `languageModelTools`. |
| `ms-python.python/configurePythonEnvironment` | Qualified form is silently ignored for `languageModelTools`. |
| `python`, `jupyter`, `database`, `containers` | Bare category names are not registered toolsets — VS Code does not resolve them to the extension. |

### 3. MCP server tools — wildcard form

For MCP servers (not covered by this ADR's profiles, but documented for
completeness), the wildcard form **is** correct:

```yaml
tools:
  - <mcp-server-name>/*    # grants all tools from the MCP server
  - <mcp-server-name>/<tool>  # grants a single MCP tool
```

This is the only place `<id>/*` is valid. Do not generalise it to
extension-provided `languageModelTools`.

## Distribution model

Domain toolsets are **not** part of the base Tool Pyramid. They are added
per-profile based on the owning senior's specialization:

| Profile | Domain toolsets | Used by |
| --- | --- | --- |
| `dba` | database + jupyter | Senior DBA |
| `devops` | containers | SRE/DevOps |
| `data-analyst` | database + python + jupyter | Data Analyst |
| `qa` | python + jupyter | Senior QA Engineer |
| `implementer` | (none) | Senior Frontend Developer, generic |
| `implementer-backend` | (none) | Senior System Engineer (no browser) |

Principle of least privilege: each domain toolset goes only to its owner.
QA does not get `database` (DBA owns live queries; QA reads via fixtures).
SRE does not get `database`. Senior System Engineer does not get `browser`
(UI is Senior Frontend Developer's domain).

## Installer behaviour

`scripts/manage_customizations.py::_resolve_tool_profile_in_text()`:

1. If the agent's frontmatter has an explicit `tools:` array → leave it
   untouched (escape hatch).
2. Else if `tool_profile:` is present → look up `profiles.<name>.tools` in
   `tool-profiles.yaml` and replace `tool_profile:` with
   `tools: ['t1', 't2', ...]`.
3. Else leave the frontmatter alone.

**`role_defaults` is advisory only** — the installer does NOT auto-apply it.
The agent's frontmatter must explicitly declare `tool_profile:` for the
profile to take effect. This was the second bug in the 2026-06-19 incident:
`role_defaults` was updated to `senior-dba: dba`, but the agent file still
said `tool_profile: implementer`, so the installer kept injecting the
`implementer` tool list (without domain tools).

## Verification

After any change to `tool-profiles.yaml` or an agent's `tool_profile:`:

```bash
make install-all
# Then in VS Code: Ctrl+Shift+P → Developer: Reload Window
# Open Configure Tools picker for the affected agent and confirm the
# domain categories (Python / Jupyter / Database Client / Container Tools)
# are checked.
```

The Configure Tools picker is the ground truth. The YAML file alone is not
sufficient — VS Code silently ignores unknown names without warning.

## Consequences

- `tool-profiles.yaml` v3.1 is the source of truth. The header comment
  documents both conventions and the forbidden forms.
- Agent frontmatter must declare the domain profile explicitly
  (`tool_profile: dba`, not `tool_profile: implementer` with a hope that
  `role_defaults` will upgrade it).
- Adding a new domain extension requires: (1) reading its `package.json`
  `languageModelTools[].toolReferenceName`, (2) adding those bare names to
  a profile in `tool-profiles.yaml`, (3) updating the owning agent's
  `tool_profile:`.
- The `role_defaults` block remains as advisory documentation for
  `GCW: Model Manager audit` and `GCW: Concierge` routing, but it is NOT
  a runtime resolution mechanism.

## References

- VS Code custom agents docs: <https://code.visualstudio.com/docs/agent-customization/custom-agents>
- VS Code chat tools cheat sheet: <https://code.visualstudio.com/docs/agents/reference/ai-features-cheat-sheet#_chat-tools>
- VS Code Language Model Tool API: <https://code.visualstudio.com/api/extension-guides/ai/tools>
- `ms-python.python` package.json: <https://github.com/microsoft/vscode-python/blob/main/package.json>
- `ms-toolsai.jupyter` package.json: <https://github.com/microsoft/vscode-jupyter/blob/main/package.json>
- `ms-azuretools.vscode-containers` package.json: <https://github.com/microsoft/vscode-containers/blob/main/package.json>
