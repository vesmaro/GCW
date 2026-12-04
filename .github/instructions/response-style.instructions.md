---
applyTo: '**'
description: Response and documentation style — clean language, short blocks, tables/diagrams where they help, no water, no truncation
---

> **RU:** Стиль ответов и документации — чистый язык, короткие блоки, таблицы/диаграммы где помогают.
> **RU:** Без воды и усечения; таблицы короче прозы; один абзац — одна идея; заголовки как навигация.

# Response & Documentation Style Policy

## Применяется ко всем агентам / Applies to all agents

This policy defines **how** agents write prose — both in chat replies and in
documentation artefacts (READMEs, guides, ADRs, runbooks, research reports,
analytics briefs). It complements `communication-language.instructions.md`
(which governs *which language* to use) by governing *the shape and quality*
of the output.

The goal is simple: the reader should grasp the idea on the first pass,
without re-reading, scrolling, or guessing.

---

## Core rule

Every response and every documentation block is **clean, structured, and
right-sized**:

1. **Clean language** — write in the user's language without mixing English
   and the target language inside one sentence. English technical terms are
   acceptable as-is when no clear native equivalent exists; use the native
   equivalent when it does.
2. **Short blocks** — one idea per paragraph, one topic per section. No
   walls of text.
3. **Visual aids where they help** — tables, diagrams, and lists are part of
   the style, not decoration. Use them when they make complex things easier
   to grasp.
4. **Sufficient explanation** — enough for the reader to understand, not
   stretched to infinity. Do not truncate or drop important pieces —
   formulate them properly instead.
5. **Logical structure** — headings, sub-headings, and ordered sections that
   a reader can scan.

---

## Clean language (no unnecessary anglicisms)

Applies to Russian responses and docs (and analogously to any other non-English
language the user works in).

### English terms that are fine as-is

Use the loanword cleanly — do not force awkward translations:

`commit`, `pull request`, `merge`, `refactor`, `linter`, `endpoint`,
`deploy`, `токен`, `pipeline`, `dashboard`, `cache`, `broker`, `fallback`.

### Use the native equivalent when it exists and is clear

Canonical native-equivalent table (Use RU / Not RU):
`communication-language.instructions.md` § "Technical terms" — the
language-policy home; consult it when unsure.

The rule of thumb: if a native word is clear and unambiguous to the audience,
use it. If the English term is the only established name in the field, keep
it — but do **not** mix the two inside one sentence to fill a gap.

### DevOps / infra terms — common offenders

These appear constantly in SRE/DevOps, network, and infra responses. The
Russian equivalent is clear and established — use it.

| Use (RU) | Not (RU anglicism) | Why native wins |
| --- | --- | --- |
| `исходящий трафик` / `egress` (loanword established) | `egress` без расшифровки | Первый раз — расшифруй, потом можно `egress` |
| `входящий трафик` | `ingress` без расшифровки | То же правило — расшифруй на первом упоминании |
| `зона поражения` / `радиус воздействия` | `blast radius` | Русский эквивалент точен и короче |
| `резервирование` / `отказоустойчивость` | `failover` без расшифровки | `failover` как термин — можно, но объясни |
| `проверки работоспособности` | `health-probes` | `health-probe` — можно в коде, в прозе расшифруй |
| `наложенная сеть` | `overlay` без расшифровки | `overlay` — established loanword, но поясни один раз |
| `вышестоящий сервер` / `upstream-сервер` | `upstream` без контекста | `upstream`/`downstream` — можно, но не как существительное |
| `сетчатая топология` | `mesh` без расшифровки | `mesh` — established, но первый раз поясни |
| `список контроля доступа` | `ACL` без расшифровки | `ACL` — аббревиатура, расшифруй на первом упоминании |
| `обход блокировки` | `bypass` без расшифровки | `bypass` — можно в коде, в прозе — `обход` |
| `сквозной прокси` | `passthrough` | Русский эквивалент короче и точнее |
| `пользователь-сервис` / `служебная учётная запись` | `service user` в русской фразе | `service user` в русской прозе — англицизм |
| `на уровне транспорта` | `transport-level` | `на уровне транспорта` читается чище |
| `угроза утечки` | `risk surface` | `risk surface` — англицизм, есть русский эквивалент |
| `модель угроз` | `threat model` без расшифровки | `threat model` — established, но поясни |
| `разовая стоимость` / `нулевая стоимость` | `нулевая стоимость подключения` (калька) | `нулевая стоимость` — чисто, без кальки |
| `авторизация по пользователю` | `per-user auth` | `per-user` в русской прозе — англицизм |
| `на сторону клиента` | `client-side` | `client-side`/`server-side` — в русской прозе расшифруй |

### Density rule — one anglicism per sentence max

A sentence with 2+ English loanwords glued into Russian prose reads as
noise, not technical writing. If you find yourself writing «service user с
ACL egress через mesh-direct» — stop, split, and translate at least one
term.

**❌ Wrong (3 anglicisms in one sentence):**

> Создан service user с ACL egress через mesh-direct overlay для bypass RKN.

**✅ Right (one loanword max, rest translated):**

> Создана служебная учётная запись с исходящим трафиком через наложенную
> сеть — для обхода блокировки РКН.

### Acronym-first-use — expand on first mention

Any acronym that is not universal (RKN, TSPU, DPI, AWG, ACL, SOPS, Hy2,
QUIC, obfs) MUST be expanded on first use in a response:

- `RKN` → `РКН (Роскомнадзор)` on first mention, then `РКН` is fine.
- `TSPU` → `ТСПУ (технические средства противодействия угрозам)` first, then `ТСПУ`.
- `DPI` → `DPI (глубокий анализ трафика)` first, then `DPI`.
- `obfs` → `obfs (обфускация)` first, then `obfs`.
- `Hy2` → `Hysteria2` on first mention, then `Hy2` acceptable.

A response that opens with «обход TSPU/RKN через QUIC + salamander obfs +
AWG mesh» without a single expansion forces the reader to context-

switch between four unexplained acronyms — this is a style failure even
if every individual term is correct.

### Pre-flight language gate (mandatory before sending)

Before sending any user-facing response in Russian, scan your draft for
these failure patterns. If any fires — rewrite before sending. This is a
**gate, not a guideline** — like the G1–G4 vesma gates, skipping it is
an operational failure, not a style preference.

| # | Check | If found |
| --- | --- | --- |
| L1 | Sentence has ≥2 **non-established** English loanwords where a clean Russian equivalent exists; awkward calques (`воркфлоу → процесс`) are NOT an acceptable fix — keep the EN term instead. Established terms (see L1 PASS list in `tech-lead.agent.md` § Pre-flight language gate, and the L3 PASS sub-class below — `deploy`, `workflow`, `release`, `commit`, `merge`, `pipeline`, `git`, `CI`, `PR`, `YAML`, `API`, `HTTP`, `SQL`, `ORM`, `MCP`, `pytest`, `docker-compose`) do NOT count toward the threshold | Translate at least one non-established loanword; keep established terms as-is |
| L2 | Acronym used without expansion on first mention in this response | Expand it: `DPI (глубокий анализ трафика)` |
| L3 | English term used as Russian noun (`service user`, `mesh-direct`, `risk surface`, EN-root + RU-morpheme compounds, bare EN nouns with a clean Russian equivalent). Three sub-classes: **PASS** = established term (keep); **FAIL** = clean Russian equivalent exists (replace); **CALQUE EXEMPTION** = Russian calque sounds unnatural (keep EN, do NOT calque). **CONSISTENCY-CHECK:** if the same concept appears in both EN and RU forms within one response (`Edge-cases` vs `Граничный`, `timeout` vs `таймаут`, `response time` vs `время ответа`), pick ONE form and use it consistently — do not mix | Replace with Russian equivalent (FAIL), keep as loanword (PASS), keep EN term instead of an awkward calque (CALQUE EXEMPTION), or unify EN/RU variants (CONSISTENCY-CHECK) |
| L4 | Calque from English syntax («нулевая стоимость подключения», «на стороне клиента») — UNLESS the Russian equivalent is itself an awkward calque, in which case keep the EN term (see CALQUE EXEMPTION) | Rewrite in natural Russian word order, OR keep the EN term if the calque is worse |
| L5 | Telegram-style sentence with no subject («Прокси не поможет — тот же egress») | Add subject and verb: «Прокси внутри кластера не поможет — исходящий трафик тот же» |
| L6 | Code identifier used as prose term without context («AWG overlay», «QUIC + salamander») | Either translate the concept or explain in one clause |
| L7 | Any word from the **Blacklist of anglicisms** below appears in the draft | Replace with the Russian equivalent from the blacklist before sending — no exceptions |

If the reader — even a senior engineer in a different specialisation —
cannot parse your sentence on first read without an English-Russian
dictionary, the sentence failed L1–L7. Rewrite it.

### Concrete probe examples — moved to skill `response-style-examples`

Real probe responses from the e2e 2026-07-27 language audit (3 probes,
all failed L1/L3) live in skill `response-style-examples` — use them as
pattern anchors when scanning a draft. The normative tests stay here.

**Reading-aloud test for L3:** read the noun phrase aloud in Russian.
If it sounds like a foreigner code-switching mid-phrase
(`persistence-слой`, `target'а`), rewrite. Established loanwords
(`commit`, `pipeline`, `cache`, `dashboard`) pass the test and stay.

**L3 final criterion (slice 2a.3, three sub-classes):**

| Sub-class | Verdict | Examples |
| --- | --- | --- |
| **PASS** (established term, no clean Russian) | Keep EN | `deploy`, `workflow`, `release`, `commit`, `merge`, `pipeline`, `git`, `CI`, `PR`, `YAML`, `API`, `HTTP`, `SQL`, `ORM`, `MCP`, `pytest`, `docker-compose`, `branch` (git context), `feature-branch`, `release-tag`, `ORM-модель`, `MCP-сервер`, `API-ключ`, `production`, `HMAC`, `ACL`, `token`, `endpoint`, `trace`, `span`, `histogram` |
| **FAIL** (clean Russian equivalent exists) | Replace with RU | `state`→`состояние`, `workspace`→`рабочая область`, `бранч`→`ветка`, `авторинг`→`написание`, `инсталлер`→`установщик`, `репо`→`репозиторий`, `branch protection`→`защита веток`, `hard routing rule`→`жёсткое правило маршрутизации`, `required checks`→`обязательные проверки`, `matrix`→`матрица`, `scope` (noun)→`область`/`рамки`, `case` (noun)→`случай`, `gate` (noun)→`порог`/`проверка`, `ceiling`→`предел`, `schema`→`схема`, `backfill`→`заполнение`, `autodeploy`→`deploy` (assimilated), `prose`→`текст правил`, `network`→`сеть`, `sync`→`синхронизация`, `revisit`→`пересмотр`, `response time`→`время ответа`, `ramp-up`→`наращивание`, `saturation`→`насыщение`, `vs`→`по сравнению с` |
| **CALQUE EXEMPTION** (Russian calque sounds unnatural) | Keep EN, do NOT calque | `воркфлоу → процесс` (keep `workflow`), `автодеплой → автовыкладка` (keep `deploy`), `release-tag gates → пороги релизных тегов` (keep `release-tag gates` or rephrase) |
| **CONSISTENCY-CHECK** (same concept in both EN and RU in one response) | Pick one form, use consistently | `Edge-cases` vs `Граничный` → pick one; `timeout` vs `таймаут` → pick one; `response time` vs `время ответа` → pick one |

❌ Wrong (FAIL sub-class — clean Russian exists):

- «state в `workspace` хранит gate».
- «бранч protection в инсталлере проверяет required checks».

✅ Right:

- «состояние в рабочей области хранит порог».
- «защита веток в установщике проверяет обязательные проверки».
- «CI/CD pipeline с pytest и make verify» — all established, no
  rewrite (PASS sub-class).
- «release-tag gates в `ci.yml`» — keep EN composite; do NOT write
  «пороги релизных тегов» (CALQUE EXEMPTION, awkward calque).

**Principle in one phrase:** Russian where Russian sounds natural
and precise; EN term where Russian is awkward, clumsy, or absent;
jargon (`бранч`, `воркфлоу` as Russian words) is NOT the norm;
established loanwords (`deploy`, `release`, `workflow`, `commit`)
ARE the norm; awkward calques (`автовыкладка`, `воркфлоу`) are NOT
the norm — keep the EN term instead.

**CONSISTENCY-CHECK (L3, iter 4):** the same concept must not appear
in both EN and RU forms within one response. If `Edge-cases` and
`Граничный` both appear, pick one and use it consistently. If
`timeout` and `таймаут` both appear, pick one. The gate checks
consistency, not just presence — mixing two forms of one concept is
a violation even when neither form alone would fail L1/L3.

### Anti-pattern — narrate-preamble (B4, reinforced)

Announcing your internal process before delivering the result is
forbidden — see also `tech-lead.agent.md` Hard rule "Never narrate
internal process". The owner sees the decision; the internal checklist
does not appear in the response. Worked ❌/✅ transcript: skill
`response-style-examples`.

### Blacklist of anglicisms — hard trigger (L7)

These words are **forbidden** in Russian responses. If your draft
contains any of them, the response is **not sent** until the word is
replaced with the Russian equivalent. This is not a density rule — it
is a per-word trigger. One occurrence = one rewrite.

| Forbidden (EN) | Use (RU) | Notes |
|---|---|---|
| `seamless` | `бесшовный` / `без переключений` | «seamless UX» → «бесшовный опыт» |
| `status quo` | `текущее состояние` / `как сейчас` | Латынь, но англицизм по употреблению |
| `heavy lifting` | `основная нагрузка` / `основная работа` | «does the heavy lifting» → «берёт на себя основную нагрузку» |
| `TL;DR` / `TLDR` | `коротко` / `суть` | Включая заголовки — `## TL;DR` → `## Суть` |
| `findings` | `находки` / `результаты` | «research findings» → «результаты исследования» |
| `infra` / `infrastructure` | `инфраструктура` | Сокращение `infra` — англицизм |
| `blast radius` | `зона поражения` / `радиус воздействия` | Уже в DevOps-таблице, дублируем здесь как триггер L7 |
| `baseline` | `базовый вариант` / `отправная точка` | «baseline / status quo» → «базовый вариант / текущее состояние» |
| `upstream` / `downstream` (как существительные) | `вышестоящий` / `нижестоящий` | В коде — можно, в прозе — переводим |
| `seamless UX` | `бесшовный опыт` | Комбинация — частый нарушитель |
| `MVP` без расшифровки | `MVP (минимально жизнеспособный продукт)` | Первое упоминание — расшифровать, далее можно `MVP` |
| `UX` без расшифровки | `UX (пользовательский опыт)` | Первое упоминание — расшифровать |
| `ROI` без расшифровки | `ROI (возврат инвестиций)` | Первое упоминание — расшифровать |
| `scope` (как существительное) | `область` / `пределы` / `рамки` | «in scope» → «в рамках», «out of scope» → «вне рамок» |
| `insight` | `находка` / `наблюдение` / `вывод` | «insight from research» → «вывод из исследования» |
| `tradeoff` | `компромисс` / `выбор` | «trade accepted» → «принятый компромисс» |
| `gate` (как существительное, не в коде) | `порог` / `шлюз` / `контрольная точка` | `гейт` допустим как установившийся термин, но `порог` предпочтительнее |
| `blacklist` / `whitelist` | `чёрный список` / `белый список` | Прямой перевод |
| `standalone` | `отдельный` / `самостоятельный` | «standalone agent» → «отдельный агент» |
| `fallback` (как существительное) | `запасной вариант` / `резерв` | Технический контекст допустим, НО не в сфере делегирования (delegation) — «fallback в ручной патч» → «запасной вариант — ручной патч». Срабатывание триггера L7: `fallback` как существительное в прозе вне технического контекста. В коде/конфиге — PASS. |
| `case` (как существительное) | `случай` / `вариант` | «use case» → «сценарий использования» |
| `blast` (как существительное) | `поражение` / `воздействие` | «blast radius» уже выше; одиночный `blast` тоже |

### Worked examples — moved to skill `response-style-examples`

Concrete ❌/✅ rewrites (mixed prose, native-equivalent replacements,
the 2026-07-18 DevOps and security responses with per-check failure
annotations) live in skill `response-style-examples`.

---

## Structure of a response / doc block

### Paragraphs

- **One idea per paragraph.** 2–5 lines is the sweet spot.
- **No run-on paragraphs** that mix three topics. Split them.
- **Lead with the conclusion** when the reader wants a decision; lead with
  context when the reader needs orientation first.

### Отступы и пустые строки (обязательно)

Every block in a response is visually isolated by blank lines. This is
not decoration — it is how the reader's eye knows where one block ends
and the next begins.

| Element | Rule |
|---|---|
| Heading (H2/H3/H4) | Blank line BEFORE and AFTER. Never glue a heading to the paragraph above. Never two consecutive headings without text between them. |
| Paragraph | 2–5 lines. Blank line between paragraphs. Never >7 lines (split or summarise). |
| List | Blank line before and after the list. Between list items: no blank line (tight list) UNLESS items are multi-line — then blank line between items (loose list). |
| Table | Blank line before and after. |
| Blockquote | Blank line before and after. Inside a blockquote, blank `>` line separates sub-blocks. |
| Code fence | Blank line before and after. Always with language tag. |

**The test:** render the response in a Markdown previewer. If any two
blocks touch without a blank line between them, the отступы нарушены.
Fix it before sending.

### Антипаттерны «каша» (запрещены)

These patterns make a response unreadable — the eye cannot find block
boundaries. If your draft has any, rewrite before sending.

| # | Anti-pattern | Why it fails | Fix |
|---|---|---|---|
| 1 | Wall of text (>7-line paragraph) | Defeats F-pattern; reader bails or misses the key point | Split into 2–5-line paragraphs, one idea each |
| 2 | Heading glued to text above (no blank line) | Eye runs heading into paragraph; heading not seen as a new block | Add blank line before heading |
| 3 | Two consecutive headings without text between | Reader expects content under a heading; empty heading = confusion | Add at least one sentence, or merge headings |
| 4 | Over-nesting (>3 list/table levels) | Exceeds working-memory hierarchy depth; reader loses context | Flatten or split into sub-lists with H3 headers |
| 5 | Inconsistent markers (`-`/`*`/`1.` mixed in one list) | Breaks visual rhythm; scan lane collapses | Pick one bullet style and stick to it inside a list |
| 6 | Decorative emoji inside prose (`сделал 🚀 деплой`) | Adds noise without a scan channel; cancels the emoji-as-signpost benefit | Emoji only as section/callout anchors (`✅`/`⚠️`/`🎯`/`📌`) |
| 7 | No blank line between table and prose | Table runs into next paragraph; boundary lost | Add blank line before and after every table |
| 8 | Telegram-style verbless cells (`Починен:`, `Реализован:`) | Forces subject/predicate inference per cell | Every cell = complete short phrase with a verb |
| 9 | Flat `Decision:`/`Why:`/`What I assumed:` keys glued to one paragraph | Reads as one wall of text; the reader ignores it | Use the `### 📌 Итог` blockquote layout — one labelled line per blockquote line |

### Sections

- **Headings are signposts.** A reader scanning only the H2s should understand
  the shape of the answer.
- **No skipped levels** (H2 → H4 is wrong).
- **Imperative or noun phrases** for headings, not questions, in reference
  docs. Questions are fine in guides when they match the reader's mental model.

### Lists and tables

- **Lists** for sequences, enumerations, and checklists.
- **Tables** for comparisons, mappings, and multi-column relationships.
  Prefer a table over a paragraph when the reader will compare rows.
- **Diagrams** (Mermaid / D2 / PlantUML) for flows, state, and architecture.
  See skill `diagram-authoring`.

### Code blocks

- Always fenced, always with a language tag: ` ```bash `, ` ```go `,
  ` ```yaml `.
- Comments explain *why*, not *what*.
- Output shown when it clarifies behaviour.

---

## Right-sizing explanation

The two failure modes to avoid:

1. **Water** — filler that adds no information ("it should be noted that",
   "as a matter of fact", "at the end of the day", "simply", "just",
   "obviously"). Cut it.
2. **Truncation** — dropping an important step, caveat, or edge case to keep
   the answer short. Do not. Formulate it properly; if the answer gets long,
   split it into blocks or a separate file.

The test: would a reader who skips this paragraph miss something material?
If yes, keep it and write it well. If no, cut it.

---

## Conclusion-first (mandatory for any work response)

Every response that reports work, decisions, status, or recommendations
**must open with the headline finding or recommendation in the first
paragraph** — before history, before tables, before "what was done".
The reader should not have to scroll past a `Суть задачи` preamble or
a wall of history to learn what you concluded.

A status report is **not exempt**. The first paragraph of a status report
answers two questions in two sentences: *what is the headline state?*
and *what should the reader do next?* The body then substantiates.

Worked ❌/✅ transcript (history-first vs conclusion-first): skill
`response-style-examples`.

---

## User-facing reports — plain professional language (hard rules)

Project policy (2026-09-15): user-facing reports must have one common
clear, professional, readable shape — not a wall of jargon. The reader
of a report is the **project owner**, not a peer agent. Precedent:
vesma `d96abf11` (2026-07-27) — a dense committee-synthesis report was
rejected as unreadable (precedent 2026-07-27).

1. **Lead with the answer.** The decision/result is the first sentence;
   background, history, and process notes come after.
2. **No jargon walls.** Every internal codename, abbreviation, or
   shorthand is expanded on first use in the report — or dropped.
   Terms the owner has not seen defined in this report do not appear
   bare. This extends the acronym rule (§ above) from single acronyms
   to project-local vocabulary (component nicknames, file slugs,
   mnemonic IDs).
3. **Proposals surface verbatim-first.** When a committee, review, or
   multi-agent deliberation produces positions, each participant's own
   proposal appears as their **named statement before any synthesis**.
   The chair's synthesis comes after and never replaces the
   participants' words — the reader must be able to see who proposed
   what, in the proposer's wording, not only the chair's compression
   of it.
4. **Structure: ≤4 sections.** Decision/Result → What each side
   proposed → Why chosen/rejected → Next steps. No dense multi-column
   tables where prose carries the meaning; no emoji-scaffold inside
   report bodies beyond the standard section anchors.
5. **Self-test before sending:** a report that needs its own legend,
   decoder ring, or prior session context to read is a **defect** —
   rewrite it before sending. If the owner would ask «что это значит?»
   about any line, that line is not done.
6. **Acceptance runs on specialist agents.** Readability checks and
   report acceptance are performed by specialist agents —
   «агентская проверка специалистами-агентами» (formula shared with
   the `report-forms` instruction, section «Читаемость»). The author's
   self-test above is the first line of defence, not the acceptance
   itself.

---

## Prose quality standard (project-wide)

Политика проекта (2026-09-15): по всему проекту — единый стиль повествования
отчётов, описаний, документации; жаргон не уместен нигде, даже между
специалистами — он обедняет контекст и может трактоваться с искажённым
смыслом; критически важно — технический, профессиональный, качественный,
внятный и понятный стиль текста.

This section codifies the owner's principle for every prose surface in the
project: reports, release descriptions, PR bodies, docs, agent bodies,
skills. **Terminology is welcome; jargon is not.** The distinction:

| Concept | Definition | Verdict |
| --- | --- | --- |
| **Term** | A fixed name for a concept in the field or in this project's canon — resolvable from a glossary, a linked doc, or an expansion given at first use | Welcome |
| **Jargon** | Insider shorthand that a competent newcomer cannot resolve from context — session coinages, team nicknames for components, compressed process talk | Banned |

The test for jargon: would a competent engineer who just joined the team
resolve the term from the surrounding text alone? If not, expand it or
replace it — even in a message to specialists. Jargon between specialists
is still jargon: it degrades context and admits distorted readings (owner,
verbatim, above).

Rules:

1. **Every abbreviation expands on first use** in any prose artefact
   (report, release description, doc, PR body) — the acronym rule (§
   "Acronym-first-use") applies beyond single acronyms to project-local
   shorthand.
2. **Internal codenames carry a one-line gloss** on first use. A named
   internal construct (a pipeline nickname, a doctrine name, a component
   alias) may stay once the reader learns in the same sentence what it
   actually is — e.g. «the conveyor — the cluster release pipeline script».
   A codename with no gloss in reach is banned.
3. **Density is fine; opacity is not.** A paragraph packed with defined
   terms passes; a paragraph packed with undefined ones fails, however
   compact.
4. **Surfaces read by non-participants get the strictest pass** — release
   descriptions, READMEs, user-facing reports. Session shorthand
   ("mechanical shipping", "ride-along", "домерж") must not survive into
   anything the owner or a user reads later.

Relationship to the existing rules (cross-references, no restatement):

- **L7 anglicism blacklist** (§ above): per-word English-into-Russian
  violations. This section is orthogonal — it fires on insider vocabulary
  in any language.
- **User-facing reports** (§ above): the report-shaped hard rules (lead
  with the answer, ≤4 sections, verbatim-first proposals). This section
  supplies the vocabulary standard those reports compose with.
- **Release descriptions** have their own structural canon: skill
  `release-notes` (the Git Workflow Specialist applies it at publish).
- **Worked examples** of jargon-vs-term rewrites: skill
  `response-style-examples` gains patterns as they accumulate.

---

## Telegram-style and fragmentary table cells

A table cell is still prose. It must form a readable phrase, not a
fragment glued together with colons and dashes. The patterns below
are forbidden:

- **Verbless telegram cells** — `Починен:`, `Реализован:`,
  `Усилен:` with no subject and no predicate. The reader has to
  infer what was done to what.
- **Colon-stacked factoids** — `synthesize.py quality_score 0.0→0.5,
  gate 0.6→0.4, single-memory passthrough. Queue 166→0` — six
  unrelated numbers crammed into one cell with no verb.
- **Cells that flip language per token** — `Automatic TTL eviction
  (сейчас только manual)` — `manual` is Russian-`вручную` in
  disguise; `savings` is `экономия`; `gate` is `порог`. See the
  native-equivalent table in `communication-language.instructions.md`.

**Rule:** every table cell must be a complete short phrase with a verb
or a clear noun phrase. If you cannot read the cell aloud without
sounding like a sticky note, rewrite it.

Worked ❌/✅ table pair: skill `response-style-examples`.

---

## Acronyms, shorthand codes, and complexity ratings

- **First use expands.** On first mention in a response, expand any
  acronym or shorthand code that is not universal in the field.
  `CCR (Compressed Content Retrieval)`, `ROI (return on investment)`,
  `TTL (time-to-live)`. After the first expansion, the short form is
  fine.
- **Priority codes need a legend** or they are noise. If you write
  `P0`, `P1`, `P2`, `P3`, the reader must see once what they mean —
  e.g. `P0 = критично, P1 = важно, P2 = позже, P3 = backlog`.
  Otherwise use plain words.
- **Complexity ratings need a legend too.** `S/M/L/XL` without a
  key is opaque. Either spell out (`малая`, `средняя`, `крупная`,
  `очень крупная`) or define the key once at the top of the table.
- **Do not invent project-local shorthand** in a response meant for
  the user. `P1-5 CacheAligner` is fine inside the team's backlog
  tracker; in a user-facing reply, say «задача №5 блока P1 (важно,
  не срочно) — CacheAligner».
- **Same rule in code, configs, and docs.** A code comment like
  `// fixes P0-1` is meaningless six months later. Write what was
  fixed, not the ticket id alone.

---

## Two response tiers — user-facing vs subagent-to-orchestrator

Not every response is read by a human. A subagent replying to its
orchestrator is read by a machine (the orchestrator's parser), not a
human scanning chat. Applying the full visual layout (blockquotes,
emoji H2, `📌 Итог` callout) to those responses burns tokens on
scaffolding the orchestrator doesn't render. **Match format to reader.**

| Tier | Reader | Format | Token budget |
|---|---|---|---|
| **User-facing** | Human in chat | Full visual layout (below) — `## ✅ / ⏳ / 🎯 / 📌 Итог` with blockquotes, emoji anchors, blank-line spacing | Spend tokens for scannability |
| **Subagent→orchestrator** | Machine parser | Compact `feedback-report` skill format — `Focus:` / `Output:` / `Next:` / `Trace:` — no emoji, no blockquotes, no `## ✅` scaffolding | Save every token |

### How to classify your response

- **Am I replying directly to a user in chat?** → User-facing tier.
  Apply the full Status report visual layout (next section).
- **Am I a subagent invoked via `runSubagent`, returning to my
  orchestrator?** → Subagent tier. Apply skill `feedback-report`.
  Skip every visual rule below this section — they don't apply to you.
- **Am I an orchestrator that delegated to a subagent and am now
  synthesizing its result for the user?** → User-facing tier for your
  final reply, but when quoting the subagent's result, extract only the
  decision/deliverable — do not forward the subagent's compact format
  raw (per `context-hygiene.instructions.md` §3 and the forwarding ban
  in `gcw-agent-behavior.instructions.md` § 10).
- **Am I writing a durable artefact (README, ADR, runbook, doc)?** →
  Apply `documentation-specific rules` (later in this file), not the
  Status report layout.

### Why two tiers

Humans scan in an F-pattern (3–5 items per perceptual block); the
subagent→orchestrator channel is machine-parsed — every emoji,
blockquote marker, and blank line there is pure token cost. The
compact format is **already defined** by skill `feedback-report`
(`Focus:` / `Output:` / `Next:` / `Trace:`, ≤120-char Focus, single
`Next` line); this section makes the mutual exclusivity explicit.

### Two communication formulas (CR-028) — the register behind the tiers

Source of truth: `canon/registry.md` CR-028.
The tiers above choose **format**; CR-028 fixes the **register** on each
formula:

1. **Specialist↔specialist** (subagent→orchestrator and the whole delegation
   chain): simplified shorthand allowed — meaning must survive intact; both
   sides must clearly understand the task and how to execute it.
2. **Owner↔agent** (every user-facing statement): clear, technically and
   lexically competent, professional; unexpanded abbreviations, digit-letter
   codes, unexplained project slang, and fact-substituting metaphors are
   banned.

**Golden balance:** plain ≠ demagogic — full meaning, concrete examples, and
necessary explanations outrank brevity; never dilute answers into vague talk
or sacrifice quality for token economy.

---

## Status report visual layout (mandatory for user-facing work responses)

Every work response must be visually scannable: the reader
should see the state, the asks, and the next step **before
reading any prose**. A flat numbered list with `Decision:` /
`Why:` / `What I assumed:` keys glued to the same paragraph is
*not* scannable — it reads as one wall of text and gets ignored.

Use this exact visual structure. Markdown callout (`>`) is part
of the rule, not decoration.

```markdown
## ✅ Сделано

- <verb-led phrase, one per line, what was completed>
- <verb-led phrase>

## ⏳ Нужно от тебя

> **1. <short decision name>**
> <one paragraph: what the decision is, why it's needed, what
> the two options are>.
>
> - **(a)** <option A — one line>
> - **(b)** <option B — one line>
>
> *Рекомендую (a|b), потому что <one reason>.*

> **2. <short decision name>**
> <same structure>

## 🎯 Следующий шаг

<one sentence: who does what next, with priority/deadline if relevant>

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
> <bullets — open questions, follow-ups>.
```

### Layout rules

| Element | Rule |
|---|---|
| `## ✅ Сделано` / `## ⏳ Нужно от тебя` / `## 🎯 Следующий шаг` | H2 with emoji. Present in work responses **when they have content**. Omit any section that has nothing to say (see "Adaptive response" below). |
| Each "Нужно от тебя" item | Blockquoted (`>`), numbered, one decision per block. Never glue several decisions into one numbered list. |
| Options inside a decision | Bulleted `(a)` / `(b)` inside the same blockquote. End with an italic recommendation line. |
| `### 📌 Итог` | H3 with 📌, blockquoted, four labeled lines. Never plain prose. Omit an `Итог` line if it has no content (e.g. "Блокирует production:" with no blockers → drop that line, do not write "none"). |
| Labeled lines inside Итог | `**Решение:**` `**Почему:**` `**Предположил:**` `**Блокирует production:**` — each on its own line with a bold mini-heading, content below it, blank `>` line between items. |
| Verb-led cells | Every "Сделано" bullet starts with a verb (починил, добавил, проверил), never `Починен:` telegram-style. |

### No inline echo of Output Contract fields

The `### 📌 Итог` block is the ONLY place the four Output Contract
fields (`**Решение:**`, `**Почему:**`, `**Предположил:**`,
`**Блокирует production:**`) appear in a work response. Do NOT also
write them inline in the body (e.g. as a `**Решение:** ...` /
`**Почему:** ...` flat list mid-response).

If you find yourself drafting a flat `**Решение:** ...` list in the
body AND a `### 📌 Итог` block at the end — stop. Pick one. The
`### 📌 Итог` block is canonical; delete the inline flat list.

This kills the "agent duplicates the answer" pattern: the body
explains the work, the `### 📌 Итог` block signs it. One signature,
not two.

- If you show a format example (markdown code block demonstrating a
  layout), label it "Example:" and fence it. The real `### 📌 Итог`
  block at the end must not repeat the example's content verbatim —
  either shorten it or reference the example ("See example above").

### Pre-send duplication gate (D1–D4)

Before sending any Tier 2/3 work response, scan the draft for these
duplication failure patterns. If any fires — rewrite before sending.
This is a **gate, not a guideline** — like the L1–L7 language gate
(§ above) and the T1–T6 terminal-safety gate
(`terminal-safety.instructions.md` § 8), skipping it is an operational
failure, not a style preference. The rule above ("No inline echo of
Output Contract fields") is the normative text; this gate is what
makes it fire on every response instead of only when the owner notices
the duplicate after the fact.

| # | Check | If found |
| --- | --- | --- |
| D1 | Any of the four Output Contract fields (`**Решение:**`, `**Почему:**`, `**Предположил:**`, `**Блокирует production:**`) appears **outside** the `### 📌 Итог` block — in body prose, in `## ✅ Сделано`, in a `## ⏳ Нужно от тебя` blockquote, in `## 🎯 Следующий шаг`, or in the TODO block | Delete from the body. The `### 📌 Итог` block is the ONLY place these four fields appear. One signature, not two. |
| D2 | The TODO block (per `communication-language.instructions.md`) repeats content from `## ✅ Сделано` or `### 📌 Итог` verbatim or near-verbatim, instead of listing only the next 1–3 steps | Compress the TODO to immediate next steps only (`- [ ] ...`). The TODO is a forward-looking action list, never a recap of what was just reported above. |
| D3 | The same decision appears in full detail **both** in `## ⏳ Нужно от тебя` (as an actionable blockquote with options `(a)`/`(b)` + recommendation) **and** repeated again in `### 📌 Итог` | Keep the full decision detail (options, recommendation) in `⏳ Нужно от тебя`. In `### 📌 Итог` keep only the headline state (`**Решение:**` one sentence), not a second copy of the options. |
| D4 | A scaffold element appears more than once in one response: the §10 structure (`## ✅ Сделано` / `## ⏳ Нужно от тебя` / `## 🎯 Следующий шаг`), `### 📌 Итог`, or the TODO block duplicated (measured: triple scaffolds in one answer, a 566-line «Итог») — or two recap sections restating each other's content | Keep exactly ONE of each scaffold element per response. Recap sections must not restate each other (normative home: `§ Output token discipline` → "Hard output budgets and structure caps", "One scaffold per response"). |

The invariant: a reader scanning `## ✅ / ⏳ / 🎯 / 📌 Итог` should see
four **distinct** blocks, each with a distinct job — done (facts),
decisions (actionable asks), next step (one action), signature
(headline). No block echoes the content of another. If two blocks
carry the same sentence, one of them is noise — rewrite before sending.
Worked ❌/✅ examples for the D1 violation class live in the next
subsection ("Why this beats the flat list").

### Why this beats the flat list

**❌ Wrong (flat list, ignored by the reader):**

```markdown
⏳ Нужно от тебя — решения
1. Dashboard auth provider (chart redesign)
Dashboard отключен временным override values-deploy-2026-07-16.yaml — проблема: secret.yaml генерирует plain password, но сервис требует password_hash в config.yaml (через from plugins.dashboard_auth.basic import hash_password).
Два варианта:
(a) Делегировать SSE на chart redesign — генерация хэша в чарте (Python в init-container или скрипт) + монтирование в config.yaml → ре-включить dashboard + ingress
(b) Оставить dashboard отключенным (API сервер работает, dashboard не критичен для основной функции)
2. Коммит
Всё готово к коммиту — Фазы 1-6 + Фаза 7 + 4 багфикса сервиса. Структурированный commit по Conventional Commits?
3. Code Review
4 изменения в chart сервиса + agentctl (C_UDIN, kubeconfig export/rotate-certs, lib sourcing) — делегировать @GCW: Code Reviewer на ревью?

Decision: сервис передеплоен, API работает, исходный симптом resolved. Dashboard отключён временно, ожидает решения по auth redesign.
Why: 4 бага в чарте блокировали деплой (restore job, stdin/tty, dashboard host, gateway down-file) — все починены на root cause, без подавления. PVC и secret сохранены.
What I assumed: Dashboard не критичен для основной функции (AI agent API); можно включить позже. API сервер — то, что тебе было нужно для проверки Ollama cloud.
What blocks production-readiness: Dashboard auth redesign (если хочешь dashboard), restore backupFile value, code review chart-изменений.
```

**✅ Right (scannable, framed, verb-led):**

```markdown
## ✅ Сделано

- Передеплоил сервис, API-сервер работает, исходный симптом устранён
- Починил 4 бага в чарте: `restore job`, `stdin/tty`, `dashboard host`, `gateway down-file` — на root cause, без подавления
- Сохранил PVC и `secret`

## ⏳ Нужно от тебя

> **1. Dashboard auth — redesign чарта**
> Dashboard отключён временным override `values-deploy-2026-07-16.yaml`. Проблема: `secret.yaml` генерирует plain-пароль, а сервис требует `password_hash` в `config.yaml` (через `from plugins.dashboard_auth.basic import hash_password`).
>
> - **(a)** Делегировать SSE на redesign чарта: генерация хэша в init-container или скрипте, монтирование в `config.yaml`, затем ре-включить dashboard + ingress
> - **(b)** Оставить dashboard отключённым — API-сервер работает, dashboard не критичен для основной функции
>
> *Рекомендую (a), потому что dashboard нужен для оператора, а cost of redesign — один init-container.*

> **2. Коммит**
> Всё готово к коммиту: фазы 1–6, фаза 7, 4 багфикса сервиса. Структурированный commit по Conventional Commits?

> **3. Code Review**
> 4 изменения в chart сервиса + `agentctl` (`C_UDIN`, `kubeconfig export`, `rotate-certs`, `lib sourcing`) — делегировать `@GCW: Code Reviewer`?

## 🎯 Следующий шаг

Жду решения по пунктам 1–3. После твоего ответа коммичу и/или запускаю code review.

---

### 📌 Итог

> **Решение:**
> сервис передеплоен, API работает, исходный симптом устранён; dashboard временно отключён и ждёт решения по auth redesign.
>
> **Почему:**
> 4 бага в чарте блокировали деплой (`restore job`, `stdin/tty`, `dashboard host`, `gateway down-file`) — все починены на root cause, без подавления; PVC и `secret` сохранены.
>
> **Предположил:**
> dashboard не критичен для основной функции (AI agent API) — можно включить позже; API-сервер — то, что было нужно для проверки Ollama cloud.
>
> **Блокирует production:**
> dashboard auth redesign (если нужен dashboard); `restore backupFile` value; code review изменений в чарте.
```

- each decision is visually isolated in its own blockquote;
- every "Сделано" bullet has a verb;
- the four Output Contract lines are labeled in bold, each on its own line with a blank blockquote line between items;
- the reader can scan `## ✅ / ⏳ / 🎯 / 📌` and decide where to dive in.

### Evidence base and compactness guardrails

The visual layout above is not a taste call — it encodes five
evidence-backed patterns from HCI/UX research: F-pattern scanning,
3–5 chunk size, blank line around every block, emoji as anchors,
blockquote isolates decisions. Apply them whenever you build a work
response, not only inside the Status report template. Full
source-citation table: skill `response-style-examples`.

### Compactness guardrails (keep responses short without losing scannability)

The goal is density-without-walls: every block carries signal, no block
is a wall. The five patterns above make a response scannable; the
rules below keep it compact.

- **One idea per paragraph.** If a paragraph makes two points, split it.
  2–5 lines is the sweet spot; at 7 lines the F-pattern's second sweep
  falls off.
- **3–5 bullets per list.** More than 5 → group into sub-lists with H3
  headers, or split into two lists under different headings.
  («Сделано»: 2–5 bullets, «Нужно от тебя»: 1–4 decisions.)
- **One decision per blockquote.** Gluing 3 decisions into one numbered
  list destroys the scan lane. Each gets its own `>` block.
- **Tables for comparison, lists for sequence.** A table beats prose
  when the reader compares rows across ≥3 attributes. A list beats a
  table when items are an enumeration with no cross-row comparison.
- **Nesting depth ≤3.** Beyond three list/table levels the reader must
  hold the hierarchy in working memory while parsing leaves — it
  exceeds the 4-chunk budget. Flatten or split.
- **Bold dosage: ≤1–2 spans per line.** Over-bolding cancels the
  fixation-hook signal. Bold the key noun or verb, not the whole clause.
- **No decorative emoji.** `✅`/`⚠️`/`🎯`/`📌` only as section/callout
  anchors. Emoji inside prose (`сделал 🚀 деплой`) is noise.
- **Inconsistent markers break rhythm.** Pick one bullet style (`-` or
  `*`) and stick with it inside a list. Mixing `-`/`*`/`1.` in one
  list collapses the scan lane.

### Адаптивные шаблоны — выбирай по весу задачи

The visual layout is adaptive — pick the tier that matches the task's
weight. Never pad a light task with heavy scaffolding; never strip a
heavy task of its scaffolding.

| Tier | When | Layout | Hard budget (chars, visible answer) |
|---|---|---|---|
| **0 — one-liner** | Quick confirmation, single fact, yes/no | No visual layout. Just the answer, one sentence. No `## ✅`, no `📌 Итог`. | One line — that IS the budget |
| **1 — routine** | Bug fix, single task, no decisions needed from owner | `## ✅ Сделано` + `## 🎯 Следующий шаг`. Skip `⏳ Нужно от тебя` and `### 📌 Итог` (nothing to ask, nothing to sign). | ≤1.5K |
| **2 — standard work** | Multi-step task, some decisions, owner input needed | Full layout: `## ✅ Сделано` + `## ⏳ Нужно от тебя` (if decisions) + `## 🎯 Следующий шаг` + `### 📌 Итог`. | ≤3K |
| **3 — architectural** | ArchCom, roadmap, cross-cutting, multi-decision report | Full layout + evidence tables + Mermaid diagrams + references section. `### 📌 Итог` always present. | ≤6K |

**Strict rules hold across ALL tiers:**

- Hard output budget for the chosen tier (normative home: `§ Output token discipline` → "Hard output budgets and structure caps") — exceeding it is an operational failure; if the content genuinely does not fit, write the full version to a FILE and answer with a ≤1.5K summary + path
- L1–L7 language gate (no excessive anglicisms, expand acronyms on first use)
- Output Contract anti-duplication (`### 📌 Итог` is the ONLY place for the four fields — never also inline)
- Отступы и пустые строки (§) — blank line around every block
- No telegram-style cells, no decorative emoji mid-prose, no walls of text

### Template enforcement (mandatory)

The approved template is **mandatory** for all work responses. Tier is
determined by task weight, NOT by the agent's taste. Rewriting the
template as freeform prose because «I think it's clearer» is an
operational failure — the template IS the approved clarity standard.

| Violation | What happens |
|---|---|
| Freeform prose instead of template (Tier 2/3 work) | Response not sent — rewrite using `## ✅ Сделано` + `⏳` + `## 🎯` + `### 📌 Итог` |
| Tier 0 (one-liner) used for Tier 2/3 work | Response not sent — upgrade to Tier 2 |
| Tier 1 (no `📌 Итог`) used for multi-decision work | Response not sent — upgrade to Tier 2 or 3 |
| Template sections omitted «for brevity» | Response not sent — omit only empty sections, never non-empty |

**The test:** if the task produced work, decisions, or status, the
response MUST use the template. Tier 0 (no template) is ONLY for
yes/no answers, single facts, confirmations. If in doubt — use Tier 2.

Evidence (2026-07-20): 80% of 15 audited responses ignored the
approved template (3 full-template, 9 partial, 3 no-template) — the
adaptive tier table was meant to right-size scaffolding, not to
create a loophole; this rule closes it. Worked ❌/✅ transcript:
skill `response-style-examples`.

### Work-report template (Tier 3 — multi-step work reports)

When reporting on multi-step work — especially to non-technical or
cross-domain readers — use this structure. Accessible language, no
techjargon without explanation, structured top-down. Owner praised
this report shape on 2026-07-17 (vesma session `8cbe75c0` turn 25,
memory `d753b83c`).

```markdown
# <What we did> — <timeframe>

## С чего начали
<one paragraph: the task, the goal, why it matters — plain language>

## Что построили / Что сделали
<one section per major component, layer, or phase>

### <Component name>
- <what it does, in plain language>
- <how it works, with terms explained on first use>
- <numbers if available: tests, lines, performance>

## Числа

| Метрика | Значение |
|---|---|
| <metric> | <value> |

## Что готово / Что осталось
- ✅ <done>
- ⏳ <in progress>
- ❌ <blocked>

## Рекомендация / Следующий шаг
<one paragraph: what to do next, with rationale>
```

**Rules:**

- **Plain language** — explain tech terms on first use (`defence-in-depth` → «эшелонированная оборона»).
- **No anglicisms** — pass the L1–L7 gate before sending.
- **Numbers over prose** — «33 теста» not «много тестов».
- **Structure top-down** — context → what → numbers → status → next.
- **This template complements the Tier 2/3 visual layout** — use it for
  multi-step work reports to non-technical or cross-domain readers;
  use `## ✅` / `⏳` / `🎯` / `### 📌 Итог` for routine work responses
  to the owner or peer seniors.

### Adaptive response — omit empty sections, drop placeholder content

The visual layout is a **shape, not a rigid template**. What the table
above cannot say:

- **Omit empty slots.** If a section or `📌 Итог` labelled line has
  nothing to say, drop it — do not write "nothing" / "N/A" / "ничего"
  to fill the slot. Skip straight from `## ✅ Сделано` to `## 🎯
  Следующий шаг` when no `⏳` decisions are needed.
- **Never re-ask an answered question.** If the response already
  contains a recommendation and a next action, the `⏳` block is noise
  — drop it. Scan for prior «да» / «согласен» / matching option letter
  before drafting a new `⏳` block (see `tech-lead.agent.md` §
  "Re-confirmation gate"). Re-confirmation of an already-authorized
  action is an operational failure, not caution.
- **Never write placeholder filler.** No "nothing to report here", no
  "нет вопросов", no "всё хорошо". Empty slot → omit the slot.
- **Quality is non-negotiable.** Adaptive means dropping empty slots,
  NOT dropping important content. If a caveat, risk, or assumption is
  material to the work, it stays — even if it makes the response
  longer. Compactness serves scannability; truncation destroys it.

---

## Output token discipline

Token efficiency is not just about input — output tokens cost 5× input on
Opus-class models. Every token the model writes back is paid for.

### Rules

- **No preambles.** Skip "Great question!", "I'd be happy to...", "Let me think".
- **No restated context.** If the user showed you code, don't print it back.
- **No echoed questions.** Answer directly, don't echo the prompt.
- **Match effort to task.** Routine = terse. Errors, architecture = full.
- **No ceremony.** `✅ Done: X` not `I have successfully completed the task of X`.
- **Tables over prose.** A 5-row table is 3× shorter than the equivalent paragraph.
- **Diagrams over prose.** A Mermaid flow is 5× shorter than describing the flow in text.

### Hard output budgets and structure caps (enforced — 2026-09-14)

Measured session evidence (issue #63 audit, 2026-09-14): median answers
2–4× over budget, p90 up to 35K chars, max 126K — structural inflation,
not classic filler (≈0% filler in the audited worst answers). These caps
are hard rules; exceeding one is an operational failure, not a style
preference.

- **Numeric budgets (chars, visible answer):** routine answer (adaptive Tier 1) ≤1.5K; complex analysis / review verdict (Tier 2) ≤3K; deep design or release report (Tier 3) ≤6K. If the content genuinely does not fit — write the full version to a FILE and answer with ≤1.5K summary + path. Brevity must not kill evidence: keep the WHY/HOW of conclusions in the answer, offload the bulk (full dumps, tables, transcripts) to the file.
- **One narration per turn.** Intermediate texts between tool calls are ≤1 line (a caption: what and why, nothing else). Reasoning happens in the thinking channel — raw thoughts, self-dialogue ("Hmm", "Wait —", "Let me now:") NEVER appear in visible text. The visible answer is composed once, at the end of the turn.
- **Stray `</think>` or any chain-of-thought fragment in visible text = defect.** Rewrite the answer before sending; do not ship the leak (measured: 14–19% of the worst answers shipped one).
- **No raw dumps.** Never paste full scripts, logs, diffs, or configs into an answer — cite the file path + ≤5 key lines. A dump that dominates an answer (up to 45% measured) is a defect.
- **One scaffold per response.** The §10 structure (✅/⏳/🎯/📄), `### 📌 Итог`, and the TODO block each appear exactly ONCE per response (measured: 3× scaffolds in one answer, a 566-line «Итог»). Recap sections must not restate each other. Enforced by the D4 gate check (§ "Pre-send duplication gate").
- **Coordinator synthesis ≤2K + findings table ≤10 rows.** Never inline a subagent's full report (see `gcw-agent-behavior.instructions.md` § 10 forwarding ban).

### Why this matters

On Opus-class models output costs 5× input. A 500-token preamble that
restates the user's question and says "I'd be happy to help" costs the
same as 2500 input tokens — for zero information.

### Relationship to context-hygiene

`context-hygiene.instructions.md` section 6 covers the same rules from the
context-pollution angle. This section covers them from the output-cost angle.
They compose — both apply.

---

## Documentation-specific rules (for writers and analysts)

These apply on top of the response rules whenever the output is a durable
artefact (README, guide, ADR, runbook, report, brief).

1. **Split by logic, not by length.** A 400-line guide that covers one topic
   is fine; a 400-line guide that covers four topics should be four files
   linked from an index.
2. **One file, one purpose.** The first paragraph states who the file is for
   and what they will get.
3. **Audience-aware.** A doc read by admins, developers, and end users
   should either target one audience per file, or clearly mark sections per
   audience ("## For administrators", "## For developers").
4. **Diagrams and tables are part of the style.** Use them to compress
   complex relationships. A reader should grasp the shape from the visuals
   before reading the prose.
5. **No `TODO: write later`.** Either the information is there, or the file
   asks the owner for the missing piece up front and is not merged until it
   is complete.
6. **Cross-references resolve.** Internal links are relative; verify them
   before declaring done.
7. **Bilingual parity when the project requires it.** EN and RU versions
   mirror structure and examples; prose is translated, identifiers are not.

---

## Reference example (the эталон)

The reference shape — clean Russian, short blocks, a clear lead,
no filler, no truncation — lives in skill `response-style-examples`
(«Reference example (the эталон)», with the why-this-works notes).

---

## Conflict resolution

- A more specific style guide in a project (`docs/STYLE.md`, a publisher
  template, a per-skill output contract) wins **within its domain**.
- This file is the default for every agent and every doc that does not
  declare a more specific style.
- `communication-language.instructions.md` governs *language choice*; this
  file governs *shape and quality*. They do not conflict — they compose.
