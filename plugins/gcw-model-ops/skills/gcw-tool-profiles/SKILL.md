---
name: gcw-tool-profiles
description: (GCW) How agent frontmatter `tool_profile:` resolves to a `tools:` array via tool-profiles.yaml.

user-invocable: false
---

# GCW tool profiles

See skill `gcw-tool-profiles` for the
authoritative policy. This skill is what agents reference to reason about
their own runtime toolbox.

## Available VS Code Copilot Chat tools

| Tool | Name in VS Code | Description |
|------|-----------------|-------------|
| `read` | `read` | Read file contents (NOT `file`) |
| `search` | `search` | Workspace + semantic + grep search |
| `todos` | `todos` | Session todo list (NOT `todo`) |
| `execute` | `execute` | Run shell commands (NOT `terminal`) |
| `web` | `web` | Fetch web pages (NOT `fetch`) |
| `edit` | `edit` | Edit file contents — write/modify files on disk |
| `agent` | `agent` | Invoke subagents (required by any body that dispatches via runSubagent) |
| `browser` | `browser` | Browser automation pages/actions |
| `vscode` | `vscode` | VS Code workspace commands |
| `server/*` | — | MCP wildcard: every tool of MCP server `server` (e.g. `vesma/*`, `a2a-orchestrator/*`); single tools use `server/raw_tool_name` per ADR-0006 §3 |

**Tool names must match VS Code Copilot Chat's `toolReferenceName` exactly.** Using the wrong name (e.g. `file` instead of `read`, `terminal` instead of `execute`) silently breaks the agent — it runs without the tool, fabricates "done" reports, and no files change on disk. This was the root cause of the 2026-08-05 subagent edit-failure incident: `edit` was missing from all profiles, subagents could not edit files, but reported "done" anyway (§11 fabrication).

## Source of truth

`tool-profiles.yaml` at the repository root. Schema:

```yaml
version: 3
profiles:
  <profile-name>:
    tools:
      - <tool>
role_defaults:
  <role>: <profile-name>
```

## Resolution rules

Applied by `manage_customizations.py::_resolve_tool_profile_in_text()`
at agent-copy time, symmetric to the model-tier resolver:

1. Parse the agent's YAML frontmatter.
2. **If `tools:` is present** (inline or block) — leave untouched.

   Explicit always wins.

3. **Else if `tool_profile:` is present** — look up
   `profiles.<name>.tools` in `tool-profiles.yaml`. Replace the
   `tool_profile:` line with `tools: ['t1', 't2', ...]`.

4. **Else** — leave alone. VS Code default toolset applies.

The source file in the repo is never modified; only the installed copy.

**Grant and consumer land in the same change.** When a profile grants,
renames or drops a tool, update the referencing agent bodies in the same
commit — a grant with no consumer in a body is dead weight, and a body
referencing an ungranted tool breaks at runtime (the 2026-10-01
design-studio grants/body divergence).

## Tool vocabulary

### MCP tool naming convention

VS Code Copilot Chat exposes MCP tools with a namespaced prefix:
`mcp_<server-id>_<tool-name>` (e.g. `vesma_search` →
`mcp_vesma_vesma_search`). A wildcard `vesma/*` in a profile expands
in the VS Code picker to the prefixed tools — picker checkmarks mean
the prefixed tools are granted. The server prefix may be truncated
(real example: server `a2a-orchestrator` → `mcp_a2a-orchestra_send_a2a`).
Therefore: match by scanning the available tool list for the tool-name
suffix — NEVER construct the prefixed name by rule.

## Profile catalog (current — tool-profiles.yaml v3)

Every senior profile grants `a2a-orchestrator/*` + `vesma/*`; worker
profiles grant neither (workers hold no memory or cross-senior session —
the orchestrator checkpoints on their behalf). `agent` appears only where
a body contracts dispatch.

| Profile | Tools (beyond the common read/search/todos/web) | Consumers |
|---|---|---|
| `orchestrator` | execute, edit, browser, agent, vscode | agent-architect, code-reviewer, concierge, product-architect, product-manager, researcher, troubleshooter |
| `orchestrator-verify` | execute, agent (no edit/browser) | tech-lead |
| `orchestrator-noedit` | agent (no execute/edit) | reserve |
| `implementer` | execute, edit, browser, agent | executor, git-workflow-specialist, senior-frontend-developer |
| `implementer-backend` | execute, edit (no browser/agent) | senior-system-engineer |
| `dba` | execute, edit, browser, dbclient-*, notebook tools | senior-dba |
| `devops` | execute, edit, browser, containerToolsConfig | sre-devops |
| `data-analyst` | execute, edit, browser, dbclient-*, python tools | analytics-lead, data-analyst |
| `qa` | execute, edit, browser, python tools, agent | senior-qa-engineer |
| `writer` | execute, edit, agent | tech-writer, docs-writer, session-operator |
| `analyst` | execute, edit, browser | reserve |
| `reviewer` | browser (no execute/edit) | — (no GCW agent after the 2026-12-23 vesma worker retirement) |
| `model-curator` | execute, edit, agent | model-manager |
| `security-auditor` | edit, agent (no execute/browser) | senior-security-engineer |
| `task-orchestrator` | execute, edit, agent | task-manager |
| `designer` | edit, agent (no execute/browser) | ui-ux-designer |
| `design-studio` | agent + read-only `vesma/<graph-tool>` singles (no execute/browser/edit) | design-studio |
| `worker-readonly` | (common only) | cr-specialist-reviewer, vision-analyst, ts-hypothesis-generator, ts-observability-correlator |
| `worker-research` | (common only) | research-analyzer, research-fact-checker, research-web-scout |
| `worker-writer` | edit | research-summarizer |
| `worker-executor` | execute, edit | ts-hypothesis-verifier, ts-repro-tester |
| `worker-implementer` | execute, edit, agent | cr-refactorer |
| `worker-reviewer` | agent | user-advocate |
| `worker-orchestrator` | agent (no web/execute/edit) | target-user-group |
| `worker-browser` | browser | reserve |
| `context-only` | (common only; no mutate) | reserve |

## Choosing a profile

1. Start from `role_defaults` in `tool-profiles.yaml` for canonical roles.
2. For new agents, match against the profile catalog by the **mutation
   axis**: does the agent write files (`edit`), run commands
   (`execute`), only read (no `execute`, no `edit`)?
3. If no profile fits within ±1 tool, escalate to Model Manager to add a
   new profile rather than introducing an explicit `tools:` override.

## When to set explicit `tools:`

Rare. Document the reason inline. Examples that justify it:

- Worker needing exactly one tool (e.g. fetch-only scraper).
- Experimental agent during prototyping.

A senior agent should almost never use explicit `tools:`. If you find
yourself wanting to, the profile catalog is probably missing a profile —
escalate to Model Manager.

## Audit

`GCW: Model Manager audit`walks all`plugins/*/agents/*.agent.md` and
reports:

- Agents using `tool_profile:` → which profile, OK.
- Agents using explicit `tools:` → flagged with their justification

  comment (or lack thereof).

- Agents with neither → flagged.
