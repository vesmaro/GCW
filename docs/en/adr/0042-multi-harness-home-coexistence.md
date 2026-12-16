# ADR 0042: Multi-harness home coexistence

**Date:** 2026-12-16
**Status:** Accepted (conditional — the committee verdict on the architecture is
final; the owner's gate on the four §9 recommendations and the G1 slice gate
remain open, per the contract)
**Decided by:** Architectural Committee D-MH1, 2026-12-16 — Tech Lead (chair),
Product Architect, Senior Security Engineer, Senior System Engineer; Product
Analyst not convened (no product-semantic questions on the agenda —
infrastructure architecture). Two critique rounds; the convergence and the
challenge record live in the committee protocol and the architectural
contract, carried by vesma decision `3cb1f247` (see References).
**Author:** Tech Writer (delegated; the committee is not complete until the
ADR exists, per the protocol). Number reserved against fresh `origin/main`
(CR-026): 0042 verified free on origin/main 2026-12-16 (highest ADR 0041).

## Context

Multi-harness homes are the norm, not the exception. The reference machine
simultaneously hosts zcode (`~/.zcode`), pi (`~/.agents` inside its own
isolated home), hermes (`~/.hermes`), VS Code (`~/.vscode/agent-plugins` +
`~/.config/Code/User`), copilot (`~/.copilot`), plus a separate legacy host
world — one `$HOME`, separate roots. Scenarios B/C of the design doc make
this explicit: one container or host, N harnesses, a shared `$HOME`, distinct
roots.

The price of getting it wrong was paid on 2026-12-15 10:16: an engine run
resurrected 54 agents + 9 commands + 127 skills over the plugin channel
`gcw@agent-plugins` — two writers, one root. The owner's directive of
2026-12-15 anchors the isolation invariant: «даже если какой харнес или IDE
совпадает по структуре — делаем для него ОТДЕЛЬНЫЙ изолированный каталог»
("even if a harness or IDE matches in structure — give it a SEPARATE isolated
catalog"). This fixes the hub-side per-channel roots `plugins/<n>/<channel>/`
(ADR 0033 lineage); this ADR does not rework that directive. The historical
precedent — incident #100 (foreign record + unequal bytes) — is codified as
the Г-1 arbitration (`installer/errors.py:32`).

The mirror precedent is being retired: PR #127 (`fix/zcode-installer-mirror-retire`)
stops the zcode profile from writing `~/.agents/skills`, and SY-98-tail prunes
the dormant mirror records from the ownership registries (records only, files
untouched). After #127, `~/.agents` is no longer "the pi path" — but the
precedent itself (two different profiles writing one root of a shared home)
is the problem: apart from registry discipline, nothing prevents the next
profile from having a write-set that crosses a foreign root. The G-1 gate
works only over paths already present in the registry
(`<state_root>/ownership.json`, merge-at-save under flock); a profile whose
root physically overlaps a foreign directory but does not intersect in
registry records passes today.

The design doc D-MH1 (`drafts/multi-harness-home-coexistence.md`, PR #128)
specified invariants I1–I6, gates G1/G2/G3, and four open decisions (§9) that
blocked the G1/G2 implementation slices. On the owner's word of 2026-12-16 —
«если есть серьёзные блокеры — формулировать и выносить на архком» ("if there
are serious blockers — formulate them and bring them to the archcom") — the
Architectural Committee convened on 2026-12-16 and produced the decision
recorded below.

## Decision

The D-MH1 design is accepted as the architectural direction **with mandatory
committee amendments**: invariants I1–I6 and gates G1/G2/G3 are affirmed;
the design doc's §9.2 recommendation (prune dormant records «при любом прогоне
любого профиля» — on any run of any profile) is **revoked**; the G1 train-1
spec gains the registry-integrity section (R1/R2/R3), the UNCLAIMED-ROOT
ladder, samefile bind-alias detection, the fail-closed post-merge assert, and
the CLI dry-run rewiring.

### Invariants I1–I6

| # | Invariant | Substance |
|---|---|---|
| I1 | One writer per root | Exactly one profile owns a root; a second profile whose write-set crosses a foreign root fails closed at preflight, before any mutation (the G-1 arbitration generalized from the skill shelf to the whole root) |
| I2 | Per-channel plugin isolation | Plugin stores, caches, `plugin-secrets.json` (0600), `enabledPlugins` configs, MCP configs — strictly per channel: never merged, reused, or read cross-channel; hub-side per-channel roots per the 2026-12-15 directive |
| I3 | Cross-delivery only explicit | A channel's skills reach another harness only by an explicit run of that harness's profile; mirroring (`~/.agents/skills`) is a documented anti-pattern, buried by PR #127 — no future profile (hermes, pi included) revives it |
| I4 | Registry = the single coordination surface | All writer coordination goes through `<state_root>/ownership.json` (shared names, Г-1); the registry is per-home, not per-harness — by design |
| I5 | Records vs files | The installer cuts registry records; files are not touched — file convergence only by sanctioned orphan machinery, and only in its own domain |
| I6 | Per-harness secrets | `plugin-secrets.json` and MCP tokens are per-harness, never co-mingled; 0600; masked in logs; secrets compared by fingerprints, never values (CR-055) |

### §9.2 — the pruning policy, revised (supersedes the design doc's text)

- Ordinary retired surfaces: pruned by the **owner profile only**, for its own
  surfaces (the current tail-slice semantics).
- A retired surface with a live consumer contract (verdict E): **never pruned
  as a side effect by anyone**. Surrender only via the named E2 slice
  (re-adopt of the consumer's records with digest transfer, report, gate).
- The mirror surface: surrendered only by the named maintenance operation
  `remove --prune-retired-records` (~120–150 lines) with the precondition
  "no live E-consumer, or E2 done"; the G2 CLI-entry idea merges into it.
- Persistent tombstones (~120–180 lines: record form + roundtrip
  render/load + G1 verdict + inclusion in `shared_names`) — **evidence for G1** (legacy
  resurrection), not consumer protection; they land after R2. The existing
  in-code `tombstones` mechanism (`ownership.py:100,341-345`) is a
  single-run merge guard ("live until the next load()"), not persistence.
- Attribution of every prune (profile + engine version) is part of the
  maintenance operation's contract.
- The retired-surfaces manifest: held in reserve, until the set of retired
  surfaces outgrows one-off slices.

### G1 train-1 scope (the first train carries, in one spec)

- **Two-stage preflight.** Stage 1 *declared*: roots from `resolve_targets` +
  marker paths (`agents_md`, `canon_target`) + the static root matrix of ALL
  known profiles as DATA from the design-time claims table (including the
  vscode roots `~/.vscode/agent-plugins`, `~/.config/Code/User`). Stage 2
  *emitted*: the actual finals via `_render_expected_finals` (from the
  orphan-cleanup branch — reuse, do not duplicate), after `begin_run`, before
  `_sweep_stages`/Phase 0/Phase 0.5.
- **The UNCLAIMED-ROOT ladder** for an observed directory, in order:
  (а) another profile's registry record → `COLLISION`; (б) another profile's
  GCW artifacts (marker blocks, `.gcw-backup`) → `COLLISION`; (б') the
  TARGET profile's GCW signatures with zero records → `UNCLAIMED-ROOT`
  (fail-closed; the unlock is a named adopt per I5, ~30–60 lines over the
  existing `adopt()` primitive); (в) the default roots of all profiles
  resolved under the current env, intersection → `COLLISION`; (г)
  harness-native content of one's own root → pass; non-empty non-GCW
  non-native → `UNCLAIMED-ROOT`; an empty directory → clean slate.
  Payload-equality (deterministic render) is checked BEFORE the GCW-like
  heuristics. An empty registry is not a new home — step (б') is what keeps
  a foreign-root adoption from masquerading as a fresh install.
- **Bind-alias detection.** `Path.samefile` over root pairs (spatial, at
  t0) → `COLLISION`; the inode canary `(st_dev, st_ino)` in the record
  (temporal) — train 2, an additive minor field.
- **TOCTOU.** No exclusive lock (per-profile mutexes are documented policy);
  the t0-knowledge window is named. The post-merge assert in the commit
  stage is a **fail-closed abort**, with the stage order assert →
  abort-or-proceed → file writes → save keeping abort cheap. Re-stat of unit
  directories rides slice Ф3, next to `TODO(Ф3) P2-2` (`pi.py:111-115`).
- **CLI.** `--dry-run` is rewired to `engine.install(dry_run=True)`;
  `ROOT-COLLISION` / `UNCLAIMED-ROOT` exit non-zero.
- **vscode-plugin:** out of G1 train-1 scope (an explicit line in the spec);
  it writes records to the shared registry via merge-at-save and is covered
  retroactively by G2. Its roots stay in the G1 matrix as data (~10–20
  lines).
- **Error class:** `ROOT-COLLISION`, next to `OWNERSHIP-CONFLICT`
  (`installer/errors.py:32`).

### Registry integrity (one section, train G1)

- **R1** structural validation on load: mandatory keys, absolute path
  (today a broken record dies with an unhandled `KeyError`,
  `ownership.py:114` gives a silent clean slate on `FileNotFoundError`),
  unknown profile → refusal in the Г-4 style.
- **R2** evolution contract: a writer preserves unknown fields (merge, not
  overwrite; raw-passthrough per record, ~50–80 lines) — the **prerequisite
  of persistent tombstones**. Minor version = additive fields only; a higher
  MAJOR → fail-closed. `render_bytes()` today serializes only
  `version` + `records` — a quiet field-loss vector on mixed machines.
- **R3** version gate: the `version` field is written but never read on load
  — add the comparison, fail-closed.
- Validation gates `_merge_from_disk` too, not only `load` — otherwise a
  parallel clean profile adopts a poisoned record from disk.
- `POISONED-REGISTRY` (a record path inside one's own canonical roots) —
  train 2; the oracle is the claims table as data.
- Threat frame, verbatim into the spec: we defend against bugs and injections
  (OWASP LLM01), not root compromise (CWE-345).

### The §9 verdicts

| § | Question | Committee verdict |
|---|---|---|
| 9.1 | Explicit co-ownership override of one root by two profiles? | Always fail-closed; no override flag. Co-ownership, if ever needed, becomes a new named form — not an env-switchable gate |
| 9.2 | Pruning policy for machines without zcode runs | Revised: owner-only pruning; live-E surfaces only via E2; the mirror only via the named maintenance op |
| 9.3 | Env-override names for future profiles | The `<PROFILE>_...` pattern (e.g. `HERMES_AGENTS_DIR`), pinned in the profile at creation |
| 9.4 | G2 in the first train? | G1 first, G2 next — prevention before retroactive verification; both are the end state |

### Recorded dissent

- **Post-merge assert — warning vs abort.** The Senior System Engineer and
  the Senior Security Engineer preferred a warning (rollback seemed heavy);
  the Product Architect's special opinion — fail-closed abort — was upheld by
  the chair (abort is cheap at the right stage order; batch rollback exists).
  The minority "warning" position is recorded here and in the protocol as
  `alternatives considered`.
- **The ladder's warning tail.** The System Engineer's ladder originally had
  a warning tail; under the Security Engineer's principle — «предупреждение,
  к которому привыкают, — механика инцидента 10:16» ("a warning one grows
  used to is the mechanics of incident 10:16") — the tail narrowed to truly
  foreign content only, surfaced as a loud finding mirrored into G2.

## Rationale

- **Fail-closed over warnings, everywhere the surface repeats.** The E-break
  of any-run pruning was confirmed in code independently by three
  participants (`pi.py:121`, `ownership.py:259-261`, and the guard's own
  comment — "incident #100 class"): a prune by any profile quietly overwrites
  digest-pinned shelf bytes. The mirror precedent shows a normalized deviation
  becomes an incident class.
- **Registry integrity rides train G1** because R2 (field passthrough) is the
  prerequisite of the persistent tombstones that G1 consumes — and because a
  registry that silently drops unknown fields is a quiet-loss vector on
  exactly the mixed-machine homes this ADR legalizes.
- **The ladder instead of a monolithic verdict:** a fresh machine with
  harness-native content in its own root must be able to install (the
  System Engineer's objection to the Security Engineer's round-1 monolith);
  a foreign registry record or foreign GCW artifacts must not pass. The
  reconciled ladder keeps both.
- **No exclusive run lock:** per-profile parallelism is documented policy;
  an exclusive lock buys a stale-lock class. The named t0 window is defended
  by the post-merge assert plus G2's retroactive check — cheaper than the
  lock.

## Alternatives considered

From the committee protocol («Альтернативы отвергнуты», 2026-12-16):

| Alternative | Verdict |
|---|---|
| Prune dormant records on any run of any profile (the design doc's §9.2) | **Rejected** — breaks verdict E (quiet overwrite of digest-pinned shelf bytes — the incident #100 class), confirmed in code by three participants independently |
| An override flag for root co-ownership (§9.1) | **Rejected** — an env-switchable safety gate; a flag normalizes deviation (the mirror precedent); co-ownership needs a fourth check semantics + schema migration (~300+ lines) against zero for fail-closed |
| An exclusive lock for the whole run (TOCTOU) | **Rejected** — breaks the documented per-profile parallelism; creates a stale-lock class |
| G2-first (§9.4) | **Rejected** — institutionalizes reporting about runs instead of prevention; the G2 loop reuses G1 |
| A monolithic UNCLAIMED-ROOT verdict | **Rejected** — breaks a fresh machine holding harness-native content of its own root |
| Warning-only post-merge assert | **Rejected** — legalizes the quiet overwrite of a contested surface; the Product Architect's special opinion won; the dissent is recorded above |
| XDG-namespace and global `GCW_HOME`/`HARNESS_HOME` overrides | **Rejected** — a relapse of the shared shelf in namespace form |

## Consequences

**Phases.**

| Phase | What | Size | Gate |
|---|---|---|---|
| Phase 0 | Land PR #127 → orphan-cleanup → revise the design doc to v2 (committee amendments) | S | GWS + the owner's gate on §9 |
| Phase 1 | The G1 slice: two-stage preflight + the ladder + registry integrity R1–R3 + samefile + the TOCTOU assert + CLI dry-run + the claims table as data | M (~410–550 lines, Senior System Engineer) | Owner gate §9 + green tests + this ADR |
| Phase 2 | G2: `POISONED-REGISTRY` + the inode canary + the I6 check + the maintenance op `remove --prune-retired-records` (+E2 on demand) + the vscode backstop | M (~300–400 lines) | After G1 stabilization |
| Phase 3 | G3 hub-side — the neighbor Hermes/Pi wave (out of this contract) | M | A separate wave |

**Costs.** G1 slice ≈ 410–550 lines; the maintenance operation ~120–150;
persistent tombstones ~120–180; R2 passthrough ~50–80; the `adopt()` unlock
~30–60; the TOCTOU checks ~45–65.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| The legacy installer writes to the mirror outside the gate | Enumeration in the spec + the OWNER's risk acceptance (not the committee's) + G2 backstop detection via the GCW-artifact leg + a retirement deadline | "Out of scope" has no right to mean "invisible" (Security) |
| A vscode-run miss of its own, ungated until G2 | The write pattern stays no wider than today's; the G1 matrix holds the foreign override → vscode root | Exposure no wider than the status quo |
| The TOCTOU t0-knowledge window under parallel runs | The post-merge assert (fail-closed) + Г-5 discipline + G2 retroactively; slice Ф3 is the deadline | An exclusive lock costs more than the window |
| Inode reuse → a false `COLLISION` | The message demands manual resolution | Cheaper than the alternative |
| `st_dev:st_ino` stability for bind aliases in containers (overlayfs) | Verify at implementation (an honesty marker in the spec) | The pitfall is named in advance |

**Follow-ups.**

- Tech Lead: the owner's gate on the four §9 recommendations (9.1 fail-closed;
  9.2 the revision; 9.3 `<PROFILE>_...`; 9.4 G1-first) — the blocker of the
  G1 slice.
- Tech Lead: a follow-up card on SY-98-tail — the visibility of the self-heal
  transition on mixed machines (the Security Engineer's finding: owner-side
  pruning blinds the pi guard; the transition must be named/visible, never
  silent; the E-surface prune-set check was already done by the chair).
- Tech Lead: a coordination card for the legacy installer — the owner's risk
  acceptance + the retirement deadline (a deliverable).
- The design doc is revised to v2 (committee amendments) on
  `design/multi-harness-home` — in PR #128 (a separate slice; this ADR does
  not modify the doc).
- Git Workflow Specialist: the landing order #127 → orphan-cleanup → G1.
- The G3 hub-side validator (neighbor wave) must treat per-channel isolation
  (the 2026-12-15 directive) as a contract, not a style preference.

## References

- Vesma: decision record id `3cb1f247` (project:gcw, `vesma:decision`,
  committee) — carries the committee protocol and the architectural contract
  (team-local artefacts, referenced by vesma id per committee convention).
- Design doc D-MH1 v1: `drafts/multi-harness-home-coexistence.md` (PR #128;
  revision to v2 — Phase 0). Code references in this ADR are verified at
  base `b766de29` per the doc's own verification note.
- PR #127 (`fix/zcode-installer-mirror-retire`) — mirror retirement + tail
  prune; PR #128 — the design doc.
- Incidents: 2026-12-15 10:16 (two writers, one root); #100 (the Г-1
  codification, `installer/errors.py:32`).
- Owner directives: 2026-12-15 (isolated catalogs); 2026-12-16 (D-MH1 to the
  archcom).
- ADR 0033 (hub architecture — per-channel plugin roots, one fail-closed
  installer); ADR 0035 (shared-shelf byte-form ruling — the verdict E
  semantics this ADR protects).
- CR-026 (the ADR number reservation against fresh origin/main); CR-055
  (fingerprint comparison of secrets — the I6 acceptance criterion).
