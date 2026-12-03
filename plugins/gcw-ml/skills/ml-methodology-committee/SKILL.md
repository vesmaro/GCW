---
name: ml-methodology-committee
description: "(GCW) Convene the ML Methodology Committee (MLC) for the current project. User-invocable — call on one of the five fixed triggers: new/changed eval surface, metric or tolerance, data recipe, pregate/methodology, or the mandatory post-mortem after every REJECT/ABORT gate outcome. Verdicts are canon for ML lines (ML-STD series)."
user-invocable: true
argument-hint: "[trigger + topic — e.g. 'trigger 2: recall tolerance for the reranker pregate']"
---

# ML Methodology Committee — convene

Convene the ML Methodology Committee (MLC) to review an ML methodology,
data, test, or metric change for the current project (or a project the
user specifies). The MLC is the supreme ML-direction council: its
verdicts are canon for ML lines, binding on all future ML pregates and
builds through the ML-STD series.

The always-loaded instruction `ml-methodology-committee.instructions.md`
defines the committee, the five triggers, participants, domain chairing,
powers and their boundary, artefacts, and vesma tagging. This skill is
the **invocation trigger** — it handles project detection, trigger
verification, member convening with position-first prompts, the written
fast-lane round, and three-artifact recording (protocol + ML-STD +
vesma).

## Style governing

All MLC output — protocol, ML-STD, user-facing report — follows
`response-style.instructions.md` and `communication-language.instructions.md`.
Conclusion-first, position-first, verb-led cells, one language per row,
no per-token EN/RU mixing, acronym legends on first use. The MLC is NOT
exempt from the response-style rules. If a member's position violates
these rules, the chair requests a rewrite before accepting it.

## Prerequisites

This skill requires an **orchestrator-capable agent** — one with the
`agent` tool so it can invoke the three members as subagents. Best
invoked from `GCW: Tech Lead` (the standing chair) or another senior
acting as convener. If the current agent lacks the `agent` tool, tell
the user to switch to Tech Lead first and re-invoke the skill there.

## When to use

- User says «нужен ML-комитет», "convene the ML committee",
  "MLC review" — deploy without asking why.
- A senior identifies that one of the five triggers fired — verify
  against the trigger table in `ml-methodology-committee.instructions.md`:

  | # | Trigger | Verdict before… |
  | --- | --- | --- |
  | 1 | New/changed eval surface (holdout, probe set, exam) | First use |
  | 2 | New/changed metric or tolerance | Activation |
  | 3 | New/changed data recipe (taxonomy, quotas, generators) | First build |
  | 4 | New/changed pregate or methodology | Activation |
  | 5 | Post-mortem after EVERY REJECT/ABORT gate outcome | Next attempt |

## When NOT to use

- **No trigger fired** — this is the anti-bureaucracy gate. Route to the
  owning senior; do not convene "for consultation".
- System architecture, engineering shape, runtime, security or
  competence boundaries — that is the Architectural Committee
  (`architectural-committee` skill). For architecture ∩ methodology
  boundary cases, convene the ArchCom and add cross written
  participation per the instruction's "Relationship to the
  Architectural Committee" section.
- **Instrumental fixes** that bring execution back to an
  already-ratified recipe (defective runner, truncated generator,
  empty-population bug) — legal without the committee; fix and record,
  no MLC review. If the fix changes WHAT the recipe prescribes, it is a
  methodology change — trigger 2/3/4 applies.
- An activated pregate or owner-ratified threshold needs changing —
  that is annulment + owner addendum; the MLC prepares the case, the
  owner ratifies. Never rewrite retroactively.

## Inputs

- **Project** (optional) — defaults to the current workspace project.
- **Trigger** (required) — which of the five fired; the session is
  invalid without it.
- **Materials** (required) — the spec / recipe / gate config / gate log
  under review, or post-mortem data for trigger 5.
- **Proposed standard** (optional) — a draft ML-STD or change proposal,
  if the submitter has one.

## Procedure

1. **Identify project** — from the workspace folder name, or as
   user-specified. Call `vesma_recall_context(project=<project>)` for
   current state.

2. **Verify the trigger** — match the request against the five-trigger
   table. If none matches, STOP: report which trigger table row was
   checked, decline the convening, and route to the owning senior. The
   trigger number is recorded in the protocol — a session without a
   trigger is invalid.

3. **Check prior decisions and standards** — search before re-deciding:

   ```text
   vesma_search(query="<topic>", tags=["mlc", "project:<slug>"])
   ```

   Also check the project's `docs/ml/standards/ML-STD-*` series for a
   settled standard covering the topic. If a prior verdict or standard
   exists, surface it: "Decided on <date> by ML-STD-NNNN; changing it =
   annulment + owner addendum, not a rewrite."

4. **Determine the domain chair** — Neural Architect chairs
   model/methodology/metrics items; Dataset Engineer chairs
   data/tests/datasets items. The domain chair's position anchors the
   discussion; it does not decide alone.

5. **Convene members** — invoke `GCW: Neural Architect`,
   `GCW: Dataset Engineer`, `GCW: ML Engineer` via the `agent` tool.
   Each receives:

   - The materials and the trigger number.
   - Their role and (if applicable) domain-chair duty.
   - **Position-first instruction (mandatory):** "State your position
     FIRST as `**Позиция:** одобрить | одобрить с условиями |
     отклонить — <one-sentence headline>`. Justify SECOND. No heading
     or three paragraphs before the position."
   - **Style guardrails (mandatory):** "Follow
     `response-style.instructions.md` and
     `communication-language.instructions.md`. Verb-led cells, one
     language per row, no telegram-style, acronym legend for any codes."

6. **Written fast-lane round** — collect all three positions inside the
   timebox (default 4 working hours; the chair may tighten for
   gate-blocking items — hours, not days). Quorum: all three positions
   mandatory; "no objection" is a valid position. If a member misses
   the timebox, the chair re-invokes once; a second miss is recorded in
   the protocol as an absence and the session proceeds only if the
   absent member is not the domain chair.

7. **Challenge round** — share the positions; each member may critique
   the others in writing within the same timebox. The domain chair
   answers critiques in their domain first. Dissent is recorded
   verbatim, never paraphrased away.

8. **Assemble only on disagreement** — if positions diverge after the
   written round, convene a synchronous session limited to the disputed
   point. Do not assemble for agreement confirmation.

9. **Decide** — the chair (Tech Lead) calls the verdict:
   `одобрить` / `одобрить с условиями` / `отклонить` /
   `эскалация владельцу`. The domain chair of the disputed domain must
   be in the majority or explicitly record minority dissent. Unresolved
   disputes go to the owner with both positions verbatim — surfaced,
   not hidden.

10. **Record** — three artifacts, in this order:

    a. **Protocol** (team-local, never committed):
       `~/.gcw/ml-committee/YYYY-MM-DD-<topic-slug>.md`, using the
       "Protocol template (Russian)" section below. Conclusion-first,
       position-first per member, trigger named, dissent verbatim.
    b. **ML-STD** (committed to the project repo,
       `docs/ml/standards/ML-STD-NNNN-<topic-slug>.md`) — produce on
       triggers 1–4 when the verdict creates or changes a standard.
       Reserve the number against the project's existing series first
       (parallel-session collision rule). The domain chair authors it;
       the committee chair confirms the file exists before closing the
       session. Owner ratification is recorded as an addendum section
       in the document. Skip for plain accept/reject verdicts.
    c. **Vesma entry**:

       ```text
       vesma_add(
         content="<verdict + rationale + alternatives rejected + ML-STD number>",
         tags=[
           "project:<slug>",
           "agent:<slug>",
           "vesma:decision",
           "mlc"
         ]
       )
       ```

       Post-mortems (trigger 5) add `vesma:learning` so the failure
       class is searchable. Open items use `vesma:open-question` with
       revisit triggers.

11. **Update index** — append one line to
    `~/.gcw/ml-committee/index.md`:

    ```text
    YYYY-MM-DD | trigger <N> | <topic> | <verdict> | YYYY-MM-DD-<topic-slug>.md | <ML-STD number or ->
    ```

## Output

The convening agent's response to the user MUST use the visual layout
from `response-style.instructions.md`:

```markdown
## ✅ Решение ML-комитета

- <глагольная фраза: что решено, по какому триггеру>
- <глагольная фраза: ключевой методологический выбор>
- <глагольная фраза: канонизированный ML-STD или принятый остаточный риск>

## ⏳ Нужно от тебя

> **1. <короткое имя решения>**
> <один абзац: суть решения, зачем, какие варианты.>
>
> - **(a)** <вариант A — одной строкой>
> - **(b)** <вариант B — одной строкой>
>
> *Рекомендую (a|b), потому что <одна причина>.*

## 🎯 Следующий шаг

<одно предложение: кто что делает дальше — владелец внедрения,
ратификация ML-STD владельцем, следующая попытка артефакта>

---

### 📌 Итог

> **Решение:**
> <одно предложение — что решено и итоговое состояние>.
>
> **Почему:**
> <2–4 коротких пункта — обоснование и принятый компромисс>.
>
> **Предположил:**
> <пункты — выбранные по умолчанию значения>.
>
> **Блокирует production:**
> <пункты — открытые вопросы, ожидание ратификации, повторная попытка>.
```

### Output rules

- **Conclusion-first.** `## ✅ Решение ML-комитета` is the first
  section — no agenda, no participants list before it.
- **Verb-led bullets.** Every decision bullet starts with a verb
  (утвердил, отклонил, канонизировал, эскалировал).
- **Trigger named.** The response names the trigger number — the
  anti-bureaucracy gate stays auditable in user-facing output too.
- **One decision per blockquote.** Each «Нужно от тебя» item is its own
  `>` block with `(a)`/`(b)` options and an italic recommendation.
- **Acronym legend.** Define P0/P1, S/M/L, and any ML codes once.
- **Ratification status explicit.** If an ML-STD was produced, name the
  file and state whether owner ratification is pending — pending
  ratification goes in «Блокирует production».

## Anti-patterns

- Do NOT convene without a trigger — the anti-bureaucracy gate makes
  trigger-free sessions invalid, not "informal".
- Do NOT rewrite an activated pregate or a ratified threshold/formula —
  change = annulment + owner addendum, always.
- Do NOT classify a prescription-changing fix as "instrumental" — the
  instrumental lane changes HOW a ratified recipe executes, never WHAT
  it prescribes.
- Do NOT skip the post-mortem after a REJECT/ABORT gate outcome — "the
  cause was obvious" is not an exemption; trigger 5 has no exceptions.
- Do NOT decide with a missing member position — quorum is all three
  written positions; an absent domain chair invalidates the verdict.
- Do NOT hide a dispute — record both positions verbatim and escalate
  to the owner; silent compromises are forbidden.
- Do NOT edit a ratified ML-STD in place — supersede it with a new
  numbered document.
- Do NOT commit protocols to the repo — they are team-local
  (`~/.gcw/ml-committee/`).
- Do NOT let a position bury its headline — reject positions that do
  not open with `**Позиция:**` and request a rewrite.

## Protocol template (Russian)

Conclusion-first: the verdict opens the file. The trigger number is
mandatory — a protocol without it is invalid.

```markdown
# ML-комитет — YYYY-MM-DD — <topic>

## Решение

<один абзац: одобрить / одобрить с условиями / отклонить / эскалация
владельцу + обоснование одним предложением>
<если создан стандарт: номер ML-STD и статус ратификации>
<если эскалация: обе позиции дословно и что требуется от владельца>

## Триггер

<номер триггера 1–5 + что изменилось/произошло + дедлайн из таблицы>

## Участники

- <имя агента> — роль (председатель / домен-председатель / член)
- <имя агента> — роль

## Материалы

<спека / рецепт / конфиг прега / лог гейта — что рассматривалось>

## Позиции участников

### <имя участника>

**Позиция:** одобрить | одобрить с условиями | отклонить — <заголовок одним предложением>

<обоснование, с конкретными примерами и отвергнутыми альтернативами>

### <имя участника>

**Позиция:** <позиция> — <заголовок>

<обоснование>

## Фаза критики

<письменная критика позиций. Особое мнение фиксируется дословно,
не замалчивается.>

## Альтернативы отвергнуты

- <альтернатива>: <причина отказа — из фазы критики>

## Следующие шаги

- <действия, с владельцем и приоритетом; ратификация ML-STD владельцем — если применимо>

## Vesma-ссылка

- vesma_add id: <id>
- tags: ["project:<slug>", "agent:<slug>", "vesma:decision", "mlc"]
- ML-STD: docs/ml/standards/ML-STD-NNNN-<topic-slug>.md (если создан)
```

## Post-mortem protocol template (Russian) — trigger 5

Every REJECT/ABORT gate outcome produces this record before the next
attempt. The failure-class field is what makes the fifth trigger pay
off: classes feed future standards.

```markdown
# ML-комитет — пост-мортем — YYYY-MM-DD — <artifact, попытка N>

## Решение

<один абзац: класс отказа, инструментальный фикс или изменение
методологии, что канонизируется>

## Триггер

5 — пост-мортем после REJECT/ABORT гейта <название гейта>

## Хроника отказа

<что ожидалось → что произошло → когда обнаружено, с числами>

## Класс отказа

<инструментальный (раннер/генератор/сэмплер — исполнение) или
методологический (рецепт/метрика/допуск — предписание)>

## Разбор

### Виновная поверхность

<компонент/рецепт/метрика + как дефект проявился>

### Инструментальный фикс (если применим)

<что починено, почему это исполнение, а не предписание —
прецедентная рамка: раннер-дефект rev1n, урезанный генератор проб g1b>

### Предлагаемая канонизация (если применим)

<какой стандарт предотвращает повторение класса: ML-STD-NNNN или
предложение нового — с формулировкой правила>

## Следующие шаги

- <владелец + действие + приоритет; следующая попытка артефакта — после чего разрешена>

## Vesma-ссылка

- vesma_add id: <id>
- tags: ["project:<slug>", "agent:<slug>", "vesma:decision", "vesma:learning", "mlc"]
```

## ML-STD template (Russian)

The canonized standard — numbered, immutable after ratification,
superseded (never edited) on change. Dense, checkable rules; every
threshold carries its measured noise floor.

```markdown
# ML-STD-NNNN — <topic>

**Дата:** YYYY-MM-DD
**Статус:** draft → approved (MLC) → ratified (владелец, дата)
**Надсмоторный домен:** модель/методологии/метрики (NA) | данные/тесты/датасеты (DE)
**Протокол:** ~/.gcw/ml-committee/YYYY-MM-DD-<topic-slug>.md

## 1. Что стандартизируется

<один абзац: область действия стандарта, на какие преги/сборки распространяется>

## 2. Правила (проверяемые)

| # | Правило | Как проверить | Значение/допуск | Шумовой пол допуска |
|---|---|---|---|---|
| 1 | <правило> | <метод замера> | <число/условие> | <замер на исторических корпусах, дата> |

## 3. Термины и легенда

<каждый код и термин с аббревиатурой — раскрыть при первом использовании>

## 4. Альтернативы отвергнуты

- <альтернатива>: <причина — из протокола, включая дословное особое мнение>

## 5. Аддендум ратификации (владелец)

> Ратифицировано владельцем: YYYY-MM-DD. <Комментарий владельца или
> условия ратификации. Стандарт обязателен с этой даты.>

## 6. История

| Дата | Событие | Документ |
|---|---|---|
| YYYY-MM-DD | Создан (MLC, протокол <path>) | ML-STD-NNNN |
| YYYY-MM-DD | Заменён | ML-STD-MMMM (если применимо) |
```

## See also

- `ml-methodology-committee.instructions.md` — always-loaded charter:
  triggers, participants, domain chairing, powers and their boundary,
  ML-STD canonization form, ArchCom demarcation.
- `architectural-committee` skill (in `gcw-concierge`) — the
  architecture-side committee; boundary cases use cross written
  participation between the two.
- `ml-engineering.instructions.md` — the standing ML gates (data-QA
  before training, eval before serving) whose standards the MLC governs.
- `cascade-review.instructions.md` — code-facing review protocol;
  composes with (does not substitute) MLC review.
- `response-style.instructions.md` / `communication-language.instructions.md`
  — output shape and language rules.
