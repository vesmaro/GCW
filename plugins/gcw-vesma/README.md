# Vesma memory-curator plugin

Memory-curator and queue-monitor agents for the GCW plugin family.

> **Status: agents GCW-owned; memory canon in the Vesma pack.** The
> memory-harness canon (session gates, tag contract, memory operations)
> ships from the **Vesma integration pack**
> (<https://github.com/vesmaro/vesma>; skills named `vesma-*`) and is
> delivered exclusively by `vesma integration setup`. GCW owns only the
> two worker agents below.

## What you get

- **`vesma-curator`** — worker. Commands: `curate`, `rollup`, `audit`.
  Memory hygiene against the Vesma tag contract; MCP mode with a
  file-mode fallback.
- **`vesma-processor`** — worker. Commands: `status`, `process`,
  `backlog`. Read-only queue/backlog monitor; never mutates memory.

Both agents follow the graceful-degradation contract: they work WITH the
memory server, never BREAK without it — when the MCP tools are absent
they report `blocked: vesma unavailable` and degrade, they never
fabricate numbers, and they never crash the session.

## Skills

- **`compaction-resilience`** — what to do before and after a context
  compaction so nothing load-bearing is lost.
- **`context-compression`** — native compress/retrieve (CCR) for large
  tool output, with file-mode fallbacks.

## Related plugin

- `gcw-session` — session lifecycle workflow (bootstrap, checkpoint,
  handoff); recommends this plugin for memory-hygiene workers.
- `gcw-agent-architect` — owns `path-scoped-rules` (rules materialised as
  `applyTo` instruction files); the team workflow skills
  (`team-workflow-protocol`, `competency-matrix`, `shadow-sync`) live with
  the team and documentation plugins.

## Honest caveats

- MCP mode requires the memory server to be installed (see the Vesma
  pack, `vesma integration setup`); without it both agents run degraded.
- The skill names `compaction-resilience` and `context-compression` are a
  contract with the Vesma integration pack (its `vesma-core` atom references
  them by name) — do not rename them.
