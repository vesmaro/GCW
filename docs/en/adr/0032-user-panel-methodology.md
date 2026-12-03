# ADR 0032: User-panel methodology (CR-050) — canonization from the first live run

**Date:** 2026-11-05
**Status:** Accepted
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Analytics Lead, Agent Architect

## Context

The target-user panel existed as a ratified model since 2026-09-28 (owner
formula: «не делать второго агента — скиллы/формулировки» — a worker-form
orchestrator `target-user-group` over independent `user-advocate` runs, no new
entity; vesma `cd972cdb`, `a69562ca`). What it lacked was live evidence and a
canonical home for run mechanics: the contracts carried panel ASSEMBLY and
synthesis, but nothing owned the step-by-step execution discipline.

That evidence arrived with run №1 (an internal pilot project, 2026-11-04): a three-profile panel
(Layperson — the mandatory leg, a humanitarian editor, an advanced operator)
walked a CLI secrets-store through hands-on sandboxes and observation legs.
The methodology self-check (§10) scored **5/5**. The run produced what
engineering review could not see by construction: a P0 barrier class invisible
to the authors (the same message the expert leg called exemplary stopped both
non-expert legs), a falsified working hypothesis (the panel REFUTED two codes
the briefing expected to confirm — evidence the instrument is valid, not just
affirming), a «не ломать» anchor list with anchors from all three profiles,
and a triaged backlog (12 structural classes, 7 doc-fixes, 3 feature-asks —
each with the triple «quote + why + what improves it»). It also paid for five amendments the
model did not yet carry: the runtime-grant gate with the relay fallback (the
run's orchestrator had no agent tool; the relay saved the panel), the
stdout/stderr/rc stand contract, mandatory preregistration (it caught the
orchestrator's confidence bias), sandbox-first with the production taboo, and
the falsifiable §9 criteria. One state store was lost to a crash mid-run —
paid for the
temp+fsync+rename rule. The open question `831bfa0e` (Q1+, 2026-09-28: skill
or entity; the profane/literate axis) is closed by this verdict (superseded):
the axis is confirmed as a COVERAGE requirement (Layperson mandatory, literate
legs explicit), proven by the run.

## Decision

Canonize the panel methodology: **instruction `user-panel-methodology`
(registry CR-050, Always-on: false) + point edits to the `target-user-group`
and `user-advocate` contracts. NO new entities** — the panel orchestrator
remains a role flow over existing agents; the owner's 09-28 formula stands.
Per the verdict:

1. **Step 0 — runtime-grant gate** before any dispatch, with the relay
   fallback «ТЛ — руки» as a named exception («релей ≠ срез»: sandbox
   commands on the member's behalf, no product code, interpretation stays
   with the advocate; fallback after grants fail, never a convenience).
2. **Stand contract** — separate stdout/stderr + exit code per command,
   idempotent build, rebuild-after-incident before further tapes,
   sandbox-first + production taboo. ONE home: the panel instruction
   (domain-neutral wording, «any observable stand»).
3. **Preregistration** is a mandatory pre-run step — falsifiable §9
   criteria, threshold ≥2 of 3 profiles, «наводка не засчитывается».
4. **Honesty contract** in the canon text (not only in reports): the marker
   «симуляция, не исследование»; a finding = the triple «quote + why + what
   improves it» (without the triple it is an anecdote, not a finding); P0 =
   a stop CLASS, never a frequency; the evidence tag «панель-симуляция» on
   any finding leaving the report; percentages, cross-run trends, and
   «пользователи хотят» phrasing banned — only «симулятор профиля X
   предсказывает барьер Y».
5. **Profile caching between runs is banned** (validity = first-meeting
   naivety; only the profile config and the stand pack are cacheable;
   sandboxes are fresh every run).
6. **No dogfood gate is created** — a release-candidate panel run is the
   EXISTING gate of the 09-28 grid («release candidate / critical flow =
   panel 2–3»); the CR-049 stage-1 trigger is the entry point, and it fired
   correctly in the run. Forking a separate dogfood gate would split the
   evidence standard.
7. **Two-track acceptance** by finding class: structural defects — Analytics
   gates the hypothesis registry (the orchestrator drafts a registry row,
   Analytics gates it into the form «hypothesis → predicted observation →
   refutation condition → status/cycle»; the prediction enters the
   preregistration of the next run; confirmed ≥2 of 3 → graduates to a
   structural defect; refuted → dies immediately; 2 cycles unverified → dies
   without fault), the product line gates the backlog, P0 / go-no-go
   verdicts = owner/PM; doc-fix → the straight tech-writer line; feature-ask
   → the full hypothesis track; «не ломать» anchors land as contract lines /
   test oracles of the product (owner: tech-lead).
8. **Enforcement of this record**: no Class field (the registry schema: Class
   is mandatory on every always-on record and forbidden elsewhere) — the
   report-shape probe is a plain bundle-test guard instead (a panel report
   without preregistration or the «симуляция» marker is flagged by tests).
   Class assignment waits for a possible future always-on reclassification
   (CR-046).
9. **State-file writers**: gate 11 in `engineering-verification` — temp +
   fsync + rename for every state-file writer; crash-injection is an M-probe
   for in-repo tools and a P-probe for external products (at acceptance the
   product declares and demonstrates «atomic writers only»).

## Alternatives considered

| Alternative | Verdict |
|---|---|
| A new dogfood gate in the panel grid | **Rejected** — forks the methodology and dilutes the evidence standard; the RC panel is the existing 09-28 gate |
| A new panel-orchestrator agent | **Rejected** — against the owner formula 09-28; the role flow over existing agents carries the load (proven by the run) |
| Bash for the advocates (hands-on legs execute directly) | **Rejected** — breaks the read-only advocate contract by design; the relay solves it |
| Profile cache between runs | **Rejected** — a warm profile has met the artifact; the panel quietly degrades into a self-poll |
| The pilot-project case fable inside rule bodies (project-init-pipeline) | **Rejected** — canon does not carry case fables; the case lives in Source/Provenance and this ADR only |
| `Class: P` on the not-always-on CR-050 record | **Rejected** — against the registry schema (Class is mandatory on always-on records, forbidden elsewhere); the probe is a test guard instead |
| The stand contract in `engineering-verification` | **Rejected** — a second home with no non-panel stands would bloat canon; one home in the panel instruction, gate 11 carries only the atomic-write rule |

## Consequences

**Positive.**

- Run mechanics now have one canonical owner: any future panel run (any
  product, any domain) executes against a written contract instead of
  tribal memory — the five run-derived amendments are permanent.
- The panel's honesty is structural: markers, the finding triple, the
  evidence tag, and the banned phrasings are canon text, enforced by bundle
  tests, not by the convener's discipline.
- The hypothesis registry gives single-profile findings a lawful life
  (predict → test at the next run → graduate or die) instead of either
  silence or unearned fact-hood.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| Runtime grant ceilings recur on other plugins (the run's orchestrator lacked the agent tool; verdict wording — «рантайм-рестрикции на честном слове») | Step 0 makes the check mechanical and the relay lawful; if the class repeats, the «common dispatch canon» returns to archcom with more facts | The relay is proven; the gate turns a silent failure into a named fallback |
| The panel erodes into ritual («panel for ceremony's sake») | Gate-grid placement (panels only where cross-profile evidence is needed), the revision triggers (run №2 in a new domain; first real-user contact; post-release contradiction; cost >2× estimate) | The single-pass wave default stays the default |
| Simulated barriers mistaken for observed user behavior downstream | The evidence tag «панель-симуляция» mandatory on escape; «пользователи хотят» banned; real users gate the release | Honesty contract + tests |
| Cost: relay cycles through the Tech Lead's context (the run's main expense) | Step-0 gate removes relay loops; compact tape excerpts; T5–T8-class legs by observation; «cheaper by a third» is the realistic next-run estimate | The instrument's yield (a P0 invisible to review; a falsified wrong investment) paid for run №1 |
| A state store lost mid-run (the crash class) | Gate 11: temp+fsync+rename; M-probe in-repo, acceptance-gate external | The rule is domain-general — every writer benefits |

## Open questions

No blocking questions. For the owner's information: the panel remains
Always-on: false (the hot-list criterion is not met; the path to true runs
through CR-046); revision triggers are armed — the second live run in a
different domain is the expected next evidence point.

## References

- Architectural Committee protocol 2026-11-05:
  `<user-home>/.gcw/architectural-committee/2026-11-05-user-panel-canonization.md`
- Vesma decision record: id `513ba672`
  («archcom-user-panel-canonization-2026-11-05», project:githubcopilotworkflow)
- Evidence — run №1 (an internal pilot project, 2026-11-04):
  `<user-home>/.gcw/tasks/<pilot-project>/artifacts/ux-panel-report.md` (synthesis,
  self-check §10 = 5/5), `ux-panel-tl-analysis-2026-11-04.md` (TL analysis);
  vesma project cards `<card-id>`, `<card-id>`
- Ratified panel model (2026-09-28): vesma `cd972cdb`, `a69562ca`; superseded
  open question `831bfa0e`
- Registry records: CR-050 (this canon), CR-049 (the stage-1 entry trigger
  the run fired) — `canon/registry.md`
- Contract text: `.github/instructions/user-panel-methodology.instructions.md`
- Edited contracts: `plugins/gcw-product/agents/target-user-group.agent.md`,
  `plugins/gcw-product/agents/user-advocate.agent.md`
- Related: gate 11 (atomic state-file writers) in
  `.github/instructions/engineering-verification.instructions.md`;
  Korrnals/GCW#97 (skill-copy parity guard, fixed in the same wave)
- Predecessor: ADR 0031 (`docs/en/adr/0031-methodology-pair-spec-wave-and-project-init.md`)
  — the methodology-pair seam (CR-048/CR-049) this third methodology docks to
- Task: GCW-005 (task:gcw-user-panel-methodology) — this branch
  `feat/user-panel-methodology`
