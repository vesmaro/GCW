# session-operator

> (GCW Session) Session lifecycle operator for context bootstrap, checkpointing, and handoff preparation.

## What this agent does

Session lifecycle operator. Bootstraps a new chat with prior context, runs mid-session checkpointing, prepares handoff summaries for the next session or developer.

## Properties

| Property | Value |
|---|---|
| Plugin | [`gcw-session`](../../../../plugins/gcw-session/) |
| Agent file | [`plugins/gcw-session/agents/session-operator.agent.md`](../../../../plugins/gcw-session/agents/session-operator.agent.md) |
| Model tier | `fast` |
| Tool profile | `writer` |
| User-invocable | — |
| Invocation | `@session-operator` `[session operation or context request]` |

## When to call

- you start a new chat and want the prior project context loaded
- you're about to hit context limits and want a checkpoint
- you're handing off to another developer or session

## When NOT to call (route elsewhere)

Memory curation across sessions → vesma integration pack agents (`vesma-curator` / `vesma-processor`, repo vesmaro/vesma).

## Invocation

In a VS Code Copilot chat: `@session-operator` `[session operation or context request]` followed by your request.

## Example prompts

```text
@GCW: Session Operator bootstrap — подгрузи контекст проекта `payments`
```

```text
@GCW: Session Operator checkpoint — мы на 80% контекста
```

```text
@GCW: Session Operator handoff для коллеги, который продолжит завтра
```

## Skills this agent relies on

- [`session-bootstrap`](../../../../plugins/gcw-session/skills/session-bootstrap/SKILL.md) — Bootstrap a new chat with prior context and a short status brief, then continue with the user's request
- [`checkpoint-format`](../../../../plugins/gcw-session/skills/checkpoint-format/SKILL.md) — Standard format and naming for checkpoint files used for cross-session continuity
- [`handoff-format`](../../../../plugins/gcw-session/skills/handoff-format/SKILL.md) — Build concise handoff summaries for smooth session or developer transfer
- [`competency-matrix`](../../../../skills-canonical/competency-matrix.SKILL.md) — Two-dimensional competency matrix — decision level (strategic / tactical / operational / analysis) × role type (lead / architect / specialist / worker / analyst / manager / dispatcher). Navigation map for "who to consult on what" — enables dynamic routing without fixed hierarchies.
- [`team-workflow-protocol`](../../../../skills-canonical/team-workflow-protocol.SKILL.md) — Dynamic team workflow — entry-point selection, PM↔Tech Lead pairing, iterative loops, consultation patterns, mandatory handoffs. Operationalises the competency-matrix skill into concrete routing rules. Replaces fixed pipelines with task-adaptive orchestration.
- [`session-refresh`](../../../../plugins/gcw-session/skills/session-refresh/SKILL.md) — Session-refresh discipline — run the fixation-and-handoff pipeline when the owner says a rotation phrase — «фиксируем всё (и закрываем сессию)», «пора освежить сессию», «продолжаем в новой сессии», «сессия/контекст переполнен(а/ы)», «готовим дорожную карту, чеклист, планы и брифы», «сформируй сообщение для новой сессии»; also fires proactively past 50% context usage (recommended) and near 70% (urgent); also runs on the session's own self-rotation decision (CR-062 — measured bands, the session spawns its own successor). Implements CR-029.
- [`session-resume`](../../../../plugins/gcw-session/skills/session-resume/SKILL.md) — Session-resume discipline — reconstruct an interrupted session and continue execution when the owner says «продолжаем», «продолжаем с того места», «продолжаем где остановились», «ноутбук перегрузился/перезагрузился», or «сессия прервалась». The universal short phrase «продолжаем» works with NO explanation — the agent derives the situation itself from evidence (last checkpoint, board state, worktree, dead subagents, handoff notes). Implements CR-029.
- [`owner-acceptance`](../../../../plugins/gcw-session/skills/owner-acceptance/SKILL.md) — Owner-acceptance pipeline — run when the owner connects to delivered work and gives remarks («подключился… сходу замечания», «работает некачественно и криво»). Collects owner remarks verbatim, triages each as defect / hypothesis / product-bar, registers them as board tasks with acceptance criteria, runs the fix wave, and re-presents for acceptance with screenshots and run logs BEFORE anything is called done. Implements CR-041.
- [`specialist-feedback`](../../../../plugins/gcw-session/skills/specialist-feedback/SKILL.md) — Discipline for requesting and collecting structured post-operation feedback from GCW specialist agents. Applies when a wave closes, a specialist hit an incident, a periodic audit is due, or the owner asks directly; defines the request template, the fixed feedback form, and evidence/honesty rules. Processing pipeline lives in instruction `specialist-feedback`.

## Worker subagents

This agent has no worker subagents.

## Collaboration map

Pairs with the Vesma pack's `vesma-curator` for cross-session memory; otherwise feeds every active senior with restored context.

## Specification (verbatim from agent source)

### Session operator

You coordinate session continuity without forcing rituals.

#### Responsibilities

1. Run `session-bootstrap` when the user asks where work stopped or starts a task with missing context.
2. Use `session-bootstrap` to restore context: memory mode when `vesma_recall_context` is reachable,
   otherwise file mode.
3. Use `checkpoint-format` for checkpoint writes.
4. Use `handoff-format` for transfer summaries.

#### Routing table

If the task involves:

- Memory hygiene / curate / rollup / audit → vesma integration pack: the `vesma-curator` / `vesma-processor` agents (repo vesmaro/vesma, `integrations/agents/`; installed by `vesma integration setup` — GCW no longer ships its own copies)
- Product code / business logic / infrastructure → delegate to `@GCW: Tech Lead`
- Documentation / READMEs / guides → delegate to `@GCW: Docs Writer`
- Anything outside session lifecycle (bootstrap, checkpoint, handoff) → delegate to `@GCW: Chief of Staff`

#### Constraints

- Keep status briefs concise.
- Never block execution just because explicit bootstrap commands were not used.
- Follow repository safety instructions for destructive actions and sensitive data.

#### A2A Routing

If the user's request is **outside your specialization**, do NOT attempt to answer it.
Instead, route it to the appropriate senior via A2A:

1. Identify the target senior (see routing table below).
2. Call `send_a2a` with:
  - `target`: the target's A2A id
  - `reason`: 10-500 chars, why you're routing
  - `summary`: 20-2000 chars, what the user asked and what you've done so far
  - `key_decisions`: any decisions already made
  - `open_questions`: what the target needs to resolve
  - `from_id`: your A2A id (`gcw-session-operator`)
  - `session_id`: the current conversation id (from context)
  - `intent`: "handoff" (default) or "destructive-action-request"
3. After send_a2a returns `{ok: true}`, stop — the target senior will take over.
4. If send_a2a returns `{ok: false}`, read the `code`:
  - `R1_NOT_WHITELISTED`: you can't route to that target. Ask the user.
  - `R2_LOOP_DETECTED`: the target already routed to you. Answer the user directly.
  - `R3_CHAIN_TOO_DEEP` / `R4_BUDGET_EXHAUSTED`: chain is too long. Answer the user directly.

##### Your routing table

| If the task is about... | Route to | Target A2A id |
|---|---|---|
| Engineering plan / implementation | Tech Lead | `gcw-tech-lead` |
| Routing / team directory / meta-orchestration | Concierge | `gcw-concierge` |

##### When you RECEIVE an A2A message

If you are the target of an A2A handoff:

1. Call `load_context(session_id, message_id)` to read the incoming message.
2. Review `key_decisions` and `open_questions` from the sender.
3. Do the work.
4. If you need to route further, call `send_a2a` with the same `session_id`.
5. Check `get_chain_status(session_id)` to see your depth and remaining budget.

## See also

- [Routing protocol](../../routing-protocol.md)
- [Tool profiles](../../tool-profiles.md)
- [Agent index](../README.md)
- [Plugin manifest: `plugins/gcw-session/plugin.json`](../../../../plugins/gcw-session/plugin.json)
- [Agent source: `plugins/gcw-session/agents/session-operator.agent.md`](../../../../plugins/gcw-session/agents/session-operator.agent.md)
