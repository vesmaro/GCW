# Developer Roster

**English** | [Русский](../../ru/org-structure/roster.md)

Section: [Agent organization](../org-structure.md) · [Groups](groups.md) ·
[Quality accountability](quality.md) · [Growth triggers](triggers.md)

The engineering division staffs ten language-developer executors and one
shared cross-stack integrator. They are executor seats under existing group
roles (CR-088), not new roster roles — the user-invocable senior roster is
unchanged and listed in the [agent index](../agents/README.md) and the skill
[`gcw-team-directory`](../../../skills/gcw-team-directory/SKILL.md).

## The uniform worker contract

Every language-developer leaf carries the same frontmatter contract; only
the language block of the body differs:

| Property | Value | Meaning |
|---|---|---|
| `user-invocable` | `false` | Not a user entry point; briefs arrive from the group leader |
| `tier` | `2` | Worker tier |
| `model_tier` | `strong-coding` | The coding model chain |
| `tool_profile` | `implementer-backend` | No `agent` grant — leaves never delegate (mechanical anti-relay) |
| Session levels | L3 only | In-process subagent; never a carrier, never a signer mandate |
| Duties | verify, freshness, memory | Each duty resolves to grants in the profile (executability test) |

Dispatch is `runSubagent` from the group leader, or a board claim (CR-064)
for a cross-session assignment — never A2A, and no a2a cards exist for
leaves. Routing upward goes to the group leader only, never to the Tech
Lead directly. Before handoff every leaf runs the
[`dev-self-check`](../../../skills/dev-self-check/SKILL.md) procedure and
emits the `self-check: v1` pack ([quality chain](quality.md)).

## The ten language leaves

| Agent | Language / stack | Group | Group leader |
|---|---|---|---|
| `python-developer` | Python | backend | Senior System Engineer |
| `go-developer` | Go | backend | Senior System Engineer |
| `rust-developer` | Rust (embedded branch in the body) | backend | Senior System Engineer |
| `java-developer` | Java (Android legacy; `android` borrow tag) | backend | Senior System Engineer |
| `csharp-developer` | C# / .NET | backend | Senior System Engineer |
| `c-developer` | C | systems | Senior System Engineer |
| `cpp-developer` | C++ | systems | Senior System Engineer |
| `ts-developer` | TypeScript (`backend-non-UI` borrow tag) | frontend | Senior Frontend Developer |
| `kotlin-developer` | Kotlin / Android | mobile | Senior Frontend Developer (interim) |
| `swift-developer` | Swift / iOS | mobile | Senior Frontend Developer (interim) |

Bodies live in `agents/<lang>-developer.agent.md` with carrier mirrors in
the owning department plugins (`gcw-engineering`, `gcw-frontend`). Each
body is an EXTRA-expert of its target language — ecosystem, idioms,
tooling, current releases — with cross-language literacy at stack seams
and auxiliary-language mastery (json/yaml/xml/toml/html/css/sql/markdown)
single-sourced in `dev-self-check`. Framework mastery is map-scoped
([groups — framework duty](groups.md)).

## The shared fullstack-integrator

One shared cross-stack integrator — not one per group (three near-identical
bodies would collapse under `roster_collapse` anyway):

- **Post:** division-level shared seat, `group_label: shared (inter-group
  seams)`, plugin `gcw-engineering`; a leaf on `implementer-backend`.
- **Job:** glues inter-group seams. Tasks arrive ONLY from the leader of
  the seam group — foreign surfaces go via that group's leader or a board
  claim.
- **Never a signer:** `signer: false` in the machine source; the pack join
  check mechanically refuses a signature from this id. It ships its own
  evidence pack without a `leader-sign:` line; the seam signs by surface
  ([quality — glue formula](quality.md)).
- **No dispatch:** the anti-relay canon applies unchanged.
- **No `browser`:** visual acceptance remains the Frontend leader's
  personal gate; a browser need opens a new-profile trigger in the
  `implementer-lead` shape.

## Growing the roster — ADDITION TEMPLATE

The roster is demand-bound, not fashion-bound; the speculative 20-agent
roster is rejected on record. A new language developer appears only on
real demand in a ratified charter/roadmap, via the ADDITION TEMPLATE (one
PR, merge-lock CR-026):

1. Name `gcw-<lang>-developer`; copy an existing developer body and
   replace ONLY the language block (verifiable toolchain assertions).
2. Register the role in `org-structure.yaml`; run
   `scripts/gen_org_mapping.py`.
3. Add the body to the owning department plugin (`agents/` +
   `plugin.json`).
4. Run `make sync-shared-skills` / `docs-regen` / installer lock; bump the
   count ratchets; add the team-directory row.

Waiting behind the template: **php** (first candidate — a TIOBE top-10
return over a large installed base), **ruby**, **dart** (on a Flutter
order), **scala** (niche). **Zig** stays on the watchlist — a watchlist is
not a roster. The reverse move is mechanical too: a rostered language with
zero accepted slices for two consecutive waves goes dormant
(`dormant_language_collapse`, [triggers](triggers.md)).