---
applyTo: '**'
description: Session closure protocol — next-session brief, start message (primary consumer = the successor session, delivered by self-rotation CR-062; owner paste = the spawn-failure fallback), memory fixation, final closure report (TERMINAL per CR-082 unless a real gate exists), the archive-ready title marker `{В АРХИВ!}` (CR-081); interrupted-session fallback (always-on)
---

# Session lifecycle — the closure protocol

> Политика проекта (2026-10-22): по завершении всего запланированного на
> сессию — бриф следующей сессии, ГОТОВОЕ стартовое сообщение для новой
> сессии, фиксация всего в памяти, финальный отчёт-закрытие владельцу.
> Always-on for every project.

## Applies to all agents

This rule governs how a working session ENDS. The roadmap and mid-flight
delta cadence live in `progress-reporting.instructions.md`; this file owns
the four end-of-session artifacts. Skipping any of them is an operational
failure, not a style issue.

## Why this exists

Practice across the vesma ecosystem shows the asymmetry: sessions that
closed with a brief + a ready start message resumed losslessly — the
successor executed the pre-registered decision rules from the brief without
re-asking a single question. Sessions that closed in chat alone forced the
successor into archaeology (diff-reading, stash rescue, re-derivation of
decisions), and crash-killed sessions lost their plan entirely until a
successor wrote a recovery card post-hoc. The owner should never have to
compose the next session's kick-off himself — the closing session prepares
it; and since CR-062 (owner supplement №2, 2026-12-10) the closing session
also DELIVERS it itself: self-rotation spawns the successor session and
hands the start message over as its mandate — the owner's paste is the
fallback for a failed spawn.

## The closure rule

A session is CLOSED only when its planned work is done AND all four
artifacts exist:

1. **Next-session brief** — the continuation point as a durable card:
   - exact resume point: repo/worktree paths, branches, commit SHAs,
     staged-vs-committed-vs-untracked state of every live artefact;
   - what is done (verified only — same bar as reporting) and what is next,
     as an ordered list;
   - ready-to-run command(s) — copy-paste level, syntax verified against
     the real tool at writing time;
   - decision rules in force: pre-registered gates, owner's standing orders
     and verdicts the next session must honor (this is what made the
     lossless resumes lossless — rules travel in the brief, not in chat);
   - «ждут владельца» decisions, one per line, with recommendations;
   - environment facts (tool paths, board/store locations, entry points)
     RE-VERIFIED at writing time — never copied forward from an older brief
     unverified (a stale tool path in a copied brief once cost a debugging
     detour);
   - predecessor semantics: the new brief names the brief it supersedes and
     marks that one «исполнен»/superseded. One ACTUAL brief per project at
     any time — no forked truths.
2. **Ready-to-paste start message** — a compact kick-off prompt whose
   PRIMARY consumer is the successor session itself: delivered by
   self-rotation (CR-062, section N of `inter-session-communication`)
   as the heir's spawn mandate. The owner pastes it into a fresh session
   only as the FALLBACK when the spawn failed: mission of the next
   session, pointer to the brief card (G1 recall picks it up), resume point
   in one line, the gates/discipline reminders that matter for this
   specific session, and the first action. Its first line is the
   per-session scope prefix `[<project>/<components>]:` (CR-051) matching
   the next session's planned scope — the `**` full list is reserved for
   project-wide sessions. Size ceiling: fits in one paste
   (≈40 lines). If the mission doesn't fit, the brief is carrying history
   it shouldn't — move it to the report or the roadmap, not the paste.
3. **Memory fixation — both channels.** The project's memory store entry
   (tag contract: one `project:`, one `agent:`, a `vesma:checkpoint`-class
   subtype) AND the file-memory card (`NEW-SESSION-BRIEF-<date>.md` in the
   project's memory directory, indexed in that project's `MEMORY.md`). If
   the store tool is unavailable in the session, the file card is the
   MANDATORY fallback — a missing tool never justifies skipping fixation;
   say so in the card and move on.
4. **Final closure report** to the owner — the final-report shape from
   `progress-reporting.instructions.md` (full-closure checklist included).
   It REFERENCES the artifacts (brief path, store memory id) rather than
   duplicating their content. The final closure report is TERMINAL per
   canon CR-082: the work is done and the session is closeable, the
   report carries ZERO asks to the owner — residual ideas and follow-ups
   route to the `board:queue` board and surface as at most one neutral
   backlog line with pointers; the GATED shape with a «ждут владельца»
   ask exists only when a genuine blocking decision prevents the
   declared completion (the ask is part of the completion statement,
   recommended default attached) — never a «done-хвост» tail.

**Plan-conditions on top of the artifacts (canon CR-068).** In a project
with a ratified roadmap, a session closes only when — in addition to the
four artifacts — all four plan-conditions hold: every board task of the
session is done (verified, not claimed); every closure carries a valid
plan-point ID (or is an approved deviation candidate closing through its
`D<n>`); the owner digest is delivered and persisted to the task's memory
card; the checkpoint is saved. A missed condition means the session is
SUSPENDED, not closed — the brief names explicitly which condition failed
and who closes it.

**The archive-ready title marker (canon CR-081).** When the session
reaches the archive-ready state — the card ribbon 📦 ГОТОВА К АРХИВУ
per CR-072, or the CR-062 fixation — the SAME act renames it: the
literal marker `{В АРХИВ!}` is prepended to the very beginning of the
harness session title, the vesma `session:card` record title, and the
file card H1 in the sessions card set (`~/.gcw/sessions/`). One writer
— the session itself (the ribbon is session-written; the marker rides
the same act, never a separate pass); the old suffix notation «— готова
к архиву» is superseded. The marker persists until physical archivation
and is never applied to ⏸ ЖДЁТ ВЛАДЕЛЬЦА or active-ribbon sessions.

## Local placement (global protocol, per-project paths)

The protocol is global; the paths are local. Each project owns:

- its memory directory (the `cli/memories/projects/<project-slug>/memory/`
  card set + `MEMORY.md` index) — the canonical home of briefs;
- optionally, repo-side surfaces it already maintains (a status board like
  `docs/status.md`, roadmap files, handoff docs in `docs/`) — when they
  exist, the brief points at them instead of copying them.

A closing session that cannot find the project's memory directory creates
the brief card there anyway (the directory is part of the harness layout)
and says where it put it.

## Interrupted sessions (fallback)

A session that ends abnormally — harness crash, quota death, owner abort —
still owes the artifacts, produced post-hoc: the SUCCESSOR session
stabilizes state first (read the diff, rescue WIP per the WIP-rescue rule),
then writes a recovery card, the brief, and the start message as soon as
state is coherent. A crash never converts into "no closure" — it converts
into "closure by the successor".

## Deltas do not hoard until closure

Deltas after every significant step are mandatory MID-session (see
`progress-reporting.instructions.md`). Closure is the last delta, not the
first one: a closing session that dumps a whole day of unreported movement
into the final report has been working blind for the owner all day.

## Next-session brief template (Russian)

```markdown
---
name: new-session-brief-<YYYY-MM-DD>
description: АКТУАЛЬНЫЙ БРИФ (сессия <дата>): <прод/версия, главные факты
  состояния, что в полёте, что ждёт>
metadata:
  type: project
---

**СОСТОЯНИЕ НА КОНЕЦ СЕССИИ <дата>**
<версии/ревизии, main SHA, задеплоено ли, верификационные числа>

**Сделано (верифицировано):**
- <пункт — что, когда, чем проверено>

**В полёте / точка продолжения:**
- <ветка/ворктри → SHA → что готово → следующий шаг>

**Правила в силе (обязательны для следующей сессии):**
- <прег-гейты, вердикты и директивы владельца>

**Поезд/дорожная карта:** <состав ближайшего поезда, ветки риска, даты>
**Ждут владельца:** <решение — по одному на строку, с рекомендацией>
**Тех-уроки сессии (только новые):** <…>
**Окружение (проверено сейчас):** <пути инструментов, борд, стор, входы>
```

## Ready-to-paste start message template (Russian)

**Scope prefix (canon CR-051, 2026-11-16).** The first line of
every start message is a scope prefix composed PER SESSION for the NEXT
session's planned functional scope: `[<project>/<components-this-session-touches>]:`.
One component → `[<project>/<component>]:`; several → `[<project>/{component-a,component-b}]:`.
The full component list with the `**` wildcard («и любые прочие компоненты
проекта») is reserved for project-wide sessions — it is never the default
and never a fixed string to copy.

```markdown
[<проект>/<охват этой сессии>]: <Миссия сессии в одном предложении.>

Бриф: <путь/имя карточки> — G1 вспомнит детали; продолжаем с:
<ветка/SHA/ворктри — одна строка>.

План: 1) <первое действие> 2) … 3) …
Гейты: <тесты/ревью/релизная дисциплина этой сессии>.
Правила в силе: <1–2 строки, остальное в брифе>.
```

## Exceptions

A session that changed no state (pure Q&A, read-only consultation) owes no
artifacts. The moment anything changed — a file, a decision, a deployed
state, a promise on the board — the full closure protocol applies.

## Conflict resolution

- `progress-reporting.instructions.md` owns the report envelope and the
  mid-flight roadmap/delta cadence; this file owns the END-of-session
  artifacts. The final closure report satisfies both (final shape + closure
  checklist).
- `context-safety` / G3 own checkpoint CADENCE during the session; the
  closure artifacts are the terminal checkpoint, on top of it, not instead
  of it.
- Memory-write mechanics (tag contract, tool names) follow the harness
  memory canon (`vesma-memory-ops`); if the harness renames tools, the
  protocol transfers and the names update in the next canon slice.

## Anti-patterns (reject in review)

- Chat-only closure: «я всё рассказал в чате, следующая сессия разберётся».
- Brief as a wiki: an ever-growing history novel instead of a continuation
  card; the start message then cannot fit in one paste.
- Environment facts or SHAs copied from an older brief without re-check.
- Brief and final report disagreeing (two sources of truth).
- A new brief written without marking the predecessor superseded.
- A scoped session's start message carrying a copied project-wide `**`
  prefix (CR-051) — the prefix is built per session, not reused.
- Skip-fixation-because-the-tool-failed: the file card is the fallback,
  always.
- A session that ends because it «разрослось» — fixation is scheduled work,
  not damage control; a session plans its closure when it plans its work.
