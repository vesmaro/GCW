# ADR 0033: Hub architecture — sections as single sources, manifest-aggregated plugins, one fail-closed installer

**Date:** 2026-11-12
**Status:** Accepted (conditional — the conditions of contract §5 and §6 are integrated into phases Ф0–Ф4)
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Analytics Lead, Senior Security Engineer, Senior System Engineer, Agent Architect (5/5 for / conditional; one minority opinion recorded below)

## Context

Owner directive of 2026-11-12 (epic `hub-architecture`, continuation of the
structure-revision gate): top-level sections — instructions, skills, rules,
plugins, canon — become first-class entities; duplication is eliminated; a
plugin pulls its dependencies (skills / instructions / rules) through manifest
links at install time; every component is installable standalone; GitHub
content becomes a part of `integrations/` and the project — not GitHub —
becomes the focus. The owner's reference point is the Anthropic hub model.

The trigger is the audited state of the repository (structure audit,
2026-11-12, numbers verified in-session): 21 plugins carry **299 copies of
131 skills** (≈2.3 copies per skill), **22 duplicate** skill definitions
diverge silently, 34 instructions and 3 installer implementations coexist.
Installation is all-or-nothing: no single-skill or single-plugin install, no
atomic update, and **no rollback** — installing into a live harness profile
without a rollback path is the incident class of an internal-platform event of 2026-11-10.
The `parity-guard` script exists only as a symptom of the copy-based model.
Any re-architecture must keep three harnesses working (VS Code Copilot,
zcode, pi) and must respect the release monopoly of the Git Workflow
Specialist (CR-009, CR-020).

## Decision

GCW adopts the **hub architecture**:

1. **Sections are the single component sources.** `skills/`, `agents/`,
   `instructions/`, `canon/`, `templates/` (plus `integrations/`) hold the
   only copies of components. Every component carries a unified minimal
   spec: `name` (unique in source), `kind` (skill | instruction | rule |
   agent), `version`, `deps[]` (`kind:id`, hard dependencies only — "See
   also" prose stays out of the graph); `applies-to` exists only on
   instructions.
2. **A plugin is a manifest aggregator.** `plugins/<name>/plugin.json`
   carries `includes[]` (aggregation: the plugin pulls what it lists) and
   `dependencies[]` (hard deps: without them the plugin does not work) —
   semantics of VS Code `extensionPack` / `extensionDependencies`. Plugin
   directories hold **only the manifest and private assets** — no component
   copies inside.
3. **Generated copies leave the source tree.** Review of generated output
   moves to a CI diff gate ("what will actually install" rendered on the
   PR); shipping happens through **release assets**: zip + sha256 +
   digest manifest, published exclusively by the Git Workflow Specialist in
   the release object (CR-009, CR-020).
4. **One installer engine, three harness profiles.** Copilot / zcode / pi
   differences live in profiles, not in engines. The pipeline is
   **resolve → lock → install**, atomic (temp → verify → swap) and
   **fail-closed**: a dependency cycle or an unsatisfiable dependency is a
   hard error, never a warning-and-partial-install. `gcw.lock` is committed
   (resolved set + sha256 per artifact + generator version); CI verifies its
   freshness against the manifests.
5. **Two channels.** The git repository remains the dev hub (pinned by
   SHA); GitHub Releases is the distribution channel; only GWS publishes to
   it.
6. **GitHub content moves to `integrations/github/`**; GitHub stops being
   the project's center of gravity.
7. **Versioned cache for the zcode profile.** Versions coexist; provenance
   is recorded per component (what / where from / when / digest); the digest
   is verified at load **and** at cache restore; rollback = switching the
   lock pointer to the previous release asset.

## Rationale

- **Industry research** (`the hub research draft (team-local drafts archive; path omitted for the public mirror)`: Claude Code
  plugins and marketplace, VS Code `extensionPack`/`extensionDependencies`,
  npm workspaces, Helm `Chart.lock`, lazy.nvim, the zcode official cache)
  converges on one proven pattern: **manifest aggregation over a
  single-repo hub**. Foreign installation roots get **namespacing
  (`gcw:skill`), not deduplication**; distribution rides on **digest
  packaging**.
- **Five MUST scenarios** (Analytics): install a fresh profile; install one
  skill; install one plugin; update (atomic); **rollback** — impossible
  today, and its absence is the live-profile incident class.
- **Metrics guardrails in CI:** copies per skill 2.3 → 1.0; duplicates
  22 → 0; hash drift = merge-blocking gate. Baselines are locked on the
  pre-migration commit, so the numbers cannot drift with the migration.
- **Supply chain** (Security): the digest manifest is published by GWS in
  the release object — a manifest only the installer reads would protect
  against corruption alone; the resolver is fail-closed; the packaging
  secret-scan is blocking, not advisory; the invariant **"verified =
  shipped"** is preserved by computing the digest on the packaged release
  assets, so installers deploy exactly the bytes that were scanned and
  reviewed at packaging. The dev channel is covered by the generator
  byte-determinism gate.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| External marketplace | **Rejected** — preserves copies; infrastructure for infrastructure's sake |
| git-tap as the primary channel | **Rejected** — no pins by default; a second trusted middleman with no benefit for a single publisher |
| "latest from main" as the resolve source | **Rejected** — source substitution; mutable history |
| Per-component copies in the source tree (status quo) | **Rejected** — 2.3 copies per skill, merge noise, parity-guard as a symptom of the wrong model |
| Copies in git with manual GENERATED discipline | **Rejected (minority, 1:4)** — see the minority record below |
| npm-workspaces symlinks in installed roots | **Rejected** — break against the zcode cache model |
| SAT / version-range solver | **Rejected** — no external registry; versions are ours; exact-match suffices |
| sha256 pins in handwritten plugin.json | **Rejected** — rot on every edit; hashes live only in `gcw.lock` / the digest manifest |
| Renaming `canon/` → `rules/` | **Rejected** — moves no MUST scenario (withdrawn by its proposer) |
| Merging `skills-canonical/` into `canon/` | **Rejected** — a category error: shipped artifact vs governance metadata |
| Big-bang migration | **Rejected** — 21 plugins × 3 harnesses do not survive a single commit |
| curl \| sh from a branch without digest verification; sudo installer | **Rejected** — supply-chain risk |
| Fail-open resolver ("install what is there, warn") | **Rejected** — a half-install silently changes agent behavior |
| One mega-plugin | **Rejected** — loses single-component installability, the epic's goal |

### Minority record — generated copies stay in git (Senior Security Engineer, 1:4)

Position: the supply chain requires **"verified = shipped"** in the literal
sense — the scan and the review must cover exactly the bytes that are later
digested; install-time generation breaks that chain under any
nondeterminism (CWE-1354). Resolution by the chair: the invariant is
**accepted** and preserved differently — the digest is computed on the
**packaged release assets** (installers deploy exactly what was scanned at
packaging), and the dev channel is covered by the generator
byte-determinism gate plus the CI diff render. The literal form ("copies
in the source tree") is rejected and recorded in the table above. The
objections were folded into the contract: the generator/template version
enters the digest manifest; the versioned cache verifies digests at
restore (cache poisoning); the final path is TOCTOU-protected (CWE-367).

## Consequences

**Positive.**

- Duplication dies at the root: one source per component, 2.3 → 1.0 copies
  per skill, 22 duplicates → 0, and the parity-guard becomes a CI diff gate
  instead of a symptom patch.
- Any component is installable standalone; plugins pull their own
  dependencies; rollback becomes a supported operation instead of an
  incident class.
- Three installer implementations converge into one engine; harness
  differences shrink to profile data.
- Review value is restored: the CI renders "what will actually install"
  instead of reviewers diffing 190 identical copies.
- The project reads project-first: GitHub is an integration, not the frame.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| Generator nondeterminism (CWE-1354) | Byte-determinism gate BEFORE the diff gate is enabled; timestamp normalization | The security minority's condition; closed in Ф0 |
| Cache poisoning at restore | Digest verification at load AND at restore | A cheap check that kills the whole class |
| TOCTOU on the final path (CWE-367) | Atomic swap on the same filesystem; parent directory check | Standard swap mechanics |
| Copilot harness reads `.github/instructions/` natively | The copilot profile copies/links into the target workspace | The only externally imposed profile difference |
| External consumers of pi generated copies during the migration window | `requires:`/`related:` closure works BEFORE Ф3 decommits the copies | Sequencing fixed by the committee |
| Degradation back into duplicates | Metrics guardrails in CI (duplicates = 0; drift = merge gate) | Without enforcement the dedup does not hold |

**Migration phases** (contract §4; the ADR commit itself is Ф0's first act):

| Phase | Content | Gate |
|---|---|---|
| Ф0 | After the dir-rename landing: lock metric baselines (2.3 copies/skill, 22 duplicates) on the pre-migration commit; verify the generator's byte-determinism; commit this ADR against fresh `origin/main` | verify green; determinism proven |
| Ф1 | New sections added alongside the legacy layout; dual-run fixture test compares old vs new installer output; component spec ratified | verify + dual-run green |
| Ф2 | Resolver + `gcw.lock` + verify gates (spec validation, resolvability without cycles, name uniqueness, diff gate, canon sha256 pin); standalone install with a compact "what was pulled" listing; per-plugin install for zcode; parity-guard → diff gate | all gates green; 5 MUST scenarios executed |
| Ф3 | pi bridge decommits generated copies; CI diff render on PRs; release assets zip + sha256 + digest manifest; blocking secret-scan gate in the GWS pipeline | GWS release cycle end-to-end |
| Ф4 | Legacy removal (`sync_shared_skills`, `skills-canonical/`, in-plugin copies, the `.github/instructions/` move); generated CANON-MAP + README; curl bootstrap over Releases | byte-equality on the golden machine; "I want X → I go to Y" in one hop |

## Open questions

Non-blocking, resolved in Э3 before the phase that depends on them:
CANON-MAP placement (repo root vs `docs/`); the semantics alignment of the
zcode official-cache seed-hash vs `gcw.lock`; the "project vs GitHub"
branding coordination with the rebranding session; the placement of the
`a2a/` and `mcp/` sections in the new tree.

## References

- Architectural Committee protocol 2026-11-12 (hub-architecture) —
  team-local: `~/.gcw/architectural-committee/2026-11-12-hub-architecture.md`
- Architectural contract (the committee's technical assignment) —
  team-local: `~/.gcw/architectural-committee/2026-11-12-hub-architecture-contract.md`
- Vesma decision record: id `<decision-record-id>`
  (project `gcw`, tag `vesma:decision`)
- Vesma contract record: id `<contract-record-id>`
- Research base: `the hub research draft (team-local drafts archive; path omitted for the public mirror)`; structure audit:
  `the structure revision draft (team-local drafts archive; path omitted for the public mirror)` (team-local `the team-local drafts archive`)
- Related: ADR 0029 (`docs/en/adr/0029-canon-registry.md` — the canon store
  this hub's governance layer builds on); ADR 0030
  (`docs/en/adr/0030-compliance-ring.md` — the M/P/T enforceability classes
  the new CI gates inherit); CR-009 / CR-020 (GWS release monopoly; release
  = merge + tag + release object); CR-026 (number reservation against fresh
  `origin/main`)
