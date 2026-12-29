# Groups

**English** | [Русский](../../ru/org-structure/groups.md)

Section: [Agent organization](../org-structure.md) · [Roster](roster.md) ·
[Quality accountability](quality.md) · [Growth triggers](triggers.md)

The engineering division staffs four real groups over two signing leaders.
Each leader sits at exactly two groups — the `fourth_org_level` boundary is
reached, not crossed, and no fourth command level exists. Group membership,
borrow tags and triggers are single-sourced in
[`org-structure.yaml`](../../../org-structure.yaml); the generated role
mapping lives in the instruction
[`agent-org-structure`](../../../instructions/agent-org-structure.instructions.md).

A group owns the clean-code guarantee: its leader signs every slice's
evidence pack before upper review and answers for the group's escape rate
(the [quality chain](quality.md)). Leaders delegate by default — routine
implementation against an approved interface, tests on specified behavior
and mechanical refactors go to the leaves. Leaders personally keep
architecture-critical paths, public contracts, spikes, concurrency and
validation-boundary work, and small fixes under ~20 lines / ~15 minutes.

## Backend

- **Leader:** Senior System Engineer (org role `group-lead-backend`,
  plugin `gcw-engineering`).
- **Leaves:** `python-developer`, `go-developer`, `rust-developer`,
  `java-developer`, `csharp-developer`.
- **Languages:** Python, Go, Rust, Java, C#.
- **Borrowed in:** `ts-developer` on the `backend-non-UI` surface tag —
  the backend group dispatches it directly with a board claim (CR-064);
  the guarantee signs with the surface owner's leader (here: the Senior
  System Engineer). Server-side Kotlin briefs arrive by the mobile borrow
  tag and sign with this leader as the backend surface owner.
- **Borrowed out:** `java-developer` is a permanent backend post the mobile
  group borrows under the `android` tag (Android legacy).
- **Frameworks:** the map covers Python (CPython, Django, FastAPI as core
  poles), Go, Rust, Java (JDK, Spring Boot) and C# (.NET, ASP.NET Core).
  Generated rows: [`frameworks.yaml`](../../../frameworks.yaml) →
  `stack-profile` asset
  [`framework-map.md`](../../../skills/stack-profile/framework-map.md).

Rust's embedded branch stays a backend-leaf body section plus framework-map
rows — it is not a systems-group membership.

## Systems

- **Leader:** Senior System Engineer (his second group; org role
  `group-lead-backend`).
- **Leaves:** `c-developer`, `cpp-developer`.
- **Languages:** C, C++.
- **Shape:** a full group, not a backend sub-tag — a sub-tag would lie to
  the trigger inventory and leave the seam without one accountable signer
  (ArchCom P8 consolidation C3).
- **Frameworks:** C has no frameworks in the managed sense; the map fixes
  ecosystem poles (POSIX / glibc as core, RTOS and BSP bring-up as common).
  C++ maps Qt as core, Unreal Engine as common, C++26 readiness as watch.
  Generated rows: [`frameworks.yaml`](../../../frameworks.yaml) →
  [`framework-map.md`](../../../skills/stack-profile/framework-map.md).

## Frontend

- **Leader:** Senior Frontend Developer (org role `group-lead-frontend`,
  plugin `gcw-frontend`).
- **Leaves:** `ts-developer` — a permanent frontend post.
- **Languages:** TypeScript (and the JS ecosystem it carries).
- **Borrowed out:** `ts-developer` serves backend non-UI surfaces under the
  `backend-non-UI` tag; the guarantee then signs with the surface owner
  (the Senior System Engineer), not with the owning group's leader.
- **Personal gate:** visual acceptance is never delegated — the eye is the
  Frontend leader's (`browser` is in his grant).
- **Frameworks:** TypeScript, React, Next.js and Node.js as core poles;
  Vue and Angular as common. Generated rows:
  [`frameworks.yaml`](../../../frameworks.yaml) →
  [`framework-map.md`](../../../skills/stack-profile/framework-map.md).

## Mobile (interim signature)

- **Leader:** Senior Frontend Developer, **interim** (org role
  `group-lead-frontend`, his second group). Compose and SwiftUI are UI
  competence — the Frontend leader's domain; a dedicated mobile lead is a
  trigger (`mobile_lead_review`), not a vacancy.
- **Leaves:** `kotlin-developer`, `swift-developer`.
- **Languages:** Kotlin (Android: Kotlin-first, Java legacy), Swift
  (iOS: Swift, Objective-C legacy at a maintenance bar).
- **Borrowed in:** `java-developer` under the `android` tag — a permanent
  backend post; the guarantee signs with the surface owner's leader.
- **Borrowed out:** server-side Kotlin is a backend surface, borrowed to
  the Senior System Engineer by tag.
- **Frameworks:** Kotlin and Jetpack Compose as core poles (Ktor and
  Kotlin Multiplatform common); Swift and SwiftUI core, UIKit common,
  Objective-C interop watch (legacy layer — no mastery claim). Generated
  rows: [`frameworks.yaml`](../../../frameworks.yaml) →
  [`framework-map.md`](../../../skills/stack-profile/framework-map.md).
- **Two-hand hot spots:** on NON-UI mobile hot spots — signing /
  provisioning / store chain, thermal and energy budgets — the two-hand
  block applies even with a named surface leader: the Tech Lead assigns a
  co-verifier (the Senior System Engineer by default for signing-chain
  seams). The interim signature stands; `mobile_lead_review` governs
  ([triggers](triggers.md), [co-verify rule](quality.md)).

## Framework mastery — the map-scoped duty

The owner's requirement — a language-developer masters all frameworks of
the language at the highest level — is operationalized as a **map-scoped
duty** over a closed observable set, not a wider claim:

- The machine source [`frameworks.yaml`](../../../frameworks.yaml) records
  per language the ecosystem poles with a current major and a status:
  `core` (guaranteed bar), `common` (expected literate), `watch`
  (legacy/edge layer, no guarantee claimed). At most 8 core rows per
  language.
- `scripts/gen_framework_map.py` renders GENERATED sections into the
  `stack-profile` assets — a single home; an agent body never embeds a
  framework list. A `make verify` drift leg holds the render fresh.
- The duty: map completeness, zero blind spots on the chosen path, and
  freshness debt. Before choosing a dependency or pattern the developer
  checks its current state and records the choice in the pack:
  `freshness: name==version — why — checked <date>`.
- A framework choice outside the map escalates to the group leader; a new
  framework must first land a row in `frameworks.yaml`. No map row plus no
  freshness line is a leader-gate miss.
- The pack references the map as `framework-map: <lang>#<fw>@<major>` —
  the framework duty adds no new pack grammar field.

## Borrow rule

One body, one owning group, one signature owner. Borrowing never moves a
post: the borrowed leaf keeps its owning group, and the dispatching group
reaches it DIRECTLY by surface tag with a board claim (CR-064) — not
through the owning leader as a relay. The guarantee signs with the
**surface owner's** leader: UI surfaces → Senior Frontend Developer,
backend-non-UI surfaces → Senior System Engineer. The Tech Lead arbitrates
only real contention.

The dispatch channel leader → leaf is `runSubagent` (the Agent tool) or a
board claim when the leaf runs as its own session — NEVER A2A; A2A is a
peer-senior channel, and leaves hold no a2a cards.