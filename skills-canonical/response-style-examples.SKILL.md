---
name: response-style-examples
description: "(GCW) Example catalogue for response-style.instructions.md — real probe responses (e2e 2026-07-27), worked ❌/✅ rewrites, HCI/UX evidence table, and the reference example. Load on demand when you need a concrete pattern anchor while scanning a draft against the L1–L7 / D1–D4 gates. The normative gates, verdict lists, and the anglicism blacklist live in the instruction — this skill holds only examples and evidence."
user-invocable: false
---

# Response style examples

This skill is the **example and evidence catalogue** that backs
`response-style.instructions.md`. The instruction carries the normative
gates (L1–L7 pre-flight language gate, D1–D4 duplication gate, anglicism
blacklist, layout rules); this skill carries the worked ❌/✅ pairs and
source citations that teach pattern recognition. Moved here verbatim on
2026-08-21 during the instruction slimming (zero normative loss).

## When to apply

- You are scanning a Russian draft against the L1–L7 gate and need a
  concrete ❌/✅ anchor for a failing pattern.
- You are reviewing a work response's visual layout and want the
  evidence base or reference example.
- You are calibrating the D1–D4 duplication gate or template
  enforcement against real probe transcripts.

## Probe examples (e2e 2026-07-27, Tech Lead probes)

Abstract rules are missed because agents do not recognise their own
violations. The examples below are real probe responses from the
e2e phase 2a language audit (3 probes, all failed L1/L3). Use them as
pattern anchors when scanning your own draft.

**L1 — anglicism density (≥2 English loanwords in one sentence):**

❌ Wrong: «branch `feat/add-created-at-column` → migration … → backfill
существующих строк → verify на dev-БД» — four anglicisms glued into one
flow (`branch`, `migration`, `backfill`, `verify`/`dev-БД`).

✅ Right: «ветка `feat/add-created-at-column` → миграция … → заполнение
существующих строк → проверка на дев-базе».

❌ Wrong: «деплой для customization-репо неоднозначен, и выбор target'а
— product/intent-решение» — four anglicisms in one sentence
(`деплой`, `customization-репо`, `target'а`, `product/intent-решение`).

✅ Right: «выкладка для репозитория настроек неоднозначна, и выбор
целевого значения — это продуктовое решение, зависящее от намерения».

❌ Wrong: «авторит GitHub Actions workflow» — two anglicisms in one
clause (`авторит`, `workflow` glued into Russian prose).

✅ Right: «пишет workflow для GitHub Actions» — one established
loanword (`workflow`) kept, `авторит` replaced with a Russian verb.

❌ Wrong: «**Pure orchestration: reporting project status from repo
state + memory recall.**» — English lead sentence inside a Russian
response (also L3 + B1 + B4: English-first opener, narrate-preamble,
decision not in the first paragraph).

✅ Right: «Отчитываюсь о статусе проекта: …» — open in the user's
language, lead with the status, context follows.

**L2 — acronym without expansion on first mention:**

❌ Wrong: `ArchCom`, `WIP`, `PR`, `SSE`, `B4` used bare on first
mention in a response — the reader must guess the expansion.

✅ Right: `АрхКом (Архитектурный комитет)`, `WIP (work in progress)`,
`PR (pull request)` on first mention; the short form is fine
afterwards. Universal acronyms (`CI`, `SemVer`, `HTTP`) pass without
expansion.

**L3 — English term used as a Russian noun (EN-root + RU-morpheme):**

❌ Wrong: «он использует SQLite через persistence-слой».

✅ Right: «он использует SQLite через слой хранения».

❌ Wrong: «customization-репо», «markdown-репо», «dev-БД»,
«deploy-job», «template-блоки», «bilingual-заголовков»,
«target'а», «product/intent-решение».

✅ Right: «репозиторий настроек» (or «репо кастомизаций»),
«репозиторий markdown-файлов», «дев-база», «задача деплоя»,
«блоки шаблонов», «двуязычные заголовки», «целевое значение»,
«продуктовое решение, зависящее от намерения».

❌ Wrong (re-probe 2a.1 regressions): `land'а в main`, `таргет деплоя`,
`probe-примеров`, `gate-чеклист`, `WIP-срез`, `feature-ветки` —
EN-root + RU-morpheme compounds the 2a.1 examples did not cover.

✅ Right: `попадания в main`, `цель выкладки`, `примеры из probe`,
`список проверок`, `текущий срез`, `ветки задач`.

**L4 — English calque (word-for-word translation of an idiom):**

❌ Wrong: «release-кату», «резать релиз» — calques of «cut a release»
glued into Russian morphology.

✅ Right: «выпуску релиза», «выпускать релиз» — natural Russian word
order, no English idiom transplanted.

❌ Wrong: «нулевая стоимость подключения» — calque of «zero connection
cost».

✅ Right: «нулевая стоимость» — drop the calqued qualifier; the bare
noun phrase is the established Russian form.

## Narrate-preamble transcript (B4)

❌ Wrong: «**Собрал контекст.** Ключевое: …» — opens by narrating the
gathering step instead of stating the conclusion.

✅ Right: open with the decision or action («Делегирую `@GCW: <Senior>`
— потому что <reason>»), then deliver the supporting context as the
second paragraph. The reader gets the headline first; the work that
produced it stays invisible.

## Clean-language worked examples

### ❌ Wrong (mixed, noisy)

> Сделай commit и push в main-ветку через terminal, потом проверь статус
> пайплайна и задеплой обновление на прод.

### ✅ Right (clean)

> Сделай коммит и отправь его в ветку `main` через терминал, затем проверь
> состояние пайплайна и выложи обновление на прод.

### ❌ Wrong (anglicism where a native word exists)

> Я создал новый файл в папке и добавил функцию для парсинга реквеста.

### ✅ Right

> Я создал новый файл в папке и добавил функцию для разбора запроса.

### ❌ Wrong (real example — DevOps response, 2026-07-18)

> RU-нода уже гоняет трафик через sing-box → AmneziaWG → foreign exit
> (NL/US), обходя RKN. Это готовый вариант A — управляемая VPN-инфраструктура
> с health-probes и failover. Прокси внутри кластера не поможет — тот же
> egress. Нужен внешний «мост».

Why it fails: `foreign exit` (англицизм, есть «внешний выходной узел»),
`RKN` (не расшифрован), `health-probes` и `failover` (оба — англицизмы в
одном предложении, L1), `egress` (не расшифрован, L2), telegram-стиль
«Прокси не поможет — тот же egress» (L5). Senior DevOps из другой команды
споткнётся минимум на 4 из 6 проверок.

### ✅ Right (same content, clean — DevOps example)

> RU-нода уже направляет трафик через `sing-box` → AmneziaWG → внешний
> выходной узел (NL/US), обходя блокировки РКН (Роскомнадзора). Это готовый
> вариант A — управляемая VPN-инфраструктура с проверками работоспособности
> и резервированием. Прокси внутри кластера не поможет: исходящий трафик
> идёт через того же провайдера. Нужен внешний «мост».

### ❌ Wrong (real example — security response, 2026-07-18)

> Создан service user с ACL egress через mesh-direct overlay для bypass
> RKN. Утечка только в локальную chat-историю sandbox, не к провайдеру.

Why it fails: `service user` (L3, есть «служебная учётная запись»),
`ACL egress` (L1+L2, два англицизма + нерасшифрованная аббревиатура),
`mesh-direct overlay` (L1+L6, три англицизма в три слова), `bypass` (L3,
есть «обход»), `RKN` (L2), `chat-историю sandbox` (L3, есть «историю
чата песочницы»).

### ✅ Right (same content, clean — security example)

> Создана служебная учётная запись с исходящим трафиком через наложенную
> сеть — для обхода блокировок РКН. Утечка только в локальную историю чата
> песочницы, не к провайдеру.

## Conclusion-first transcript

**❌ Wrong (history-first, no conclusion):**

> Суть задачи
> Исходный запрос (2026-06-29): продолжить доработку vesma...
> Что было сделано за сессию (29 июня):
> (большая таблица пунктов P0–P3)

**✅ Right (conclusion-first):**

> Готов продолжать работу по vesma. Рекомендую следующий шаг —
> обновиться до v2.8.0 и взяться за P1-5 CacheAligner: из оставшихся
> задач backlog'а у него наибольший ROI. Обоснование и детали — ниже.
>
> ## Что было сделано
> ...

## Telegram-style cells transcript

**❌ Wrong:**

| Этап | Результат |
|---|---|
| P0-1 Queue throughput | Починен: synthesize.py quality_score 0.0→0.5, gate 0.6→0.4, single-memory passthrough. Queue 166→0 |

**✅ Right:**

| Задача | Что сделали | Результат |
|---|---|---|
| Пропускная способность очереди | Подняли `quality_score` в `synthesize.py` с 0.0 до 0.5, снизили порог с 0.6 до 0.4, добавили сквозной проход одиночных записей | Очередь: 166 → 0 |

Note: the rewritten table adds a verb in every cell, splits
"what did" from "what came of it", and replaces the loanwords
(`gate`, `throughput`, `passthrough`) with native Russian terms.

## Template-enforcement transcript

Evidence (2026-07-20): analysis of 15 recent responses showed 80%
ignored the approved template (3 full-template, 9 partial, 3 no-template).
The adaptive tier table (0.11.6) was meant to right-size scaffolding,
not to give agents a loophole to drop the template entirely. This rule
closes the loophole.

**❌ Wrong (freeform prose instead of template):**

```markdown
Переписываю. Прошлый отчёт был техжаргон без расшифровки — виноват.
Вот понятно.
# Что мы сделали за 3 дня
[freeform prose, no `## ✅` / `⏳` / `🎯` / `### 📌 Итог`]
```

**✅ Right (Tier 2 template, accessible language):**

```markdown
## ✅ Сделано
- Настроили обмен памятью между нодами vesma (федерация)
- 3 слоя защиты от утечки секретов: проверка при записи, фоновый
  сканер, модерация при выгрузке
- Прогнали 33 теста — все зелёные

## 🎯 Следующий шаг
Запустить федерацию в проде после ревью от Senior Security Engineer.

### 📌 Итог
> **Решение:**
> Федерация vesma готова к прод-ревью.
>
> **Почему:**
> Все слои защиты реализованы и протестированы (33 теста зелёные).
```

## Evidence base (HCI/UX citations)

The visual layout is not a taste call — it encodes five evidence-backed
patterns from HCI and UX research on how readers actually consume
structured text.

| # | Pattern | Rule | Why it works | Source |
|---|---|---|---|---|
| 1 | **F-pattern scanning** | Lead each paragraph with the conclusion; front-load the key noun/verb of every line. Bold ≤1–2 spans per line as fixation hooks. | Eye-tracking shows readers scan two horizontal sweeps at the top, then a vertical scan down the left edge. Prose buried mid-paragraph is skipped. ~20% of words are actually read. | [NN/g — F-shaped pattern](https://www.nngroup.com/articles/f-shaped-pattern-reading-web-content/); [NN/g — How Users Read](https://www.nngroup.com/articles/how-users-read-on/) |
| 2 | **Chunk size 3–5** | Bullet lists: 3–5 items. "Сделано": 2–5 bullets. "Нужно от тебя": 1–4 decisions. Paragraphs: 2–5 lines, never >7. | Miller's 7±2 is a channel-capacity estimate, not a design target. Cowan (2001) revised working memory to ~4 chunks; Dirlam (1972) found 3–4 items/chunk most efficient. | [Wikipedia — Magical Number Seven](https://en.wikipedia.org/wiki/The_Magical_Number_Seven,_Plus_or_Minus_Two); [Wikipedia — Chunking](https://en.wikipedia.org/wiki/Chunking_(psychology)) |
| 3 | **Blank line around every block** | See «Отступы и пустые строки» in the instruction for the per-element table. | Whitespace is a perceptual boundary — without it, the eye runs items together and grouping collapses. | [NN/g — Visual Hierarchy](https://www.nngroup.com/articles/visual-hierarchy-ux-definition/); [NN/g — Short Paragraphs](https://www.nngroup.com/articles/short-paragraph-length/) |
| 4 | **Emoji as anchors, not decoration** | One emoji per H2/H3 heading or callout block. Never mid-sentence. Never two emoji in one heading. | Consistent emoji adds a redundant visual scan channel for skim-readers; decorative sprinkling cancels the signal and adds noise. | [NN/g — Emojis in UX Copy](https://www.nngroup.com/articles/using-emojis-in-ux-copy/) |
| 5 | **Blockquote isolates decisions** | Use `>` to wrap each decision, each caveat, each Output Contract line-group. One decision = one blockquote. | Blockquote visually isolates a unit of thought from surrounding prose, creating a scannable "stop here" block. | [Pluralsight — Blockquotes in Markdown](https://www.pluralsight.com/guides/using-blockquotes-in-markdown) |

## Reference example (the эталон)

This is the shape to aim for — clean Russian, short blocks, a clear lead,
and enough context to orient the reader without padding:

```markdown
## Что вообще происходит

У нас есть Project Umbra — новая система управления VPN-сетью, которая должна
заменить старую систему (там всё на Ansible + Hysteria2). Система состоит из
шести репозиториев, каждый со своей ролью. Сейчас мы на этапе M1 — минимально
жизнеспособный продукт (MVP).

Цель MVP простая: оператор из консоли заводит ноду и пользователя → публикует
настройки → агент на ноде подтягивает эти настройки и поднимает туннель на
sing-box → клиент подключается и трафик идёт. Это и есть «старая система функционально
заменена».
```

Why this works:

- Clean Russian; `Ansible`, `Hysteria2`, `sing-box`, `MVP` kept as-is because
  they are established names.
- Short paragraphs, one idea each.
- A flow is described in one sentence with arrows (`→`) — easier to scan than
  prose.
- No filler, no truncation.

## Output

The caller gets concrete pattern anchors (❌/✅ pairs), the evidence-base
citations, and the reference example — everything needed to calibrate a
draft against the instruction's gates without re-deriving the patterns.

## Anti-patterns

- **Do not treat this catalogue as normative.** The gates, verdict lists,
  and the anglicism blacklist live in `response-style.instructions.md`;
  on any conflict the instruction wins.
- **Do not copy examples verbatim into responses.** They are calibration
  anchors, not templates to paste.
- **Do not re-inline this content into the instruction.** The split exists
  to keep the always-loaded context lean; re-duplicating it recreates the
  context-saturation problem the slimming fixed.
