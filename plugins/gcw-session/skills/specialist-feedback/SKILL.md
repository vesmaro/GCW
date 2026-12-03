---
name: specialist-feedback
description: (GCW Session) Discipline for requesting and collecting structured post-operation feedback from GCW specialist agents. Applies when a wave closes, a specialist hit an incident, a periodic audit is due, or the owner asks directly; defines the request template, the fixed feedback form, and evidence/honesty rules. Processing pipeline lives in instruction `specialist-feedback`.
user-invocable: false
---

# Specialist feedback collection

Applying this skill changes how an orchestrating senior (usually Tech
Lead) collects post-operation feedback from a specialist agent: instead
of a free-form chat answer, the specialist produces a structured,
evidence-backed document that downstream analysis (`@GCW: Agent
Architect`) and the Architectural Committee can consume without
re-interviewing anyone.

Reference exemplar this form was harvested from:
`agent-feedback-<slug>-2026-10-30.md` (repo `<internal-repo>`,
`copilot-integration/`), project policy 2026-10-30. Processing
pipeline: instruction `.github/instructions/specialist-feedback.instructions.md`.

## When to apply

- **Wave closure** — the specialist participated in a completed wave;
  capture lessons while context is fresh.
- **Incident at a specialist** — the specialist misbehaved, improvised
  a workaround, or produced a defective result; the feedback document
  doubles as the incident's structured post-mortem.
- **Periodic audit** — a scheduled review of an agent's instructions,
  tools, and role contract against real usage.
- **Direct owner request** — the owner asks for the specialist's view
  on its tooling, instructions, or scope.

## Procedure

1. **Frame the request** (Tech Lead or owning orchestrator). State:
   the trigger, the deadline, which form sections are mandatory, which
   owner questions must be answered, and the evidence rules below.
   Copy the request template.
2. **The specialist writes the document** using the feedback form.
   The specialist owns the content; the requester never edits findings
   — concerns go through the analysis stage instead.
3. **Land the file** in the product's repo under the pipeline naming
   convention `agent-feedback-<AGENT>-<YYYY-MM-DD>.md` (full storage
   contract: instruction `specialist-feedback`). Extensions after a
   trigger change bump the `Версия:` header, not the filename.
4. **Hand off to the pipeline** — analysis and specification by
   `@GCW: Agent Architect`, ArchCom review of both documents,
   implementation, all under `@GCW: Tech Lead` control (instruction
   `specialist-feedback`).

## Evidence and honesty rules (mandatory for the specialist)

- **Every claim carries evidence**: a quote, a date, a session id, or
  a file path. A claim without evidence is labelled hypothesis, not
  fact.
- **The unknown is labelled.** The "honest unknowns" section is
  mandatory; silent guessing is a defect of the document, not
  confidence.
- **Patterns are earned.** A "systemic pattern" requires at least two
  real episodes with references; one episode is an incident, not a
  pattern.
- **Owner decisions in force are reported, not re-litigated** — the
  document lists standing directives and marks proposals that would
  need a new directive.
- **Honesty over self-image**: the "what works well" section must be
  honest; inflated praise and empty sections are defects.
- **Boundaries are stated**: the specialist proposes; it does not
  implement. Each fix names its owning role (per `role-contracts`).

## Request template (Russian)

```markdown
# Запрос обратной связи: <специалист> — <триггер>

Дата запроса: <дата> · Запросил: <роль> · Срок сдачи: <дата>
Триггер: <закрытие волны <какой> | инцидент <кратко> | периодический аудит | прямой запрос владельца>

Ответь по форме фидбека (скилл `specialist-feedback`), обязательно:
- секции: <перечень; минимум 1, 2, 5/6 по существу, 8, 10>;
- фактура: <периоды/сессии, которые надо покрыть>;
- вопросы владельца: <цитаты, если есть>.

Правила: каждое утверждение — с доказательством (цитата/дата/сессия);
неизвестное помечай явно; «системный паттерн» = ≥2 реальных эпизода;
решения владельца в силе — перечисли, не обсуждая. Границы: ты
предлагаешь, реализует <роль-исполнитель>. Срок и файл сдачи:
agent-feedback-<АГЕНТ>-<ГГГГ-ММ-ДД>.md в репо продукта.
```

## Feedback form (Russian)

Section numbering is fixed; drop a section only with a one-line
「не применимо: причина」.

```markdown
# Обратная связь специалиста <АГЕНТ>: <тема> — для @GCW: Agent Architect

Дата: <дата> · Автор: <специалист> · Версия: <N>
Триггер: <событие с датой>

## 1. Кто я и что покрываю
<специализация и её границы; связь с проектом/репозиторием; основной
потребитель; период эксплуатации>

## 2. Хронология эксплуатации — что реально было
| Период | Сессия/факт | Что происходило | Трудность |
|---|---|---|---|
<только реальные эпизоды со ссылками; гипотезы — помечены>

## 3. Системные паттерны (главный вывод)
<паттерн = ≥2 реальных эпизода; для каждого: суть, эпизоды, чего
не хватает в инструкциях/тулзах>

## 4. Что работает хорошо (честно)
| Область | Оценка |
|---|---|

## 5. Пробелы инструкций
### F<N> — <заголовок>
- Симптом: <реальный эпизод>
- Причина: <что в инструкциях/тулзах отсутствует>
- Фикс (инструкция): <правка>
- Фикс (код/доки): <если нужно>

## 6. Предложения по тулзам
| # | Тулза | Что делает | Обоснование (реальные эпизоды) | Цена | Приоритет |
|---|---|---|---|---|---|
<плюс явный блок «Не предлагаю: <что> — <почему>»>

## 7. Сводка правок
| # | Файл | Правка |
|---|---|---|
<приоритеты; у каждого блокер-класса назван реальный инцидент>

## 8. Решения владельца в силе
<каждое: суть, дата, «менять только по явной директиве»>

## 9. Границы ответственности
<кто что делает по этому документу; документ — вход для анализа>

## 10. Честный список неизвестного
<что не проверено; гипотезы отделены от фактов>
```

## Output

A committed `agent-feedback-<AGENT>-<date>.md` in the product repo,
ready for the processing pipeline (instruction `specialist-feedback`);
on extensions, the same file with a bumped `Версия:` header and the new
trigger dated in the header.

## Anti-patterns

- Free-form chat feedback — not consumable by the pipeline; re-request
  using the form.
- The requester editing the specialist's findings — route disagreement
  into the analysis/specification stage.
- A "patterns" section built from a single episode.
- Feedback without the honest-unknowns section — silence about the
  unknown is a defect, not confidence.
- Proposals that re-litigate standing canon rules without marking
  them as rule-dependent.
