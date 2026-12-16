# ADR 0039: ECC assimilation implementation contracts ratified

**Date:** 2026-12-05
**Status:** Accepted (Architectural Committee, 2026-12-05 — unanimous 4/4 voting seats; conditional: two release-gate items of the З4 batch take effect only after Git Workflow Specialist sign-off, per CR-009)
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Senior Security Engineer, Senior System Engineer (invited by the chair), Agent Architect (4/4 for; no dissent; one round-1 minority position withdrawn in round 2 — recorded under Alternatives considered)
**Author:** Tech Writer. This file is created uncommitted; commit/merge is a separate owner/Git Workflow Specialist decision. Number reserved against fresh `origin/main` (CR-026).

## Context

The ECC assimilation program (Korrnals/GCW#116–#121) ran three research
waves — R1 deep research (#117), R2 borrowing list (#118, 15 items,
owner-approved 2026-12-05), R3 roster audit (#119) — and converged on
committee ratification A1 (#120). The committee's task: for every accepted
borrowing item, fix its placement, scope, and enforcement on the GCW
surface.

Two architectural choices frame all verdicts below:

- **Nothing is vendored.** Rules and scanners are reimplemented natively
  against the GCW surface; the npm donor packages are read as design
  sources only.
- **The roster does not grow.** Accepted competencies land as skills over
  existing roles — the R3 lean verdict (0 new agents / 6 skills) is part
  of the ratification.

Implementation mechanics (surfaces, parsing rules, phase gates, residual
risks) live in the architectural contract of the same date; this ADR
records the decisions and links, not the mechanics.

## Decision

Eight verdicts, all ratified unanimously in round 2 (the single round-1
divergence — З3 placement — was resolved by attaching the P-probe to the
gate; the withdrawn minority position is preserved below).

| Item | Verdict (compact) | Lands in |
|---|---|---|
| З3 "fact-forcing" | Gate 12 in `engineering-verification`: a fact block (importers, schema, verbatim task) before the first Edit/Write of a file. Exemption manifest with a per-entry reason and expiry (manifest edits via branch+review); fail-closed (doubt = gather facts). Donor A/B marked "external, not reproduced". Enforcement = P-probe (transcript-grep; probe signature fixed in advance; threshold 2 misses/cycle → CR-046). Resident script deferred; a separate CR only if incidents recur | `engineering-verification` (applyTo `**`), checked in the compliance-ring |
| З7 context-mode pillars | Three patterns (honest-status proposed≠activated, metadata budget, digest-binding) handed to the open question A queue (71eece70, `committee:queue`) as design input; digest-binding is double-linked (context-mode + З5). Question A itself is **not** decided here | queue entry |
| З5 curator manifest | 8th checklist of `product-grade-distribution`, dormant until the first distributable movement; the normative phrase "done = all pillars" is amended to 8; `scanAllowlist` entries carry reason + owner + review date | `product-grade-distribution` |
| З4 release gates | One CR batch: reviewed release notes as a CI gate; artifact tests per the declared support matrix; byte-verify merged into the CR-020 post-tag probe with separate verdicts (tag / publication / bytes) — **CONDITIONAL** on GWS sign-off; supply-chain-watch as a standing task with owner and budget (heavy runs per CR-036) — **CONDITIONAL** on GWS sign-off; releases immutable ("never move a tag — ship a patch"); cheap-first ordering; GWS co-author | release pipeline (GWS monopoly, CR-009/CR-020); own CI cluster (CR-033) |
| З1 config_shield v1 | Native scanner (Python stdlib, `argv_shield` style: exit 0/1/2, value-free reports, fail-closed YAML-subset parsing — an unparseable profile is a finding). **No confidence discounts.** Baseline governance: baseline committed to the repo (digest-pinned to a commit), re-baseline = explicit Tech Lead act, acceptance only on a full non-degraded scan. Matching: `secrets_boundary` primary, category patterns fallback; policy mentions of secret infrastructure = info, zero deduction, mandatory listing. v1 surface: `agents/*.agent.md`, `skills/**/SKILL.md`, `tool-profiles.yaml`, `mcp/mcp.json`, `instructions/*.md`; AGENTS.md mirrors, `integrations/*`, `models.yaml`, `canon/registry.md`, SARIF → v1.1 | `scripts/config_shield`, wrapper skill under senior-security-engineer; mechanics: contract §3 |
| silent-failure priority | P1 (R2's P2 acknowledged as miscalibrated). Skill wave 1 = C1 `silent-failure-hunt` + C3 `oss-release-sanitization`; wave 2 = C2, C4, C6; C5 after a stable compliance-ring probe counter. C3 has no execute grant (read-only security profile — a fact, not a defect): mechanical runs go through delegated hands per the gate-4 brief or config_shield | skill catalog (C1–C6, contract §3) |
| З15 digest-dispatcher | Rejected until an explicit owner request; the return path is the project-init pipeline, not a committee re-hearing | — |
| Roster | Lean verdict R3 ratified: 0 new agents / 6 skills (5 SKILL.md + 1 mode). chief-of-staff rejected. C6 cadence = release cycle + any wave that changes the catalog; the first full C6 run opens wave 2. Phase-1 catalog acceptance = dangling-refs `make verify`; dead-skill detection stays manual until З2 | roster |

## Rationale

- **Gate 12 over a standalone CR.** Gates 9–11 set the precedent: borrowed
  rules land in `engineering-verification`; the registry's hot-list
  criterion says a borrowed A/B figure with no GCW incident would make a
  standalone CR weaker by the registry's own rules.
- **The P-probe, not a script, is the instrumentation.** Without a hook
  bus a resident script only keeps state; the probe closes CR-046
  cause 4 ("a rule nothing checks"), and its signature and miss threshold
  are fixed before wave 1.
- **Discounts are excluded on evidence, not taste.** The donor's
  `score.ts` classifies findings by path segments — moving a file into
  `examples/` devalues it; the v1 surface contains no docs-like trees, so
  the discount solves a missing problem at a gaming risk. The invariant
  "secrets are never discounted" is pinned by a test fixture.
- **`instructions/*.md` joins v1** because it is zero code, two–three
  fixtures, and dense with secret-bearing examples; the security condition
  (info-only, no deduction, mandatory listing) was accepted in round 2.
- **Tests follow declared support, not an OS count** — a host-only
  artifact declares and tests its own target.
- **Byte-verify merges into the CR-020 post-tag probe** because the
  committee formulates requirements while release mechanics belong to the
  release-monopoly owner (CR-009); the merged probe keeps separate
  verdicts (tag / publication / bytes).
- **R3 self-correction in committee:** the C3 executor profile carries no
  execute grant (gate-4 precedent); the audit author verified the profile
  and acknowledged the error — hence the delegated-hands mechanics above.
- **C3 is named `oss-release-sanitization`** (CR-035 terminology); the
  donor-inherited name is dropped.
- **The roster stays lean:** skills over roles — the R3 0/6 verdict is
  ratified unchanged.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| Separate CR for fact-forcing (Senior System Engineer, round 1) | **Withdrawn minority** — rejected on the registry's hot-list criterion (no GCW incident → weaker CR by its own rules) and the gates 9–11 precedent; withdrawn after the donor exit-code verification (0–6 in `src/index.ts`) attached the P-probe to gate 12, with the borrowed proof honestly marked |
| Resident reminder script in wave 1 | **Rejected** — weaker than the probe at higher maintenance cost; without a hook bus a script only keeps state (Security and Product Architect converged on this) |
| `runtimeConfidence` discounts in v1 | **Rejected** — gaming risk confirmed in the donor source (`score.ts`); missing problem on the v1 surface. May return in v1.1 only for declared example trees, with status in the report |
| Vendoring npm `ecc-agentshield` | **Rejected** — different surface, supply-chain exposure, rules written from scratch; native reimplementation chosen |
| Literal "3 OS" test matrix | **Rejected** — infeasible without the own cluster's runner matrix; replaced by declared-support testing |
| chief-of-staff as an agent | **Rejected** — personal communications are outside GCW's domain |
| Any new agents (roster growth) | **Rejected** — skill-first; the lean R3 verdict (0 agents / 6 skills) is ratified |

## Consequences

**Positive.**

- Every item of the owner-approved 15-item borrowing list now has a
  placement, a scope, and an enforcement path — the program moves from
  research to implementation (phase slicing is Task Manager work after A1
  closes).
- The config surface gets a mechanical scanner with honest governance
  (digest-pinned baseline, explicit re-baseline, fail-closed parsing).
- "Facts before the first edit" becomes a checkable rule (P-probe with a
  pre-registered signature) instead of an exhortation.
- The roster stays lean; question A receives a concrete design input
  without pre-empting its decision.

**Negative / accepted risks** (full table: contract §5).

- Two З4 gates (byte-verify merge, supply-chain-watch) do not start until
  GWS signs off; the rest of the batch is not blocked.
- v1 ships without anti-noise: false positives are not suppressed; the
  baseline-delta workflow absorbs the noise.
- The donor's "+2.25" A/B figure is not reproduced; it is marked
  "external, not reproduced", and the P-probe will produce GCW's own
  metric.
- Dead-skill detection is manual until З2 lands; generated AGENTS.md
  mirrors are outside the v1 scan (the hand-written sources are covered
  first — one scan of the source instead of duplicating).
- The baseline could hide drift; the governance cost (digest, PR review,
  full-scan acceptance, explicit TL act) is paid deliberately.

### Phases (contract §4, compact)

| Phase | Scope | Gate |
|---|---|---|
| Phase 0 (P0) | З1 config_shield → З2 tool-budget-audit → З3 gate 12 (M / S–M / M) | З3 P-probe live in the compliance-ring; З1 dogfood scan green |
| Phase 1 (P1) — issue #121 | C1 + C3 skills; З4 CR batch (2 items pending GWS sign-off); З7 queue entry | Phase-1 catalog acceptance = dangling-refs `make verify` |
| Phase 2 (P2) | C2, C4, C6 (the first full C6 run opens the phase); З8, З10, З11 (design doc) | Catalog retrospective after phase 1 |
| Phase 3 (P3) | C5 (after a stable ring counter); З14 (after З2 data) | Triggers per contract §3 |

## References

- Architectural contract (mechanics: §3 surfaces, §4 phases, §5 risks):
  team-local committee archive (path deliberately omitted for the public
  mirror)
- Committee protocol, 2026-12-05: team-local committee archive (path
  deliberately omitted for the public mirror)
- Vesma: decision `972002e2-d1c7-475c-bcbe-a624d76822d6` (project:gcw,
  vesma:decision, committee); contract record
  `archcom-contract-ecc-assimilation`; question-A queue record
  `committee:queue`; owner approval of the borrowing list
  `ce11c689-15bc-4650-852b-7c85d03f4313` (2026-12-05)
- Issues: Korrnals/GCW#116 (EPIC), #117 (R1 deep research), #118 (R2
  borrowing list), #119 (R3 roster audit), #120 (A1 — this ratification),
  #121 (P1 — next wave)
- Research inputs: `the ecc deep research draft (team-local drafts archive; path omitted for the public mirror)` (R1),
  `the ecc r2 borrowing list draft (team-local drafts archive; path omitted for the public mirror)` (R2, owner-approved
  2026-12-05), `the ecc r3 roster audit draft (team-local drafts archive; path omitted for the public mirror)` (R3)
- Source pins: `scratch/ecc` @ v2.2.3 (c05b2d6), `scratch/agentshield` @
  v1.6.0 (b089130)
- Related: ADR 0030 (compliance-ring — home of the З3 P-probe and the C5
  counter); canon CR-009, CR-020, CR-026, CR-033, CR-035, CR-046

**Attribution.** Nothing from the donor projects is vendored or copied
verbatim; all accepted items are reimplemented natively against the GCW
surface. Design inspiration: affaan-m/ECC (MIT), affaan-m/agentshield
(MIT). (Per the contract's MIT discipline, verbatim transfer would carry a
copyright notice instead; this program chose reimplementation.)
