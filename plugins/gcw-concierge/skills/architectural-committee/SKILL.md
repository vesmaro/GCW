---
name: architectural-committee
description: "(GCW) Convene the Architectural Committee for the current project (or a user-specified project). User-invocable — call in a new session to start a multi-senior deliberation on an architectural proposal: core backend rewrite, new security subsystem, cross-repo contract change, or schema migration affecting multiple consumers."
user-invocable: true
argument-hint: "[topic to discuss — e.g. 'Go rewrite of vesma backend']"
---

# Architectural Committee — convene

Convene the Architectural Committee to deliberate on an architectural
proposal for the current project (or a project the user specifies). The
committee is a deliberative governance body, not a single-senior decision
— it convenes multiple perspectives to challenge, debate, and decide
before a proposal becomes binding.

The always-loaded instruction `architectural-committee.instructions.md`
defines the committee, participants, process, principles, artefacts, and
vesma tagging. This skill is the **invocation trigger** — it handles
project detection, participant convening with position-first prompts,
the challenge phase, and four-artefact recording (protocol + contract +
ADR via Tech Writer + vesma).

## Style governing

The committee's output — protocol, contract, user-facing report — is
governed by `response-style.instructions.md` and
`communication-language.instructions.md` exactly like every other agent.
Conclusion-first, visual scannability, verb-led cells, no
telegram-style, no per-token EN/RU mixing, acronym legends for any
codes. The committee is NOT exempt from the response-style rules. If a
participant produces output that violates these rules, the chair
requests a rewrite before accepting the position.

## Prerequisites

This skill requires an **orchestrator-capable agent** — one with the
`agent` tool so it can invoke participants (and Tech Writer) as
subagents. Best invoked from `GCW: Chief of Staff` or `GCW: Tech Lead`.
If the current agent lacks the `agent` tool, tell the user to switch to
Chief of Staff first and re-invoke the skill there.

## When to use

- User says "convene architectural committee", "созови архитектурный
  комитет", "let's discuss architecture", "нужно обсудить архитектуру".
- A senior agent identifies a proposal that crosses architectural
  boundaries — check the "When to convene" table in
  `architectural-committee.instructions.md` first.

## When NOT to use

- Routine bug fixes inside one module.
- Local refactors with no API change.
- Docs-only changes.
- Anything a single senior can decide within their own domain without
  architectural impact.

## Inputs

- **Project** (optional) — defaults to current workspace project. User
  can specify explicitly: "convene committee for Project-Umbra".
- **Topic** (required) — what to discuss, in natural language.
- **Proposal** (optional) — if the user has a written proposal, include
  it. Otherwise the skill helps formulate one before convening.

## Procedure

1. **Identify project** — from the workspace folder name, or as
   user-specified. Call `vesma_recall_context(project=<project>)` to
   get current state.

2. **Check for prior decisions** — search memory before re-deciding a
   settled question:

   ```text
   vesma_search(query="<topic>", tags=["committee", "project:<slug>"])
   ```

   If a prior committee decision exists, surface it: "This topic was
   already decided on <date>: <decision>. Re-open only if revisit
   triggers have fired."

3. **Determine mandatory participants** — use the Participants table
   in `architectural-committee.instructions.md`. Summary: Tech Lead
   (chair) and Product Architect are always mandatory; Product Analyst
   is mandatory for product-affecting proposals; Senior Security
   Engineer is mandatory for security-affecting proposals; Senior
   System Engineer is optional, called by the chair. The chair decides
   who else joins. A proposal is valid only if every mandatory
   participant for its domain has weighed in.

4. **Convene participants** — invoke each mandatory participant as a
   subagent (`runSubagent`). Each receives:

    - The proposal (problem statement, proposed change, alternatives
      considered, expected impact).
    - Their role in the committee.
    - **Position-first instruction (mandatory):** "State your position
      FIRST as `**Position:** recommend | recommend against |
      conditional — <one-sentence headline>`. Justify SECOND with
      concrete examples and rejected alternatives. No heading or three
      paragraphs before the position. The position is the first line of
      your response."
    - **Style guardrails (mandatory):** "Follow `response-style.instructions.md`
      and `communication-language.instructions.md`. Verb-led table
      cells, no telegram-style fragments, one language per row, no
      per-token EN/RU mixing inside a sentence, acronym legend for any
      codes (P0/P1, S/M/L, JTBD)."

5. **Challenge phase** — share each participant's position with the
   others. Each participant critiques the others' positions openly.
   Honesty over politeness: a bad proposal must be called bad, with
   reasons. Every opinion matters, including dissent. Record all
   dissent in the protocol's "Challenge phase" section — a minority
   position enters the ADR as "alternatives considered", not silently
   dropped.

6. **Decide** — Tech Lead (chair) calls the decision: accept, reject, or
   defer. Defer only with explicit re-evaluation triggers.

7. **Record** — four artefacts, in this order:

   a. **Protocol file** (team-local, never committed):
      `~/.gcw/architectural-committee/YYYY-MM-DD-<topic-slug>.md` (or
      project-local `.archcom/sessions/` if the project owns that
      convention). Use the "Protocol template (Russian)" section later
      in this skill. **Conclusion-first** (`## Решение` at the top),
      **position-first per participant** (`**Position:**` bold headline
      as the first line of each participant section), **blockquote-
      isolated decisions**, **verb-led cells**, **no telegram-style**,
      **no `archcom:session` decorative markers**.

   b. **Architectural contract** (team-local, never committed) —
      produce this ONLY if the decision is complex enough: multi-phase,
      multi-component, risk acceptance, or a contract change affecting
      multiple consumers. Simple accept/reject decisions skip this
      artefact. File: `~/.gcw/architectural-committee/YYYY-MM-DD-<topic-slug>-contract.md`
      (or `.archcom/sessions/...-contract.md`). Use the
      "Architectural contract template (Russian)" section later in
      this skill. The
      contract is the technical specification (phases, components,
      risks accepted, open questions) — denser than the protocol,
      lighter than the ADR. The chair authors the contract or
      delegates to a senior (usually `@GCW: Senior System Engineer`).
      The contract is referenced from the ADR's `## References` section
      by vesma id, not by file path (the file is team-local and may
      move).

   c. **ADR** (the formal record, committed to the project repo) —
      `docs/*/adr/NNNN-<topic-slug>.md`. **The committee does NOT
      author the ADR inline.** The convening agent MUST invoke
      `@GCW: Tech Writer` via `runSubagent` with:

      - The protocol file path (or inline content if the subagent
        cannot read team-local paths).
      - The architectural contract file path (if produced).
      - The decision, rationale, and alternatives rejected (drawn from
        the challenge phase — every rejected alternative becomes a row
        in the ADR's "Alternatives considered" section).
      - The vesma id of the decision entry (for the ADR's References).
      - Instruction to use the `adr-writer` skill as the format.

      Tech Writer produces the ADR file in `docs/*/adr/`, returns the
      path, and the convening agent confirms the file exists. If Tech
      Writer is unavailable (no `agent` tool or delegation fails), the
      chair records a follow-up: "ADR authoring pending — delegate to
      `@GCW: Tech Writer` when available." The committee is NOT
      considered complete until the ADR is authored or explicitly
      deferred with a tracking owner.

   d. **Vesma** — capture the decision with rationale and alternatives
      rejected:

      ```text
      vesma_add(
        content="<decision + rationale + alternatives rejected>",
        tags=[
          "project:<slug>",
          "agent:<decision-owner-slug>",
          "vesma:decision",
          "committee"
        ]
      )
      ```

      For deferred proposals, use `vesma:open-question` instead of
      `vesma:decision`, and include revisit triggers in the content.
      If an architectural contract was produced, write a second
      `vesma_add` for the contract (same tags, title
      `archcom-contract-<topic-slug>`) so the contract is findable via
      `vesma_search(tags=["committee"])` and referenceable from the
      ADR's `## References` section by vesma id.

8. **Update index** — append one line to
   `~/.gcw/architectural-committee/index.md`:

   ```text
   YYYY-MM-DD | <topic> | <decision> | YYYY-MM-DD-<topic-slug>.md
   ```

   If a contract was produced, append a second line:

   ```text
   YYYY-MM-DD | <topic> contract | <status> | YYYY-MM-DD-<topic-slug>-contract.md
   ```

## Output

The convening agent's response to the user MUST use the visual
layout from `response-style.instructions.md`. The old flat
`📋 Architectural Committee` block is retired.

```markdown
## ✅ Решение комитета

- <verb-led bullet: what was decided>
- <verb-led bullet: key architectural choice>
- <verb-led bullet: residual risks accepted>

## ⏳ Нужно от тебя

> **1. <short decision name>**
> <one paragraph: what the decision is, why it's needed, what the two
> options are.>
>
> - **(a)** <option A — one line>
> - **(b)** <option B — one line>
>
> *Рекомендую (a|b), потому что <one reason>.*

> **2. <short decision name>**
> <same structure>

## 🎯 Следующий шаг

<one sentence: who does what next — implementation owner, ADR author
via Tech Writer, priority/deadline if relevant>

---

### 📌 Итог

> **Решение:**
> <one sentence — what was decided and the headline state>.
>
> **Почему:**
> <2–4 short bullets — rationale, including the trade accepted>.
>
> **Предположил:**
> <bullets — defaults chosen silently>.
>
> **Блокирует production:**
> <bullets — open questions, ADR pending, follow-ups>.
```

If deferred, the "Решение комитета" section states the defer with
revisit triggers, and the "Нужно от тебя" section lists the triggers
that would re-open the question.

### Output rules

- **Conclusion-first.** `## ✅ Решение комитета` is the first section.
  No "archcom:session" header, no participants list, no agenda before
  the decision.
- **Verb-led bullets.** Every "Решение комитета" bullet starts with a
  verb (принял, утвердил, отклонил, делегировал).
- **One decision per blockquote.** Each "Нужно от тебя" item is its own
  `>` block with `(a)`/`(b)` options and an italic recommendation.
- **Visual layout mandatory.** `## ✅ / ⏳ / 🎯 / 📌 Итог` with emoji
  anchors.
- **Acronym legend.** If the response uses priority codes (P0/P1) or
  complexity ratings (S/M/L), define them once.
- **ADR status explicit.** If the ADR was authored, name the file path.
  If ADR authoring is pending (Tech Writer deferred), say so in
  "Блокирует production".

## Anti-patterns

- Do NOT convene for routine bug fixes, local refactors, or docs-only
  changes — check the "When to convene" table in the instruction first.
- Do NOT skip the challenge phase — that is the whole point of the
  committee.
- Do NOT decide by fatigue — if unresolved, defer with explicit
  re-evaluation triggers.
- Do NOT commit protocol or contract files to the repo — they are
  team-local.
- Do NOT re-decide a settled question without checking vesma first.
- Do NOT author the ADR inline — delegate to `@GCW: Tech Writer` via
  `runSubagent` (step 7c). The committee deliberates; Tech Writer
  records.
- Do NOT let participants bury their position — reject any position
  that does not open with `**Position:** recommend | recommend against

  | conditional — <headline>`. Request a rewrite.

- Do NOT use telegram-style cells (`Починен:`, `Утвердил roadmap` with
  no subject) or per-token EN/RU mixing — enforce verb-led cells and
  one-language-per-row per `response-style.instructions.md`.
- Do NOT use `archcom:session` decorative markers at the top of
  protocol or contract files — the H1 title already identifies the
  artefact.

## Protocol template (Russian)

The protocol is **conclusion-first**: the decision appears at the top,
before participants and positions. The reader should grasp the outcome
on the first screen, then dive into reasoning if they need it.

```markdown
# Архитектурный комитет — YYYY-MM-DD — <topic>

## Решение

<один абзац: accept / reject / defer + обоснование одним предложением>
<если accept: ссылка на ADR (после авторства) и на архитектурный контракт>
<если defer: список триггеров пересмотра>

## Участники

- <имя агента> — <роль>
- <имя агента> — <роль>

## Повестка

<проблема, предложенное изменение, рассмотренные альтернативы>

## Позиции участников

### <имя участника>

**Позиция:** рекомендовать | рекомендовать против | условно — <заголовок одним предложением>

<обоснование ниже, с конкретными примерами и отвергнутыми альтернативами>

### <имя участника>

**Позиция:** <позиция> — <заголовок>

<обоснование>

## Фаза критики

<критика позиций друг друга. Честность важнее вежливости.
Особое мнение фиксируется здесь, а не замалчивается.>

## Альтернативы отвергнуты

- <альтернатива>: <причина отказа — из фазы критики>

## Следующие шаги

- <действия, с владельцем и приоритетом>

## Vesma-ссылка

- vesma_add id: <id>
- tags: ["project:<slug>", "agent:<slug>", "vesma:decision", "committee"]
- Архитектурный контракт: YYYY-MM-DD-<topic-slug>-contract.md (если создан)
- ADR: docs/*/adr/NNNN-<topic-slug>.md (после авторства Tech Writer)
```

## Architectural contract template (Russian)

The contract is the technical specification — denser than the protocol,
lighter than the ADR. It tells the implementer *what* to build, *in what
order*, with *which risks accepted*, and *which questions are still open*.

```markdown
# Архитектурный контракт — <project> — <topic>

**Дата:** YYYY-MM-DD
**Статус:** accepted | accepted (conditional — pending open questions §N) | deferred
**Владелец реализации:** `@GCW: <senior>`
**Председатель:** `@GCW: Tech Lead`
**Протокол:** YYYY-MM-DD-<topic-slug>.md

## 1. Краткое резюме

<один абзац: что решено, ключевой архитектурный выбор,
обоснование одним предложением. Conclusion-first.>

## 2. Участники комитета

| Роль | Домен | Позиция по контракту |
|---|---|---|
| `@GCW: Tech Lead` | chair, engineering owner | <глагольная фраза: что решили> |
| `@GCW: Product Architect` | продуктовая стратегия | <глагольная фраза> |
| `@GCW: Senior System Engineer` | техническая архитектура | <глагольная фраза> |
| `@GCW: Senior Security Engineer` | threat model | <глагольная фраза> |

## 3. Архитектура

<архитектурные диаграммы (Mermaid), разбор компонентов, интерфейсы.
Это техническое ядро контракта.>

## 4. Фазы

| Фаза | Что | Сложность | Срок | Гейт |
|---|---|---|---|---|
| Phase 0 | <что> | S/M/L | <длительность> | <условие гейта> |
| Phase 1 | <что> | | | |

## 5. Принятые остаточные риски

| Риск | Митигация | Обоснование принятия |
|---|---|---|
| <риск> | <митигация> | <почему принято> |

## 6. Открытые вопросы

1. <вопрос — требует решения владельца>
2. <вопрос — требует совместной спецификации>

## 7. Связанные артефакты

- Протокол: <path>
- ADR: docs/*/adr/NNNN-<topic-slug>.md (автор — Tech Writer)
- Vesma: <id>
- Связанные issue: <список>
```

## Reference example (Russian)

A short reference committee report in clean Russian — conclusion-first,
verb-led, one decision per blockquote. Use as a pattern anchor when
drafting a committee response; do not copy the content.

```markdown
## ✅ Решение комитета

- Утвердил федерацию vesma через SSH-rsync (Phase 0) как базовый транспорт
- Отклонил Go-binary broker с глубокой интеграцией — регрессия по 3 осям безопасности
- Принял остаточный риск: кража SSH-ключа = доступ на чтение к входящей директории синхронизации

## ⏳ Нужно от тебя

> **1. Автоматизация федерации**
> Phase 0 требует ручного запуска `rsync` оператором. Автоматизация через
> cron (ed38f162) — низший риск; `Go-broker` как простой транспорт — будущая опция.
>
> - **(a)** Добавить автоматический cron сейчас — минимальная поверхность атаки
> - **(b)** Оставить ручной запуск — оператор контролирует каждую синхронизацию
>
> *Рекомендую (a), потому что оператор уже тратит ~15 мин/неделю на ручную синхронизацию.*

## 🎯 Следующий шаг

Делегировать `@GCW: Senior System Engineer` на реализацию автоматического cron
(приоритет P2, слот после M2).

---

### 📌 Итог

> **Решение:**
> Федерация утверждена через SSH-rsync Phase 0; `Go-broker` отклонён с условием пересмотра.
>
> **Почему:**
> SSH-rsync — проверенный в боях транспорт с целостностью HMAC; `Go-broker` с глубоким доступом = регрессия по границе доверия + доступ к открытому тексту + поверхность атаки.
>
> **Предположил:**
> автоматический cron приемлем для однотенантного local-first развёртывания; попарный ACL (список контроля доступа) уже реализован в ADR-0016.
>
> **Блокирует production:**
> ADR на попарный ACL (в работе у Senior Security Engineer); `federation_access_log` (§10).
```

Why this works: conclusion-first, verb-led bullets, one decision per
blockquote, `📌 Итог` block with four labelled lines, no telegram-style,
no anglicisms in prose (established terms `SSH-rsync`, `cron`, `Go-broker`,
`HMAC`, `local-first`, `Phase 0`, `ADR` kept as code identifiers in backticks;
anglicisms with clean Russian equivalents translated: `deep integration` →
`с глубокой интеграцией`, `read-access` → `доступ на чтение`, `sync-incoming` →
`входящая директория синхронизации`, `dumb-transport` → `простой транспорт`,
`battle-tested` → `проверенный в боях`, `trust boundary` → `граница доверия`,
`plaintext access` → `доступ к открытому тексту`, `attack surface` →
`поверхность атаки`, `single-tenant` → `однотенантный`, `per-peer` → `попарный`,
`revisit` → `пересмотр`, `sync` → `синхронизация`).

## Queue how-to blocks

### How to add a question to the queue

```text
vesma_add(
  content=<problem statement, context, what the committee must decide>,
  tags=[
    "project:<slug>",
    "agent:<slug>",
    "vesma:open-question",
    "committee",
    "committee:queue"
  ]
)
```

### How to find the queue

```text
vesma_search(query="...", tags=["committee:queue"])
```

Returns all pending questions, sorted by recency. Scope to a project
with `tags=["committee:queue", "project:<slug>"]`.

## See also

- `architectural-committee.instructions.md` — always-loaded instruction
  defining the committee, participants, process, artefacts (protocol +
  contract + ADR + vesma), formats, and vesma tagging.
- `adr-writer` skill (in `gcw-techwriter` plugin) — the format Tech
  Writer uses to produce the ADR from committee input.
- `response-style.instructions.md` — visual layout, telegram-style ban,
  cell-level consistency, acronym legend, evidence base.
- `communication-language.instructions.md` — reading-aloud test,
  native-equivalent table, no per-token EN/RU mixing.
