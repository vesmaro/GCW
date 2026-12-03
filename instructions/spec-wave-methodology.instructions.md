---
applyTo: '**'
description: Spec-wave methodology — one specification/design wave over a ratified core runs a fixed sequence position-first working group → owner question form → archcom analysis and owner gate → TL synthesis with an open-points register → independent domain audit gate → fix slice → report-forms print; NOT for micro-tasks or implementation waves
---

# Spec-Wave Methodology (group → questions → spec)

> **RU:** Методика волны спецификации «группа → вопросы → спека»: одна волна
> рабочей группы доменных направлений закрывает и спецификацию, и вопросы
> владельцу, и независимый аудит — вместо последовательности «сначала вопрос,
> потом волна». Канонизирована по волне спецификации клиентской UI-платформы (2026-11-03/04,
> 7 разделов + 4 ADR одной волной; 8 независимых доменных аудитов поймали
> текстовые швы до утверждения). Санкция владельца 2026-11-04.

## Applies to

The Tech Lead runs this methodology when orchestrating a **specification or
design wave** that has a **ratified core**: ratified decisions (owner answers,
an architectural contract, committee protocols) already exist and the wave's
job is to turn them into a complete, auditable specification.

**The ratified core is a named handover artifact, not a vibe** — all three
parts, or the wave does not start:

1. the owner-answers form (the answered question artifact of station 3);
2. the owner-approved MVP cut;
3. the module map with the work-package breakdown (what gates MVP, what
   gates later waves).

A wave missing any part routes to the init pipeline (the initiation flow:
group → questions → analysis → spec → committee gate) — that flow produces
the core; this methodology consumes it. When the core came from the init
pipeline, spec-wave stations 3–4 are satisfied by those ratified artifacts:
station 4 (committee analysis) then runs in **delta mode** — if the owner's
answers changed nothing materially, the analysis records the confirmation
and only the affected points re-open.

**Not for:** micro-tasks and single-slice changes (no working group is
convened); implementation waves (they run under the review process and, for
critical nodes, the cascade-review protocol — a spec wave is their input,
not their substitute).

## Wave sequence

Run the stations in order. Stations 1–3 happen in one working session;
stations 4–7 follow after the owner's answers. Every station produces a
named artifact — the wave is not done while any artifact is missing.

1. **Workspace grounding.** Before convening anyone: assemble the ratified
   corpus (protocols, contracts, owner answers, code facts) and verify the
   facts used later against the actual code/documentation — a lane must never
   re-derive what is already ratified. Register the wave and its lanes on the
   task board before dispatch (registration channel named explicitly).
2. **Working group formation — position-first.** The Tech Lead chairs and
   forms domain lanes; the composition is situational (the proven example:
   product, security, system/integration, frontend, UX, SRE/deploy, QA,
   tech-writer — eight lanes for a web-console spec). Two composition rules
   bound that freedom: a domain that is in the wave's scope but NOT convened
   is named explicitly in the convening protocol with the reason — that is a
   decision, not an omission; and critical-class domains that fall into the
   wave's scope — authn/authz, the public-facing perimeter, data-boundary
   surfaces — are never dropped from the composition: the composition is
   situational, this class is mandatory. Each lane gets a short
   brief (see the brief contract below) and returns ONE file: its position
   (`**Позиция:**` headline first, rationale second, per the committee
   position-first rule), its draft spec section, and its open points. The
   chair's architecture skeleton is distributed to every lane with the brief,
   and the brief requires a «критика скелета» section — skeleton critique is
   embedded in the brief instead of a second critique round.
3. **Owner question form.** The chair consolidates all lanes' owner-directed
   points into ONE question artifact: a full checklist AND a minimal
   blocking subset named explicitly (the subset the wave cannot proceed
   without). Lanes' questions are never sent to the owner piecemeal.
4. **Committee analysis of the answers + owner gate.** The committee
   convenes on the owner's answers (per `architectural-committee`): the
   analysis produces the module map, the MVP cut, and the work-package
   breakdown (what gates MVP, what gates wave 2, what gates later waves).
   The MVP cut goes back to the owner for approval — the spec wave starts
   writing only after that approval. When the ratified core came from the
   init pipeline and already carries these artifacts, this station runs in
   delta mode (see «Applies to»).
5. **Tech Lead synthesis.** One summary document + one file per section
   (lane draft sections merged and cross-checked). The synthesis verifies
   the drafts against the ratified corpus with mechanical gates (grep-level
   invariant checks: forbidden patterns absent, ratified numbers present)
   and maintains the **open-points register** (see below) — every lane
   point resolves into a register row or dies. Ratified decisions are never
   re-opened in synthesis; a lane that contradicts the ratified core gets
   its alternative recorded, not applied.
6. **Independent committee audit — the gate.** Auditors are read-only, and
   the drafter never audits their own text. The default is one auditor per
   domain (the lane's domain, a fresh auditor each); merging several domains
   into one auditor is allowed only when ALL of the following hold: (i) the
   merged domains are orthogonal — sections that cross-reference or seam
   together never share one auditor, because the overlap of findings from
   two heads is the seam signal and one head cannot see a seam between its
   own sections; (ii) the verdict is issued per section, not as one blob;
   (iii) the merge is recorded in the wave protocol. Each auditor receives
   the summary spec, their section, the ratified corpus, and the actual
   code; verdicts are exactly **accept / accept-after-fix / reject**.
   Findings are cross-compared: the same point found by two auditors is a
   **seam signal** — the boundary between sections is under-specified even
   when each side is locally correct; seams become their own fix cluster.
   A reject verdict sends the section back to the drafting lane, not to the
   fix slice.
7. **Fix slice, then print.** Fix findings are grouped into clusters and
   applied by parallel executors (one cluster per executor, disjoint file
   sets); the synthesis gates re-run after the slice. The final document is
   assembled and printed under the `report-forms` canon: role neutralization
   of the print build, PDF text-layer check after every render. For large
   specs an explicit OPTION exists: a draft print (marked DRAFT, team-local)
   may be assembled during the wave for internal review — it is never an
   approval artifact; the owner approves only the neutralized final build.
   The wave closes with the owner approval gate on that printed result.

## Working-group brief contract

Every lane brief is short and binds the lane to the same rules (the proven
set — keep all five lines in every brief):

- The ratified core is given, not re-opened: contradicting it goes to the
  chair as an explicit dispute, never resolved silently in a draft.
- The output is ONE file (the lane's spec section + position + open points);
  naming per the wave's file convention.
- Only the Tech Lead commits; lanes write files, not commits.
- Acceptance criteria sit at the END of the lane file (what «done» means for
  this section, checkable by the auditor).
- The chair's skeleton is attached; the brief demands a critique section of
  the skeleton (factual errors found in the skeleton are wave findings, not
  lane failures — the client-platform UI spec-wave precedent caught an idempotency contract error
  this way).

## Open-points register (ID scheme)

Every lane file ends with open points; the synthesis merges them into one
register. Each point gets a stable ID (short mnemonic prefix + number) and
exactly one resolution category — a point with no category is a synthesis
defect. The categories, in working vocabulary:

| Category | Meaning | Typical example |
|---|---|---|
| Решение ТЛ | Resolved by the chair within the wave; recorded with rationale | Two lanes used different terms for one concept |
| Стыковка | Resolved by docking sections together; no new decision needed | Section A references what section B already defines |
| На волну реализации | Postponed to the implementation wave; non-blocking for the spec | Environment detail verifiable only on a live stand |
| Владельцу | A decision only the owner can make; lands in the question form or the waits block | Retention policy, external-resource approval |
| Архкому | A cross-cutting question to resolve at a committee gate | A ratified invariant needing a new surface |

The register ships inside the summary document as a table; rows move between
categories as audits land, and every movement keeps the same ID.

## Document templates (Russian, neutral)

Template blocks below are **deliverable-facing** and follow the document
neutrality rule of `report-forms`: no references to internal executors,
roles, or committees — authorship reads «команда проекта», the addressee is
«руководитель». The WORKING files (briefs, protocols, register drafts) may
carry role traceability; the delivered documents and the print build do not
(see «Neutrality boundary»).

### Lane brief template (Russian)

```text
Бриф направлению <домен> — волна спецификации <объект>, <дата>

Ратифицированное ядро (не переоткрывается): <список документов-фактов>
Скелет архитектуры команды проекта (приложен; критика обязательна): <файл>
Выход: ОДИН файл <путь> — позиция (заголовок «Позиция:» первым абзацем),
       черновик раздела спецификации, критика скелета, открытые точки.
Коммитит только консолидация; направления файлы пишут, не коммитят.
Приёмочные критерии раздела — в конце файла (проверяемы аудитором).
```

### Open-points register template (Russian)

```text
## Решения открытых точек направлений (реестр синтеза)

| ID | Точка | Решение |
|---|---|---|
| <PREFIX>-<N> | <суть точки одним предложением> | <решение с обоснованием; категория: решено в волне / закрыто стыковкой / на волну реализации / руководителю / на отдельное рассмотрение> |
```

### Owner question form template (Russian)

```text
Чеклист вопросов по <объект> — <дата>
Статус: ждёт ответов руководителя. Спецификация пишется после ответов.

Минимальный блокирующий набор: <номера вопросов, без которых волна не идёт>
Полный чеклист:
| # | Вопрос | Рекомендация команды проекта | Что блокирует |
|---|---|---|---|
| <N> | <вопрос одним предложением> | <рекомендация с обоснованием> | <что определяется ответом> |
```

## Neutrality boundary

This instruction is **process canon**: like the architectural-committee
instruction, its prose names roles and the committee — that is how the
methodology is executed. Every **document artifact of a wave** is governed
separately: the question form, the spec documents, ADR drafts, and the print
build follow `report-forms` document neutrality — no executor names, roles,
or committee references in the delivered text; authorship «команда проекта».
Working files (briefs, protocols, register drafts) keep full traceability and
are team-local, never committed to the project repository (the protocol rule
of `architectural-committee` applies). The print build neutralizes role
labels mechanically (the neutralization map is part of the print assembler)
and the neutralized build is what the owner approves.

## Station anti-patterns (lessons from the proven wave)

- **Background agents die on day rotation — gates dispatch in synchronous
  pairs.** A long-lived background agent does not survive the day-rotation
  boundary; for audit gates and other verdict-critical dispatch, use
  synchronous pairs (dispatch, wait for the verdict, record) instead of
  fire-and-forget background runs. Background execution stays fine for
  mechanical work whose loss costs a re-run, not a gate.
- **Name the registration channel explicitly.** Task-board registration has
  two channels (the memory store CLI and the YAML board file as fallback);
  a dispatch brief that does not name the channel gets the fallback silently,
  and the card can end up in a different store than the team searches. Every
  wave registration states which channel was used.
- **The station danger-scanner false-matches «system:» in headings.** A
  heading of the form «system: …» trips the command-safety scanner; write
  document headings with a dash («system — …»), not a colon.
- **`find` depth counts from the target parent.** When scoping a file search
  for wave artifacts, anchor the search root at the intended parent directory
  and compute `-maxdepth` from it — a depth computed from an arbitrary working
  directory silently misses or overreaches.
- **Print-build lessons live in `report-forms`.** The weasyprint ordered-list
  start workaround and the PDF glyph trap (hyphen glyphs extracting as control
  characters, table line breaks as `\r`) are station rules of the print canon —
  see «Станционные требования рендера» in the `report-forms` instruction and
  the station rules section of the `report-forms` skill. Do not re-derive them
  per wave; do not duplicate their details here.

## Conflict resolution

- `architectural-committee.instructions.md` governs **committee mechanics**
  (convening, position format, protocol/contract/ADR artifacts); this
  instruction governs the **wave sequence** that uses those mechanics — a
  spec wave's committee sessions (analysis, audit gate) follow the committee
  instruction, positioned inside this sequence.
- `report-forms.instructions.md` governs the **delivered documents** (the
  question form, spec print, ADRs); this instruction governs **how the wave
  produces them**. On document shape, report-forms wins; on wave sequence
  and gates, this file wins.
- `progress-reporting.instructions.md` governs **chat reports** about the
  wave (checkpoint board, waits block); the wave's document artifacts are
  out of its scope.
- Implementation waves are governed by the review process (and cascade
  review for critical nodes); if a wave turns out to be implementation
  rather than specification, stop this sequence and switch — do not run a
  spec-wave audit gate over code changes.
- A wave with NO ratified core is a product-initiation flow; this
  methodology assumes the owner gate of station 4 has ratified material to
  verify against — without it, convene the committee first.
