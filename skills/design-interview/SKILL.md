---
name: design-interview
description: (GCW Frontend) Design intake pipeline — turn a vague brief into a grounded brief via ONE batch of questions with options and defaults, and after a rejected deliverable run an axis-diagnosis questionnaire instead of regenerating blind; maps the intake onto the owner's ЧТО/КОНТЕКСТ/СТИЛЬ/ГРАНИЦЫ/ПРИЁМКА/ЦИКЛ brief template.

user-invocable: false
---

# design-interview

Used by `GCW: UI/UX Designer` (modes `direct` and `spec`) as the design
intake layer: it produces the grounded brief that the mandatory Design
Read line (`design-direction`) consumes. For the design role this skill
is the counterpart of the generic `clarifying-questions` canon — the
generic skill keeps its max-2 budget for every other agent; when a task
is a design intake, this skill replaces that cap with the batch protocol
below (project policy, 2026-09-30). This is the process layer that
answers «why does unguided output read as slop»: the direction was
chosen before anyone asked what the client actually wanted the surface
to feel like.

## When to apply

- A brief arrives vague — «сделай красиво», «make it look premium», no
  named references, no palette expectations, no «done» criterion.
- A deliverable was rejected — the final reference is «not liked», and
  nobody can say yet which axis is wrong.
- The brief names a product/asset in the owner's prompt-template shape
  `[ЧТО]/[КОНТЕКСТ]/[СТИЛЬ]/[ГРАНИЦЫ]/[ПРИЁМКА]/[ЦИКЛ]` — then intake is
  already done; skip straight to Design Read.

## When NOT to apply

- The brief is already grounded: named references + explicit criteria —
  record the Design Read directly.
- Revision work after intake: interviews NEVER repeat on revisions —
  the answers live in the blueprint; use the axis protocol (below).
- Non-design agents' disambiguation: `clarifying-questions` and its
  max-2 canon are untouched and keep their own boundary.

## The dimension checklist (the question base, not the questions)

Nine dimensions form the base. The checklist is **in the base but does
not bind** — pick the highest-signal questions for THIS brief, do not
interrogate the client on all nine. Each dimension maps to the owner
brief-template slot it fills:

| Dimension | What to establish | Template slot |
|---|---|---|
| Audience / usage scene | who looks at it, on what device, in what moment | `[КОНТЕКСТ]` |
| Mood | 3–5 adjective anchors (e.g. «calm, dense, instrumental») | `[СТИЛЬ]` |
| References by name | what they like — and what they explicitly dislike; anti-references are signal, not noise | `[СТИЛЬ]` / `[ГРАНИЦЫ]` |
| Palette expectation | colors they already picture, or explicit freedom | `[СТИЛЬ]` |
| Density | air (gallery whitespace) vs data (cockpit) vs in between | `[КОНТЕКСТ]` / `[СТИЛЬ]` |
| Motion | how often it appears and in what tone — none / functional / expressive | `[СТИЛЬ]` / `[ЦИКЛ]` |
| Brand boundaries | what is sacred: logo, existing tokens, layout the users learned | `[ГРАНИЦЫ]` |
| Quiet constraints | a11y, regulation, platform norms — things clients do not volunteer | `[ГРАНИЦЫ]` |
| «Done» criterion | how we will agree the result is good — a checkable statement | `[ПРИЁМКА]` / `[ЦИКЛ]` |

A grounded brief, after intake, reads in the owner template shape: ЧТО
(the surface), КОНТЕКСТ (audience/scene), СТИЛЬ (mood + palette +
density + motion + refs), ГРАНИЦЫ (brand + quiet constraints + negatives),
ПРИЁМКА (the done criterion), ЦИКЛ (the acceptance loop it will run).

## Intake protocol

1. **Select** the highest-signal questions for this brief from the
   checklist. Typical 5–7; complex briefs honestly more — say so and
   batch anyway. Drip-feeding one question per turn is a defect.
2. **ONE batch**, each question plain-language with **3–4 concrete
   answer options**, every option stating its **consequence** for the
   direction, and a **recommended default** marked.
3. **Silence accepts defaults** — the pipeline never stalls waiting for
   answers. Unanswered questions resolve to their defaults, and the
   defaults get recorded in the brief's provenance.
4. **Free-text always allowed**: any option line carries «or write your
   own» in spirit — a custom answer overrides the option set.
5. **Output**: a grounded brief (in the template shape) + the Design
   Read line it feeds (`design-direction` Step 1). The brief carries
   per-answer provenance: `interview:<question #>` alongside the usual
   `brief:<quote>` / `profile:<name>` tags.

### Intake batch template

```text
Before I pick a direction, six questions — defaults apply on silence.

1. Кто будет пользоваться и где? — кто смотрит, на чём, в какой момент.
   (a) инженеры за столом — плотно, всё с клавиатуры, быстрее до приёмки;
   (b) покупатели с телефонов — крупно, фото вперёд, понятно сразу;
   (c) смешанная аудитория — прощающий дефолт.
   Рекомендация: (a) — ежедневная работа с цифрами за столом.
   Дефолт при молчании: (a).

2–4. Настроение, референсы (антиреф → ГРАНИЦЫ), палитра — same block
   shape; defaults stand: calm/instrumental · no refs · pick for me.

5. Насколько плотным делать экран? Плотность — сколько воздуха на
   экране: «воздушно» (много пустого места, как в галерее) или «данные»
   (всё видно сразу, как в кокпите).
   (a) воздушно — красиво, но данных на экране помещается меньше;
   (b) данные — всё перед глазами, но дольше искать нужное;
   (c) смешанно — плотно в таблицах, воздух вокруг заголовков.
   Рекомендация: (b) — это рабочий дашборд расходов, объём растёт.
   Дефолт при молчании: (b).

6. Что считаем «готово»? — same block shape; default stands:
   checklist pass + owner eyeball.
Anything else → write it under any question; it overrides the options.
```

### Intake package format (normative)

Owner meta-feedback (2026-10-01 pilot): the batch arrived as one crammed
run-on wall — unreadable, options under-explained, no recommendation.
Binding on every emitted intake question:

1. **One question = one visual block**: numbered heading + one-line
   essence; options on their own lines — never a run-on list.
2. **Two labeled lines close every question, verbatim**:
   «Рекомендация: <option> — <one-sentence why>» (professional opinion
   with reasoning) and «Дефолт при молчании: <option>» (silence contract).
3. **Options are consequences in owner language** — «быстрее до приёмки,
   но только один раздел», not bare labels like «(a) mixed».
4. **A domain term gets one plain sentence BEFORE the options** —
   плотность (сколько воздуха на экране против данных), диалы, variance:
   the reader must not need design vocabulary to answer.
5. Grounding-by-name stays (checklist above) — this governs the package
   format only, not the question base.

## Revision protocol — when the deliverable is rejected

For the «итоговый референс не понравился» class of feedback. Never
regenerate blind, never re-interview from zero.

1. **Diagnose the axis first.** Ask what exactly feels wrong, per axes:
   палитра / шрифты / настроение / плотность / компоновка / движение /
   imagery / микро-текст. Offer the axis list as options — clients say
   «не нравится» long before they can say «the density is wrong».
2. **On the named axis, offer 2–3 concrete candidate directions**
   with mini-descriptions (e.g. «A: drop accent count, keep hue —
   quieter, closer to [anchor]»; «B: invert surface, keep accents —
   darker, more instrument-like»). Never «here is v2» without options;
   never a full redesign when one axis was named.
3. **Partial-edit discipline**: change the named axis, **preserve the
   rest explicitly** — the reply names what stays untouched so the
   change does not ripple (same discipline as redesign-preserve).
4. **Mode detection before acting**: «поправить / tweak» →
   `redesign-protocol` mode `redesign-preserve`; «переделать / redo» →
   `redesign-overhaul`. When the client does not say which —
   redesign-protocol's one-question rule applies (default: preserve).
5. **Record every accepted change as a blueprint delta** with
   provenance — the MASTER+page-overrides precedent
   (`design-blueprint` §Variants and persistence): prior decisions are
   kept or explicitly superseded with a note, never silently
   overwritten.
6. **No interviews on revisions.** The intake answers are already in
   the blueprint; the axis questionnaire is different in nature — it
   asks about the deliverable, not the client.

### Revision batch template

```text
What feels wrong — pick any (or write free-form):
1) палитра  2) шрифты  3) настроение  4) плотность
5) компоновка  6) движение  7) imagery  8) микро-текст
On your named axis, two candidates:
A) <change + mini-description + what it preserves>
B) <change + mini-description + what it preserves>
Everything outside <axis> stays as-is.
```

### Delta record format

```yaml
delta:
  revision_cycle: 2
  axis: palette            # exactly one named axis per cycle
  supersede: "accent terracotta → graphite signal"  # old → new
  preserved: "layout, typography, motion tiers, density"  # explicit
  provenance: interview:rev-ax-palette   # alongside brief:/profile: tags
```

## Patience ceiling (3 revision cycles)

After **3 revision cycles** on the same deliverable, stop iterating and
escalate to the owner with honest framing: «меняем направление или
продолжаем править?» — with a recommendation attached (e.g. «three
palette passes did not land; I recommend re-reading the brief's mood
line with you before a 4th attempt — direction change, not another
tweak»). Spinning the same axis a 4th time is a defect, not patience.

## Procedure

1. Classify the brief: grounded / vague / rejected-deliverable.
2. Vague → run the intake batch (template above), select 5–7 checklist
   questions, defaults marked; map answers onto
   ЧТО/КОНТЕКСТ/СТИЛЬ/ГРАНИЦЫ/ПРИЁМКА/ЦИКЛ; emit grounded brief +
   Design Read input.
3. Rejected deliverable → axis diagnosis → 2–3 candidates on the named
   axis → partial edit with explicit preserves → blueprint delta with
   provenance; run `redesign-protocol` mode detection when the ask is
   «поправить» vs «переделать».
4. Count revision cycles; at 3, escalate to the owner with the honest
   framing and a recommendation.
5. Hand the grounded brief / deltas to `design-direction` (dials,
   anchors) and `design-blueprint` (formatting, MASTER persistence).

## Output

Two shapes, both copyable from the templates above: the **intake
batch** (5–7 questions with options, consequences, defaults) and the
**revision questionnaire** (axis menu + per-axis candidates +
preserves), plus the **delta record** (yaml block) for every accepted
revision. The intake's grounded brief feeds the `design-direction`
Design Read; deltas feed the blueprint's provenance ledger.

## Worked micro-example

Brief: «сделай красиво для Ledgerly — дашборд расходов» (vague).

Intake (6 questions, defaults marked; client answers Q2, Q3 free-text
«не люблю пурпур», rest silent):

1. Audience/scene → default: owner + accountant at desks, daily.
2. Mood → answered free-text: «строго, но живо».
3. Refs → anti-ref answered: «no purple/AI-purple» → записано в
   ГРАНИЦЫ. Default: no refs.
4. Palette → default: pick for me (no default purple per canon anyway).
5. Density → default: data-dense.
6. «Done» → default: checklist pass + owner eyeball.

Grounded brief: ЧТО /dashboard spend overview; КОНТЕКСТ owner+accountant,
daily desk use; СТИЛЬ «строго, но живо», data-dense, designer-picked
palette; ГРАНИЦЫ no purple (interview:Q3), brand tokens untouched;
ПРИЁМКА checklist pass + owner eyeball; ЦИКЛ generate → self-critique →
fix loop. Design Read: «Reading this as a daily-use expense dashboard
for owner+accountant, with an instrumental-energetic language, leaning
toward the Linear archetype with one warm accent» — dials variance 5 /
motion 3 / density 8, quiet constraint none beyond a11y.

Cycle 1 delivered → «не нравится, слишком стерильно». Axis diagnosis →
client picks «настроение + micro-text». Candidates: A) warmer neutrals +
friendlier empty-state copy (preserves palette count, layout); B) keep
surfaces, rewrite all microcopy in first person (preserves everything
else). Client picks B. Delta: axis=micro-text+настроение(copy side),
supersede system-voice → first-person, preserved everything else,
provenance interview:rev-1. Cycle 2 delivered, accepted. Interviews:
zero repeats.

## Anti-patterns

- Question dumps with no options — pushes the thinking back onto the
  client, which is exactly the intake's job.
- Drip-feeding questions one per turn — the batch is ONE batch.
- Interrogating through all nine checklist dimensions when 4 carry all
  the signal.
- Regenerating everything after «не нравится» — diagnose the axis
  first; blind regeneration is how a direction dies and slop is born.
- Re-running intake on a revision — the answers are in the blueprint.
- A 4th cycle on the same axis — escalate at 3, honestly framed.
- Replacing `clarifying-questions` for non-design agents — this skill
  governs design intake only.