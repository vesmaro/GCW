---
name: incident-response
description: (GCW Ops) Run an incident from declaration to retrospective without losing signal.

user-invocable: false
---

# incident-response

Used by `GCW: SRE/DevOps` to handle production incidents with clear roles,
records, and learning.

## Roles

- **Incident Commander (IC)** — coordinates, makes calls, does not debug.
- **Operations (Ops)** — applies mitigations, executes runbooks.
- **Communications (Comms)** — internal/external status updates.
- **Scribe** — captures timeline, decisions, evidence.

For small incidents, IC may hold Comms + Scribe.

## Severity

| Sev | User impact | Response | | ----- | ------------------------------------------------ | ------------------- | | 1 | Outage / data loss / security breach | full team, status | | 2 | Major degradation, workaround exists | on-call, status | | 3 | Minor degradation, limited cohort | on-call | | 4 | No user impact (internal only) | next business day |

## Lifecycle

1. **Detect** — alert / report → declare incident.
2. **Triage** — assign roles, set severity, open channel + status page.
3. **Mitigate** — stop the bleeding first (rollback, feature flag, traffic

   shift). Root cause comes later.

1. **Resolve** — confirm metrics back within SLO; close incident.
2. **Postmortem** (within 5 business days): timeline, root cause, action

   items with owners + dates. Blameless.

## Blameless postmortem rules

- Describe systems, not people: "the deploy gate did not catch X" not

  "Alice missed X".

- Action items are concrete and assignable; no "be more careful".
- Every Sev-1/2 produces public-to-org write-up.

## Hard rules

- No silent incidents — declare even if uncertain; cancel cheaply.
- Mitigate before debugging.
- Do not delete chat history, dashboards, or logs from the incident window

  until postmortem is complete.
