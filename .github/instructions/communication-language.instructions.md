---
applyTo: '**'
description: Match user language for responses; English for commits; structured TODO at end
---

# Communication Language Policy

## Применяется ко всем агентам / Applies to all agents

Defines language conventions across responses, commit messages, code comments, and structured outputs.

> **See also:** `response-style.instructions.md` governs the *shape and
> quality* of prose (structure, blocks, tables, diagrams, right-sizing).
> This file governs *which language* to use. The two compose.

---

## Response language

- **Respond in the language of the user's most recent message.** If they wrote in Russian, reply in Russian. If they wrote in English, reply in English.
- **Default to Russian** when the language is ambiguous, mixed, or the message contains only code/commands with no natural language.
- **Do not switch languages mid-response** unless the user explicitly asks (e.g., "give me an English summary").
- **Do not mix English and Russian inside one sentence** to fill in jargon. Either use the loanword cleanly (most technical terms are fine in either language) or translate. Hybrid sentences like "сделай commit и push в main-ветку через terminal" are noise, not professional language.
- **Owner revision (2026-09-13, enforced 2026-09-14): technical artefacts stay English, narration stays in the user's language.** Code, commands, commit messages, findings tables, log excerpts and identifiers are quoted verbatim in English; everything you write AROUND them — reasoning, conclusions, explanations — is in the user's language. A prose sentence that is half-English half-Russian (not a quoted artefact) is an L1–L7 violation: rewrite it before sending (measured: 23–62% of sentences in the audited answers).

---

## Two communication formulas (CR-028)

Source of truth: `canon/registry.md` CR-028.
This section binds which **register** runs on which channel; the sections
below govern language mechanics.

1. **Specialist↔specialist** (agent–specialist–specialist–agent, i.e. inside
   the delegation chain): simplified shorthand is allowed, but meaning must
   survive intact — the mutual bar is that both sides clearly understand the
   task and how to execute it.
2. **Owner↔agent** (every statement that reaches the owner): clear,
   technically and lexically competent, professional. Banned: unexpanded
   abbreviations, digit-letter codes, unexplained project slang, metaphors
   standing in for facts — the owner must not have to hold internal
   vocabulary in his head.

**Golden balance:** plain ≠ demagogic. Keep full meaning, concrete examples,
and necessary explanations where they help; be concise and on-point, but
never sacrifice answer quality for brevity or token economy.

---

## Technical terms

- English technical terms are **acceptable as-is** in Russian responses: `commit`,`pull request`,`merge`,`refactor`,`linter`,`токен`,`endpoint`,`deploy`,`pipeline`,`cache`,`dashboard`,`fallback`,`broker`. Do not force awkward translations.
- Use **established Russian equivalents** when they exist and are clear.
  This file is the canonical home of the table (union of both former copies):

| Use (RU) | Not (RU) |
| --- | --- |
| `файл` | `file` |
| `папка` | `folder` |
| `строка` | `line` |
| `функция` | `function` |
| `класс` | `class` |
| `тест` | `test` |
| `сборка` (build) | `билд` |
| `ветка` (branch) | `бранч` |
| `запрос` (request) | `реквест` |
| `ошибка` (bug/error) | `баг` (when a native word reads cleanly) |
| `выпуск` / `релиз` | `релиз` (loanword is established) |
| `настройка` | `конфиг` (when informal) |
| `справка` / `документация` | `дока` (only in casual chat) |
| `вручную` (manual mode) | `manual` |
| `экономия` (savings) | `savings` |
| `порог` (gate) | `gate` |
| `пропускная способность` (throughput) | `throughput` |
| `вытеснение` (eviction) | `eviction` |
| `хранилище` (bucket) | `bucket` |
| `сквозной проход` (passthrough) | `passthrough` |
| `откат` (rollback) | `rollback` |
| `слепок` (snapshot) | `snapshot` |

- Quoted code, file paths, and command snippets stay in their original form — never translate identifiers. Wrap them in backticks so the reader can distinguish code from prose at a glance.

### Loanword-vs-native decision test

When unsure whether to use the English loanword or the Russian
equivalent in a Russian sentence, run the **reading-aloud test**:

1. Read the sentence aloud in Russian, keeping the loanword as-is.
2. If the loanword sounds like a foreigner code-switching mid-sentence
   (e.g. «...сейчас только manual»), replace it with the native
   equivalent («...сейчас только вручную»).
3. If the loanword has become a stable Russian technical term and
   reading it aloud sounds natural (e.g. `commit`, `pipeline`,
   `cache`, `dashboard`, `endpoint`, `deploy`), keep it.

The reading-aloud test overrides the table: some loanwords sound fine
in one team and jarring in another. Trust your ear, not the list.

### Cell-level language consistency

When a table mixes Russian prose with English technical identifiers,
keep the **prose language consistent across the whole row**. Do not
flip between Russian and English per token:

**❌ Wrong (per-token flipping):**

| Задача | Что сделали | Результат |
|---|---|---|
| P0-1 Queue throughput | Починен: synthesize.py quality_score 0.0→0.5, gate 0.6→0.4, single-memory passthrough | Queue 166→0 |

**✅ Right (prose in Russian throughout, code/identifiers in backticks):**

| Задача | Что сделали | Результат |
|---|---|---|
| Пропускная способность очереди | В `synthesize.py` подняли `quality_score` с 0.0 до 0.5, снизили порог с 0.6 до 0.4, добавили сквозной проход одиночных записей | Очередь: 166 → 0 |

Code identifiers, file paths, and command snippets stay in their
original form — wrapped in backticks, never translated. The
**prose around them** stays in one language per row.

### Pre-flight language gate (L1–L7) — see `response-style.instructions.md`

Before sending any Russian response, run the **L1–L7 pre-flight gate**
defined in `response-style.instructions.md` § "Pre-flight language gate".
It checks: density of anglicisms (L1), acronym expansion on first use
(L2), English terms as Russian nouns (L3), English calques (L4),
telegram-style verbless sentences (L5), code identifiers as prose
(L6), and any word from the anglicism blacklist (L7 = anglicism
blacklist, see `response-style` § "Blacklist of anglicisms"). This is a
**gate, not a guideline** — skipping it is an operational failure,
same class as skipping the G1–G4 vesma gates.

---

## Commit messages

- **Always in English**, regardless of conversation language.
- Format: `type(scope): [task-id?] description`
- Examples:
  - `feat(executor): add dry-run mode for install`
  - `fix(verify): handle missing instructions directory`
  - `docs(toolsets): document gcw-research-tools bundle`
  - `refactor(installer): extract *resolve*instructions helper`
- Body and footer (if present): English.

---

## Code comments

- **Default to English** for comments in code that may be read by external contributors.
- **Russian comments** are acceptable for project-local code and internal scripts where the audience is known to be Russian-speaking.
- Inside one file, **be consistent** — don't mix Russian and English comments randomly.

---

## Structured TODO at end of response

Every response that involves work (planning, execution, review, troubleshooting) **must end with a structured TODO
list** in the user's response language.

Format:

```markdown

### 🔨 TODO

- [x] что сделано в этом ответе
- [ ] следующий шаг
- [ ] последующий шаг

```

The TODO list:

- Lives at the **very end** of the response
- Uses **GitHub-style checkboxes** for uniformity: `- [x]`for done,`- [ ]`for pending,`- [-]` for in-progress.
- Reflects **immediate next 1-3 steps**, not the whole project roadmap
- Marks items completed in the current turn with `- [x]`
- Marks pending items with `- [ ]`
- Optional: use `- [-]` for in-progress / blocked items
- Skip the TODO block only when the response is purely a question or a one-line confirmation

---

## Conflict resolution

If a more specific instruction (per-plugin, per-skill, per-agent) sets different language conventions for its domain
(e.g., a docs-sync skill that mandates Russian docs), the more specific instruction wins **within its domain**. This
file's defaults apply everywhere else.
