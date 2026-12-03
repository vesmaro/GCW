---
name: runbook-writer
description: (GCW TechWriter) Write operational runbooks that an on-call engineer can execute under stress.

user-invocable: false
---

# runbook-writer

Used by `GCW: Tech Writer` to produce runbooks that work at 3 AM.

## Required sections

1. **Trigger** — alert name / symptom that brings someone here.
2. **Severity guidance** — what makes this Sev-1 vs Sev-3.
3. **Diagnose** — ordered, copy-pasteable commands to confirm the

   symptom. Each command paired with expected output.

1. **Mitigate** — ordered steps to stop the bleeding. Smallest-blast-

   radius option first; rollback option named.

1. **Resolve** — return to steady state; verification.
2. **Escalate** — when and to whom (role, not name).
3. **Related** — links to dashboards, source code, postmortems.
4. **Last verified** — date + commit / version.

## Style rules

- Numbered, single-action steps.
- One command per line, language-tagged.
- Show **expected** output so an engineer knows when something is wrong.
- Mark destructive steps with **⚠** and require explicit confirmation.
- No prose paragraphs in the middle of a procedure — pull explanation

  into a "Why this works" sidebar.

## Example skeleton

````markdown

## Trigger

Alert: `api-error-rate-5xx-high` (>1% for 5 min).

## Diagnose

1. Check overall traffic:

   ```bash

 kubectl -n prod logs deploy/api --tail=200 | grep '5..' | head

   ```

   Expected: <50 lines if isolated; >200 if widespread.

## Mitigate

1. Shift 50% traffic away from canary (smallest action):

   ```bash

   kubectl -n prod patch svc api --type=json -p '...'

   ```

   ⚠ If error rate not back below 1% in 3 min, proceed to step 2.

````

## Hard rules

- Test the runbook in staging at least once before declaring it

  authoritative.

- Re-verify after any change to the service; update `Last verified`.
- Never link to a deleted dashboard or stale doc.
