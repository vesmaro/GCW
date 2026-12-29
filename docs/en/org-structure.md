# Agent Organization

**English** | [Русский](../ru/org-structure.md)

<!-- NAVIGATION: START -->

## Navigation

- This section
  - [Groups — the four engineering groups in detail](org-structure/groups.md)
  - [Developer roster — language leaves and the shared integrator](org-structure/roster.md)
  - [Quality accountability — the self-check and signature chain](org-structure/quality.md)
  - [Growth triggers — when the structure changes](org-structure/triggers.md)
- Related
  - [Agent index](agents/README.md)
  - [Routing protocol](routing-protocol.md)
  - [ADR 0045 — developer org structure and code-quality accountability](adr/0045-developer-org-quality-accountability.md)

<!-- NAVIGATION: END -->

GCW is an organization of agents, not a flat list of them. Every agent holds
an org post with a named quality responsibility, and the staffing hierarchy
**department → division → group** is the primary backbone of that
organization (canon rule CR-088). This section describes the organization as
a whole and then each level, the developer groups in detail, and the
guarantee chain that keeps trivial defects below the upper review.

Decision record: [ADR 0045](adr/0045-developer-org-quality-accountability.md)
(Architectural Committee 2026-12-28, amendment P8 of 2026-12-29). Contract
text: instruction
[`agent-org-structure`](../../instructions/agent-org-structure.instructions.md).
Machine source: [`org-structure.yaml`](../../org-structure.yaml) at the repo
root. Human prose that contradicts the machine source is a bug — fix the
prose, never the generated tables.

## The org backbone and the session transport

Two axes describe the same agents, and they must not be confused:

- **The org backbone (primary).** Department → division → group → executor.
  An org post is constant: it owns duties, signing authority and
  accountability, and it survives session rotation.
- **The session levels (transport).** L0 owner / L1 coordinator / L2
  line-carrier / L3 subagent (canon rule CR-084,
  [ADR 0043](adr/0043-session-coordination-model.md)). A session level says
  how an org post is instantiated in a given wave — never what it owns.

Org authority does not depend on the session level: a group leader signing
an evidence pack carries the same signature duty whether the leader runs as
an L2 carrier session or as an L3 in-process subagent. The full role ↔
level ↔ runtime mapping is a **generated table** inside the instruction
[`agent-org-structure`](../../instructions/agent-org-structure.instructions.md)
(regenerated from `org-structure.yaml` by `scripts/gen_org_mapping.py`; a
drift leg of `make verify` holds it fresh). Read the table there — this page
deliberately does not duplicate it.

The stable shape of the mapping:

| Org post | Session levels | Runtime kind |
|---|---|---|
| Group leaders (Senior System Engineer, Senior Frontend Developer) | L2, L3 | carrier session or in-process subagent |
| Language-developer leaves, shared fullstack-integrator | L3 only | in-process subagent |

Leaves never carry L1/L2 and never hold a signer mandate. The Tech Lead is
the department's L1 function and an L2 on its own line; the Architectural
Committee sits outside the levels (advisory, convened).

**No duty without a legal runtime instantiation.** An org duty is real only
when the role's tool profile carries the grants behind it; the executability
test `tests/test_org_structure.py` enforces duties ⊆ grants over the machine
source. A leaf profile has no `agent` grant, so leaves cannot delegate —
the anti-relay rule is mechanical, not textual.

```mermaid
flowchart TD
    D["Department — policy, acceptance, arbitration"] --> V["Division — quality throughput, inter-group seams"]
    V --> G["Group — clean-code guarantee, leader signature"]
    G --> X["Executor leaf — self-check, green-by-fix, pack completeness"]
```

## Department

The department level owns policy, acceptance and arbitration. Nobody at
this level writes code.

| Holder | Role at this level |
|---|---|
| Owner | The customer — outside the staff; sets directives and ratifies |
| Tech Lead / CTO | Quality policy and canon; final wave acceptance; the batched test-integrity verdict (CR-087); arbitration of repeat guarantee breaches |
| Product Architect | Product vision and system shape; metrics panel member |
| Architectural Committee (ArchCom) | Advisory body, convened on triggers; ratifies org and canon decisions (CR-044/CR-045) |

## Divisions

A division owns quality throughput: the wave budget per slice, demand
distribution across groups, signature of inter-group seams, and escalation
of chronic breaches. The divisions of the quality backbone (ADR 0045):

| Division | Head | Shape |
|---|---|---|
| Engineering | Tech Lead | Senior specialists lead groups; the four developer groups below are its staffed core. DBA/QA/SRE groups are frame, unstaffed by the org wave |
| Design | Design Lead | Design department-lead pattern: UI/UX, 3D-art and animation lanes |
| Product | Product Manager / Product Architect | WHAT/WHY, roadmap, discovery and analytics |
| ML | ML direction leads | Dataset → training → serving pipeline with its two gates (data-QA before training, eval before serving) |

Engineering is the division this section details: its seniors — the Senior
System Engineer and the Senior Frontend Developer — are the signing group
leaders, and its executor leaves are the ten language-developers plus the
shared integrator. The full department/plugin chart of the wider org v2
(20 department plugins and the cascade department) lives in the skill
[`gcw-team-directory`](../../skills/gcw-team-directory/SKILL.md) and
[ADR 0040](adr/0040-pln-org-v2.md); the CR-088 backbone maps onto it,
it does not replace it.

## Groups

Four real groups over two signing leaders — each leader sits at exactly two
groups, the `fourth_org_level` boundary reached but not crossed:

| Group | Leader | Leaves |
|---|---|---|
| backend | Senior System Engineer | python, go, rust, java, csharp |
| systems | Senior System Engineer | c, cpp |
| frontend | Senior Frontend Developer | ts |
| mobile | Senior Frontend Developer (interim) | kotlin, swift |

Per-group detail — composition, framework mastery, borrow rules and
triggers: [Groups](org-structure/groups.md). The executor roster and the
shared `fullstack-integrator`: [Developer roster](org-structure/roster.md).

## Quality accountability

Every slice passes a named chain before the upper review: the executor
packs a `self-check: v1` evidence pack, the group leader re-runs and signs
it (`leader-sign:`), the Tech Lead step-zeros the wave and issues the
batched test-integrity verdict, and the cascade reviews with its unchanged
floor of two consecutive clean waves (CR-054). A trivial finding surviving
a signature is a `guarantee-breach` on the signer. The full chain, the pack
grammar and the two-hand `co-verify:` rule: [Quality
accountability](org-structure/quality.md).

## Growth triggers

The structure grows by observable conditions, not by committee mood: a
fourth org level, a dedicated mobile lead, dormant-language collapse,
per-group liaison escalation, the `implementer-lead` profile, roster
collapse, and the ADDITION TEMPLATE for new languages. All conditions are
single-sourced in `org-structure.yaml`: [Growth
triggers](org-structure/triggers.md).

## References

- Instruction [`agent-org-structure`](../../instructions/agent-org-structure.instructions.md)
  — the contract text with the generated role ↔ runtime mapping table.
- [ADR 0045](adr/0045-developer-org-quality-accountability.md) — decision,
  rationale, alternatives and the P8 amendment (roster expansion, groups
  4×2, frameworks, integrator).
- [`org-structure.yaml`](../../org-structure.yaml) — machine source:
  groups, roles, duties → grants, triggers.
- [`frameworks.yaml`](../../frameworks.yaml) — machine source of the
  per-language framework maps (rendered into `stack-profile` assets by
  `scripts/gen_framework_map.py`).
- Canon records [CR-088, CR-089, CR-087](../../canon/registry.md) — org
  backbone, pre-review self-check gate, test integrity.
- Skill [`gcw-team-directory`](../../skills/gcw-team-directory/SKILL.md) —
  the narrative roster of seniors, workers and dispatch wiring.
- Skills [`dev-self-check`](../../skills/dev-self-check/SKILL.md) and
  [`test-integrity`](../../skills/test-integrity/SKILL.md) — the pack
  grammar and the test-delta marker procedure.
- [ADR 0043](adr/0043-session-coordination-model.md) — the session
  transport layer; [ADR 0040](adr/0040-pln-org-v2.md) — the org v2
  department chart and the empty-hierarchy precedent.