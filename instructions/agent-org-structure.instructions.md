---
applyTo: '**'
description: Agent org structure — department/division/group backbone, the CR-084 runtime mapping table, group-leader dispatch and guarantee duties, borrow and trigger rules (CR-088)
---

# Agent Org Structure Policy

Applies to all agents / Применяется ко всем агентам. Canon: **CR-088**
(org structure & group accountability), **CR-089** (pre-review self-check
gate) and **CR-092** (group-as-carrier dispatch executability); decision
records: ArchCom 2026-12-28 (issue #134) and ArchCom 2026-12-30, ADR-0045,
ADR-0048. Machine source: `org-structure.yaml` (root). This instruction
is the contract text; the mapping table below is GENERATED — never
hand-edit the marker-bounded block, change `org-structure.yaml` and run
`python3 scripts/gen_org_mapping.py`.

## The org backbone (primary) — CR-084 levels (transport)

The staffing structure department → division → group is the PRIMARY
backbone of the agent organization; it is what the org-roles in the
mapping table describe. The session levels L0–L3 (CR-084, three-level
session coordination) are RUNTIME TRANSPORT: they say how an org role is
instantiated in a given wave, never what it owns. Org authority does not
depend on the session level: a group leader signing an evidence pack is
the same signature whether it runs as an L3 in-process subagent or an L2
carrier session. Invariant (CR-046 cause 3): **no duty without a legal
runtime instantiation** — an org duty is only real when the mapping
table's tool_profile carries the grants behind every duty;
`tests/test_org_structure.py` enforces exactly this. Executability is
harness-checked, not only catalog-checked: the `dispatch` duty is EXECUTED
on the leader's carrier instantiation (§Dispatch executability, CR-092) —
while a runtime withholds the `agent` grant from in-process subagents, a
fan-out leg signed on any other form without the CR-092 threshold
justification is a `guarantee-breach` on the leg's signer.

Zones of responsibility (table ratified by ArchCom 2026-12-28):
**department** — policy, acceptance, arbitration; writes no code;
**division** — quality throughput and inter-group seams;
**group** — the clean-code guarantee: the leader signs the evidence pack,
owns the escape rate; **executor leaf** — self-check, green-by-fix,
pack completeness, the right to refuse a brief without acceptance
criteria. Dispatch channel leader→leaf: `runSubagent` executed on the
leader's carrier instantiation (CR-092), or the board claim when the leaf
runs as its own session — NEVER A2A; A2A is for peer seniors. On
test-deltas the CR-087 chain runs through the group:
executor flags a power-reducing delta and keeps working (no pre-edit
lock); the leader pre-verifies marker completeness (empty `verdict:` is
legal until the Tech Lead rules), folds the flagged set into the TL
handoff, and NEVER verdicts;
the batched asynchronous verdict is TL authority (CR-087). Leaves never delegate (their profile has no `agent` grant —
mechanical anti-relay).

## Dispatch executability (CR-092)

The RIGHT to dispatch belongs to the group leader in every instantiation;
its EXECUTION belongs to a carrier. While a runtime withholds the `agent`
grant from in-process subagents (observed on the zcode-adapter: the L3 tool
set is cut by a fixed strip set — the strip is harness-side, never a
catalog defect), the legal shapes of a group fan-out are:

- **Carrier leg (mandatory at threshold).** The leader runs as its own L2
  carrier session (CR-084 transport; a CR-072 session card registered by
  the main session before dispatch; a CR-064 board claim; one carrier per
  group per wave); the leaves are its `runSubagent` instantiations. The
  signature duty is unchanged — `leader-sign: transport=carrier:l2-*`
  (skill `dev-self-check`).
- **Threshold.** The carrier is mandatory when the leg fans out to ≥2
  leaves OR the brief is expected to be refined while the leg runs.
- **Labeled relay (below threshold).** A single non-iterative slice may
  ride the TL carrier verbatim: the leader verifies and signs
  `transport=relay:tl rel=<link>` — first-class and metric-visible, never
  silent. Iterative clarification on a relay is a defect — switch the leg
  to a carrier.
- **Board channel.** Long-running or cross-session assignments stay board
  claims (CR-064) — unchanged.

A leader-as-L3 instantiation is verification-only: it stops per CR-001 or
signs through a labeled relay, never fakes a dispatch. The runtime grants
probe (`make probe-grants`, CR-092) enumerates the realized L3 tool set
once per wave start and per harness bump; the wave gate accepts
carrier-labeled legs only against a probe card of the running harness
version. Leaves still never dispatch (CR-088 anti-relay); the carrier is a
transport, not an authority tier — the 4th org level trigger stands
unchanged below.

## Role ↔ runtime mapping (generated)

<!-- agent-org-structure:mapping-begin -->

| Org role | Agent (runtime handle) | Group | Division | Session levels | Runtime kind | Tool profile | Duties -> grants |
|---|---|---|---|---|---|---|---|
| developer-c | `c-developer` | systems | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-cpp | `cpp-developer` | systems | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-csharp | `csharp-developer` | backend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-go | `go-developer` | backend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-java | `java-developer` | backend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-kotlin | `kotlin-developer` | mobile | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-python | `python-developer` | backend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-rust | `rust-developer` | backend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-swift | `swift-developer` | mobile | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| developer-ts | `ts-developer` | frontend | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| fullstack-integrator | `fullstack-integrator` | shared (inter-group seams) | engineering | L3 | in-process-subagent | implementer-backend | verify(execute,read); freshness(web); memory(5 vesma singles) |
| group-lead-backend | `senior-system-engineer` | backend (lead), systems (lead) | engineering | L2,L3 | carrier-session, in-process-subagent | implementer | dispatch(agent); verify(execute,read); freshness(web); memory(5 vesma singles) |
| group-lead-frontend | `senior-frontend-developer` | frontend (lead), mobile (lead, interim) | engineering | L2,L3 | carrier-session, in-process-subagent | implementer | dispatch(agent); verify(execute,read); freshness(web); memory(5 vesma singles) |

<!-- generated by scripts/gen_org_mapping.py from org-structure.yaml — DO NOT EDIT between markers -->

<!-- agent-org-structure:mapping-end -->

## Review panel composition (generated)

<!-- agent-org-structure:review-begin -->

| Panel | Form | Seat | Kind | Disposition | Note |
|---|---|---|---|---|---|
| canon-asset | instrument: cr-056-consilium | - | pointer | - | the CR-056 consilium cast stands; the panel adds no seat |
| multi_hand | extends: routine | author-leader | signer | - | veto-layer, never-sole-accept |
| multi_hand | extends: routine | co-verifier | advisory-required | required | - |
| multi_hand | extends: routine | design | signer | - | - |
| multi_hand | extends: routine | docs | signer | - | - |
| multi_hand | extends: routine | domain-peer | advisory-required | required | - |
| multi_hand | extends: routine | qa | signer | - | - |
| multi_hand | extends: routine | quality-arch | advisory-required | - | process-only |
| multi_hand | extends: routine | security | signer | - | - |
| multi_hand | extends: routine | tl | signer | - | - |
| routine | cast | author-leader | signer | - | veto-layer, never-sole-accept |
| routine | cast | design | signer | - | - |
| routine | cast | docs | signer | - | - |
| routine | cast | domain-peer | advisory-required | required | - |
| routine | cast | qa | signer | - | - |
| routine | cast | quality-arch | advisory-required | - | process-only |
| routine | cast | security | signer | - | - |
| routine | cast | tl | signer | - | - |
| seam | extends: routine | author-leader | signer | - | veto-layer, never-sole-accept |
| seam | extends: routine | design | signer | - | - |
| seam | extends: routine | docs | signer | - | - |
| seam | extends: routine | domain-peer | advisory-required | required | - |
| seam | extends: routine | integrator-advisory | advisory-required | required | - |
| seam | extends: routine | qa | signer | - | - |
| seam | extends: routine | quality-arch | advisory-required | - | process-only |
| seam | extends: routine | security | signer | - | - |
| seam | extends: routine | tl | signer | - | - |
| significant | same_as: routine | author-leader | signer | - | veto-layer, never-sole-accept |
| significant | same_as: routine | design | signer | - | - |
| significant | same_as: routine | docs | signer | - | - |
| significant | same_as: routine | domain-peer | advisory-required | required | - |
| significant | same_as: routine | qa | signer | - | - |
| significant | same_as: routine | quality-arch | advisory-required | - | process-only |
| significant | same_as: routine | security | signer | - | - |
| significant | same_as: routine | tl | signer | - | - |

**Seat resolvers.**

| Seat | Resolves to | Mechanism |
|---|---|---|
| author-leader | group-lead-backend, group-lead-frontend | group-leaders join |
| co-verifier | TL-assigned co-verifier | tl-assigned |
| design | cascade-design | named-agent |
| docs | tech-writer | named-agent |
| domain-peer | same-language-leaf-non-author, same-group-neighbor-language, group-leader-non-author, borrow-surface-tag, tl-assigned-co-verifier | peer-ladder (D5) |
| integrator-advisory | fullstack-integrator | named-agent |
| qa | senior-qa-engineer | named-agent |
| quality-arch | code-reviewer | named-post |
| security | senior-security-engineer | named-post |
| tl | tech-lead | named-post |

<!-- generated by scripts/gen_org_mapping.py from org-structure.yaml — DO NOT EDIT between markers -->

<!-- agent-org-structure:review-end -->

## Groups & signatures

Four real groups over two signing leaders — SSE: **backend** (python, go,
rust, java, csharp) + **systems** (c, cpp; rust's embedded branch stays a
body section + framework-map rows); Senior Frontend: **frontend** (ts) +
**mobile** (kotlin, swift), the latter **interim** — Compose/SwiftUI are
his UI competence; a dedicated mobile lead is a trigger, not a vacancy.
Each leader sits at exactly two groups: the 4th-level boundary, not an
exceedance. The borrow rule runs both ways (server-side Kotlin ↔ backend;
Java under the `android` tag ↔ mobile).

The shared **`fullstack-integrator`** is a leaf (`implementer-backend`,
no dispatch, `signer: false` in the machine source): it glues
inter-group seams, receives tasks ONLY from the leader of the seam
group, ships its own evidence pack without a signature of its own.
Glue diffs sign by surface — each group leader signs his own piece; the
seam itself is signed by the leader of the seam's SURFACE group
(default: whoever shaped the slice); an unowned seam surface needs a
two-hand block (shaping group's leader + a TL-assigned co-verifier).

**Frameworks are map-scoped:** machine source `frameworks.yaml` renders
GENERATED sections inside `stack-profile` assets (single home — a body
never carries a framework list). Duty: map completeness + zero blind
spots on the chosen path + freshness debt; a choice outside the map
escalates to the group leader; the pack references it as
`framework-map: <lang>#<fw>@<major>` — no new pack grammar field.

On NON-UI mobile hot spots — signing/provisioning/store chain, thermal/
energy budgets — the two-hand block applies even with a named surface
leader: the TL assigns a co-verifier (SSE by default for signing-chain
seams); the interim signature stands and `mobile_lead_review` governs.
The co-verifier is never the author of the fix under verification — the
Tech Lead picks the other signer (separated signers). The pair records
on the pack as one conditional `co-verify:` line (carrier: skill
`dev-self-check`; CR-089).
Recorded by amendment in ADR-0045; canon: CR-088/CR-089.

## Borrow rule

One body, one owning group, one signature owner. `ts-developer` is a
permanent frontend-group post; the backend group dispatches it DIRECTLY
by the surface rule (tag `backend-non-UI`) with a board claim (CR-064);
the guarantee signs with the SURFACE-OWNER's leader (Senior Frontend for
UI surfaces, Senior System Engineer for backend-non-UI surfaces). The
Tech Lead arbitrates only real contention.

## Triggers (conditions, not TODOs)

- **4th org level** — do not create now; activate only at more than two
  groups per signing senior, or inter-division contention over an
  executor surviving one wave. Rejected alternatives of record: a
  deputy-lead tier (pure relay, fifth signature) and the term «guild» —
  WITHDRAWN from the canon vocabulary: cross-language freshness and
  aux-language norms belong to carriers that already have a legal home
  (skill `dev-self-check`, `stack-profile` assets), NOT a separate
  horizontal construct (a separate instantiation = duty without a
  carrier, against the executability clause above).
- **`implementer-lead` profile** — do not create now; the group leads run
  on `implementer`. Cut a lead-only profile at any of: browser must be
  removed from a leader by a panel or audit; the `implementer` cap
  breaches in `tool_budget_audit`; the number of leader roles grows
  (it pays a one-time memory-fragment matrix bump 9→10 and the profile
  inventory — cap records, matrix, snapshot). Defense-in-depth clause
  for the next touch of the leaf profile: drop the `a2a-orchestrator/*`
  grant from `implementer-backend` (a leaf must hold no session-messaging
  surface at all — Security leg, wave 1).
- **Roster collapse** — two developer bodies text-match >80% outside
  their language block: collapse into one body + `stack-profile` asset.
- **dormant_language_collapse** — a rostered language with zero accepted
  slices for two consecutive waves: its row moves to the template list,
  the name stays reserved (revival = demand).
- **liaison_per_group_escalation** — the integrator bottlenecks one seam
  group two waves running (queued seam tasks, re-dispatched glue): fund
  a per-group liaison via the template; signer rules unchanged.
- **mobile_lead_review** — a real mobile senior demand (charter/roadmap)
  or a regressing mobile escape rate: replace the interim signature with
  a dedicated lead and re-count the two-groups-per-signer boundary.
- **ADDITION TEMPLATE** (full procedure; keep one PR, merge-lock CR-026):
  a new language developer appears only on real demand in a ratified
  charter/roadmap. Steps: name `gcw-<lang>-developer` → copy an existing
  developer body, replace ONLY the language block (verifiable toolchain
  assertions) → register the role in `org-structure.yaml` → run
  `gen_org_mapping.py` → add the body to the owning department plugin
  (`agents/` + `plugin.json`) → run `make sync-shared-skills` /
  `docs-regen` / `installer lock` → bump the count ratchets →
  team-directory row. `php`, `ruby`, `dart`, `scala`, `zig` wait behind
  this template; the speculative 20-agent roster is rejected on record.
