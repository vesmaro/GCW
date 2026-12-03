---
applyTo: '**'
description: User-panel methodology — a gate that needs cross-profile user evidence runs the target-user panel as a PROCEDURE over existing agents (target-user-group + user-advocate + the Tech Lead's hands relay), never a new entity — step-0 runtime-grant gate with the «relay ≠ slice» fallback, profiles per the user-profile skill with the mandatory Layperson leg and no profile cache, preregistration before runs, hands-on/observation legs, the stdout/stderr/rc stand contract, and the honesty contract («симуляция, не исследование»; finding = quote + why + what improves it); NOT for real-user research, a single user-advocate pass, or spec waves
---

# User-Panel Methodology (target-user-group panel)

> **RU:** Методика «целевая группа пользователей»: гейт, которому нужны
> кросс-профильные улики, проводит панель — ПРОЦЕДУРУ над существующими
> агентами (target-user-group + user-advocate + релей «ТЛ — руки»), а не
> новую сущность. Шаг 0 — гейт фактических tool-грантов рантайма с
> fallback-релеем («релей ≠ срез»); профили — по скиллу `user-profile`
> (Layperson-нога обязательна, кэш профилей между прогонами запрещён);
> preregistration ожиданий до прогонов; ноги hands-on/наблюдение; стенд с
> раздельными stdout/stderr и кодом возврата; контракт честности —
> «симуляция, не исследование», находка = тройка «цитата + почему + что
> улучшит». Канонизировано архкомом 2026-11-05 по первому живому прогону
> (самопроверка методики 5/5). Санкция владельца: формула 2026-09-28
> «не делать второго агента — скиллы/формулировки».

## Applies to

The panel runs when **a gate needs cross-profile user evidence** —
barriers that single-profile engineering review cannot see by
construction. The procedure is domain-neutral: UI packs, copy exports,
CLI stands, and any observable product surface are all valid panel
artifacts. The panel is a procedure over EXISTING agents — the
`target-user-group` orchestrator, independent `user-advocate` runs as
panel members, and (when grants demand it) the Tech Lead's hands as the
execution relay. No new agent, no new plugin, no new skill.

**Relationship to the ratified gate grid (2026-09-28):** the grid already
names where panels run — this instruction governs HOW a panel run is
executed, it does not create a new gate:

- **A wave** = one default user-journey pass (`user-advocate` alone) —
  no panel unless the gate-owner explicitly needs cross-profile
  evidence.
- **A spec for a large user-visible surface** = a panel of 2–3 runs
  BEFORE code exists — the findings feed the spec.
- **A release candidate or a critical flow** = a panel of 2–3 — this is
  the SAME existing gate of the grid, not a new «dogfood gate»; a
  release-candidate run on a real product is not a special methodology.

**Not for:**

- **Real-user research** (interviews, usability studies, n ≥ 5) — PM
  discovery lanes own those; simulation never replaces research, and
  REAL USERS GATE THE RELEASE.
- **A single user-advocate pass** — dispatch `user-advocate` directly;
  a panel for one journey is ceremony.
- **Spec/design waves over a ratified core** — `spec-wave-methodology`
  (CR-048) owns those; panel findings may feed a spec, the panel does
  not run the wave.

## Step 0 — the runtime-grant gate (before any dispatch)

Panel mechanics die silently when the runtime cannot actually do what
the procedure assumes. Before dispatching anything, verify the runtime's
**FACTUAL tool grants** — not the profile catalog's intent, the session's
real capabilities:

1. The orchestrator (`target-user-group`) needs the **agent tool** to
   dispatch independent `user-advocate` runs.
2. Each **hands-on leg** needs an **execution path**: either the member
   carries an execute tool (rare — the advocate contract is read-only by
   design) or the relay is available.
3. The **stand** is reachable and observable (the stand contract below).

A grant that is missing is not improvised around and not silently
degraded — it switches the run to the **relay fallback «ТЛ — руки»**.

**«Релей ≠ срез».** The relay is a NAMED, bounded exception to the rule
«the Tech Lead makes no slices», and it is exactly this, nothing more:

- the relay **executes commands in the sandbox on the member's behalf**
  — verbatim steps the member (advocate) dictates, no more;
- the relay **writes no product code** — never a fix, never a
  workaround, never «since I'm here anyway»;
- **interpretation stays with the advocate** — the relay pastes outputs
  back into the member's context and does not summarize, explain, or
  pre-digest them;
- the relay is a **fallback after grants fail** — never a convenience
  shortcut when grants exist; using it as a default re-introduces the
  orchestrator's bias into every member's hands.

## Profiles

Personas come from the `user-profile` skill — its preset catalog, domain
overlays, and domain matrix; the panel invents none of its own.

- **The Layperson leg is mandatory in every composition** — the outside
  view is never dropped. Literate legs (domain expert, advanced
  operator) are named explicitly with their overlay; an unnamed
  «expert» leg is a caricature.
- Composition, weighting, and the panel budget (≤3 presets) follow the
  `target-user-group` contract — that contract owns panel assembly
  mechanics; this instruction does not re-state them.
- **Profile caching between runs is BANNED.** A profile carried over
  from a previous run (a saved persona file «with memory», a reused
  session context, a warm sandbox) has already met the artifact — its
  naivety is gone, and the panel quietly degrades into a self-poll. The
  panel's validity = first-meeting naivety. Cacheable between runs:
  the profile CONFIG (preset + overlay definitions) and the stand pack
  (artifact, brief, preregistered cases). Sandboxes are fresh on every
  run.

## Preregistration (before the first run)

Expectations are written BEFORE any member runs — for every member:
the mandatory comprehension cases, that preset's focus cases, and the
panel's own §9-class probe questions, each with a **falsifiable
criterion**: the predicted observation, the threshold (≥2 of 3 profiles
for a structural claim), and the rule **«наводка не засчитывается»** —
a prompted or led answer confirms nothing; only an unprompted
verbalization by the member counts.

Preregistration is not bureaucracy — its first live use caught the
orchestrator's own confidence bias before it could contaminate the
briefs. Post-hoc «as expected» claims are not findings. Case design per
artifact (which flows, which probes) is fixed here, at preregistration —
not improvised mid-run.

## Leg types

A run is executed through legs of two types; concrete tasks for each
leg are designed per artifact at preregistration:

- **Hands-on** — the member executes the flow itself in its own fresh
  sandbox (directly, or via the relay after step 0 failed the grant
  check). Every command/output/error lands in that leg's tape. This is
  the evidence-dense leg: mistakes, self-recovery, and friction are
  recorded, not smoothed.
- **Observation** — the member watches a recorded or live demonstration
  of the flow and reports comprehension, expectations, and breaks in
  the picture of the world. Used where hands-on is impossible (grant
  ceiling, session budget) or where the question is comprehension, not
  manipulation. An observation leg is marked as such in the report
  header — its evidence class is weaker and never silently upgrades to
  hands-on.

## Stand contract

Any observable stand qualifies — domain-neutral; the contract names the
minimum an artifact must expose so panel evidence is interpretable:

- **Separate stdout/stderr + an exit code per command.** Merged streams
  hide which channel a message came from — and channel discipline is
  often the finding. Where the artifact cannot separate streams, the
  limitation is stated in the report header (an evidence-class mark,
  not a silent merge).
- **Idempotent build.** The stand builds the same way every time; a
  one-off manual fix does not count as a build.
- **Rebuild after an incident BEFORE further tapes are written.** A
  soiled stand (crashed state, double-init, leaked sandbox residue)
  invalidates the tapes from that point — rebuild first, rerun the leg,
  and document the incident in the report. Tapes recorded on a dirty
  stand are discarded, not interpreted.
- **Sandbox-first + production taboo.** Every run happens in fresh
  disposable sandboxes; production stores, real tokens, and live user
  data are never touched by a panel run. Teardown is confirmed and
  recorded.

## Honesty contract

The panel is a simulation instrument. Its license to inform a gate
exists only while the report says so:

- **The header marker «симуляция, не исследование»** is mandatory on
  every panel report — it goes in the report template itself, not only
  in the convener's memory.
- **A finding = the triple «quote + why + what improves it».** The
  verbatim quote (or element reference) from the run, why it is a
  barrier in the persona's terms, and what would improve it — phrased
  as the user's expected outcome. A finding without the triple is an
  anecdote: it does not enter the defect table, it does not reach a
  backlog.
- **The report separates facts / hypotheses / «не ломать» anchors.**
  Structural defects (repeated by ≥2 profiles — the threshold lives in
  the `target-user-group` contract) are separated from single-profile
  hypotheses; the «не ломать» list (what works and must survive the fix
  wave) is not decoration — it is the panel's second product.
- **P0 = a stop class, not a frequency.** P0 means the barrier class
  halts the run for that profile (cannot complete the key action, or
  walks away) — one profile's halt is a P0 candidate; two profiles'
  mild annoyance is not.
- **Evidence tag on escape.** A finding that leaves the report (a board
  card, an issue, a spec line, a handoff) carries the evidence tag
  «панель-симуляция» — so no downstream reader mistakes a simulated
  barrier for observed user behavior.
- **Banned phrasings:** percentages on n («67% пользователей»), cross-run
  trend comparisons («в этом прогоне больше, чем в том» — runs are not
  comparable as trends), and «пользователи хотят X». The only legal
  predictive form: **«симулятор профиля X предсказывает барьер Y»**.

## Hypothesis registry

Single-profile findings do not die and do not become facts — they enter
the hypothesis registry:

1. The orchestrator submits a registry-row DRAFT per unique finding.
2. **Analytics gates the registry** — the Analytics Lead owns the rows:
   a hypothesis enters only in the form **«гипотеза → предсказанное
   наблюдение → условие опровержения → статус/цикл»**. A row without a
   predicted observation and a refutation condition is not a hypothesis,
   it is a vibe — rejected at the gate.
3. The prediction is included in the **preregistration of the next
   panel run** on the same artifact (that is where it gets tested).
4. Lifecycle: confirmed (the prediction reproduces, ≥2 of 3) → it
   graduates to a **structural defect**; refuted → dies immediately
   (a refutation is a result, not a failure); unverified for **2
   cycles** → dies without fault (the artifact moved on).

## Acceptance — two tracks

Panel findings are accepted by their CLASS, each with its own gate
owner — never as one undifferentiated list:

| Finding class | Track | Gate owner |
|---|---|---|
| Structural defect (≥2 of 3) | defect registry → product backlog | Analytics gates the registry; the product line gates the backlog; P0 / go-no-go verdicts = owner/PM |
| doc-fix (documentation gap) | straight documentation line | tech-writer |
| feature-ask | hypothesis track (registry, see above) | Analytics |
| «не ломать» anchor | lands as a contract line / test oracle of the product | tech-lead |

The «не ломать» anchors are binding: an anchor («the machine-readable
minimum on which automation rests — do not break») must land as an
explicit contract line or a test oracle, so the fix wave cannot
silently erase what the panel confirmed as working.

## Limits

- The panel **complements engineering review; it does not replace it.**
  Expert-confirmed correctness and layperson comprehension are
  different axes — the first live run confirmed the expert contract as
  exemplary while the layperson leg stopped at the same message.
- The panel does **not validate performance, security, or correctness**
  — those are engineering lanes.
- Findings are **hypotheses about real users until real users say
  otherwise.** Real users gate the release; the panel gates nothing by
  itself — it feeds gate-owners with evidence.
- n ≤ 3: **no statistics.** The ≥2-of-3 threshold is deduplication
  across profiles, not a significance test. Percentages are banned
  (see the honesty contract).

## Revision triggers (for this canon)

This instruction is revised when any of these fires:

1. **Panel run №2 in a different domain** — the domain matrix, leg
   types, or stand contract may need amendments from the second live
   data point.
2. **First contact with real users** — a systematic divergence between
   panel predictions and observed user behavior = a revision of the
   markers and the profile overlays (the honesty contract gets re-audited
   first).
3. **Post-release feedback contradicts a panel verdict** — the verdict,
   not the feedback, goes under review.
4. **A run costs more than 2× its estimate** — the cost model (leg
   types, relay usage, tape compaction) is revised before the next run.

## Neutrality boundary

Panel reports are **team-local gate artifacts with role traceability** —
they name profiles, legs, the relay, and gate-owners, because that is
how the evidence is weighed. The `report-forms` neutrality rule applies
ONLY if a panel document is deliberately shipped outside the team
(an external study report): then it is re-rendered under report-forms —
no internal executors or committee references, authorship «команда
проекта». A panel report is not automatically a report-forms document.

## Conflict resolution

- The ratified **gate grid (2026-09-28)** owns WHERE panels run (which
  gate, how many runs); this instruction owns HOW a run executes. On
  gate placement, the grid wins; on run mechanics, this file wins.
- The **`target-user-group` contract** owns panel assembly, dispatch
  independence, synthesis, and the report template (it already carries
  preregistration and the ≥2-profile threshold — this instruction
  references them, it does not duplicate them). On orchestrator
  mechanics, the contract wins.
- The **`user-advocate` contract** owns the member run itself (persona
  walk, evidence rule, severity scale). On member behavior, the
  advocate contract wins.
- The **`user-profile` skill** owns personas (presets, overlays, domain
  matrix). On who the members are, the skill wins.
- The **CR-049 stage-1 trigger** decides WHEN a panel first enters an
  initiative (an external user/stakeholder exists OR success metrics
  depend on their behavior); this instruction takes over after the
  trigger fires.
- **`report-forms`** governs delivered documents if a panel artifact is
  shipped outside the team (see the neutrality boundary).
- **`architectural-committee`** governs methodology disputes — a
  revision trigger firing convenes it (this canon was itself decided
  there, protocol 2026-11-05).
