# ADR 0035: shared-shelf byte-form ruling — variant E (zcode-owned shared names, dynamic pi exclusions) ratified, Ф2b pi-cutover unblocked

**Date:** 2026-11-24
**Status:** Accepted (Architectural Committee, 2026-11-24 — unanimous 4/4; the ruling is conditional on gates Г-4…Г-6 and the VG-09 reformulation, which are binding parts of the decision)
**Decided by:** Architectural Committee — Tech Lead (chair, verdict; tabled candidate E), Product Architect, Senior Security Engineer, Senior System Engineer, Agent Architect (4/4 for among the four voting positions; no dissent)

## Context

ADR 0034 ratified the ownership of the shared root `~/.agents/skills` (К-6):
zcode owns by records (a `surface` field), pi owns only its own names via
exclusions, "a native pi skill wins" is preserved. The Ф2b cutover of live
deployments to the installer engine (slice report 2026-11-17) hit the first
real exercise of that invariant: the pi-cutover was **refused by the engine
under Г-1 (OWNERSHIP-CONFLICT, fail-closed)** — zero trace on the surfaces.

The cause: **10 of the 124 shared skills render to different bytes** across
profiles. The zcode mirror rewrites instruction links to the absolute home
path (`…/.zcode/gcw/instructions/…`), while pi deploys the canonical
repo-relative form (`.github/instructions/…`). The ten names: docs-core,
docs-style-guide, feedback-report, gcw-scope-discipline,
git-workflow-detailed, lint-suppression-catalogue, markdown-authoring,
release-notes, report-forms, specialist-feedback (each verified: a 2–4 line
diff, instruction links only). The remaining 114 shared skills are
byte-equal, and the foreign-equal no-op works.

This is exactly the incident class #100 ("last writer wins"): the legacy
deployer used to silently overwrite; the engine refused instead. The К-6
invariants worked as designed — the refusal is the system asking for a
ruling on the byte-form of shared names, not a defect. The options on the
table were A (pi writes the zcode form — the SRE recommendation from the
cutover report), B (mirror without rewrite), C (fix the canon, Ф4), and
E (the chair's candidate — К-6 executed verbatim); the queue item was
Vesma `a89160d5`.

This ADR records the ruling; the committee does not write its own ADRs —
authorship: Tech Writer; landing: Git Workflow Specialist (number reserved
against fresh `origin/main`, CR-026).

## Decision

**Variant E is ratified** — not a new decision, but the verbatim execution
of the ratified К-6 (ADR 0034: "pi owns only its own names via exclusions"):

- **All shared names on `~/.agents/skills` are owned by zcode** — the
  zcode byte-form, with ownership records carrying the `surface` field.
- **pi excludes shared names from its write-set** and consumes them from
  the shelf without rewriting (skip-with-consumption).
- **pi's own (non-intersecting) names install as usual.**
- **A standalone pi on a machine without zcode is self-sufficient:**
  no zcode ownership records means the exclusions set is empty and pi
  installs everything itself.
- **Exclusions are dynamic** — read from the shelf's ownership records at
  plan time, never maintained as a static file.
- **Self-heal on zcode removal:** uninstalling zcode removes its ownership
  records, the name drops out of pi's exclusions, and pi installs it
  itself on the next run — deterministic, no manual role.

The ruling is ratified with the following verifiable conditions:

| Condition | Content | Where it lands |
|---|---|---|
| Г-4 | pi refuses a write of any name under zcode ownership BEFORE render; the source of shared names is one and explicit — zcode's ownership records (`surface` field); any source error = refusal, never a silent pass | `installer/profiles/pi.py` + resolver |
| Г-5 | Canon: one machine — one writer of shared names (the zcode engine with its digest journal); pi consumes without rewriting; the cutover pre-flight check compares the mirror-form against the pi-form (the Ф2b lesson) | cutover procedure |
| Г-6 (backlog) | pi / the pre-flight check verifies consumed bytes against the `gcw.lock` sha256 manifest | backlog Ф3+ |
| С-мех-E | Self-heal: disappearance of zcode ownership → pi installs the name itself on the next run | maintenance/resolver |
| VG-09' | The cross-form parity of VG-09 is replaced: parity is per-surface (the legacy copy == the engine render within a profile); an ownership assert of pi's write-set; the two-writer fixture (А-3) asserts the Г-1 refusal, not byte equality; after Ф3 — a CI per-surface diff-render | spec §7 |

Document edits required by E (Agent Architect's list): spec §1.3 (pi
deploy-set = own names; the 10 shared names excluded and consumed through
the discovery root; the standalone-pi clause), design §1.2/§4.3 (exclusions
as first-class data of the engine's pi profile), spec §7 (VG-09 → VG-09'
per the table above).

## Rationale

- **E is the ratified text, not a new option.** Verified against ADR 0034's
  К-6 table: "pi owns only its own names via exclusions" matches E without
  interpretation; A and B contradict the ratified text and would require a
  re-ratification to land (Agent Architect).
- **Г-1 is strengthened, not merely preserved.** Protection shifts from
  detection to prohibition — pi never reaches the write of a foreign name;
  the refusal remains as the backstop (Senior Security Engineer).
- **A is cut by determinism.** Render as a function of the environment makes
  bytes environment-dependent: idempotence dies (the install order selects
  the form), digests diverge between machines, verify loses its reference.
  A's price (~150 lines, 12–15 tests) buys a determinism violation
  (Senior System Engineer).
- **A is cut by portability.** Profile coupling; a rollback on a machine
  without zcode reproduces the multi-byte state exactly where portability
  matters most (Product Architect).
- **A is cut by verifiability.** Two forms of one component selected by
  environment means checksum journals diverge between machines; a trust
  chain must not branch on the environment (Senior Security Engineer).
- **B is cut by the consumer.** Canonical repo-relative links are dead in
  the zcode context — a MUST-regression that degrades the primary user and
  breaks the zcode runtime the rewrite exists for (all positions).
- **C is the right end state, on the wrong clock.** It rewrites 124 files
  on Ф4 territory and would extend the TEMP-workaround for #100 without
  necessity; all positions moved it to the Ф4 track.
- **A static exclusions file drifts.** The first new shared skill outside
  the list reopens #100; the dynamic source from ownership records closes
  this by construction (convergence of the Product Architect's
  "generated exclusions" and the Senior System Engineer's "dynamic source").
- **E is the de facto state of recent years** — one byte source per machine
  with no #100-class incident under it (Product Architect).

## Alternatives considered

| Alternative | Verdict |
|---|---|
| A — pi writes the zcode form | **Rejected** — bytes become a function of the environment: idempotence dies, digests and checksum journals diverge between machines, verify loses its reference; profiles couple; a rollback on a zcode-less machine reproduces #100 |
| B — mirror without rewrite | **Rejected** — canonical instruction links are dead in the zcode context; breaks the runtime of 10 skills for every zcode user (MUST-regression) |
| C — fix the canon (single link form) | **Parked to Ф4** — the correct end state, but rewrites 124 files on Ф4 territory and prolongs the TEMP-workaround for #100 without necessity; it remains the Ф4 track and does not unblock the slice |
| Static exclusions file | **Rejected** — drifts: a newly shared skill outside the list reopens #100; superseded by dynamic exclusions read from ownership records |

## Consequences

**Positive.**

- The Ф2b blocker is removed: the pi-cutover proceeds per verdict E, with
  order-independence exercised in both install orders.
- The retirement path of the TEMP-workaround for #100 opens: after pi runs
  on the engine, the workaround is withdrawn and the card closes.
- Г-1 hardens from detection to prohibition; one writer per shared name and
  one byte source per machine hold by construction.
- zcode uninstall becomes clean: self-heal hands orphaned shared names back
  to pi without a manual role.
- Ф4 scope is narrowed: the 10 shared names drop out of pi's migration set.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| Cross-form parity for the 10 names is unattainable by design | VG-09 reformulated as per-surface parity (VG-09'); ownership assert of pi's write-set; two-writer fixture asserts the refusal | The two byte-forms serve two runtimes; parity across them was never achievable without breaking one |
| pi consumes shelf bytes as-is (a documented trust model) | Г-6 backlog: sha256 verification against the `gcw.lock` manifest | A local attacker with home-write access touches pi's canon core too; consumer-side checks protect against divergence, not against the attacker |
| Two writers remain on the shared root | Г-4 refusal before render + Г-5 one-writer canon + dynamic exclusions | Subdirectories and a pi monopoly were already rejected in ADR 0034 (they break discovery/dogfood) |

**Follow-ups.**

| Step | Content | Owner |
|---|---|---|
| Engine pi-profile implementation | Dynamic exclusions from ownership records, skip-with-consumption, the "foreign-but-consumable" class in pi's manifest, self-heal; 15–18 tests (including uninstall-zcode self-heal and the Г-4 refusal); spec §1.3/§7 and design §1.2/§4.3 edits; "ratified 24.11" stamps | Senior System Engineer + Agent Architect |
| pi-cutover | Per verdict E, order-independence in both orders → retire the TEMP-workaround for #100, close the card | SRE/DevOps |
| Г-6 hardening | pi / pre-flight byte verification against the `gcw.lock` sha256 manifest | backlog Ф3+ |
| C — single canonical link form | The Ф4 track, unchanged | Ф4 |

## Open questions

Carried over, non-blocking:

1. Г-6 timing: when the sha256-manifest verification of consumed skills
   lands (backlog Ф3+).
2. The CI per-surface diff-render (VG-09' tail) — after Ф3.
3. ОВ-6/ОВ-7 and the other ADR 0034 carry-overs — unchanged, outside this
   ruling's scope.

## References

- ADR 0034: `docs/en/adr/0034-hub-architecture-ratification.md` — the
  ratified К-6 that this ruling executes verbatim
- ADR 0033: `docs/en/adr/0033-hub-architecture.md` — the hub architecture
  the epic runs under
- Architectural Committee protocol 2026-11-24 (the verdict, positions, and
  gates) — team-local:
  `~/.gcw/architectural-committee/2026-11-24-shared-shelf-byteform.md`
- Ф2b cutover slice report 2026-11-17 (the refusal factoring, the 10-name
  list, the pre-flight lesson) — team-local:
  `the hub f2b cutover draft (team-local drafts archive; path omitted for the public mirror)`
- Vesma queue item `a89160d5` (project `gcw`, the byte-form question) —
  closed by this verdict
- Issues: #100 (TEMP-workaround retirement after pi runs on the engine —
  the replacement condition from ADR 0034, Ф1)
- Related: CR-026 (number reservation against fresh `origin/main` — 0035
  reserved on 2026-11-24 against a fresh fetch; last taken number 0034)
