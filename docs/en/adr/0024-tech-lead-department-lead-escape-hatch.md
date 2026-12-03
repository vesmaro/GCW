# ADR 0024: Tech Lead role redefined — department lead with escape hatch

**Date:** 2026-08-07
**Status:** Accepted
**Decided by:** Owner (final) + Agent Architect (design) — pre-committee fast-track for an urgent Tech Lead dysfunction

## Context

The owner reported a Tech Lead dysfunction (2026-08-07 session): when
delegating edit-work to a domain specialist, the delegatee returned a
fabricated `done` (despite §11b self-verify protocol from v0.15.1).
The Tech Lead escalated to the owner with three options, one of which
was **"give me the edit tool and I'll do it all myself"**.

The owner rejected this framing on three grounds:

1. **Role violation.** A lead asking for the implementer's tool to do
   the implementer's work is escaping the role, not filling a gap.
2. **Stretch-definition risk.** "Small fixes" as an escape trigger is
   a stretchable concept that will collapse the delegation default.
3. **Role vocabulary.** "Orchestrator" is a valid role (it fits Chief
   of Staff); the lead role should be a **new** type, not a rename of
   an existing one. Different department heads (engineering, sales,
   marketing) may later share the same role type.

The owner also clarified a critical nuance: the lead's escape hatch
must be **step-level**, not task-level. If a delegatee stalls on step
5 of 10, the lead unblocks step 5 and hands the work back — never
takes over steps 5–10.

## Decision

Redefine Tech Lead as a **department lead** with a strictly-gated
escape hatch. Six changes to `tech-lead.agent.md`:

1. **`tool_profile: orchestrator-verify` → `orchestrator`.** Adds
   `edit` and `browser` to Tech Lead's toolset — the escape hatch
   capability. The profile change alone does NOT license
   implementation; the Hard rules below constrain when `edit` may
   fire.

2. **Role section rewritten.** Was `## Role: orchestrate, do not
   implement`. Now `## Role: department lead — own outcomes, delegate
   the work, escape only on D503/D408/D451`. The new role text
   explains why `edit` exists (step-level unblock) and why delegation
   remains the default (domain depth).

3. **Routing table added** after Delegation-first principle. Codifies
   which task shape goes to which specialist. Critically, the trivial
   edit row (≤5 lines, no domain context) routes to `@GCW: Task
   Executor` — a cheap worker — instead of burning a senior's context
   budget on a typo fix.

4. **Escape Hatch Doctrine added** as a Hard rules subsection. Six
   rules, all mandatory:
  - **Step-level, not task-level** — one block, one step, one hand-back.
  - **Minimum intervention** — smallest possible action; >20 lines or
     2 files is NOT an escape.
  - **Domain deference** — the delegatee is always deeper; escape is
     a stopgap, not a replacement.
  - **Aggregate blocker threshold** — 3+ blockers on one task → STOP,
     escalate to owner honestly ("don't fight a fire from the
     foundation").
  - **Transient failure recovery** — retry the delegatee first; only
     after 2 retry cycles may escape fire.
  - **Cite the trigger code** — every escape edit must be preceded in
     `Output:` by D503 (blocked after retries), D408 (crash after
     retries), or D451 (owner directive).

5. **Anti-pattern block added.** Explicitly names the failure mode
   "give me edit and I'll do it all" as role escape and prescribes the
   correct response (retry → step-unblock → aggregate-escalate).

6. **Chief of Staff unchanged.** Chief of Staff keeps the
   `orchestrator`/dispatcher role — it routes, does not own outcomes.
   The split: Chief of Staff = router; Tech Lead = department head
   with escape hatch.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| Keep `orchestrator-verify` (no edit); fix delegation by improving §11b | **Rejected.** §11b already shipped in v0.15.1; the owner's report shows it did not fire for the delegatee. While §11b may need its own probe, the role-design gap is independent and must be closed. |
| Rename "orchestrator" → "lead" everywhere | **Rejected by owner.** Orchestrator is a valid role (fits Chief of Staff). New role as a type, not a rename. |
| Allow "small fixes" as escape trigger | **Rejected by owner.** "Small" is stretchable; will collapse delegation. Replaced with deterministic D503/D408/D451 codes. |
| Task-level escape (lead finishes the task if blocked) | **Rejected by owner.** Step-level only — unblock one step, hand back. Never take over the task. |
| No aggregate threshold (keep escaping until task done) | **Rejected by owner.** "Don't fight a fire from the foundation." 3+ blockers = structural problem → honest escalation. |

## Consequences

- **Positive.** Tech Lead can unblock a stalled delegatee without
  handing the work back to the owner. Trivial edits no longer burn
  senior context (route to Task Executor). Role vocabulary is richer:
  dispatcher / orchestrator / department lead / product owner.
- **Positive.** The escape hatch is gated by deterministic codes, not
  subjective judgment. Tech Lead cannot quietly slide into
  implementation — every escape edit cites its trigger in `Output:`.
- **Negative.** Tech Lead body grows (now ~1050 lines). Token cost per
  invocation increases. Future cleanup: move Routing table and Escape
  Hatch Doctrine to a skill, keep only the contract in the agent body.
- **Operational.** `make install-all` + VS Code reload required for
  the change to take effect in the subagent registry.

## Open questions for Architectural Committee

This ADR is a **pre-committee fast-track** for an urgent dysfunction.
The full committee should ratify or revise:

1. **Generalize "department lead" as a role type.** Apply the same
   structure (own outcomes / delegate / escape with codes) to future
   department heads (Head of Sales, Head of Marketing). Should this
   live in a canonical skill `department-lead-charter`?
2. **Tech Lead body size.** 1050 lines is heavy. Should Routing table +
   Escape Hatch Doctrine extract to skills to slim the agent?
3. **§11b probe.** This ADR assumes §11b self-verify is sound; the
   delegatee's fabricated `done` may indicate §11b needs operational
   hardening. Committee should commission a probe.
4. **Product team restructuring.** Related work (research complete,
   see `notes/product-team-research-2026-08-07.md`): consolidate
   Product Analyst + Data Analyst → one Product Researcher; add
   Product Manager as a new first-line senior. Committee decides.

## References

- `plugins/gcw-engineering/agents/tech-lead.agent.md` — Role section,
  Routing table, Hard rules, Escape Hatch Doctrine, Anti-pattern
- `tool-profiles.yaml` — `orchestrator` profile (now used by Tech Lead)
- ADR 0023 — Subagent self-verification (§11b) — the anti-fabrication
  layer this ADR builds on
- Owner session 2026-08-07 — dysfunction report + escape-hatch
  principles (step-level, minimum intervention, domain deference,
  aggregate threshold, transient recovery)
- `notes/product-team-research-2026-08-07.md` — parallel research on
  product team composition (PM role, Analyst consolidation)
