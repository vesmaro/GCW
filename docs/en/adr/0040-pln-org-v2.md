# ADR 0040: Multi-level planning procedure [PLN] and org structure v2 [ORG-v2] ratified

**Date:** 2026-12-10
**Status:** Accepted (Architectural Committee, 2026-12-10 — unanimous 4/4 voting seats, converged over 2 rounds with no dissenting opinions; the canon rule texts and materialization take effect only after the owner ratifies the final rule texts)
**Decided by:** Architectural Committee — Tech Lead (chair; arbitrator of the numbering collision), Product Architect (author of both specs), Senior Security Engineer (mandatory seat — both topics are security-significant), Senior System Engineer (implementation seat, invited by the chair), Agent Architect (agent architecture; C6 stocktake mode, secondment proposal, canon-text formalizer)
**Author:** Tech Writer. This file is created uncommitted; commit/merge is a separate owner/Git Workflow Specialist decision. Number reserved against fresh `origin/main` per the scheme ratified below (G.1): 0040 verified free on origin/main 2026-12-10 (`20cba7b`).

## Context

Two interwoven directives were heard together because they bind into one
operating model:

- **[PLN] planning incoherence.** Surfaced by the ECC assimilation
  program: the live-roadmap policy (2026-10-22) had no fixed artifact, no
  plan-ID scheme, and no enforcement; single-sprint habits break on
  multi-epic work (owner directive 2026-12-05; spec
  `the pln procedure spec draft (team-local drafts archive; path omitted for the public mirror)`).
- **[ORG-v2] org restructure** (owner directive 2026-12-10): a full org
  structure that installs either "as a full organization" or "only the
  needed departments individually — without breaking", with "no orphans",
  department-granular install, and reconciliation of neighbor-session
  work: the cascade line (accepted by ADR 0036) merged as PR #122
  between the spec measurement and this hearing; the ECC bindings
  (C1–C6/З1, ADR 0039) are accepted unchanged; the C6 stocktake mode ran
  manually this session and confirmed "no orphans" in the catalog.

Research lineage: the ECC program's R1–R3 waves (ADR 0039) produced the
skills now mapped into the chart; the org side contributed the
org-revision research (`the org revision draft (team-local drafts archive; path omitted for the public mirror)`) and the C6
stocktake (`the org c6 stocktake draft (team-local drafts archive; path omitted for the public mirror)`).

Implementation mechanics (surfaces, schema details, phase gates, residual
risks) live in the architectural contract of the same date; this ADR
records the decisions and links, not the mechanics.

## Decision

### Part I — [PLN] multi-level planning procedure

Four canon rules [PLN-1..4] (M/P classes as listed); texts are final for
the registry-entry branch with four mechanical formalization edits
(placeholders, cross-links, the warning paragraph → link to the numbering
scheme).

| Rule | Verdict (compact) | Lands in |
|---|---|---|
| [PLN-1] plan-ID coherence (M) | Layers: project → roadmap → epic → architecture/ADR → specs → component → slice → task. Plan layers carry immutable plan-IDs (no graveyard, no reuse); artifact layers keep their own numbering and link to the plan from roadmap rows. The single-peak format stays legal for the project's life; a move to E-segments is a migration delta with old IDs as E1 aliases | canon registry; task-manager |
| [PLN-1] roadmap artifact (M) | `docs/roadmap-<slug>.md` — one live roadmap per project, append-only delta journal; the board is the state mirror (roadmap for plan, board for fact). A roadmap↔board divergence is marked in the journal immediately (P-class) and fixed the same day. A freshness script (~250 lines stdlib, <1 s run) checks at the wave gate: projects.yaml schema, roadmap existence, "updated:" ≥ the wave boundary, mandatory sections, plan-ID regex validity + uniqueness | canon; progress-reporting |
| [PLN-1] plan_ref linkage (M) | `plan_ref` is mandatory on every task; a dangling plan_ref = close refusal at the Task Manager failure point, the same point that refuses dangling `depends_on` (precedent #50). The transcript probe gains the anti-laundry signature "a slice whose acceptance does not cover what was done"; service records of the closure mechanics are excluded from the probe | task-manager contract |
| [PLN-2] deviation gate (P) | Fail-closed criterion "does the work change the slice scope". A D<n> request to the plan owners (TL+TM) is registered BEFORE work; its essence backfill precedes the first Edit/Write — an incomplete request legalizes reading only. Edit/Write outside `the team-local drafts archive` without an approved D<n> = FAIL at the wave gate. TL spot-checks "research→code" reclassifications. Measurable acceptance criteria are fixed at slicing (mechanics check non-emptiness; measurability is a procedural TL spot-check, not false automation). Review/cascade findings are part of the slice; hard mode for code/canon/system docs, soft mode for research until the first touch of code | canon |
| [PLN-4] session closure + owner-digest (P) | A session is closed ⇔ four plan conditions hold: all session tasks done on the board; each closed with a valid plan_ref; the owner-digest delivered and stored; the checkpoint saved. The owner-digest rides the CR-010 report envelope — no separate channel. Fallback when the memory store is down: the digest goes into the project's memory record + brief, explicitly marked ("suspended, not closed" is honest; fictitious closure is not) | session-lifecycle |
| Enforcement | In existing failure points, no new role: TM close validation; CR-010 envelope; the freshness script; the transcript probe. **Planning Officer deferred** — a mandatory PLN retro in 2–3 cycles defines the measurement first (TM command logs or a ring probe), then the >30% threshold over two consecutive cycles | — |

**Numbering reservation scheme (G.1, ratified).** Spec placeholders are
not reservations. A reservation is made by the registry-entry branch:
fetch fresh origin/main → claim a contiguous block H+1..H+k → provenance
line "verified free on origin/main `<date>` (`<commit>`)" → TL re-check
at merge (ff-only, CR-026) → a collision means renumbering inside the
branch before merge. Claims are tracked as board cards (append-only; no
placeholder lines in the registry). "Earlier verification" = a dated
trace (board card or draft provenance); unproven earliness is not
arbitrated. Applied here: the brief's premise "CR-052..054 free" was
stale — they are occupied by the merged cascade wave (verified by two
seats against the registry and origin/main); **CR-057 is arbitrated to
the cascade diffmode draft**, which verified it earlier (2026-12-09).
[PLN] claims the next free contiguous block; org membership and the З4
release-gate batch claim the next one after it.

### Part II — [ORG-v2] org structure

| Item | Verdict (compact) | Lands in |
|---|---|---|
| Chart v2 | 21 departments + the base unit `gcw-core` = 22; with the cascade (merged PR #122) as the 23rd unit, whose always-on canon (CR-052/053/054/056) is core class К.1 — membership fixed in ORG-S1. The roster stays 46 roles (ADR 0039). `gcw-it-team` remains an install bundle, not an org unit | team-directory; ORG-S1 |
| Core composition — "no orphans" | 28 cross-cutting skills = **23 multi-legged core members** (13 canonical + 10 unmanaged canonized in ORG-S2) + **5 single-leg canon-legacy** in their owning departments until Ф4 (the parity gate holds the copies; pm/rn stay CANON×1 — zero deletions). The core also carries: the canon layer (52 CR + 34 instructions), sync/drift + wiring rules, tool/model catalogs (`tool-profiles.yaml`, `models.yaml`), navigation/transport (team-directory, CANON-MAP, a2a) | `gcw-core` manifest, ORG-S1/S2 |
| Secondment | File owner (core = disciplinary; department = domain) → consumer declarations (`plugin.json` `skills:`; the declarations are the anchoring registry) → drift gate (`sync --check` + catalog-gate). Domain-owner criterion: named owner + ≥2 consuming departments + drift-gate coverage. Content authority always stays with the canon process; a declaration grants no rights to canon; deadlocks go to the Architectural Committee. Schema formalization (type = enum department/bundle; `includes` only to a bundle; deps validated for dangling) lands in the SAME ORG-S3 slice — the cascade manifest is the first live case | ORG-S3 |
| Install rules R1–R6 | R1 — the core is part of every install (fail-closed, free via the engine's dependencies closure). R2 — operational edges fail open with a machine-readable degradation report at resolve/install/dry-run (security-scope losses listed by name; until ORG-S4 the window is honestly noted in the release note). R3 — uninstalling the core while dependents live = **REFUSED** with enumeration; closure counts the INSTALLED lock set, not the fresh manifest; the legal full teardown `all` survives; profile migration walks reverse-topological order in a separate state tree — the only sanctioned R3 bypass, pinned as an engine contrast. R4 — an `includes` with an unresolvable member refuses the install. R5 — inherited atomicity (no partial states). R6 — degradations are rendered at resolve/install/dry-run. All tamper-evident (`installed_via`/`gcw.lock`, precedent VG-14); the enum gains `bundle:<name>`, which must survive `maintenance.update` (ORG-S4 test) | installer engine, ORG-S4 |
| M-class shipped-surface gate | catalog-gate in `make verify`, hard from ORG-S2: shipped skills/agents/instructions/plugins must not reference internal `the team-local drafts archive…` files (lesson `20cba7b`) and must not carry machine-specific paths (the ADR 0039 lesson); generic home-relative paths (`~/.gcw/`) are legal — otherwise the gate false-fires on install canon. Allowlist = trust-class glob patterns (a classification, not a reference). Wiring rule: "a skill ships wired or marked" — in the same slice ≥1 executor body cites the skill by name, or the frontmatter declares it user-invocable; cross-plugin citing is mirrored by the consumer manifest. The two live drafts references (`specialist-feedback:89,97`) are fixed by the same slice — the gate is not born red | catalog-gate, ORG-S2 |
| Delivery channel | A digest-manifest of artifacts on the delivery channel (release assets, bootstrap, hub download) — the seam with CR-020 and the product-grade distribution checklist | ORG-S7 |

Bundle scoping: `gcw-it-team` V-A "full organization" is the committee's
recommendation — the owner ratifies the final composition (ORG-S5);
delivery/product-office/security-pack follow; the security-pack README
carries the K2 pair. The bundle lifecycle rides `bundle:<name>` above.

## Rationale

- **Enforcement in existing failure points.** TM close validation, the
  CR-010 envelope, the wave-gate freshness script and the transcript
  probe already own their failure moments; a new role adds coordination
  cost before the need is measured. A criterion without a counter is an
  opinion — hence Planning Officer deferred and the measure-first retro.
- **The base unit is the mandatory install floor.** The mechanical
  inventory (21 manifests, 46 agent bodies) found zero hard
  cross-department dependencies; the graph holds on ~30 recommended edges
  and ~160 operational calls. That is exactly why partial install
  survives: the core carries everything cross-cutting, everything else
  degrades softly and by name.
- **A reservation scheme, not numbers.** Numbers age — CR-055 was
  renumbered to CR-056, and the brief's own "052–054 free" premise died
  inside the hearing. The rule (branch-time claim against fresh
  origin/main, provenance, TL re-check) does not.
- **The fail-closed list is accepted verbatim from the security seat**:
  uninstall REFUSED with enumeration, closure over the installed lock
  set, named security losses, tamper-evident `installed_via` — it closes
  the "core silently removed" hole rather than documenting it.
- **The M-gate stands hard immediately, without a grace cycle**: the C6
  stocktake already ran its checks manually this session and the catalog
  is ready; one shadow (non-blocking) run in a PR validates the tool.
- **Matrices are generated, never hand-maintained**: read from 21
  manifests + 46 agent bodies at resolve-time; a manual matrix file would
  drift by construction.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| Brief numbers 052–054 → [PLN] | **Rejected** — stale premise: occupied by the merged cascade wave, verified by two seats against the registry and origin/main |
| Concrete numbers in the verdict (058–061 / 062+) | **Rejected** in favor of the reservation scheme — numbers go stale (CR-055/056 precedent), the rule does not |
| Merge plan-ID coherence with session-closure into one rule | **Rejected** — different classes (M/P), scopes, and triggers; closure condition 2 references [PLN-1] by ID |
| Resident enforcer script for the deviation gate | **Rejected** — the transcript probe plus TL spot-check are cheaper and catch the remainder (the CR-019 "crutch without a bus" class) |
| In-repo signature layer for skill integrity | **Rejected** — git history + sha256 pin + `sync --check` cover the repo; the digest layer is mandatory on the delivery CHANNEL (ORG-S7/Ф4) |
| Hand-maintained bundle-matrix file | **Rejected** — generated from 21 manifests + 46 agent bodies, read at resolve-time |
| Operational edges → hard dependencies | **Rejected** — partial install would degenerate into all-or-nothing; hard cross-department deps stay zero |
| Planning Officer now | **Rejected (deferred)** — the criterion is not operationalized; the PLN retro defines the measurement first |
| M-gate with a grace cycle | **Rejected** — the stocktake already ran the checks manually; the gate stands hard from ORG-S2, one shadow run validates the tool |

## Consequences

**Positive.**

- Planning gets teeth: immutable plan-IDs, mandatory `plan_ref` with a
  close refusal, one live roadmap with a freshness gate — spec→task
  traceability (CR-049 stage 4) becomes mechanical, because `plan_ref`
  *is* the trace.
- The org chart accounts for every cross-cutting skill ("no orphans");
  department-granular install survives without breakage by design.
- Uninstalling the core is structurally refused while departments live;
  the install provenance is tamper-evident.
- Shipped surfaces stop referencing internal drafts and machine paths by
  gate, not by exhortation.

**Negative / accepted risks** (full table: contract §5).

- Canon rule texts and materialization wait for the owner ratification
  (five items below); until ORG-S4 the installer ships without the
  degradation report — an honest window noted in the release note, a
  minimal K1 report is a candidate for S3.
- Two writers (roadmap/board) without atomicity: divergence is marked
  immediately (P-class) and fixed the same day; the freshness script
  guards the gate. M-class would be false automation here.
- Five single-leg canonical skills stay outside the core until Ф4; the
  parity gate holds the copies — orphans none, owner known.
- Dead-skill detection stays manual until З2; the spec counters were
  stale at measurement (46 agents / 125 skills vs the brief's 51/127) —
  the chart gets a freshness pass at ORG-S1.

### Pending owner ratification

1. Chart v2 and the base unit's name (accepted in the hearing by
   "the names are accepted" — formalized here).
2. `gcw-it-team` re-scope to V-A "full organization" (migration note in
   the release).
3. Canonization of the 10 unmanaged skills + pm/rn CANON×1 (ORG-S2).
4. [PLN-1..4] rule texts after Agent Architect formalization (a branch
   with numbers reserved per the scheme, CR-045).
5. R1–R6 as ratified install rules (after the ORG-S4 tests); launch of
   ORG-S1, the first materialization slice.

### Phases (contract §4, compact)

| Phase | Scope | Gate |
|---|---|---|
| ORG-S1 | `gcw-core` manifest (К.1 incl. cascade canon, К.2 23+5 legacy, К.4 catalogs, К.5 navigation) + chart v2 in team-directory + freshness script + card inventory | `make verify`; freshness green |
| ORG-S2 | Canonize 10 unmanaged + pm/rn CANON×1; catalog-gate M-class hard + one shadow run; sanitize `specialist-feedback:89/97`; wiring rule into skill-authoring/instruction-authoring | gate green on the new tree |
| ORG-S3 | plugin-json.schema formalization (type enum, `includes`, dangling-validated deps); declarations of 20 manifests → `gcw-core`; quote↔declaration check fails both ways | schema test; cascade manifest = first live case |
| ORG-S4 | Matrix from the generator into the engine; R2 degradation report; R3 REFUSED pre-check; `bundle:<name>` enum | ORG-S4 tests (installed_via survives update) |
| ORG-S5 | Bundles: it-team V-A (migration note + installed_via report), delivery/product-office/security-pack; K2 pair in the security-pack README | owner ratification of composition |
| ORG-S6 (compressed) | Cascade formalization folded into S1/S3: К.1 membership line in ORG-S1, bundle inclusion, agent-composition check (5 vs 4) | — |
| ORG-S7 / Ф4 seam | Digest-manifest on the delivery channel (release assets, bootstrap, hub download) | security leg |
| PLN slicing | Rules [PLN-1..4] + §7.3 instruction edits (progress-reporting, session-lifecycle, task-manager, task-tracking, task-breakdown) on a CR-045 branch, numbers reserved per the scheme | TL gate; owner ratification |
| C6 slice | Minimal mode update (4 Agent Architect points) after ORG-S2; the first post-ORG stocktake run together with the pm/rn consequence | the stocktake records the settled state |
| Ф2 remainder / Ф3 | З8 (token-economics evidence), З10 (graders in user-panel/MLC), З11 (hook-pattern design doc), З4 formalization / C5 harness-optimization, З14 (lean audit on З2 data) | per roadmap |

## References

- Committee protocol, 2026-12-10: team-local committee archive (path
  deliberately omitted for the public mirror)
- Architectural contract (mechanics: §3 architecture, §4 phases, §5
  residual risks, §6 open questions): team-local committee archive (path
  deliberately omitted for the public mirror)
- Vesma: committee decision `1b87debe-bc34-4fa5-857a-7d14adf785e4`
  (project:gcw, vesma:decision, committee); contract record
  `archcom-contract-pln-org-v2`; question-A queue record `4896d67f`
  (З7 design input, `committee:queue`); question A `71eece70` (open;
  the З7 design input was handed to the queue per ADR 0039); question B
  `eb7a5e5f` (transport seam — stays open); [PLN] record `ccbb6e63`;
  [ORG] record `f2f41d97` → superseded by this [ORG-v2] ratification
- Issues: Korrnals/GCW#116–#121 (ECC assimilation program: R1 deep
  research #117, R2 borrowing list #118, R3 roster audit #119, A1
  ratification #120, P1 wave #121; its planning friction surfaced the
  [PLN] directive)
- Specs and inputs: `the pln procedure spec draft (team-local drafts archive; path omitted for the public mirror)` ([PLN]),
  `the org structure v2 spec draft (team-local drafts archive; path omitted for the public mirror)` ([ORG-v2]),
  `the org revision draft (team-local drafts archive; path omitted for the public mirror)` (org research),
  `the org c6 stocktake draft (team-local drafts archive; path omitted for the public mirror)` (C6 stocktake),
  `the ecc roadmap draft (team-local drafts archive; path omitted for the public mirror)` (ECC roadmap, format
  `ECC/F<n>/S<n>`), `the ecc f1 s3 release gates draft (team-local drafts archive; path omitted for the public mirror)`
  (З4 draft — its placeholder numbers 057–061 are void; real numbers are
  reserved per the scheme against fresh origin/main)
- Skill paths mapped by the chart: C1
  `plugins/gcw-code-review/skills/silent-failure-hunt/` (canon copy in
  `skills-canonical/`, CANON×2), C3
  `plugins/gcw-security/skills/oss-release-sanitization/`, C2
  `spec-mining` — P2 backlog, `gcw-engineering` or `gcw-techwriter`
  (the TL decides the department at slicing)
- ECC donor source pins (design sources for the ECC-derived skills; per
  the ADR 0039 attribution, nothing vendored): `scratch/ecc` @ v2.2.3
  (c05b2d6), `scratch/agentshield` @ v1.6.0 (b089130)
- Related: ADR 0036 (cascade aggregator — PR #122; holds CR-057 for its
  diffmode amendment draft), ADR 0039 (ECC contracts; the roster-46
  invariant; the machine-path lesson), ADR 0037 (public mirror — the
  omitted-path discipline), ADR 0029 (canon registry); canon CR-010
  (report envelope), CR-026 (fresh-origin reservation), CR-045 (canon
  changes via branch + review), CR-046 (every rule FAIL gets a cause);
  cascade canon CR-052/053/054/056, secrets-in-text CR-055

## Addendum 2026-12-10 (owner addition, pre-ratification)

**Author:** gcw-agent-architect (canon formalizer of the PLN wave).
Appended section only — the ratified body above is untouched. Extended
2026-12-11 (merge to origin/main `b67eb8d`; archcom composition session).

### A.1 The pre-planning stage: the project charter

Before ratification the owner added a stage to the [PLN] procedure:
before planning, the team (with the Architectural Committee) composes
the **project charter** («Устав проекта», `docs/charter-<slug>.md`) —
a 1–2-page ratified baseline. The owner's directive of 2026-12-10
explicitly declared his own enumeration PARTIAL («there are things I may
simply not know») and moved the composition to research + Architectural
Committee + owner ratification as a charter template standard.

Because the owner cannot always formulate every detail up front, the
author first conducts an interview: competent, precise questions in
plain Russian any user understands (CR-011/CR-028), with examples and
explanations; the interviewer extracts requirements and proposes
defaults; no mandatory section stays empty without an explicit owner
decision. Authorship: the Product Architect (turns ideas into project
charters); for engineering internal programs (ECC, ORG-v2) the Tech
Lead authors with a Product Architect review. Existing projects (ECC,
ORG-v2) are backfilled from already-ratified specs / ADRs / archcom
contracts — the interview only fills the gaps.

### A.2 The ratified composition (archcom, 2026-12-10, variant B)

Session `charter-composition`: Tech Lead (chair), Product Architect,
Senior System Engineer — unanimous; the composition is self-sufficient
here. Header: slug, name, owner, author, status, ratification date,
pointers to the registry and the roadmap. Sections:

| # | Section (ratified formulation) | Marking |
|---|---|---|
| 1 | Idea and problem — with the evidence of need | owner floor |
| 2 | Global goal + success metric AS A NUMBER + 1–2 guardrail metrics | owner floor |
| 3 | Intermediate goals: 3–5 milestones with a verifiable exit, WITHOUT dates — dates live in the roadmap | owner floor |
| 4 | Scope: what we do / what we do NOT do (project-wide); out-of-boundary ideas consolidate in the proposal registry (`docs/proposals-<slug>.md`, CR-071 same wave) — never silently discarded | addition (the committee's most critical one) |
| 5 | Target group (if applicable; for engineering programs — the real consumer + the current replacement, named in text) | owner floor |
| 6 | Stack direction (pointer to PROJECT_PROFILE) | owner floor |
| 7 | Architecture direction (invariants + pointer to ADR) | owner floor |
| 8 | Constraints and dependencies — an appetite boundary, NOT a budget estimate; money is owner-only | owner floor («other particulars», expanded into 8–11) |
| 9 | Risks: the top-3 causes of failure with an early-detection sign and a response | owner floor (expanded) |
| 10 | Completion and stop conditions | owner floor (expanded) |
| 11 | Ratification + append-only amendment journal + the artifact map | owner floor (expanded) |

Floor rule: removals from the owner floor only with the owner's
explicit consent; additions go through the archcom — a new section is a
baseline edit. Anti-drift carriers: the metric-as-number (2), the
explicit «НЕ делаем» (4), the top-3 failure causes (9); the interview
questions that extract the unknown (owner-unknowable domains) sit in
sections 2/4/9/10.

### A.3 Micro-decisions (ratified)

- **Section 10** is mandatory for NEW projects; backfill uses the form
  «критерий не устанавливался, устанавливаем теперь: …» with a date and
  an explicit owner decision — never retroactively.
- **Survivability default — two-part:** two consecutive wave gates
  without unprocessed deltas AND an observable utility sign from
  section 2 (a frozen zombie project must fail it).
- **Artifact map:** ≤6 pointers; goal schema `path:` (in-repo — the
  script checks it, dangling = red) / `id:` `url:` (outside the repo —
  the script skips them, a human checks at ratification and baseline
  edits).
- **tpl-skeleton:** `skills/report-forms/templates/tpl-charter.md`
  (beside tpl-spec; form cosmetics — tech-writer per CR-045; the
  section composition changes only via archcom + owner = baseline
  edit). Anti-bloat «pointer instead of copy»: the skeleton carries ONE
  prohibition line per section («здесь план не пишем — живёт в
  роадмапе»); the FULL anti-bloat table lives HERE — a copy in the
  skeleton was rejected by the committee as a «second truth». The
  appetite note is a template comment inside section 8, removed when
  filled; it never reaches the ratified charter.
- **Deliberate PMBOK deviation:** an appetite boundary instead of a
  budget estimate (no preapproved financial resources) — the canon
  «no estimates» outranks the external standard.
- **Charter freshness is NOT tied to `--since`** (a baseline must not
  be forced to churn every gate): the staleness detector is the
  wave-gate charter↔roadmap reconciliation logged in the roadmap's
  delta journal; the freshness script owns «existence and sanity»
  (existence, parseable ratification date not in the future, section
  headings per SECTION_VARIANTS, the registry pointer, dangling only
  on `path:` targets), the gate procedure owns «still about us».

**The anti-bloat table — ratified, lives HERE in the ratifying
document** (protocol №1, critic phase item 2; the tpl-skeleton carries
one prohibition line per section, never a copy — «pointer instead of
copy»). The charter answers «why, what, and within which boundaries»;
«how exactly, and down to which day» lives in its own artifacts.

| What does NOT belong in the charter | Where it lives instead | Why |
|---|---|---|
| Detailed stack design (versions, dependency trees) | `PROJECT_PROFILE`, manifests | The profile is authoritative on its own (skill `project-profile`); a copy in the charter = a second truth and version drift |
| Detailed architecture: diagrams, contracts, data schemas | ADRs, specs, archcom contracts | PLN §9.3.6 «direction, not detailed design»; a document prescribing the solution is an anti-pattern (Cagan) |
| Detailed requirements, EARS criteria | The TZ/spec (project-init stage 3, GOST 34.602-2020) | The charter's requirements level is a header, not a search surface; dual requirements bookkeeping = direct drift |
| A plan with dates, statuses, plan-IDs | The roadmap `docs/roadmap-<slug>.md` (the single source of plan truth, PLN §2.1) | Two planning documents diverge immediately; the charter carries milestone direction only (section 3) |
| Estimates, hours-based budgets | The appetite boundary (section 8) | The hard rule «no estimates»; an external standard's budget line translates into an appetite + an owner-only decision |
| Copies of canon rules, instruction quotes | Pointers to `canon/registry.md` (CR numbers) | The canon is single; a charter restating a rule will lag behind it |
| A retelling of decision history | Decision-log link + the amendment journal (section 11) | History is an append-only journal, not prose |
| Stub sections without content | The interview did not close | Mandatory sections never stay empty without an explicit owner decision; instead of an empty section the charter carries the owner's «not applicable, because…» |

**Overflow rule** (per the project-init fast-path pattern): the charter
is 1–2 printed pages; when it does not fit, do NOT shrink the font —
(a) move the detail out by its pointer, and (b) check whether the
charter has started describing «how» — that is the signal the material
belongs in a spec.

### A.4 The anti-drift mechanism

The Tech Lead periodically serves the charter into context and
reconciles planning and the roadmap against its goals and baseline
description: context does not wash out, and goals do not drift without
explicit, archcom-coordinated amendments. Amending the charter =
amending the baseline: an Architectural Committee conclusion + owner
ratification + an entry in the append-only amendment journal (+ a
roadmap rebuild when needed) — explicitly NOT a `D<n>` deviation under
CR-066. At every wave gate the plan owners (TL+TM) reconcile the
roadmap against the charter and log the reconciliation as a line in the
roadmap's delta journal; the roadmap header gains the pointer
«устав: `docs/charter-<slug>.md`». Memory mirror: at ratification and at
every baseline edit the plan owners mirror the charter (and the roadmap)
into the team memory (vesma, project slug) — one record-card per
artifact, updated in place, its `id:` pointer in the artifact map
(section 11); store unavailable → the file card carries it and the brief
notes the substitution.

### A.5 Canonization

The charter is canonized as **CR-069** in the same branch
(`feat/pln-org-canon`; hooks into CR-066 and CR-067 amended the same
day; the ORG-S2 wiring rule lands next to it as CR-070). Existing
assets it binds: skill `project-charter` (authoring), skill
`discovery-interview` (the interview), instruction
`project-init-pipeline` (the project-start pipeline). The instrumental
leg — the charter check in `scripts/roadmap_freshness.py`, the
`charter` field in `docs/projects.yaml`, the tpl-charter skeleton —
lands as a separate slice AFTER wave 4 (precedent: the CR-067 roadmap
freshness script landing with ORG-S1; shadow until the tightening
wave).

### A.6 Numbering: collision, arbitration, reservation finding

**Fact (2026-12-10/11).** Parallel canon lines merged their records
into main the same evening the PLN branch held block CR-058–061:
main's CR-059 = diff-only default review (cascade diffmode line,
published as CR-059 although the ADR-0040 arbitration had assigned
CR-057 to that draft — the divergence from the arbitration is recorded
here; foreign PUBLISHED records are not rewritten), main's CR-060 =
consult-before-decide (owner directive). Fresh origin/main re-checked
at the merge: `b67eb8d`, highest remote record CR-060, CR-061..066
free (0 occurrences).

**Decision (TL collision ruling, the foreseen «renumbers in the
branch» case).** The PLN block renumbers to **CR-061–066** (plan-ID
coherence 061, deviation gate 062, living roadmap 063, session closure
064, charter 065, wiring 066); the З4 release-gates batch — reserved
per Part I G.1 as «the block after CR-058–061» — consequently shifts
to **CR-067+**. Applied in this branch's merge to `b67eb8d`; on 2026-12-11 the proposal pool (archcom session `proposal-system`) joined the wave as CR-067, shifting the З4 batch again to **CR-068+**.

**Third pass (2026-12-11, second absorption, TL ruling).** origin/main
merged `feat/inter-session-comm` (`f65c8fd`, then release v0.51.0
`1c7b8aa` — the release carried no new canon records): its own records
took 062..064 (session self-rotation 062, trusted-scope structural
refusal 063, intra-project staking + spawned-session lifecycle 064).
The PLN block renumbers to **CR-065–071** (plan-ID coherence 065,
deviation gate 066, living roadmap 067, session closure 068, charter
069, wiring 070, proposal pool 071; 061 stays a main-side gap); the
З4 release-gates batch — held through the previous passes without a
number in canon surfaces — consequently shifts to **CR-072+**. Applied
in this branch's renumber commit on top of the `f65c8fd` absorption
merge; re-checked against fresh origin/main immediately before the
commit (highest remote record unchanged — CR-064).

**Released hole (the same ruling, mechanical consequence).** CR-061 is
released as a hole: the inter-session-comm wave (`f65c8fd`) took
062–064 leaving 061 unclaimed, and the PLN lane's third pass moved the
block to CR-065–071 — no merged or local lane spends 061. The
contiguity invariant (`tests/test_report_forms_bundle.py`,
`test_registry_ids_contiguous`) is amended accordingly:
DOCUMENTED_GAPS numbers ratified here in §A.6 are legal released holes
(undocumented gaps still fail), and the guard test
`test_documented_gaps_are_not_defined` keeps that list from hiding live
content. Reclamation policy — who may spend 061 and on what terms — is
deferred to the mechanical reservation registry slice (backlog).

**Finding (improvement candidate, outside this slice).** Number
reservations live only in memory and ADR prose — there is no mechanical
reservation registry, so same-evening collisions between parallel
lines are undetectable until a merge. A machine-readable reservation
ledger (board-adjacent, G.1-integrated) is a candidate for a follow-up
slice.

**Fourth pass (2026-12-15, session-cards wave, TL ruling).** The
session-cards wave (owner-ratified 2026-12-15, branch
`feat/session-cards-canon`, landing first) took CR-072–073 for its two
records; the З4 release-gates batch — held without a number in canon
surfaces — consequently shifts to the next free block after the session-cards wave. Verified against fresh
origin/main `1d6f1abd` immediately before the branch write (highest landed
record CR-071; the only CR-072 mention was this reservation). Documented in
ADR-0041 (§Numbering) and the registry provenance of CR-072/073.

**Fifth pass (2026-12-28, test-integrity canon wave, archcom ruling — the
reservation-gap case).** The test-integrity canon (owner directive
2026-12-28; archcom decision card `1b5e6eeb`, board card `408f78d9`) spends
**CR-087** on base `eff3213f`: the number 085 is spent on the unmerged
line-carrier lane (`feat/orchestrating-specialist-canon`, visible to the
contiguity union through the local-ref scan), while 086 is RESERVED-UNSPENT
for the vesma-candidates line (owner directive 2026-12-25) — reservations
live in board memory only until the mechanical reservation ledger above
lands, so no ref spends 086 and a reservation-honouring wave would leave an
undocumented hole. Ruling: 086 enters `DOCUMENTED_GAPS`
(`tests/test_report_forms_bundle.py`) as a **reservation gap** — not a
released hole — until its lane lands; that wave defines its record and
removes the gap entry in the same change, and the anti-rot guard
(`test_documented_gaps_are_not_defined`) turns any forget into a mechanical
fail, not a convention. The canon corpus (registry, instructions, plugin
agent/skill bodies) carries no literal mention of unlanded numbers — the
CR-087 provenance names its reservations by branch and card reference (the
dangling-refs test is HEAD-only), and the CR-085/086/087 landing race keeps
the CR-026 rule: whoever merges later recomputes `canon/manifest.json` and
`gcw.lock`.

### A.7 The proposal pool (archcom 2026-12-11, CR-071)

Owner directives 2026-12-10/11: ideas falling outside the charter's boundaries
or deferred for any reason are never cut off — they consolidate in the
project's proposal registry `docs/proposals-<slug>.md` (append-only; record
id `<PROJECT>/P<n>`, the letter P agreed with the plan owners — free in the
ID scheme, E/F/S/D taken; fields: date, source, essence, triage_trace,
priority, status, backlog_approval, refs; an append-only outcome journal).
Deferred-approved («Backlog») is a registry status with an observable return
condition, not a separate mechanism. Escalation to the archcom follows an
EXHAUSTIVE trigger list (critical → immediately; high → nearest planning
session + `committee:queue`; medium → a phase-boundary batch; low → threshold
5 or the phase boundary; the pool sweep rides every wave gate; convening
outside the triggers = a process defect; the owner pulls out any item
immediately, CR-044). Disposition pipeline: pool → archcom + owner → plan /
charter baseline / canon (CR-045), or approved-now → `D<n>` under CR-066;
rejected → the journal with the reason. The archcom queue's source of
truth is the registry record status (`in-archcom-queue`); the vesma
`committee:queue` entry is a mirror — store unavailable, the queue reads
from the registry and a resolution closes by a status edit; on recovery
the TL/PA restores `committee:queue` from the registry and the outcomes
journal notes the substitution. Consultations methodology per the
critic-phase fixes: one named domain specialist, position-first (CR-060),
the 5-question triage checklist in the trace, fail-closed ranking; the batch
trail duplicates the common block per package member. Mechanics (the
`roadmap_freshness.py` registry check — status classes, age FAIL for active
only, `return_when` grammar ISO | plan-ID | `event:` with dangling = FAIL and
mature-date = WARN, empty approval = FAIL) land with the instrumental slice
after wave 4; the append-only journal stays an honest P-probe.
