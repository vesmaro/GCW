---
name: task-tracking
description: (GCW Engineering) Persist, query, and update the engineering task backlog. Primary store is vesma (tasks as memory records, board:queue + owner tags); filesystem YAML is the fallback, path declared via GCW_TASKS_DIR.
user-invocable: false
---

# Task tracking

State protocol for the `GCW: Task Manager` worker and the `/gcw-tasks`
prompt. A task is a durable record: it is created once, transitions
through states, and must survive context resets, harness restarts, and
multi-session work.

## Storage contract (vesma-first, filesystem-fallback)

The backlog lives in **vesma** whenever vesma is available. Vesma is
the enhancement; the filesystem YAML is the certified baseline (canon
§2a: detect → prefer → baseline). A hard dependency on vesma is a bug;
a silent filesystem dump when vesma exists is the same bug in the
other direction — the owner's memory tool already has a task mechanism
(`vesma:open-question` + `board:queue` + `owner:<slug>` tags, workflow
lifecycle), so use it.

### Detection (once per session, before the first store read/write)

1. Probe vesma with ONE cheap call: `vesma_stats()` or
   `vesma_search(query="task queue", tags=["board:queue"], limit=1)`.
   Resolve the runtime tool name by scanning the available tool list
   for the tool-name suffix (`mcp__plugin_vesma_vesma__vesma_stats`, and
   so on) — never construct the prefixed name by rule
   (memory canon: the Vesma pack, `vesma integration setup`).
2. Probe succeeds → **primary store = vesma** for the whole session.
3. Probe fails or no vesma tool is present → **fallback store =
   filesystem YAML**, disclosed in the output (see "Announce rule").

### Primary store — vesma

Each task is ONE memory record. The YAML schema fields (below) map into
the entry content; tags carry the queryable dimensions.

```text
vesma_add(
  content=<markdown task record: title, acceptance, size, priority,
           depends_on, blocked_by, notes — same schema as tasks.yaml>,
  tags=[
    "project:<project-slug>",       # exactly 1
    "agent:gcw-task-manager",       # store owner
    "vesma:open-question",         # task = open item until done
    "board:queue",                   # board shelf: the task queue
    "owner:<specialist-slug>"       # REQUIRED for board:queue entries
    # optional: "priority:P0".."priority:P3", "severity:..." as needed
  ],
  title="task <ID>: <title>"
)
```

- **State transitions** use the vesma workflow lifecycle where
  available: `vesma_workflow(action="set", memory_id=<id>, to=<state>,
  actor="gcw-task-manager", reason=<why>)`. Status mapping:
  `backlog → open`, `in_progress → in-progress`, `blocked → blocked`,
  `done → resolved-or-done`, `dropped → withdrawn`. Check current state
  with `action="get"`; consult the audit trail with `action="history"`
  before overriding. `blocked → done` is forbidden — resolve the
  blocker first (the state machine enforces this).
- **Kanban / list / status** = `vesma_search` scoped by tags:
  `tags=["project:<slug>", "board:queue"]`, narrowed with
  `owner:<slug>` or status. Render from the search results.
- **Tag migration (read fallback).** Until the vesma release with the
  store-tag migration ships and its observation week closes, records
  written earlier still carry the legacy shelf tag `task:queue` — read
  the queue with a fallback: query `tags=["project:<slug>", "board:queue"]`
  first, retry with `tags=["project:<slug>", "task:queue"]`, and merge
  the two result sets. New records are written with `board:queue` only.
- **Update** = edit the entry (re-`vesma_add` the delta referencing
  the prior entry) or transition via `vesma_workflow`; never duplicate
  — search first (`vesma_search` by task ID) and update in place.
- Tag discipline follows the Vesma pack memory canon
  (`vesma integration setup`; contract is mandatory; `owner:` is REQUIRED
  on every `board:queue` entry).

### Fallback store — filesystem YAML

Only when vesma is unavailable (probe failed). The path is DECLARED,
predictable, and environment-overridable — never a harness-private
mystery directory:

```text
${GCW_TASKS_DIR:-$HOME/.gcw/tasks}/<project-slug>/
  tasks.yaml            # current backlog (schema below)
  history.log           # append-only audit (one line per change)
```

- `GCW_TASKS_DIR` — overrides the whole root (highest precedence).
- Default: `~/.gcw/tasks/` — a predictable location in the home
  directory; identical on all three GCW harnesses (copilot, zcode, pi).
  Example: `~/.gcw/tasks/myproject/tasks.yaml`.
- **Migration.** The first run under the new default starts a fresh
  store unless `GCW_TASKS_DIR` points at the previous location — set
  `GCW_TASKS_DIR` to the old store root to keep reading an existing
  backlog. The legacy `~/.copilot/state/tasks/` path remains READABLE
  for migration (read it if the default path has no `tasks.yaml`); no
  writes to legacy paths, no auto-migration.
- The YAML schema (below) is unchanged — the same records the vesma
  entries mirror.

### Announce rule (mandatory)

The FIRST response that creates a task (or the first fallback read)
must state, in one line: **which store is in use and where the backlog
lives** — e.g. `Task store: vesma (memory records, tag board:queue)`
or `Task store: filesystem YAML at ~/.gcw/tasks/<slug>/tasks.yaml (override: GCW_TASKS_DIR)`.
Every subsequent status/kanban render carries a one-line store header
(`source: vesma | source: tasks.yaml <path>`) so the reader always
knows where the picture comes from. A store switch (vesma recovered
mid-session) is announced the same way.

## tasks.yaml schema (fallback store; mirrored in vesma entry content)

```yaml
project:
updated_at:
tasks:
  - id:
    title:
    owner:
    acceptance:
    why:
    out_of_scope:
    references: []
    where:
    size: XS | S | M | L
    priority: P0 | P1 | P2 | P3
    plan_ref: <PROJECT>/[E<n>/]F<n>/S<n> | null   # required at create (non-candidates) and close; null only for deviation candidates
    depends_on: [<id>, ...]
    status: backlog | in_progress | blocked | done | dropped
    blocked_by: <id>          # only when status == blocked
    notes:
    created_at:
    updated_at:
```

Body-completeness fields (definitions live in `task-breakdown` §
"Task-writing standard"): `why` is REQUIRED except XS (1-3 sentences —
the defect/need served, with the evidence pointer where one exists); XS
may collapse `why` + `out_of_scope` into one line, S+ carries both as
separate fields. `out_of_scope` is required when the boundary is
non-obvious; `references` is an optional normalized list of issue ids /
vesma ids / file paths the executor must read; `where` is optional
(working location for cross-repo tasks; default = the project repo
root). `plan_ref` binds the task to a roadmap slice
(`<PROJECT>/[E<n>/]F<n>/S<n>`) and is REQUIRED at close (canon CR-065):
`close` refuses a task whose `plan_ref` is missing (`plan_ref required`)
or resolves to no roadmap row / a rejected ✖ slice (`dangling
plan_ref: <id>` — the same dangling family as `depends_on`); nullable
only for deviation candidates (`[заявка D<n>]`).

`<project-slug>` is derived from the workspace folder name; if the
workspace is unknown, use `default`.

## Operations

### create

Input: task fields (id may be omitted → auto-assign next sequential ID
per project prefix). Validates required fields AND the task-writing
standard (`task-breakdown` § "Task-writing standard"): title an
imperative deliverable phrase ≤80 chars; acceptance 1-3 observable
"done when" conditions citing a verification command where one exists;
`why` present (REQUIRED except XS — "why missing" is a defect for any
non-XS task; XS may collapse why + out_of_scope into one line); exactly
one owner slug; size/priority from the enums; `depends_on` /
`blocked_by` reference existing IDs only (a dangling reference is a
defect — refused, same class as the repo verifier's dead-reference
check, issue #50); `plan_ref`: in a project with a ratified roadmap,
creating a non-candidate task without a valid one is refused
(`plan_ref required`, mirroring the close rule — canon CR-065); when
set, it resolves to a roadmap slice row of an active project registry
entry (dangling refused, same class); one language per task, no mixed.
A task failing the
standard is rejected with the violated rule named, not silently stored.
Refuses duplicate IDs. Primary: `vesma_add` with the tag set above.
Fallback: append to `tasks.yaml`.

### list

Optional filters: `--owner`, `--status`, `--priority`, `--blocked-by`.
Default sort: priority ASC, then created_at ASC. Primary: tag-scoped
`vesma_search`. Fallback: read `tasks.yaml`.

### update

Change a single field on a single task. Primary: update the memory
entry (search by task ID first). Fallback: edit `tasks.yaml` and append
a line to `history.log`: `<timestamp> <id> <field> <old> -> <new>`.

### close

Set `status: done`. Primary: `vesma_workflow(action="set", to="done")`.
Fallback: edit `tasks.yaml`. Records `updated_at`. Optionally unblocks
dependents. In a project with a ratified roadmap, refuses a task whose
`plan_ref` is missing or dangling — errors `plan_ref required` /
`dangling plan_ref: <id>` (canon CR-065); a valid closure triggers the
roadmap recount (slice row → phase/epic roll-up → delta-log line).

### drop

Set `status: dropped` with a reason in `notes`. Primary:
`vesma_workflow(action="set", to="withdrawn")` with the reason.
Fallback: edit `tasks.yaml`. Never delete a task.

## Concurrency

Single-user store, sequential operations. Fallback only: if
`tasks.yaml` has a newer `updated_at` than the in-memory copy (rare;
multiple sessions), reload from disk before writing. Vesma handles
its own concurrency — search before every write and update in place
rather than appending duplicates.

## Failure modes

- Vesma probe fails → fallback store, disclosed per the announce rule;
  recommend vesma installation in the output.
- Missing fallback directory → create it.
- Corrupt YAML → refuse to write; surface a diff and let the user fix.
- ID collision → refuse; ask user for explicit override.
- Tag-contract rejection (`TagContractError`) → fix the tag set per
  the Vesma pack memory canon (`vesma integration setup`); never
  retry with tags stripped.