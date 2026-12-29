# Growth Triggers

**English** | [Русский](../../ru/org-structure/triggers.md)

Section: [Agent organization](../org-structure.md) · [Groups](groups.md) ·
[Roster](roster.md) · [Quality accountability](quality.md)

The structure changes by observable conditions, not by committee mood.
Every trigger below is single-sourced in the `triggers:` block of
[`org-structure.yaml`](../../../org-structure.yaml) and surfaced in the
instruction
[`agent-org-structure`](../../../instructions/agent-org-structure.instructions.md);
this page is the reader's guide, the machine source wins on divergence.
Triggers are conditions, not TODOs — nothing here is "planned work".

## Trigger inventory

| Trigger | Condition | Effect |
|---|---|---|
| `fourth_org_level` | More than two groups per signing senior, OR inter-division contention over an executor surviving one wave | Activate the fourth command level. Today each leader sits at exactly two groups — the boundary is reached, not crossed; the level is NOT created |
| `mobile_lead_review` | A real mobile senior demand appears (charter/roadmap), OR the mobile-group escape rate regresses behind the cascade baseline | Replace the interim Frontend signature with a dedicated mobile lead; re-count the two-groups-per-signer boundary |
| `dormant_language_collapse` | A rostered language has zero accepted slices for two consecutive waves | Its body line moves to the ADDITION TEMPLATE row (dormant); the name stays reserved, revival = demand. A freshness duty carried for a traffic-less language is a false claim |
| `liaison_per_group_escalation` | The integrator is the bottleneck of a seam group in two consecutive waves (queued seam tasks or re-dispatched glue slices) | Fund a per-group liaison body via the ADDITION TEMPLATE; signer rules unchanged |
| `implementer_lead_profile` | A panel or audit requires taking `browser` away from a leader; OR the `implementer` cap breaches in `tool_budget_audit`; OR the number of leader roles grows | Cut the dedicated `implementer-lead` profile — a one-time price: memory-fragment matrix bump 9→10 plus the profile inventory (cap records, matrix, snapshot) |
| `roster_collapse` | Two developer bodies text-match >80% outside their language block | Collapse into one body + a `stack-profile` asset |
| `addition_template` | A language absent from the roster appears as real demand in a ratified charter/roadmap | Add `gcw-<lang>-developer` by the template ([roster — growth](roster.md)); one PR, merge-lock CR-026 |
| `leaf_a2a_grant_removal` | Defense-in-depth (Security leg): at the next touch of `implementer-backend` | Drop the `a2a-orchestrator/*` grant — a leaf must hold no session-messaging surface at all |

## Rejected alternatives of record

The triggers above exist because the alternatives were considered and
rejected — do not reopen them without the trigger condition:

- **A fourth command level now ("division deputy").** Rejected unanimously:
  a relay without its own observable decision, a fifth signature under one
  guarantee (CR-034 token cost). Precedent: ADR 0040 rejected the empty
  hierarchy.
- **A deputy-lead tier.** Pure relay — rejected on the same grounds.
- **The term «guild».** WITHDRAWN from the canon vocabulary: cross-language
  freshness and auxiliary-language norms belong to carriers that already
  have a legal home (skill `dev-self-check`, `stack-profile` assets). A
  separate horizontal construct would be a duty without a carrier, against
  the CR-088 executability clause.
- **A speculative 20-agent roster.** Rejected: routing accuracy drops and
  every agent is permanent maintenance cost in a distributable package;
  the demand-bound ADDITION TEMPLATE stands instead.
- **One liaison per group now.** Rejected: a per-group liaison is a shadow
  second leader that blurs seam accountability; one shared integrator
  stands, escalation is the observable trigger.
- **A mobile vacancy slot.** Rejected on trigger-honesty grounds: the
  interim signature is real accountability today; the minority position
  (signing competence over a mobile stack) is recorded in the ADR 0045
  amendment.

Decision trail: [ADR 0045](../adr/0045-developer-org-quality-accountability.md)
(Alternatives considered; Amendment P8) and the ArchCom protocols of
2026-12-28/29 (issue #134).