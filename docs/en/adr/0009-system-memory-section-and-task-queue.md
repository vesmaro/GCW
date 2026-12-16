# ADR 0009: System memory section for agent systematica and mnemos task queue

- **Status:** Accepted
- **Date:** 2026-07-18
- **Decision owner:** `@GCW: Tech Lead` (committee chair)
- **Participants:** `@GCW: Tech Lead`, `@GCW: Agent Architect`, `@GCW: Product Architect`, `@GCW: Senior System Engineer`, `@GCW: Senior Security Engineer`, `@GCW: Product Analyst`
- **Related:** ADR 0007 (context loading architecture), ADR 0008 (RLM patterns in GCW), `mnemos-operations.instructions.md`, `architectural-committee.instructions.md`

> **Amendment (2026-12-16).** The board shelf tag `task:queue` referenced
> throughout this record was renamed to `board:queue` (vesma W2/W3
> attribution migration — archcom session `149def1f`; GCW canon wave
> `feat/board-queue-canon`): the board shelf now lives on `board:queue`,
> the task axis stays on `task:<slug>`. The composition decision below —
> a workflow tag over a new subtype — is unchanged; the `task:queue`
> mentions are kept verbatim as the dated record of what was accepted.

## Context

GCW agents have three sources of behavioural rules (per ADR 0007):
agent bodies, always-loaded instructions (`applyTo: '**'`), and
on-demand skills. ADR 0007 settled *which* rules belong in each layer
but did not settle how `mnemos` (the cross-session memory store) relates
to those layers when it indexes the same systematica.

Two topics were open in the Architectural Committee queue and reached
decision on 2026-07-18:

**Topic 1 — System memory section.** The user proposed moving all
systematica (`.instructions.md`, `SKILL.md`, `.agent.md`) into mnemos so
agents could discover them via search. The full-rewrite path would make
mnemos the source of truth for behavioural rules, replacing the
always-loaded instruction layer for everything except a minimal
security subset.

**Topic 2 — Task queue and dedicated archcom area.** Product Analyst
proposed a task-tracking mechanism inside mnemos so work items could
cross sessions, plus a dedicated mnemos area to hold architectural
committee ADRs and contracts (instead of committing ADRs to
`docs/*/adr/`).

### Forces at play

- **Bootstrap paradox.** An agent cannot load rules *from* mnemos before
  mnemos itself is loaded. The always-loaded layer must be bootstrapped
  from disk, not from memory.
- **VS Code harness control.** VS Code Chat controls the inference loop
  and instruction loading. Agents are Markdown files, not programs; we
  cannot replace the loader.
- **Search non-determinism.** `mnemos_search` returns ranked matches, not
  exact files. If behavioural rules lived only in memory, an agent could
  miss the rule it needs on any given turn.
- **Token economics.** A full rewrite forces every agent to search memory
  at session start to reconstruct rules it already had — the opposite of
  the recall-first, search-when-needed discipline from ADR 0008.
- **Task visibility across sessions.** The user wants work items to
  survive context compaction and session boundaries; mnemos already
  persists `mnemos:open-question` entries, so a workflow-state tag may be
  sufficient without a new subtype.

## Decision

**Topic 1 — ACCEPTED, additive path.** Mnemos becomes a read-only-derived
index layered on top of the disk-authoritative source of truth. The
always-loaded instruction layer is preserved with a cap and a
non-trimmable security-critical subset. The watcher indexes systematica
for *findability*, not for *loading*. Eight constraints bind the design.

**Topic 2 — PARTIALLY ACCEPTED.** Task queue is implemented as
composition (`task:queue` tag over `mnemos:open-question`) instead of a
new subtype. The dedicated archcom ADR/contract area is rejected — ADRs
stay committed in `docs/*/adr/`, mnemos references them via
`mnemos:decision` + `committee` tags. The general task queue is deferred
until the boundary with `@GCW: Task Manager` is documented.

### Topic 1 — System memory section (accepted, additive path)

The committee accepted the additive path with eight binding constraints:

1. **Disk stays authoritative.** Mnemos is a read-only-derived index.
   A `mnemos:rule` entry is a navigation hint pointing back to the source
   file, never the rule itself.
2. **Critical rules stay always-loaded.** The watcher indexes
   `.instructions.md`, `SKILL.md`, `.agent.md` for findability via
   `mnemos_search`, NOT for runtime loading. Always-loaded instructions
   with `applyTo: '**'` remain the loading mechanism.
3. **Subtype/tag separation.** `mnemos:rule` carries a `kind:*` tag to
   separate indexed systematica: `kind:instruction` for behavioural
   rules, `kind:skill-manifest` for skills, `kind:agent-body` for agent
   bodies. `mnemos_search(tags=["mnemos:rule", "kind:instruction"])`
   returns only behavioural rules.
4. **Reference-only indexing.** `SKILL.md` and `.agent.md` are indexed
   with metadata + pointer (path, frontmatter, description), NOT full
   content. The pointer leads back to the source file.
5. **Per-session watcher start.** `mnemos_watch_start` is added to the
   `mnemos-session-init` skill, NOT auto-started on MCP boot. Auto-start
   would re-index ~224 files on every reload.
6. **≤20-file cap on the always-loaded layer** with a mandatory
   security-critical subset. `destructive-actions`, `sensitive-data`,
   `gcw-agent-behavior`, and `scope-discipline` are non-trimmable inside
   the cap.
7. **Watcher health gate in `make verify`.** The verifier emits a warning
   (not an error) if the `mnemos:rule` count is zero or the watcher is
   stopped.
8. **Integrity field as tracked debt.** The revisit trigger is: any agent
   treating a `mnemos:rule` entry as authoritative without disk-side
   verify elevates to a blocker. The enforcement mechanism (instruction
   text, linter, or `make verify`) is an open question.

### Topic 2 — Task queue and archcom area (partially accepted)

| Item | Decision | Rationale |
|---|---|---|
| `task:queue` workflow tag | Accepted | `committee:queue` precedent proves the workflow-tag-over-subtype pattern works; no whitelist change required |
| `owner:<slug>` mandatory tag | Accepted | Tasks without an owner are unactionable; the tag is required on every `task:queue` entry |
| `project:gcw-ecosystem` for cross-project tasks | Accepted | Cross-project work needs a project slug that is not tied to one repo |
| New `mnemos:task` subtype | Rejected | Composition via `task:queue` follows the `committee:queue` precedent without a whitelist edit |
| Dedicated archcom ADR/contract area in mnemos | Rejected | Shadow store parallel to committed ADRs in `docs/*/adr/` would drift; mnemos references via `mnemos:decision` + `committee` tags instead |
| General task queue | Deferred | Boundary with `@GCW: Task Manager` worker is undocumented; deferred until that spec exists |

## Alternatives considered

Every alternative surfaced in the challenge phase is recorded here so
future contributors know what was tried and why it lost.

| Alternative | Proposed by | Rejected because |
|---|---|---|
| Full rewrite — move all systematica into mnemos, make memory the source of truth | User (initial proposal) | Bootstrap paradox (cannot load rules from memory before memory loads); search non-determinism (an agent may miss the rule on any turn); VS Code harness controls loading, not us; token economics regressive (every session pays a search tax to reconstruct rules it already had) |
| New `mnemos:task` subtype for the task queue | Product Analyst (initial) | Composition via `task:queue` over `mnemos:open-question` follows the `committee:queue` precedent and requires no whitelist change; subtypes are for cognitive categories, not workflow states |
| Dedicated mnemos area for committee ADRs and contracts | Product Analyst | Shadow store parallel to committed ADRs in `docs/*/adr/` would drift from the canonical record; mnemos can reference ADRs via `mnemos:decision` + `committee` tags without duplicating them |
| Auto-start the watcher on MCP boot | Considered during challenge | Re-indexes ~224 files on every VS Code reload; per-session start via `mnemos-session-init` avoids the cost and respects graceful degradation |
| Reference-only indexing with full content cached | Considered | Full content caching re-introduces the stale-hint risk that the disk-authoritative rule exists to prevent; metadata + pointer is sufficient because the agent reads the source file before acting |

## Consequences

### Positive

- **Just-in-time skill discovery.** An agent can `mnemos_search` for a
  skill by description and get a pointer to the right `SKILL.md` without
  the skill having to be already loaded.
- **Cross-session task visibility.** `task:queue` entries survive context
  compaction and session boundaries; any agent can find pending work via
  `mnemos_search(tags=["task:queue"])`.
- **Defense-in-depth.** Disk is authoritative and the search index is a
  hint; if mnemos returns stale or missing data, the agent still reads
  the source file on disk before acting.
- **Subtype hygiene.** Workflow states live as tags, not as new
  subtypes; the whitelist stays small and the cognitive categories stay
  clean.
- **Committed record stays canonical.** ADRs continue to live in
  `docs/*/adr/` where future contributors expect to find them.

### Negative

- **Watcher extension requires mnemos project work.** Reference-only
  indexing of `SKILL.md` and `.agent.md` is estimated at ~1–2 days of
  MEDIUM-complexity work in the mnemos repository.
- **Per-session watcher start adds an operational step.** Session-init
  must call `mnemos_watch_start`; if it is skipped, the index is stale
  until the next start. The `make verify` health gate warns, it does not
  error.
- **Integrity field is tracked debt.** Until the enforcement mechanism is
  settled (open question §6.3), the "disk-side verify before acting on
  `mnemos:rule`" rule relies on instruction text, not on a linter.

### Neutral

- **Always-loaded layer unchanged in size.** Today the layer is 14
  files; the cap is set at 20. No trim is required now; the cap exists
  to prevent drift.
- **No change to ADR authorship flow.** Tech Writer still authors ADRs
  via `runSubagent` from the convening agent; the only addition is the
  mnemos `committee` tag on the decision entry.

## Verification

```bash
make verify
```

Expected: `ALL CHECKS PASSED`. The watcher health gate warns (does not
fail) if `mnemos:rule` count is zero or the watcher is stopped.

The disk-authoritative rule is enforced by instruction text in
`mnemos-operations.instructions.md` (subsection "Disk-authoritative rule
for `mnemos:rule` entries") until open question §6.3 settles the
enforcement mechanism.

## Open questions

These are tracked in mnemos and revisited on the trigger noted:

1. **Watcher scope boundary.** Does the watcher index `plugin.json`
   manifests? Owner: `@GCW: Agent Architect`.
2. **Task queue vs Task Manager boundary.** When does a task live in
   `task:queue` (mnemos) vs `@GCW: Task Manager` (structured tracker)?
   Owners: `@GCW: Agent Architect` + `@GCW: Product Analyst`.
3. **Integrity field enforcement.** Is "agent treats `mnemos:rule` as
   authoritative without disk-side verify → blocker" enforced via
   instruction text, linter, or `make verify`? Owner:
   `@GCW: Senior System Engineer`. Revisit trigger: first observed
   violation.

## References

- Architectural contract: mnemos entry `924099a2` (search
  `tags=["committee"]`) — team-local, never committed.
- Committee queue entries: `07d7aead` (system memory section, decided),
  `eb680493` (task queue + archcom area, partially decided).
- Related ADRs: ADR 0007 (context loading architecture), ADR 0008 (RLM
  patterns in GCW).
- Related instructions: `mnemos-operations.instructions.md`,
  `context-hygiene.instructions.md`, `architectural-committee.instructions.md`.
- Committee process: `architectural-committee.instructions.md` §"Artefacts"
  — ADR authored by Tech Writer via `runSubagent`, not inline by chair.
