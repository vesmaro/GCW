# ADR 0034: Hub architecture ratification — component spec v1 (rev 2) ratified, open questions К-1…К-9 closed

**Date:** 2026-11-16
**Status:** Accepted (Architectural Committee, 2026-11-16 — unanimous 5/5; the ratification is conditional on gates Г-1…Г-3 and fixations А-1…А-4, which are binding parts of the decision)
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Analytics Lead, Senior Security Engineer, Senior System Engineer, Agent Architect (5/5 for; no dissent; three positions conditional — their conditions are listed under Decision)

## Context

ADR 0033 accepted the hub architecture conditionally, and the architectural
contract of 2026-11-12 (§6) deliberately left nine open questions to be
resolved in the spec wave (Э3) before the phases that depend on them:
К-1 instruction targeting key · К-2 status of plugin/template/prompt ·
К-3 rule versioning · К-4 includes∩dependencies · К-5 cross-kind name
collisions · К-6 ownership of `~/.agents/skills` · К-7 CANON-MAP placement ·
К-8 placement of `a2a/` and `mcp/` · К-9 the `instructions[]` field in
manifest v2 (ОВ-11, raised by the spec author in session).

Both working lanes converged in the revision-2 drafts — lane A (Agent
Architect): the component spec v1; lane B (Senior System Engineer): the
installer engine design. The package passed the deep audit and the re-check
(revision 2 of both documents) with no spec defects found. On 2026-11-16 the
committee converted the converged proposals into decisions: the package
К-1…К-9 is ratified unanimously (5/5, no dissent), the Ф1 gate "spec
ratified" opens, and §6 of the base contract is closed by the ratification
contract supplement. This ADR records the ratification; the committee does
not write its own ADRs — authorship: Tech Writer; landing: Git Workflow
Specialist (number reserved against fresh `origin/main`, CR-026).

## Decision

GCW ratifies the component spec v1 (revision 2) together with the nine
decisions below (contract supplement §3, rendered verbatim) and binds the
conditions in the second table to the ratification: К-2/К-3/К-6 are accepted
together with the verifiable gates Г-1…Г-3 of the Senior Security Engineer
and the guardrail fixations А-1…А-4 of the Analytics Lead; the mechanics of
К-3 follow the Senior System Engineer's formulation (provenance vs
freshness).

### Ratified decisions (К-1…К-9)

| # | Question | Decision |
|---|---|---|
| К-1 | Instruction targeting key | Canonical `applies-to`; `applyTo` is a valid legacy alias; the copilot profile renders the native `applyTo` |
| К-2 | Status of plugin/template/prompt | First-class entities outside the frontmatter kind registry; the plugin appears in the lock as a dedicated `plugins:` section (`includes_resolved` is a projection of `installed_via`, rendered at write time); `plugin:*` in `deps[]` is forbidden (DEP-PLUGIN); template/prompt are carried by their files |
| К-3 | Rule versioning | Registry-level: a rule carries no semver, its CR-id is eternal; the rule record in the lock is `{id, version: null, digest: sha256(registry at install time), source_path: canon/registry.md}`; freshness is semantic — the CR-id exists and its Status ≠ superseded; a supersede honestly invalidates the lock (re-resolve); tamper-evidence is VG-10 (two surfaces) |
| К-4 | Manifest intersection | `includes ∩ dependencies = ∅`; a violation is PLUGIN-OVERLAP, error |
| К-5 | Name collisions | Cross-kind collisions are allowed; uniqueness is per-kind; an optional lint warning, no gate |
| К-6 | Ownership of `~/.agents/skills` | The shared root stays; zcode owns by records (a `surface` field), pi owns only its own names via exclusions (pi's data — zcode does not remove it); "a native pi skill wins" is preserved |
| К-7 | CANON-MAP | A generated artifact, not committed to git; the render target is `docs/` (gitignored) with a pointer from README; rendered by the same generator as the diff gate |
| К-8 | `a2a/` and `mcp/` | Move under `integrations/` in the new tree; not components, outside the spec passport; VG-11 does not count them as legacy components |
| К-9 | `instructions[]` v2 | The instructions-content field in manifest v2 is confirmed; hub→legacy resolution |

### Binding conditions of the ratification

| Condition | Content | Where it lands |
|---|---|---|
| Г-1 | Shared-root ownership invariants: write only via own ownership records; overwriting another writer's record = refusal; a writer collision with unequal bytes = hard error; digest verification at restore extends to the mirror; a two-writer fixture is mandatory | design §3/§4.3; test fixture before Ф2 |
| Г-2 | The `plugins:` deployment is cross-checked against `components[]` by digest; plugin-id is re-validated against the slug pattern before the path join | design §3 + a line in §2.4 |
| Г-3 | The registry digest is computed from the bytes at resolve (never copied from the manifest); reconciliation against the manifest before resolve; a release-channel mismatch = refusal | design §2.4/§3 rule record |
| С-мех (К-3) | Rule record: `version: null` + digest as install provenance; freshness is semantic — the CR-id exists and is not superseded | design §3 + the spec's VG-14 caveat |
| А-1 | The duplicates guardrail counter is same-kind | spec VG-12 wording |
| А-2 | The baseline perimeter is the source tree; deploy surfaces (`~/.agents/skills`, cache) are outside the copies metric; deploy drift is caught by `gcw verify` against ownership records | spec §2 / VG-12 note |
| А-3 | С1 acceptance ("a fresh profile from zero") — both install orders pi↔zcode are exercised on a clean machine | Ф1/Ф2 fixture plan |
| А-4 | The update/rollback report renders the names of changed CR-ids (registry diff); a bare hash is verbose-only | design §6/§7 reports |

## Rationale

- **The #100 incident class closes at the root.** The "last writer wins"
  behavior in the shared `~/.agents/skills` root is replaced by ownership
  records with Г-1 invariants (refusal on foreign-record overwrite; unequal
  bytes = hard error) — invariants, not a discovery redesign.
- **The guardrails stay honest.** Same-kind duplicate counting (А-1) and the
  source-tree baseline perimeter (А-2) prevent false merge blocks on
  cross-kind name matches and a permanently red copies gate — gate fatigue
  devalues enforcement.
- **The append-only registry does not rot every lock.** Semantic freshness
  (К-3) means appending a CR never mass-invalidates unchanged installed
  bytes; the digest stays as rollback provenance, and tamper-evidence rides
  its own gate (VG-10) instead of doubling as a freshness check.
- **The kind registry stays small.** plugin/template/prompt live outside the
  frontmatter kind registry (К-2), and rules carry no fake semver (К-3) —
  the existing `canon/manifest.json` pin already does the work.
- **The security position integrates without splitting the package.** The
  Senior Security Engineer's Г-3 (pin computed from bytes at resolve) and
  the Senior System Engineer's formulation (digest = provenance, freshness
  semantic) are compatible; the committee adopted the unified formulation
  with Г-3 layered on top. Code-id semantics stay separated — runtime
  DIGEST-MISMATCH vs spec-level PIN-HASH — so R-03 stays clean.
- **Sequencing effects.** The Ф1 gate "spec ratified" opens with this
  ratification; §6 of the base contract is closed by the supplement.

### Resolved divergence — CANON-MAP placement (К-7)

The session's only real divergence: Product Architect (`docs/`) against the
spec author and Senior System Engineer (repo root). Chair verdict:
**`docs/`** — the reader criterion wins (the navigation surface sits next to
README, and the Ф4 acceptance "I want X → I go to Y in one hop" is preserved
by the pointer from README); the `git status` noise is removed by
`.gitignore`; generation simplicity does not depend on the directory. The
repo root is rejected and recorded in the alternatives table.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| CANON-MAP at the repo root | **Rejected** — `git status` noise and a false air of curation for an untracked file in the root; the reader's navigation lives in `docs/` (К-7) |
| `a2a/`, `mcp/` at the top level | **Rejected** — breaks the contract invariant "top level = source sections" and would grant a phantom kind status (К-8) |
| Per-rule semver for rules | **Rejected** — with an append-only registry it is empty bureaucracy over ~50 records (К-3) |
| The whole `~/.agents/skills` zone given to pi | **Rejected** — zcode loses its mirror and its dogfood layout (К-6) |
| Two subdirectories instead of the shared root | **Rejected** — breaks the flat discovery root of both harnesses (К-6) |
| Hash-based freshness for the rule record | **Rejected** — VG-14 would fail on every CR append while the installed bytes are unchanged (К-3, Senior System Engineer) |
| Renaming PIN-HASH | **Rejected** — machine-interface churn without a security gain; the semantics are already separated (R-03); reconsidered only inside a future churn window |

## Consequences

**Positive.**

- The component spec v1 (rev 2) is ratified: the Ф1 gate "spec ratified"
  opens, and §6 of the base contract is closed — the epic moves from
  design to landing.
- The #100 "last writer wins" incident class closes through ownership
  records and Г-1 invariants rather than a discovery rework.
- The metrics guardrails stop misfiring: same-kind counting (А-1) and the
  source-tree perimeter (А-2) keep the gates meaningful.
- Locks stay fresh under registry growth: semantic freshness (К-3) plus
  digest-as-provenance keeps re-generation tied to actually changed bytes.
- Plugin deployment cannot bypass per-component verification: the
  `plugins:` section is digest-checked against `components[]` (Г-2), and
  plugin ids are re-validated before any path join.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| The shared root `~/.agents/skills` remains dual-writer | Г-1 invariants + ownership records + exclusions; subdirectories and a pi monopoly were rejected (they break discovery/dogfood) | The #100 incident class is closed by invariants, not by reworking discovery |
| The lock's rule record "rots" by digest on every CR append | Freshness is semantic (CR-id / Status); the digest is rollback provenance | Otherwise mass regeneration with unchanged installed bytes |
| Rolling back a single rule is impossible | Rollback restores the whole registry (append-only model) | Documented; the delta renders as CR-ids (А-4) |
| The PIN-HASH code name reads ambiguously | The authority for definitions is the spec §6.4 table; the rename is not blocking | Machine-interface churn is not justified |

**Follow-ups (stamp slice and sequencing).**

| Step | Content | Owner / when |
|---|---|---|
| Stamp slice, lanes A/B in parallel | Spec status edits (§4.4 ОВ-2 → ratified; §4.6 ОВ-1 → ratified; §3.2/§10.1 ОВ-3 → ratified; §9 rows ОВ-1…5, 8, 9; the VG-14 caveat "rule freshness is semantic") + design mechanics edits (rule record, `surface` field, Г-2/Г-3 rows) | Agent Architect / Senior System Engineer |
| Ф1 unblocks | After the stamps; slicing: `installer/` skeleton; hub sections + dual-run fixtures (including the Г-1 two-writer and А-3 two-order fixtures) | Senior System Engineer |
| Issue in Ф1 | Replacement condition of the TEMP-workaround for #100: "after both profiles run on the engine" | per Ф1 slicing |
| Pre-Ф2, outside the committee | Seed-hash reconciliation (card `hub-e4-pre-f2-seedhash`, 2026-11-23); ОВ-6 bump policy → GWS/owner (Ф2+); ОВ-7 recommends removal → Ф4 | named per item |

## Open questions

Carried over, non-blocking (ratification contract supplement §6):

1. ОВ-7: removing `recommends[]` from the schema — Ф4 (it stays advisory,
   outside the graph, until then).
2. ОВ-6: component version-bump policy — GWS/owner, Ф2+ (basis: spec §4.4).
3. в.2/ОВ-10: zcode-cache seed-hash vs lock reconciliation — verification,
   card `hub-e4-pre-f2-seedhash`, 2026-11-23, before Ф2.
4. в.9: timing of switching the runtime canon gate to REFUSED within Ф3.
5. Optional: renaming PIN-HASH — when a machine-interface churn window
   opens.

## References

- ADR 0033: `docs/en/adr/0033-hub-architecture.md` — the hub architecture
  whose open questions this ADR closes
- Base architectural contract 2026-11-12 — team-local:
  `~/.gcw/architectural-committee/2026-11-12-hub-architecture-contract.md`
  (its §6 is closed by this ratification); Vesma records: decision id
  `<decision-record-id>` (project `gcw`, tag
  `vesma:decision`), contract record id
  `<contract-record-id>`
- Architectural Committee protocol 2026-11-16 (ratification) — team-local:
  `~/.gcw/architectural-committee/2026-11-16-hub-architecture-ratification.md`
- Ratification contract supplement 2026-11-16 — team-local:
  `~/.gcw/architectural-committee/2026-11-16-hub-architecture-ratification-contract.md`
- Revision-2 drafts (the ratified package's source): `the spec component v1 draft (team-local drafts archive; path omitted for the public mirror)`,
  `the installer engine design draft (team-local drafts archive; path omitted for the public mirror)` (team-local `the team-local drafts archive`)
- Ф0 metric baseline: 2.3 copies per skill and 22 duplicates, locked on the
  pre-migration commit per ADR 0033 Ф0; А-2 fixes the baseline perimeter to
  the source tree
- Issues: #100 (closes via Г-1/К-6 once both profiles run on the engine; the
  replacement-condition issue is due in Ф1), #107 (`generated_at`
  normalization before Ф2)
- Related: CR-009 / CR-020 (GWS release monopoly; release = merge + tag +
  release object); CR-026 (number reservation against fresh `origin/main` —
  0034 reserved on 2026-11-16 against a fresh fetch; last taken number 0033)
