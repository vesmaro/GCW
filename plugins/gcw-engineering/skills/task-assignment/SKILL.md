---
name: task-assignment
description: (GCW Engineering) Match a broken-down task to the right senior agent and produce a paste-ready hand-off prompt.

user-invocable: false
---

# Task assignment

Pairs each task from `task-breakdown` with the correct GCW senior and writes
the exact prompt the user (or the Tech Lead via `@`-mention) should send.

## Role → senior table

| Owner role | Senior agent | | ----------------------------- | ------------------------------------ | | Senior System Engineer | `@GCW: Senior System Engineer`| | Senior DBA |`@GCW: Senior DBA`| | Tech Lead |`@GCW: Tech Lead`| | Senior Frontend Developer |`@GCW: Senior Frontend Developer`| | Senior QA Engineer |`@GCW: Senior QA Engineer`| | SRE/DevOps |`@SE: DevOps/CI`(or gcw-ops) | | Senior Security Engineer |`@GCW: Senior Security Engineer`| | Tech Writer |`@GCW: Tech Writer`| | Product Analyst |`@GCW: Analytics Lead`| | Docs Writer |`@GCW: Docs Writer`| | Code Reviewer |`@GCW: Code Reviewer` |

If the role doesn't match any senior — escalate to `@GCW: Chief of Staff`. Never
invent a senior.

## Procedure

For each task from the backlog:

1. Look up its owner role in the table above.
2. Build a hand-off prompt containing: task id, goal (1 sentence), acceptance

   criterion, dependencies (with their current status if known), and any
   risk note flagged by `task-breakdown`.

1. If the task depends on incomplete work, **do not assign yet** — mark it

   `blocked:`.

1. Emit assignments grouped by senior, in priority order.

## Output format

```text

## Assignments

### @GCW: Senior System Engineer

- [BIL-02] Build /charge endpoint

  Acceptance: returns 201 with charge_id on valid payload.
  Depends on: BIL-01 (schema, done).
  Prompt:
  > BIL-02 — build POST /charge endpoint. Acceptance: returns 201
  > {charge_id} on valid payload, 4xx with structured error otherwise.
  > Schema is ready (BIL-01). Risk: idempotency — see notes.

### @GCW: Senior DBA

- [BIL-01] ✅ done

## Blocked

- [BIL-05] Frontend checkout form — blocked on BIL-02.

```
