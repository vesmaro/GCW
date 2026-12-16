---
applyTo: '**'
description: Progress reporting — checkpoint-board reports to the owner, the fixed session-report shape (intermediate with continuation checklist, final with closure checklist), report terminality — TERMINAL/GATED shapes, ждут владельца GATED-only, the done-хвост ban (CR-082), every report persisted to the task's memory card, living-roadmap cadence every wave, team-work visibility; always-on
---

# Progress reporting & team-work visibility — the checkpoint-board contract

> Canon CR-010 (2026-08-31, reaffirmed 2026-09-20): every report = checkpoint
> board + ждут владельца; the living roadmap updates every wave. Violations
> produced «working blind» complaints twice — this contract is always-on.
> Extended by canon CR-010 (2026-10-06): the fixed session-report shape
> below and report persistence into the task's memory card.
> Extended by project policy (2026-10-22): the living roadmap carries
> goal / milestones with dates / risk branches / release-train links and is
> reported as a DELTA after every significant step; session END-of-work
> artifacts (brief, start message, memory fixation, closure report) have
> their own protocol — `session-lifecycle.instructions.md`.
> Extended by canon CR-082 (2026-12-15): report TERMINALITY — every
> owner-facing report ends in exactly one of two shapes (TERMINAL /
> GATED); the «ждут владельца» block survives GATED-only; the
> «done-хвост» anti-pattern is banned; residuals route to the
> `board:queue` board.

## Trigger phrases

- «как обстановка» · «что по линии X» · «ну шо как»
- Route: each of these owner phrases requests the standard report envelope from this contract (board + findings; the «ждут владельца» block per CR-082 — GATED-only), immediately, no narrative detour — canon registry CR-043 (`canon/registry.md`).

## Why this exists

A team can execute flawlessly and still lose the owner's trust if reports are
narratives: sequences of stories hide status, ownership, and blockers. The
report is not a diary — it is a **dashboard, plus — only when genuinely blocked
(canon CR-082) — the one blocking decision**. The owner
reads boards, not novels; new sessions inherit this contract from the
AGENTS.md core, no rediscovery required.

## The checkpoint-board contract (every work report to the owner)

1. **Board first, prose second.** Every report opens with a per-line board of
   the active plan (one row per roadmap line or epic):
   `| Line | Status | % or stage | Next |` — status verbs are ✅ done /
   🔄 in flight / ⏳ queued / ⛔ blocked (with the blocker named) / ⏸ deferred
   by decision. Prose explains exceptions only. Each board row carries the
   plan-ID of its roadmap line (`<PROJECT>/[E<n>/]F<n>/S<n>`, canon CR-065);
   a row without a plan-ID is a report defect.
2. **Done means verified.** A row moves to ✅ only after independent
   verification (reviewer verdict, canonical gates, or TL re-run) — never on
   an implementer's claim alone.
3. **Ждут владельца is GATED-only (CR-082)** — the block exists only when a
   genuine blocking decision prevents the DECLARED completion, and then it is
   part of the completion statement itself (что сделано / что блокирует / один
   вопрос с рекомендуемым вариантом по умолчанию); parked owner decisions
   (`awaiting:owner` on the board) appear as board-snapshot facts, never as
   asks. No genuine blocker → the report is TERMINAL and carries no
   ждут-владельца block at all — the terminality is the statement.
4. **Plain-language layer** for anything the owner must decide: no unexplained
   codes, slice names, or acronyms; decisions phrased as product behavior
   («что появится»), one decision per item (see GCW#77).
5. **Interim + final checklists** for any multi-wave effort: an interim board
   at every wave boundary and a closing checklist that enumerates what the
   final gate decides.

## The two terminal shapes of an owner-facing report (canon CR-082, 2026-12-15)

Every owner-facing report ends in EXACTLY ONE of two shapes:

- **TERMINAL** — the work is done and the session is closeable. ZERO asks
  to the owner: no trailing «ждут владельца» block, no follow-up
  suggestions, no open questions addressed to the owner. Residual ideas,
  follow-ups and observations found during the work are routed
  AUTOMATICALLY to the backlog/task store (the `board:queue` board, per
  the owner-idea-pipeline mechanism) and may surface as at most ONE
  neutral line — «N пунктов вынесено на борд, действий не требуется» —
  with pointers.
- **GATED** — only when a genuine blocking decision prevents the DECLARED
  completion. The ask is part of the completion statement itself: что
  сделано / что конкретно блокирует / один вопрос с рекомендуемым
  вариантом по умолчанию. One ask, never an afterthought tail.

The «ждут владельца» block of the CR-010 envelope survives ONLY in the
GATED form and only for genuinely blocking decisions; parked owner
decisions (`awaiting:owner` on the board) appear in reports only as
board-snapshot facts, never as asks. The **«done-хвост»** anti-pattern —
declaring completion while appending new asks — is banned: it contradicts
the completion claim, breaks closeability, and disorients the owner. The
CR-043 status phrases still return the full envelope; its ждут-владельца
block obeys this section.

## The session report shape (canon CR-010, 2026-10-06)

Every work report a session produces — **intermediate or final** — uses ONE
fixed envelope, in this order (all blocks mandatory; block 6 is GATED-only —
a TERMINAL report omits it entirely, canon CR-082; any other empty block
says so explicitly):

1. **Checkpoint board** — per plan line: `Status | % or stage | Next`
   (row semantics per the contract above).
2. **Session checklist** — what was done, every item carries WHEN (date, or
   in-session order); «done today» is never mixed with «line state».
3. **Findings / conclusions** — «what the problem was / what was done /
   what it changes» in plain language, plus the
   `problem → fix in plain words → where it lives (file:line)` table.
4. **Verification** — real gate numbers and evidence (commands, counts,
   exit codes); never a claim without a run.
5. **Line position** — ✓ done / current / ⛔ blocked (with the blocker named
   and who owns the unblocking decision).
6. **«Ждут TL/владельца» — GATED-only (CR-082)** — present only when a
   genuine blocking decision prevents the declared completion; one
   decision per line, plain language, recommendation attached (owner
   asks follow the CR-082 GATED grammar; TL-level residuals route to
   the board like any residual). In a TERMINAL report the block is
   ABSENT — not «пусто»: the terminality is the statement. The
   FINAL form always carries the «Дайджест по плану» block (закрыто из
   плана / в работе / сдвинулось и почему / ждут владельца — canon
   CR-068; its ждут-владельца part is a board-snapshot fact, not an
   ask); a final report without it stays intermediate.
7. **What the team does next.**

## The session report template (Russian)

The mandatory 7-block envelope as a fill-in shape (agents copy this; block
order matches the numbered shape above):

```markdown
## Чекпоинт-борд (<задача/волна>, <дата>)

| План | Статус | % | Дальше |
|---|---|---|---|
| <линия> | ✅/🔄/⏳/⛔/⏸ | <% или этап> | <следующий шаг> |

## Чеклист сессии (сделано <дата>)
- <пункт с WHEN (дата или порядок в сессии)>

## Выводы
**В чём проблема.** … **Что сделано.** … **Что это меняет.**

| Проблема | Решение по-простому | Где живёт |
|---|---|---|
| <проблема> | <решение по-простому> | <файл:строка> |

**Как проверено.** <команды/числа, exit-коды>
**Дорожка линии:** ✓ <готово> → текущий <что в работе> → ⛔ <чем заблокирован, кто владелец решения>

## Ждут TL/владельца — только GATED (canon CR-082)
GATED: одно блокирующее решение (что сделано / что блокирует / вариант по умолчанию).
TERMINAL: блока нет; остатки — на борд («N пунктов вынесено на борд, действий не требуется»).

## Что дальше делает команда
- …
```

## Intermediate reports: the continuation checklist

When the session plan is NOT fully closed, the report additionally carries a
**continuation checklist** — the next session (or the TL) resumes from the
report alone, without archaeology:

- **Exact resume point**: repo/worktree path, branch, commit SHA, staged vs
  committed vs untracked state of every artefact.
- **Ready-to-run next command(s)** — copy-paste level, including prepared
  message files (e.g. a `COMMIT_MSG_*.txt` in the gitdir when a commit is
  prepared but blocked).
- **Open blockers** with owners and the decision that unblocks each.
- **Deferred / out-of-scope items** («за кадром») so they are not rediscovered
  or silently lost.
- **Remaining acceptance criteria** — line-by-line tick of what is still open.

## Final reports: the full-closure checklist

A report is FINAL only when every slice, task and extra task of the session
is done in full. The final report carries everything above PLUS:

- **Line-by-line acceptance check**: criterion → evidence → ✅ (no ✅ without
  evidence; a failed criterion keeps the report intermediate).
- **Final gate numbers re-run by the reporting session itself** (not
  inherited from executors' claims).
- **SHAs**: commits, PRs, tags/releases involved.
- **Deploy/rollout state**: executed / handed off with the instruction path.
- **Memory trail**: checkpoint ids saved; task cards updated.
- **Explicit closing line — TERMINAL per CR-082**: either «ничего не
  осталось» or the one neutral backlog line («N пунктов вынесено на
  борд, действий не требуется») with pointers; a genuine gate converts
  the report to the GATED shape (one blocking ask inside the completion
  statement) — never a done-хвост.

## Report persistence: every report lands in the task card (canon CR-010, 2026-10-06)

Task cards in the interface must carry readable report history. Therefore
EVERY report — intermediate included, final included — is persisted to the
task-scoped memory record **at the moment it is delivered**, not later:

- **Mechanism**: the memory-write tool of the session's harness — today
  `vesma_add` (memory gates G0–G4); if the current harness renames the
  tool or ships a successor, the rule transfers and the name in this
  line is updated in the next canon slice.
- **Tags**: the harness tag contract, composed as
  `[project:<slug>, agent:<slug>, vesma:checkpoint, task:<bare-task-slug>]`
  — one `task:` tag per entry (the task-scope primitive's cardinality
  rule, vesma ADR-0027 multi-context memory; also enforced as an
  always-fatal write check);
- **Content** = the report body itself (board + checklist + findings +
  waits), never a bare pointer to a file the card cannot render;
- **Titles**: `Промежуточный отчёт — <date>` / `Финальный отчёт — <date>`;
- YAML-fallback tasks (GCW_TASKS_DIR store, per `task-tracking`) get the
  same memory entry — the YAML keeps state fields only, report prose
  lives in memory first;
- **Skipping the persistence step is an operational failure**, same
  weight as skipping the board: the report exists for the card, not only
  for chat.

## User-panel gates in wave acceptance

Every wave that ships user-facing surfaces carries a simulated-user gate
(archcom user-persona verdicts, 2026-09-28). Personas come from the
`user-profile` skill; multi-profile panels are run by the `target-user-group`
worker. The ladder, by scope:

1. **Wave with UI features** — one `user-advocate` run with the default
   persona (Layperson), every such wave.
2. **Spec of large surfaces** — a new user path, more than one flow
   affected, or first-impression surfaces (onboarding, billing, the
   core loop) — a paper panel of 2-3 `user-profile` presets BEFORE code.
3. **Critical flow in a wave, or a release candidate** — a
   `target-user-group` panel; the panel's target point is chosen by cost of
   error (the `user-profile` axis), not by recency.
4. **Roadmap review** — panel objections enter as hypotheses, never as
   facts.

Findings split by kind: **structural defects** (dead ends, no feedback,
jargon walls) gate **merge**; every other panel finding is a hypothesis —
a tracker row: hypothesis → predicted barrier → confirmed / refuted /
dead after 2 cycles, led by `GCW: Analytics Lead`, consumed by
`GCW: Product Manager`. Real users gate **release** — simulation never
substitutes for research.

## The living-roadmap contract (project policy, 2026-10-22)

- The project's living roadmap file (dev-plan, status board, or equivalent)
  is **the single source of plan truth**. It carries, at minimum: the goal,
  milestones **with dates**, **risk branches** (decision branches with their
  fallback and who decides), and the linkage to the release trains the work
  feeds. A roadmap without dates or risk branches is incomplete.
- The roadmap file is ONE per project, at `docs/roadmap-<slug>.md` in the
  project's repo; its structure and ID scheme follow the PLN specification
  (2026-12-10); the board mirrors EXECUTION — it is not a second plan
  (canon CR-067).
- The roadmap header points at the project charter
  (canon CR-069): at every wave gate the plan
  owners (TL+TM) reconcile the roadmap against the charter, and the
  reconciliation is logged as a line in the roadmap's delta journal. A
  goals/scope drift without a charter amendment (archcom conclusion +
  owner ratification + the append-only amendment journal) is a defect,
  not evolution.
- **Delta cadence — after every significant step, not only at wave
  boundaries.** A significant step is anything that moves a plan row, opens
  or closes a risk branch, or moves a date: the roadmap is updated at that
  moment, and every report leads with the DELTA against the roadmap — what
  moved since the last report, which risk branches changed, which dates
  moved. Wave-boundary updates remain the minimum, not the target.
- **A decision-branch change is an immediate event.** When the plan
  switches branch (approach rejected, fallback activated, line closed or
  redirected), the roadmap is updated IMMEDIATELY and the owner is notified
  IMMEDIATELY — the notification never waits for the next scheduled report.
- A report may summarize the roadmap but never replace it: numbers and
  percentages in reports are fact-checked against the tracker before sending.
- Falling behind on roadmap cadence is an operational failure, not a style
  issue — catch up at the next step boundary with dated rows, never rewrite
  history silently.
- End-of-session artifacts (brief, ready-to-paste start message, memory
  fixation, closure report) are governed by
  `session-lifecycle.instructions.md`; this file owns the mid-flight
  cadence.

## Team-work visibility

- **Attribute work to specialists**: wave reports name who did what —
  implementer, reviewer, analyst, release engineer — including review cycles
  (verdict → fix-up → merge) and what the review caught. The owner must see
  the team, not a single narrator.
- **Orchestration discipline** (Tech Lead pattern): every «done» is verified
  before relaying; delegated findings are routed to issues or follow-up
  slices the same day (nothing lives only in chat); parallel specialists get
  isolated worktrees and non-overlapping scopes.
- **Blockers are reported with owners**: a ⛔ row names the blocker, its
  owner, and the decision that unblocks it.

## Anti-patterns (reject in review)

- Narrative-only reports with no board; a «done-хвост» — completion
  declared while new asks to the owner are appended (CR-082); a
  ждут-владельца block in a report with no genuine blocking decision
  (the block is GATED-only, CR-082); ✅ on unverified work; phase codes
  without legends; roadmap not updated across a wave boundary; findings
  that die in chat instead of issues; «я сделал» where the team did it.
- Deltas hoarded until the next wave or scheduled report after a decision
  branch changed; a roadmap row or report «дельта» without dates or risk
  branches.
- A report delivered outside the session-report envelope; a report (any
  kind, intermediate included) not persisted to the task's memory card at
  delivery time.
