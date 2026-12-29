# Vesma memory-working skills plugin

Context-compaction and compression discipline skills for the GCW plugin
family. This plugin no longer ships worker agents.

> **Status (retired 2026-12-23): the curator/processor agents moved to
> the Vesma integration pack.** The memory-harness canon (session gates,
> tag contract, memory operations) and the two worker agents
> **`vesma-curator`** / **`vesma-processor`** now ship canonically from
> the **Vesma integration pack** (<https://github.com/vesmaro/vesma>,
> `integrations/agents/`; installed without the `gcw-` prefix by
> `vesma integration setup`). GCW's legacy copies were retired — they
> were duplicates of the pack bodies. GCW keeps only the two
> memory-working skills below.

## What you get

- **`compaction-resilience`** — what to do before and after a context
  compaction so nothing load-bearing is lost.
- **`context-compression`** — native compress/retrieve (CCR) for large
  tool output, with file-mode fallbacks.

Both skills are host-harness-neutral and work with or without the
memory server installed.

## Related plugins

- `gcw-session` — session lifecycle workflow (bootstrap, checkpoint,
  handoff); recommends the Vesma-pack curator/processor agents for
  memory hygiene.
- `gcw-agent-architect` — owns `path-scoped-rules` (rules materialised as
  `applyTo` instruction files); the team workflow skills
  (`team-workflow-protocol`, `competency-matrix`, `shadow-sync`) live with
  the team and documentation plugins.

## Honest caveats

- The memory workers themselves (`vesma-curator`, `vesma-processor`) are
  installed by `vesma integration setup`, not by GCW; without the pack
  there are no GCW-side stand-ins for them.
- The skill names `compaction-resilience` and `context-compression` were
  historically bound to the retired GCW agent bodies; the Vesma pack
  de-branded its umbrella routing (compaction / large-output steps now
  route to its own `vesma-compress` / `vesma-checkpoint` skills), so the
  old name contract no longer applies — keep the names anyway (they are
  the stable surface other GCW skills, e.g. `session-refresh`, cite).
