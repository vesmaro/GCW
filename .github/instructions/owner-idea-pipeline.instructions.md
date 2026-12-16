---
applyTo: '**'
description: Owner raw ideas voiced in dialogue — and orphaned WIP found in the tree — MUST be canonized into the tracker via the Task Manager (backlog/validation lanes); never kept only in a session todo or an untracked heap
---

# Owner Idea Pipeline (canon CR-015, 2026-09-22 — born in an internal research project, made global; orphaned-WIP intake added 2026-09-28, proven by the user-advocate canonization, tasks UA-01..UA-09)

## Applies to

Any agent acting in a lead/coordinator capacity (Tech Lead, Product Manager,
Task Manager) in any project with a tracker (kanban board, task store, or
memory-backed task queue).

## Trigger evidence

> Во время живой проверки владелец не нашёл на канбан-доске задач валидации
> и бэклога и спросил, почему его идеи из диалога не оформляются через
> Task Manager в канбан (2026-09-22). Формулировка обезличена.

## Core rule

When the owner voices an idea, wish, scenario, or concern in dialogue, the
coordinating agent MUST route it through the Task Manager into the tracker —
as a properly formatted task with acceptance criteria, specialist, and the
correct lane. **A raw owner idea may never live only in the coordinator's
internal todo list or session memory.**

## Orphaned-WIP intake (second intake source)

The same tracker-is-source-of-truth contract covers valuable work that
arrives NOT via dialogue but via discovery: a session (often crashed or
rotated) leaves behind untracked WIP — a hand-authored agent copy, a draft
spec, a half-edited file — and a later session finds it during a tree
inspection. The finder MUST run the same pipeline as for owner-voiced ideas:
inventory the finding → dispatch to the Task Manager as canonization tasks
(ac, specialist, lane; provenance recorded) → the artifacts go through the
normal review/gates pipeline. An orphaned artifact may never be silently
adopted, silently deleted, or left untracked «until someone gets to it».
Provenance rule: the canonized copy carries a one-block note about its
origin (date, project, cross-session hand-off) — later readers must see it
was not authored in-place.

Lane mapping (default; tracker-specific state machines win where they
differ):

| Owner utterance | Lane |
| --- | --- |
| Raw idea, no commitment yet | `backlog` |
| Idea under clarification / needs owner decision or design | `validating` |
| Approved for immediate work | `open` (with AC + specialist) |
| Explicitly rejected / parked | `backlog` with a `gated/parked` note — not silently dropped |

**Pool disposition (canon CR-071).** An owner idea that falls outside the
project charter's boundaries or is deferred for any reason lands in the
project's proposal registry `docs/proposals-<slug>.md` (id
`<PROJECT>/P<n>`, canon CR-071): the tracker entry stays in `backlog` with
the mark «gated/parked → `<pool-ID>`» in its notes; a rejected idea moves
to `dropped` with the reason recorded in the registry's outcome journal;
the owner's priority voice is the floor «средний» — triage may raise it,
never lower it. Raw ideas WITHOUT a boundary conflict follow the ordinary
CR-015 flow — the pool references, never duplicates.

## Why

The kanban is the owner's primary interface to the team's obligations. If
ideas live only in a coordinator's session, they (a) die at compaction, (b)
are invisible to the owner, and (c) break the "tracker is the source of
truth" contract. An internal research project incident (precedent 2026-09-22): the backlog and
validation lanes were found empty — the pipeline (raw idea → Task Manager →
board) had been bypassed for the whole session.

## Wrong / right

- **Wrong:** "noted, will do" — idea stays in the assistant's plan only.
- **Wrong:** coordinator creates a task directly for every owner remark
  without Task Manager formatting (no AC, wrong lane, no specialist).
- **Wrong:** a session finds orphaned WIP from a crashed session and quietly
  edits it in-place (or leaves it untracked) with no tracker record and no
  provenance note — the next session cannot tell artifact from accident.
- **Right:** coordinator dispatches to Task Manager (or applies its own
  formatting when the Task Manager role is unavailable) with: title, AC
  checklist, specialist, lane per the table above; then reports the created
  task ids back to the owner.
- **Right:** finder of orphaned WIP inventories it, files canonization
  tasks through the Task Manager, and the canonized copy carries its
  origin note (date, project, cross-session hand-off).

## Boundary

This does not change what the coordinator may decide autonomously: routine
work already on the roadmap still flows without asking. The rule covers only
NEW owner-originated ideas: they get a tracker record in the same session
they were voiced, even when implementation is deferred or gated. The
orphaned-WIP section likewise covers only valuable discoveries worth
canonizing; obvious garbage (empty scratch files, stale caches) is just
cleaned up.
