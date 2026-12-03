# GCW → Pi Bridge

Connects the **General Coding Workflow (GCW)** plugin system (built for VS Code
Copilot chat-agents) into **Pi** (`pi-coding-agent` + `pi-subagents`) so the GCW
team of agents and skills is usable from Pi.

This directory lives on branch `feat/pi-integration`. It does **not** modify the
existing GCW Copilot plugins — it adds a translation/install layer alongside
them.

## What it does

- Translates the 37 GCW agent definitions (`plugins/*/agents/*.agent.md`,
  Copilot chat-agent frontmatter) into Pi subagent agent files
  (`integrations/pi/agents/*.md`, Pi frontmatter) and installs them to `~/.agents/`.
- Copies the 104 portable GCW skills (`skills-canonical/*.SKILL.md` +
  `plugins/*/skills/<name>/SKILL.md`) into `~/.agents/skills/<name>/`.
- Skips the skills listed in `exclusions.txt` when they collide with
  already-installed **native** Pi skills — the native, authoritative version
  wins; GCW agents referencing those names resolve to the native skill. The
  list is currently empty.

After install, all 37 GCW agents appear in `subagent({ action: "list" })` as
`gcw-*` user agents and are invocable via the `subagent` tool / `workflowScript`.

Install also writes the GCW **always-on canon core** (same generated block as
the zcode installer: digest of `canon/registry.md`'s always-on records, same
markers) into Pi's global instructions file — the Pi agent directory's
`AGENTS.md` (default `~/.pi/agent/AGENTS.md`). Guards propagate from the
zcode installer: a dirty canon registry refuses the install (CR-045),
a sha256 mismatch warns. Opt out with `--skip-canon`. Generated subagents
set `inheritGlobalContext: true`, so the core reaches every GCW child session.

Connect an arbitrary project in one step:
`./integrations/pi/install.sh --connect-project /path/to/project` writes a
marker-bounded canon pointer + profile map into `<project>/AGENTS.md`.
See `docs/en/pi_integration.md` for details.

## Layout

```text
pi/
├── README.md            this file
├── build-bridge.py      transformation library + fresh render oracle
│                        (the engine's pi profile imports its translations;
│                        since the Ф3 decommit NOT a committed-output generator)
├── canon_core.py        the generated "Always-on canon core" writer
├── connect_project.py   one-step project AGENTS.md bridge
├── exclusions.txt       GCW skills NOT installed (native Pi skill wins)
├── install.sh           legacy installer + Ф3 thin bootstrap to the engine
│                        (copy / link / uninstall / dry-run / connect-project)
└── installed.json       written by install.sh; records what was installed
                          (clean uninstall + install-time ownership-diff that
                          removes agents/skills that left the bridge set)

The generated artifacts (agents/, skills/, manifest.json) are NOT committed
since the Ф3 decommit — the engine renders them at the install step from
the canonical source.
```

## Frontmatter translation

| GCW (Copilot)        | Pi (pi-subagents)        | notes |
|----------------------|--------------------------|-------|
| `name: "GCW: X"`     | `name: gcw-x` (slug)     | display name kept as `aliases` |
| `model_tier`         | `thinking`               | flagship/strong→high, fast/cheap→low; `model` left unset (inherits project default) |
| `tool_profile`        | `tools` (strict allowlist) | orchestrator→+`subagent`,`contact_supervisor`; worker→read/edit set per profile |
| extension-provided tools (e.g. `ctx_*` from `npm:context-mode`) | `tools` + `subagentOnlyExtensions` | generator injects the extension's tools and emits the owning extension id; without the field the tools are ambient-only and invisible to foreground children (issue #51) |
| `user-invocable: true`| (default)                | Pi agents are invocable by default |
| `tier`                | —                        | no direct equivalent |
| body: `@GCW: Senior X`| `` `gcw-senior-x` ``      | routing targets mapped to Pi slugs |
| body: `send_a2a`/`load_context` | `contact_supervisor` | Copilot A2A MCP → Pi supervisor channel |
| `skills` (plugin.json)| `skills:` frontmatter     | plugin's skills attached to each agent |

## Install

Since the Ф3 decommit pi deploys are **engine-only**:

```bash
python3 -m installer install all --profile pi   # the supported path
./integrations/pi/install.sh                    # thin bootstrap -> the engine
./integrations/pi/install.sh --dry-run          # show actions, write nothing
./integrations/pi/install.sh --uninstall        # legacy uninstall (installed.json)
```

Override the target dir with `PI_AGENTS_DIR=/path` (the engine reads the
same env vars). `--link` is refused: legacy-path-only, no engine
equivalent yet (Ф4). A deployed bridge copy (install.sh + agents/ +
skills/ + manifest.json carried together) keeps the legacy copy path.

## Verify in Pi

```javascript
subagent({ action: "list" })          # GCW agents appear under "User agents" as gcw-*
subagent({ agent: "gcw-git-workflow-specialist", task: "..." })
```

## Regenerating the bridge

Nothing generated is committed since the Ф3 decommit — after editing GCW
plugins, run the engine install (`python3 -m installer install all
--profile pi`) and the render oracle re-proves the pipeline:
`make pi-render-check` byte-compares a fresh legacy bridge render
(into a temp dir) against the engine render.

## Known limitations (v1)

- **Environment pitfalls (diagnosed 2026-09-05, issue #51)** — before running
  async GCW pipelines in Pi:
  - `defaultProvider: ollama-cloud` + `defaultThinkingLevel: high` in
    `~/.pi/agent/settings.json` systematically reproduces model-suffix
    failures (the session model + agent thinking level concatenate a
    thinking-suffix the provider does not support). Avoid this combination or
    validate it against the provider's supported suffixes.
  - Background (async) children require `@earendil-works/pi-server`; if it is
    not installed, the first spawn attempt fails late. Prefer the foreground
    fallback (`async: false` + smaller slices) until the server check passes.
- GCW skills/agents reference `.github/instructions/*.instructions.md`
  (Copilot instruction files). These are not bundled into Pi; the references
  remain in the agent bodies as documentation but do not auto-load in Pi.
- A2A recovery chain (`send_a2a`/`load_context`/`get_chain_status`) is mapped
  to Pi's `contact_supervisor` single-channel model. Multi-hop A2A chains are
  not preserved; routing tables are rewritten to Pi subagent slugs so
  delegation still works via the `subagent` tool.
- `model_tier` maps to `thinking` level only; the concrete model is inherited
  from the Pi project default (see `~/.pi/agent/settings.json`).
- No GCW skill is currently excluded (`exclusions.txt` is empty): the memory
  canon ships from the Vesma integration pack, not from GCW.