---
name: feedback-report
description: (GCW) Output block for executor/worker subagents; uniform, machine-parseable for orchestrator synthesis.

user-invocable: false
---

# Feedback report format

Every executor turn and every worker subagent reply ends with a `Focus / Output / Next` block.

## Mutual exclusivity with response-style

This compact format is the **subagent→orchestrator tier** defined in
`.github/instructions/response-style.instructions.md` § "Two response
tiers". It **replaces, not complements**, the user-facing visual layout
(`## ✅ Сделано` / `## ⏳ Нужно от тебя` / `## 🎯 Следующий шаг` / `### 📌 Итог`
with blockquotes and emoji anchors). Applying that scaffolding here burns
tokens the orchestrator's parser discards. **No emoji, no blockquotes,
no H2 headings, no `📌 Итог` callout — the schema below is the entire
response.**

## Schema

```text

Focus:
Output:

Next:

```

## Rules

- `Focus` ≤ 120 chars, one line.
- `Output`may be multi-line, structured. Use sub-keys (`Recommendation:`,`Files:`,`Findings:`) when helpful.
- `Next`is a single actionable sentence or the literal word`done`.
- Do NOT include conversational prose outside the block.
- Do NOT repeat verbose tool output — link to it.
- **`Next: done` requires verification.** The literal `done` asserts that
  the claimed work was actually executed and verified. If a tool call
  crashed, returned empty, or you are unsure — `Next:` must point at the
  recovery action (`Next: re-run <cmd> after <cause> stabilises`), never
  `done`. Writing `Next: done` from an unexecuted tool call is fabrication
  (see `gcw-agent-behavior.instructions.md` §11 Honest reporting).
- **Every `done` cite the actual tool output.** `Output:` must contain
  the factual result of the executed command (`make verify → green (0
  errors)`), not a summary of intent (`make verify passed`). An
  unverifiable `Output:` is a claim, not a report.
- **`COMPROMISE` flag is mandatory when a secret was seen.** If you
  detected a secret (token, key, password, passphrase) in ANY tool
  output during this turn — terminal, file read, search result — the
  FIRST line of `Output:` MUST be:
  `⚠️ COMPROMISE: leaked <NAME> in <source>. Recommend rotation.`
  Redact the value everywhere else in `Output:`. Omitting this line
  when a secret was seen is fabrication of safety — same class as a
  fabricated `done` (see `gcw-agent-behavior.instructions.md` §11 and
  `sensitive-data.instructions.md` §Mandatory compromise disclosure).
  The orchestrator scans your `Output:` for secret patterns as the
  last line of defense; do not make it carry that load alone.

## Self-verification before `Next: done` (MANDATORY)

`Next: done` after a state-changing action (edit, create_file, execute
that mutates state) is valid ONLY if you ran a verification command
in the same turn AND cited its output in `Output:`. Apply skill
`self-verify-before-report` for the full procedure.

The verification citation shape is an action / verify / status triple:

```text
Action: create_file path/to/file → new file
Verify: grep -n '<marker>' path/to/file → line N: <marker present>
Verify: git diff --stat → path/to/file | <N> +++++
Status: done
```

A `Next: done` written from an unverified action — even a successful
one — is fabrication of `done`. The 2026-08-06 Architect incident
(edit tool worked, but Architect reported `done` without re-reading
the file; orchestrator re-check showed empty diff) proved that
"tool returned success" is NOT verification. Re-read or re-run.

## Reasoning trace

Every subagent reply includes a short reasoning trace in the feedback
report — 5-7 lines showing the path from task to result, including
decision points and rejected alternatives. This lets the orchestrator
verify the vector of reasoning, not just the final output.

The trace is **always in the report**. Writing it to vesma is
**only for non-trivial tasks** — see "When to also write trace to vesma"
below.

### Format

```text

Trace:
  Step 1 — {what I understood the task to be}
  Step 2 — {what I checked/read first}
  Step 3 — {approaches considered: A (chose) / B (rejected — reason)}
  Step 4 — {what I did}
  Step 5 — {how I verified}

```

### Trace rules

- **5-7 lines max.** Not a full log — a summary of the reasoning path.
- **Include decision points.** Where did you choose between alternatives?
- **Include rejected alternatives.** What did you consider and reject, and why?
- **Include verification.** How did you confirm the result is correct?
- **If you went down a wrong path and corrected:** note it explicitly —
  "initially tried X, realized Y, switched to Z". This is the most
  valuable trace for future debugging.

### When to also write trace to vesma

Write the trace to vesma memory (not just the feedback report) when
ANY of these are true:

| Situation | vesma subtype | Why |
|-----------|-----------|-----|
| Wrong path corrected — went down X, realized error, switched to Y | `vesma:bug-pattern` | Future agents avoid the same wrong path |
| Non-trivial decision — considered alternatives, chose one with rationale | `vesma:decision` | Future agents know why this approach was chosen |
| Surprising finding — discovered something the initiator didn't expect | `vesma:learning` | Valuable for all agents, not just the initiator |
| Architectural conclusion — affects other domains | `vesma:decision` | Cross-cutting impact must be visible |

Routine tasks (read file, fix typo, passing test) — do NOT write trace
to vesma. That is noise.

### Vesma trace format

```text

vesma_add(
  content="## Reasoning trace\n"
          "Step 1 — {step}\n"
          "Step 2 — {step}\n"
          "Step 3 — {decision: A (chose) / B (rejected — reason)}\n"
          "Step 4 — {action}\n"
          "Step 5 — {verification}\n"
          "\n## Alternatives rejected\n"
          "- {alt}: {reason}",
  tags=[
    "project:{slug}",              # required — binds to codebase
    "agent:{executor-slug}",       # required — who performed the work
    "source:{initiator-slug}",     # optional — only if delegated (omit if self-initiated)
    "vesma:bug-pattern"           # required — concrete subtype, NOT literal "{subtype}"
  ],
  title="trace-{task-slug}-{date}"
)

```

### Tag semantics

| Tag | Role | Required? | Example |
|-----|------|-----------|---------|
| `agent:<slug>` | **Executor** — the subagent that performed the work | yes | `agent:cr-specialist-reviewer (security)` |
| `source:<slug>` | **Initiator** — the senior agent that delegated | only for delegated tasks | `source:gcw-tech-lead` |
| `project:<slug>` | Binds entry to a codebase / initiative | yes | `project:gcw` |
| `vesma:<subtype>` | Cognitive category (concrete value from whitelist) | yes | `vesma:bug-pattern` |

Omit `source:` when the agent writes its own trace (no delegation).
The full tag schema lives in the Vesma pack memory canon (`vesma integration setup`).

Any agent can search: `vesma_search(query="...", tags=["source:gcw-tech-lead"])`
to find all traces of tasks delegated by Tech Lead.

## Cross-references

- `context-hygiene.instructions.md` §5 (Credit Assignment) — why traces
  matter and when to write them to vesma.
- The Vesma pack memory canon (`vesma integration setup`) — full tag schema, required vs
  optional tags, `source:` / `agent:` semantics.

## Examples

### Executor finishing a task

```text

Focus: Add retry policy to api client
Output:
  Files: src/client.py (+12 -3)
  Tests: tests/test_client.py — 4 new cases, all pass
Next: done

```

### Worker returning analysis

```text

Focus: Should we use threadpool or asyncio for the watcher?
Output:
  Recommendation: asyncio
  Tradeoffs: simpler cancellation, less CPU overhead, requires Python 3.11+
  Risks: existing sync code needs await wrapping
  Confidence: high
Next: executor should refactor watcher.py to async

```

Inspired by [gotr](https://github.com/copilot-extensions/gotr) Output-block convention.
