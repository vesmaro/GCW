---
applyTo: '**'
description: Project-init pipeline — a new owner-voiced idea runs five stages (intake card → concept → clarification/ratification → spec → decomposition) with per-stage owner-question filters, a five-condition fast path, a visible kill-path and a delta-mode re-entry; the ratified core it produces is the named handover artifact that spec-wave consumes; NOT for spec waves over an existing ratified core, micro-tasks, or implementation waves
---

# Project-Init Pipeline (idea → ratified core → spec)

> **RU:** Конвейер «идея → ТЗ»: новая озвученная владельцем идея проходит пять
> стадий — intake-карточка → концепция → уточнение/ратификация → ТЗ →
> декомпозиция — с фильтром вопросов владельцу на каждой стадии, быстрым
> путём 0→3 по проверяемому правилу, видимым кладбищем убитых идей и
> ре-ентри через дельту. Канонизировано архкомом 2026-11-04 (пара со
> spec-wave: конвейер производит «ратифицированное ядро», spec-wave его
> потребляет). Санкция владельца 2026-11-04 (задача GCW-004).

## Applies to

The pipeline runs when **the owner voices a new idea, project, or
initiative** in any project. The stages are domain-neutral — they apply to
software products, to systems, and to intangible deliverables (processes,
documents, org changes); the stage-1 trigger refers to «an external user or
stakeholder exists», not to any product surface. The team runs the pipeline;
the owner is a source of words and decisions, never a form-filler.

**Not for:**

- **Specification/design waves over an existing ratified core** —
  `spec-wave-methodology` (registry CR-048) owns those. The seam is
  bilateral and named: the **ratified core is a named handover artifact,
  not a vibe** — all three parts, or the pipeline does not pass stage 2:
  (1) the owner-answers form; (2) the owner-approved MVP cut; (3) the
  module map with the work-package breakdown. The init pipeline PRODUCES
  the core; the spec wave CONSUMES it (its stations 3–4 are satisfied by
  those artifacts; station 4 runs in delta mode). A wave started without
  a core routes here; a pipeline that has not ratified the core must not
  start writing specs.
- **Micro-tasks and single-slice changes** — no stages, no cards.
- **Implementation waves** — they run under the review process (and
  cascade-review for critical nodes); the pipeline ends where
  decomposition hands work packages to the board.

## Question filter (per stage)

Owner questions are a budget, not a flow. The per-stage budgets:

| Stage | Owner questions | Admissible question |
|---|---|---|
| 0 Idea | **zero** — the team classifies itself | none |
| 1 Concept | **≤2** | owner-only domains only: money/infrastructure, positioning/narrative, licensing/monetization |
| 2 Clarification | **blocking minimum** | changes scope/money/external obligations OR two equal variants with no team tie-breaker; each with a recommendation and the price of error |
| 3 Spec | **zero** | open points go to the spec's open-points register, not to the owner |
| 4 Decomposition | zero | engineering sequencing is the Tech Lead's authority |

**The cap:** more than 5 open questions accumulated at the stage-2 gate is
a concept defect — the concept failed to make decisions the team was
mandated to make. Send it back to stage 1; do not forward the heap to the
owner.

## The five stages

Run the stages in order. Every stage produces a named artifact and ends in
a gate; the pipeline is not done while an artifact is missing or a gate is
unrecorded.

1. **Stage 0 — Idea.** The team fills a ~5-field intake card **from the
   owner's words** (the owner fills no forms — the card template is below):
   the problem in one sentence, who hurts, the JTBD progress it serves, the
   success signal, the main hypothesis with its risks. A full Lean Canvas
   is a stage-1 tool of the full path only — its cost must never sit before
   the first gate. The team's FIRST response to the idea is the card back
   plus one classification line («классифицировали: путь X, вердикт go,
   начали Y») — not a lecture about the process. **Gate G0** = go /
   needs-clarification / kill; the verdict is prepared by the team. A kill
   of the owner's own idea is confirmed by the owner before it is recorded;
   go of a small initiative is executed by the team without re-asking;
   needs-clarification returns the blocking-minimum questions in the same
   dialogue, never as a form dropped on the owner later.

2. **Stage 1 — Concept.** The concept artifact is a PR-FAQ plus a mandatory
   «top-3 failure reasons» block plus a draft MVP cut (the backbone plus
   horizontal slices — what gates the MVP, what gates later waves).
   Product Architect owns the stage; PM co-authors the narrative and scope.
   **Target-group panel trigger:** an external user/stakeholder exists OR
   success metrics depend on their behavior → discovery evidence is
   gathered BEFORE the stage-1 gate passes; the panel itself runs before
   the release gate of the real product, and its findings feed the spec at
   stage 3. When the trigger fires, the panel run executes per
   `user-panel-methodology` (registry CR-050). Internal tools take the
   owner JTBD interview instead — one profile is the acceptable minimum.
   Questions to the owner: ≤2, and only owner-only domains. **Gate G1** =
   the concept is approved (concept artifact +, when the trigger fired,
   the discovery evidence).

3. **Stage 2 — Clarification/ratification.** The owner-directed points of
   stages 0–1 consolidate into ONE question artifact in the spec-wave
   station-3 shape: a full checklist AND an explicitly named blocking
   minimum, every question with a recommendation and the price of error,
   filtered by the admissibility rule above. PM owns the form's content
   and the dialogue with the owner; the Tech Lead owns the gate mechanics.
   **RFC track — optional by trigger:** the pipeline convenes an RFC only
   when the initiative changes canon, architecture, or a cross-project
   contract; an engineering RFC is authored by tech-writer, a canon RFC by
   agent-architect/archcom; the fast path bypasses the RFC track entirely.
   **Gate G2 = ratification of the core:** the handover artifact — owner
   answers + owner-approved MVP cut + module map — is assembled and
   approved. With the core ratified and the full path chosen, the pipeline
   hands over to `spec-wave-methodology` (CR-048).

4. **Stage 3 — Spec.** With a ratified core and a justified full spec, the
   spec-wave sequence runs — its stations 3–4 are satisfied by the init
   artifacts, and its station 4 (committee analysis) runs in delta mode.
   The spec skeleton follows **GOST 34.602-2020 discipline**: the 10
   mandatory sections of the standard, none dropped — a section with no
   requirements for this initiative is kept with an explicit «требования
   не предъявляются» line — plus the non-goals and considered-alternatives
   blocks. The GOST requirement-quality criteria (single meaning /
   consistency / feasibility / verifiability / unambiguity) are the
   checklist of the spec gate. Functional acceptance criteria are written
   in **EARS** — English keywords WHEN/WHILE/IF/WHERE with the verb
   «ДОЛЖНА»; non-functional criteria fall back to the GOST quality
   criteria. The EARS form and the GOST mapping appendix live in tpl-spec
   (skill `report-forms`). An **external RF-client contour** renders the
   full 34.602-2020 form (the mapping appendix makes the render mechanical;
   a software product takes the 19.201-78 mini-form; a separate template waits
   for lazy canonization — created after the first real external RF spec).
   Internal specs use tpl-spec without the GOST frame.

5. **Stage 4 — Decomposition.** Design → tasks → the task board
   (`gcw-task-manager`); the Tech Lead owns the stage. **Spec↔tasks
   convergence** (domain-neutral): every work package traces to a spec
   requirement, and every in-scope requirement lands in a work package or
   carries an explicit deferral — a requirement with no package and a
   package with no requirement are both decomposition defects.

## Fast path (0→3)

A small initiative skips stages 1–2 and goes straight from G0 to stage 3
when **ALL five conditions hold at once**:

1. ≤1 user-visible surface;
2. ≤2 open questions that block the design;
3. no new external contract;
4. reversible — revert without data migrations;
5. appetite ≤1 wave.

The decision logs one line — «почему малое» (which five facts held). The
fast-path spec is capped at **one page**: it does not fit = that is the
upgrade signal, not a reason to shrink the font. If the initiative outgrows
the fast path in flight, upgrading to the full path is MANDATORY — it is a
rule, not a shame; the work already done is kept, the missing stages are run.

## Stage ownership (no TBD)

| Stage | Owner | Support |
|---|---|---|
| 0 Idea | Product Manager | Analytics Lead (card quality, JTBD wording) |
| 1 Concept | Product Architect | PM (co-author of narrative and scope) |
| 2 Clarification/ratification | PM — form content and owner dialogue | Tech Lead — gate mechanics |
| 3 Spec | Tech Lead (chairs the spec wave) | PM — goals/non-goals/metrics sections; tech-writer — external GOST render; QA lane — EARS audit |
| 4 Decomposition | Tech Lead | task-manager (board) |

RFC authoring follows the trigger: engineering RFC — tech-writer; canon RFC
— agent-architect/archcom. Instruction text owner: agent-architect (canon);
methodology content owner: Product Manager (the product process).

## Kill-path and re-entry

- **Kill-path.** A killed or deferred idea is registered on the task board
  with the reason — a visible graveyard, not a silent drop (the Rust-RFC
  precedent: rejected work stays findable). The owner confirms a kill of
  his own idea; team-internal kills (of a variant, a slice) are recorded by
  the team.
- **Re-entry.** A spec defect found during implementation re-opens a DELTA
  through stages 2–3 (delta mode — the affected questions and spec sections
  only), never a full pipeline re-run; this is the anti-drift guard: an
  in-flight initiative is not re-concepted because a section had a hole.

## The artifact serves the gate

Every mandatory artifact traces to the gate that consumes it: intake card →
G0; concept + discovery evidence → G1; question form → owner answers → G2;
ratified core → spec wave; work packages → board. **An artifact with no
consuming gate is cut** — the pipeline accumulates no ceremony for its own
sake. The paired anti-pattern, «ТЗ ради ТЗ» (a spec for the spec's sake),
has two named symptoms: more than half of the GOST sections marked
«требования не предъявляются» in a small/fast-path initiative, and a
concept edited after implementation started — both mean the pipeline ran
ahead of the decision it serves.

## Health metrics (the methodology is healthy when…)

1. The share of initiatives reaching stage 3 **without repeated owner
   questions** (a repeated question = a seam defect between the stages).
2. The time from idea to a recorded go/kill verdict.

Both are counted from the board as the methodology is used — they are
diagnostics, not automatic gates; a number nobody counted is not a failure,
a pipeline nobody ran is.

## Standards links

- **Plain language** — the 13-rule checklist in skill `docs-style-guide`;
  enforced through the document acceptance checklist of the `report-forms`
  canon (the point consolidated documents already pass), not by a linter
  (no lint infrastructure until the first real use — CR-046 boundary).
- **Diátaxis type test** — skill = how-to, registry = reference,
  methodology (this instruction) = explanation, onboarding = tutorial;
  reports, ADRs and gate artifacts sit outside the four types.
- **ISO 24495-1** — «found / understood / used» is the gate for
  USER-FACING documentation (a reader test), not for internal canon.
- **Rules as data** (S1000D principle) — machine-checkable gates and
  invariants are welcome; the boundary is CR-046: a rule is translated
  into data only after its own FAIL with cause 4 (nothing checks it).
- **GOST 34.602-2020 / 19.201-78** — spec discipline per stage 3; the
  mapping appendix in tpl-spec keeps the full render mechanical.

## Document templates (Russian, neutral)

Template blocks below are **deliverable-facing** and follow the document
neutrality rule of `report-forms`: no internal executors, roles, or
committees — authorship reads «команда проекта», the addressee is
«руководитель». The WORKING files (gate verdicts, board notes) may carry
role traceability; delivered documents do not (see «Neutrality boundary»).

### Intake card template (Russian, stage 0)

```text
Intake-карточка — <рабочее название идеи>, <дата>
Заполнено командой проекта со слов руководителя.

Проблема (одно предложение): <что сейчас не работает и для кого>
У кого болит: <кто носитель боли; внешний пользователь или внутренний>
JTBD-прогресс: <какой прогресс в жизни/работе носителя боли даёт решение>
Признак успеха: <наблюдаемое изменение, по которому признаем успех>
Главная гипотеза и риски: <предположение + что может его убить>

Классифицировали: путь <полный/быстрый>, вердикт <go / needs-clarification / kill>,
начали <что именно>. Вопросы (только needs-clarification): <блокирующий минимум>
```

### PR-FAQ skeleton with failure reasons (Russian, stage 1)

```text
PR-FAQ — <название>, <дата>

Пресс-релиз (будущее): <что вышло, для кого, какую боль закрыло — 3–5 предложений>
FAQ: <5–7 вопросов, которые задаст первый читатель, с ответами>

Топ-3 причины провала:
1. <причина> — <как узнаём заранее / что делаем при признаках>
2. <причина> — <...>
3. <причина> — <...>

Черновик MVP-среза: backbone — <минимальный скелет, без которого нет смысла>;
горизонтальные срезы — <что наращивается после MVP, что сознательно позже>.
```

### Spec skeleton checklist — 10 sections of GOST 34.602-2020 (Russian, stage 3)

The section is kept even when this initiative has no requirements for it —
the «требования не предъявляются» line is written explicitly:

```text
Чек-лист состава ТЗ (ГОСТ 34.602-2020, 10 обязательных разделов)

| # | Раздел | Где живёт / статус |
|---|---|---|
| 1 | Общие сведения | шапка tpl-spec (название, версия, дата, статус) |
| 2 | Цели и назначение создания | разделы «Контекст и проблема», «Цели и результат»; + «НЕ-цели» |
| 3 | Характеристика объектов автоматизации | раздел «Контекст» (текущее состояние среды) / не предъявляется |
| 4 | Требования к системе | раздел «Требования» + «Интерфейсы и данные»; функциональная приёмка — EARS |
| 5 | Состав и содержание работ по созданию | раздел «План и этапы» |
| 6 | Порядок разработки системы | раздел «План и этапы» (стадии, документы, экспертиза) / не предъявляется |
| 7 | Порядок контроля и приёмки | раздел «Критерии приёмки» |
| 8 | Требования к подготовке объекта к вводу | «План и этапы» (миграции, обучение) / не предъявляется |
| 9 | Требования к документированию | раздел «Требования» (документы выпуска) / не предъявляется |
| 10 | Источники разработки | раздел «Решения и обоснования» (ссылки, протоколы) |
```

### EARS acceptance section (Russian shell, English keywords, stage 3)

```text
## Критерии приёмки (EARS)

| № | Критерий |
|---|---|
| А-1 | WHEN <событие> система ДОЛЖНА <наблюдаемая реакция с проверяемым результатом>. |
| А-2 | WHILE <состояние> система ДОЛЖНА <инвариант поведения>. |
| А-3 | IF <условие/отказ> система ДОЛЖНА <реакция на отказ>. |
| А-4 | WHERE <фича/режим включён> система ДОЛЖНА <поведение в этом режиме>. |

Нефункциональные требования — критерии качества ГОСТ (единичность,
непротиворечивость, выполнимость, проверяемость, однозначность):
<по одному предложению на требование с измеримым порогом>.
```

## Neutrality boundary

This instruction is **process canon**: like the spec-wave methodology, its
prose names roles and gates — that is how the pipeline is executed. Every
**document artifact of a pipeline run** is governed separately: the intake
card delivered back to the owner, the PR-FAQ, the question form, the spec
documents, and any print build follow `report-forms` document neutrality —
no executor names, roles, or committee references in the delivered text;
authorship «команда проекта». Working files (gate verdicts, classification
notes, board cards) keep full traceability and stay team-local.

## Conflict resolution

- `spec-wave-methodology.instructions.md` (CR-048) governs **spec waves
  over a ratified core**; this instruction governs **how the core comes to
  exist**. The seam is the ratified-core artifact («Applies to»): the
  pipeline produces it and passes it over at G2; the wave consumes it and
  runs its stations 3–4 from it (station 4 in delta mode). A task with a
  core starts at the wave; a task without one starts here.
- `owner-idea-pipeline.instructions.md` governs **intake** — an owner idea
  voiced in dialogue goes to the board (backlog/validating) in the same
  session. This pipeline governs **processing** — the board card is where
  a pipeline run is tracked (including the kill-path registrations). The
  pipeline never replaces the board record; the board record never
  replaces the gates.
- `architectural-committee.instructions.md` governs **committee
  mechanics**. The G1 and G2 gates MAY convene the committee — when the
  concept carries a cross-cutting decision (G1) or the owner's answers
  need analysis into a module map (G2, the spec-wave station-4 mechanics).
  On convening format, the committee instruction wins.
- `report-forms.instructions.md` governs **delivered documents** (shape,
  neutrality, print); this instruction governs **which documents the
  pipeline produces and what each must contain**. On document shape,
  report-forms wins; on stage sequence and gates, this file wins.
- Implementation waves are governed by the review process (and
  cascade-review for critical nodes). When a pipeline run turns out to be
  a single implementation slice, stop the stages and execute it as one —
  do not run stage 3 ceremony over a one-page change (the fast path exists
  exactly for that case).
