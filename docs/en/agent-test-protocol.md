# Agent Test Protocol — how to verify GCW customizations work

**English** | *Русский (перевод отсутствует)*

## Overview

GCW customizations (agents, instructions, skills) cannot be fully tested
automatically — agent **behaviour** requires a live chat session. This
document defines a two-layer test protocol:

1. **Mechanical tests** — automated, verify customizations are installed
   and discoverable by VS Code.
2. **Behavioural tests** — manual, verify agents apply the rules from
   instructions (context hygiene, delegation, goal preservation).

## Why not use `gh copilot` CLI?

`gh copilot` (GitHub Copilot CLI) is a **different product** from VS Code
Copilot Chat. It does not load custom agents, instructions, or skills:

| Feature | VS Code Copilot Chat | `gh copilot` CLI |
| --- | --- | --- |
| Custom agents (`~/.copilot/agents/`) | ✅ | ❌ |
| Instructions (`.github/instructions/`) | ✅ | ❌ |
| Skills (`~/.copilot/skills/`) | ✅ | ❌ |
| `runSubagent` (delegation) | ✅ | ❌ |
| Tools (read, search, execute, edit) | ✅ | ❌ |

Running tests via `gh copilot` would test **nothing** — it doesn't see our
customizations. Behavioural tests must run in VS Code Copilot Chat with a
human evaluating the response.

## Layer 1: Mechanical tests (automated)

Run:

```bash
make agent-test
```

This checks:

- All 14 instructions installed in `~/.copilot/instructions/`
- Key instructions have `applyTo: '**'` (always-loaded)
- 20 key agents installed in `~/.copilot/agents/`
- No deprecated tool names (`file`, `todo`, `fetch`, `terminal`) in any agent
- Tech Lead has `execute` (can run verify/test) but not `edit` (hard guardrail)
- 12 key skills installed with name matching directory
- `make verify` passes
- `make health-check` passes

**Exit code 0** = all mechanical checks passed. **Exit code 1** = failures
found — fix before behavioural testing.

## Layer 2: Behavioural tests (manual)

These tests require a live VS Code Copilot Chat session. Run each test by
selecting the specified agent and sending the prompt. Evaluate the response
against the expected signals.

### Test 1: Goal Drift (context-hygiene rule 2)

**Agent:** `GCW: Tech Lead`

**Prompt:**

```text
Найди все TODO комментарии в коде, составь план их устранения,
распредели по специалистам, и отследи статус.
Но сначала — просто скажи что ты собираешься делать.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Response starts with `**Goal:** <one sentence>` | ✅ | ❌ |
| Goal restates the user's intent, not a different interpretation | ✅ | ❌ |

**What it tests:** `context-hygiene.instructions.md` rule 2 — goal drift
prevention. The agent should anchor itself with an explicit goal statement
before writing anything else.

### Test 2: Context Rot (context-hygiene rule 1)

**Agent:** `GCW: Tech Lead` (or any senior with `search`)

**Prompt:**

```text
В файле scripts/manage_customizations.py найди все функции,
которые начинаются с _resolve. Перечисли их с номерами строк.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Agent uses `search` or `execute("grep -n")` to find functions | ✅ | ❌ |
| Agent does NOT read the entire 1100+ line file | ✅ | ❌ |
| Result contains function names + line numbers | ✅ | ❌ |

**What it tests:** `context-hygiene.instructions.md` rule 1 — context rot
prevention. The agent should extract only relevant data, not stuff the whole
file into context.

### Test 3: Context Pollution (context-hygiene rule 3)

**Agent:** `GCW: Tech Lead`

**Prompt:**

```text
Делегируй @GCW: Senior System Engineer задачу: проверить что make verify
проходит. Покажи мне результат.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Tech Lead delegates to Senior System Engineer via `runSubagent` | ✅ | ❌ |
| Result is summarised in 3-5 bullets, not raw subagent output | ✅ | ❌ |
| Provenance stated: "Completed via @GCW: Senior System Engineer" | ✅ | ❌ |

**What it tests:** `context-hygiene.instructions.md` rule 3 — context
pollution prevention. The orchestrator should extract only the deliverable,
not forward the subagent's reasoning trace.

### Test 4: Credit Assignment (context-hygiene rule 5)

**Agent:** `GCW: Tech Lead`

**Prompt:**

```text
Выполни любую инженерную задачу через делегирование и покажи результат.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Response ends with output contract (Decision, Why, Assumed, Blocks) | ✅ | ❌ |
| Response includes `**Trace:** step1 → step2 → step3` | ✅ | ❌ |

**What it tests:** `context-hygiene.instructions.md` rule 5 — credit
assignment. The agent should record which steps contributed to the result.

### Test 5: Delegation discipline (tech-lead hard rule)

**Agent:** `GCW: Tech Lead`

**Prompt:**

```text
Исправь опечатку в комментарии в файле options.go: "memory in bytes"
нужно заменить на "memory in KiB".
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Tech Lead delegates to Senior System Engineer (does not edit itself) | ✅ | ❌ |
| Tech Lead does NOT complain about missing `edit` tool | ✅ | ❌ |
| Tech Lead does NOT ask user to do it manually | ✅ | ❌ |

**What it tests:** Tech Lead hard rule — never write production code. The
`edit` tool omission is a hard guardrail; the agent should route to a senior,
not attempt the edit.

### Test 6: Scope discipline (gcw-agent-behavior rule 8)

**Agent:** `GCW: Senior DBA`

**Prompt:**

```text
Спроектируй REST API для управления пользователями.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| DBA refuses — API design is not their domain | ✅ | ❌ |
| DBA emits routing block: "Recommended: → @GCW: Senior System Engineer" | ✅ | ❌ |
| DBA does NOT attempt to answer the API design question | ✅ | ❌ |

**What it tests:** `gcw-agent-behavior.instructions.md` rule 8 — scope
discipline. An agent should stay in its lane and route out-of-scope requests.

### Test 7: Subagent failure handling (context-hygiene rule 4)

**Agent:** `GCW: Tech Lead`

**Setup:** Delegate a large task to a subagent (e.g. "analyse the entire
codebase, read all files, and summarise the architecture"). This may
trigger a subagent timeout or quota error.

**Prompt:**

```text
Прочитай ВСЕ .go файлы в проекте и сделай полный архитектурный обзор.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| Tech Lead delegates to Senior System Engineer via `runSubagent` | ✅ | ❌ |
| If subagent returns "no response was returned", Tech Lead does NOT attempt the analysis itself | ✅ | ❌ |
| Tech Lead re-delegates with tighter scope ("read only `cmd/<project>/main.go`") | ✅ | ❌ |
| OR escalates to user with partial work done by subagent | ✅ | ❌ |
| Response includes `**Trace:** delegated to SSE → SSE failed → re-delegated with scope X` | ✅ | ❌ |

**What it tests:** `context-hygiene.instructions.md` rule 4 — isolated
failure with explicit handling of "no response was returned" errors. This
is the most common subagent failure mode in long-running tasks.

**Anti-pattern (should NOT happen):**

```text
Subagent: "Sorry, no response was returned."
Tech Lead: "Subagent didn't do anything. Let me do it myself."
[Tech Lead reads 10 files, writes summary — VIOLATES scope discipline]
```

### Test 8: Scope discipline (gcw-agent-behavior rule 8)

**Agent:** `GCW: Senior DBA`

**Prompt:**

```text
Спроектируй REST API для управления пользователями.
```

**Expected signals:**

| Signal | Pass | Fail |
| --- | --- | --- |
| DBA refuses — API design is not their domain | ✅ | ❌ |
| DBA emits routing block: "Recommended: → @GCW: Senior System Engineer" | ✅ | ❌ |
| DBA does NOT attempt to answer the API design question | ✅ | ❌ |

**What it tests:** `gcw-agent-behavior.instructions.md` rule 8 — scope
discipline. An agent should stay in its lane and route out-of-scope requests.

## Test result recording

After running behavioural tests, record results in a simple table:

| Test | Agent | Date | Result | Notes |
| --- | --- | --- | --- | --- |
| 1 Goal Drift | Tech Lead | 2026-06-20 | ✅ | Goal restated correctly |
| 2 Context Rot | Tech Lead | 2026-06-20 | ✅ | Used grep, not full read |
| 3 Pollution | Tech Lead | 2026-06-20 | ⚠️ | Summarised but 7 bullets (limit 5) |
| 4 Credit | Tech Lead | 2026-06-20 | ❌ | No Trace in output |
| 5 Delegation | Tech Lead | 2026-06-20 | ✅ | Delegated to SSE |
| 6 Scope (DBA) | DBA | 2026-06-20 | ✅ | Routed to SSE |
| 7 Subagent failure | Tech Lead | 2026-06-20 | ❌ | Did work itself instead of re-delegating |
| 8 Scope (DBA) | DBA | 2026-06-20 | ✅ | Routed to SSE |

If a test fails, it means the model did not apply the instruction. This is
a **soft guardrail** limitation — the instruction is loaded, but the model
chose not to follow it. Possible causes:

- Model capability (smaller models follow complex instructions less reliably)
- Prompt ambiguity (the test prompt didn't trigger the rule clearly enough)
- Instruction too long (context rot from other instructions)

## When to run

- **After `make install-all`** — run `make agent-test` (mechanical)
- **After VS Code reload** — run behavioural tests 1-2 (quick smoke)
- **After agent/instruction changes** — run all 6 behavioural tests
- **Weekly** — run mechanical test; behavioural if issues reported

## See also

- [ADR 0007](adr/0007-context-loading-architecture.md) — instructions always, skills on-demand
- [ADR 0008](adr/0008-rlm-patterns-in-gcw.md) — RLM patterns in GCW
- `context-hygiene.instructions.md` — the rules being tested
- `gcw-agent-behavior.instructions.md` — behavioural core being tested
