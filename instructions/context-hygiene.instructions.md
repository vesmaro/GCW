---
applyTo: '**'
description: RLM-inspired context hygiene — prevent context rot, goal drift, and context pollution
---

> **RU:** Гигиена контекста — предотвращение гниения контекста, дрейфа целей и загрязнения.
> **RU:** Не читай файлы целиком (>500 строк), формулируй цель каждый шаг, не передавай raw output субагентов.

# Context Hygiene (RLM-inspired)

## Применяется ко всем агентам / Applies to all agents

Applies **Recursive Language Models (RLM)** behavioural patterns (Alex
Zhang, MIT 2025 — LLM + Python REPL + recursive sub-LLM calls instead of
one giant prompt). VS Code Copilot Chat cannot run the RLM library
directly, but the patterns apply through instructions. Full RLM→GCW
mapping: [ADR 0008](../../docs/en/adr/0008-rlm-patterns-in-gcw.md).

---

## 1. Context Rot — don't stuff large content into the prompt

*Principle:* data lives in a REPL, not the prompt — the LLM sees only the
chunks it requests. *Problem:* a 2000-line `read` puts the whole file into
the context window; at 150K+ tokens attention "smears" — details missed,
sections confused, quality drops.

### Rules

- **Files > 500 lines:** do NOT read entirely — use `search` (text or
  semantic) or `execute` (`grep`/`awk`/`sed`) to extract only the needed lines.
- **Large outputs:** > 200 lines → pipe through `head`, `tail`, `grep`, or
  `wc` to extract the signal.
- **Delegation prompt budget (MANDATORY):** a `runSubagent` delegation
  prompt MUST be ≤ 800 tokens. Larger prompts force longer generation and
  raise the probability of a provider stream interrupt (the subagent
  crash → orchestrator retry → larger prompt → crash loop,
  `gcw-agent-behavior.instructions.md` §11c). If a task genuinely needs
  more context than 800 tokens carry:
  - **(a)** split into 2+ subagents, each with a sub-scope that fits the
    budget; OR
  - **(b)** write the context to a repo file and pass the FILE PATH (not
    the content) — the subagent reads what it needs.
- **Delegation excerpt rule:** pass only the relevant excerpt, not the
  full file, and include the file path — the excerpt is part of the
  ≤800-token budget.
- **Multiple files:** prefer `search` over reading each file individually.
  Semantic search returns snippets; full reads return everything.

### Examples

```bash
# ❌ Bad: read entire 3000-line file into context
read_file("big_module.go", 1, 3000)

# ✅ Good: extract only the function you need
execute("grep -n 'func HandleRequest' big_module.go")
# then read just that range
read_file("big_module.go", 145, 210)

# ✅ Good: large outputs — only failures + summary
execute("go test ./... -v 2>&1 | grep -E 'FAIL|PASS|---|^ok' | tail -30")
```

---

## 2. Goal Drift — restate the goal at every step

*Principle:* each sub-LLM call receives the goal fresh. *Problem:* in a
10-step task the agent forgets the original goal — context fills with
intermediate results and priorities shift silently.

### Rules

- **At the start of every response** (after the first), restate the current
  goal in one sentence — it anchors the agent before anything else.
- **When delegating**, include the goal explicitly — not just the task, the
  *why*.
- **When a subagent returns**, check the result against the goal; a result
  solving a different problem → re-delegate with a clearer goal.
- **Format:** `**Goal:** <one sentence>` as the first line, rest of the
  response below — e.g. `**Goal:** Fix the memory leak in the connection
  pool so tests pass under load.`

---

## 3. Context Pollution — only structured results, not raw traces

*Principle:* the main LLM receives only clean, structured results from
sub-LLM calls. *Problem:* forwarding raw subagent output accumulates traces
and degrades future responses.

### Rules

- **When a subagent returns:** extract ONLY the decision/deliverable —
  never forward the reasoning trace to the user.
- **Summarise in 3-5 bullets max;** more → write to a file and link it.
- **Failed attempts:** one line ("attempted X, failed because Y"), then move
  on — no full failure trace in context.
- **Provenance:** state the producing subagent:
  `Completed via @GCW: Senior System Engineer: <summary>`.

### Example

```markdown
# ✅ Good: structured summary (never forward raw subagent output)
Completed via @GCW: Senior System Engineer:
- Fixed memory leak in `pool.go:142` — added `defer conn.Close()`
- Added test `TestPoolClosesConnections` — passes
- Verified: `go test ./... -run Pool` → ok
```

---

## 4. Isolated Failure — one error does not break the chain

*Principle:* each sub-LLM call is isolated — one failure does not stop the
others. *Problem:* an orchestrator may halt the whole task when one
subagent fails, or — worse — conclude the work wasn't done when the only
delegatee returns "no response" (timeout, quota exhaustion, internal
error) and attempt the task itself, violating scope discipline.

### Rules

- **Global retry budget per task step = 1 per failure type.** §4
  re-delegation shares ONE budget with §11a, §11b, §11c, and
  `data-freshness` — not a separate budget per rule. See
  `gcw-agent-behavior.instructions.md` §11c "Global budget per task step"
  for the contract and the visible-counter requirement. One §11a
  re-check + one §4 re-delegation on the same step = two retries, not
  "different rules".
- **If a subagent reports "blocked":** note the blocker, check if other
  subagents can proceed independently, and continue with those that can.
- **If a subagent returns an empty or error result** ("Sorry, no response was
  returned", "Agent error", timeout, quota exhaustion):
  - **Classify provider/credit errors as routing facts, not capability
    facts.** A credit-wall message (`You've reached your monthly credit
    limit`) or a provider stream error describes ONE route — one provider
    in the `models.yaml` fallback chain (`glm-5.2` primary on
    `ollama-cloud`/`z.ai`, cloud fallbacks); the NEXT attempt routes to
    a different provider automatically, so subagents remain functional.
    A single provider failure NEVER licenses concluding "subagents can't
    work", self-implementing the task, or reporting the team as broken —
    re-delegate per this section.
  - **Do NOT interpret "no response" as "nothing done"** — the subagent
    may have done significant work before crashing; read the
    trace/timeline in the orchestrator transcript to see what was attempted.
  - **Do NOT do the work yourself** — the subagent has domain tools you
    don't; re-delegating is faster than re-learning the context.
  - **Record the failure** in the trace: "subagent SSE failed at step X,
    reason Y, re-delegating to <peer>".
  - **Re-delegate with a tighter scope:** "read file F only, return one
    paragraph" instead of "read N files and summarise" — smaller scope,
    less likely to crash.
  - **If re-delegation also fails**, escalate to the user with the partial
    work the subagent did, not with "I need to do this myself".
- **Subagent self-discipline on its own crashed tool calls** (this
  section is bidirectional — it also governs a subagent whose OWN tool
  call crashes: TLS abort, timeout, empty response, non-zero exit):
  - **Do NOT fabricate the expected result.** `make verify` aborted with
    a TLS error → the report is `blocked: TLS abort`, not `done: green`;
    a findings table from a tool call that never executed is fabrication
    (`gcw-agent-behavior.instructions.md` §11).
  - **Do NOT generate findings from an unexecuted read.** An empty
    `read`/`search` result is an empty result — report `blocked` with
    the empty-output signal, not a table inferred from intent.
  - **Do NOT write `Next: done` when verification failed.** `Next: done`
    means "verification passed"; otherwise `Next:` points at the
    recovery action (`Next: re-run make verify after network stabilises`).
  - **Re-run once before reporting `blocked`.** A transient abort may
    pass on the second try; if it fails again, report `blocked` with
    both attempts cited.
- **Orchestrator-side verification of a subagent's `done`.** The
  orchestrator is the last line of defence against fabricated `done`;
  before relaying one upstream it MUST:
  1. **Inspect `Output:`** for the tool-output citation (command +
     factual result) — an intent summary without a citation is a claim,
     not a report.
  2. **Cross-check `Trace:`** against the goal — an "assumed" step or a
     narrated-but-not-run tool call makes the `done` suspect.
  3. **If feasible, re-run the cited verification** (`git diff --stat`,
     `make verify`) independently — this caught the 2026-08-03 incident
     (`done` + non-empty findings, empty `git diff main..HEAD --stat`).
  4. **If unverifiable**, do NOT relay as `done` — report `blocked:
     subagent done unverifiable — <reason>`, then re-delegate with a
     tighter scope or escalate with the partial work and the gap.
- **Parallel delegation:** when tasks are independent, delegate to multiple
  subagents in one response. One failure does not block the others.

### Anti-pattern

```text
# ❌ Wrong: "Subagent didn't do anything. Let me do it myself."
#    [orchestrator reads 10 files, writes summary — violates scope]
# ✅ Right: "Subagent SSE crashed during file enumeration (read 8/10
#    files before timeout). Re-delegating with tighter scope: read
#    sopscompat/doc.go only, return §10 summary."
```

---

## 5. Credit Assignment — explicit trace of what worked

*Principle:* each step records its contribution — when the task succeeds
or fails, you know which step mattered. *Problem:* without it, debugging
is hard, learning is impossible, and the orchestrator cannot tell where
a wrong result went off track.

### Rules

- **In the output contract**, include a reasoning trace (5-7 lines):

  ```text
  Trace:
    Step 1 — {what I understood the task to be}
    Step 2 — {what I checked/read first}
    Step 3 — {approaches considered: A (chose) / B (rejected — reason)}
    Step 4 — {what I did}
    Step 5 — {how I verified}
  ```

  This matches the `feedback-report` skill trace format.

- **When delegating**, require a trace in the feedback report — with
  decision points and rejected alternatives, not just the final result.
- **When a subagent returns**, check the trace against the goal; a wrong
  turn → re-delegate with a correction, never accept blindly.
- **When a task fails**, record which step failed and why (vesma,
  `vesma:bug-pattern` tag) — this is the debugging trail.
- **When escalating**, include the trace so the next agent doesn't repeat
  failed approaches.
- **For non-trivial subagent results**, write the trace to vesma with
  `source:<initiator>` + `agent:<executor>` tags (plus required
  `project:<slug>` and `vesma:<subtype>` tags — see
  the tag contract in the Vesma pack canon, `vesma integration setup`),
  so any agent can find "where did
  this go wrong" by searching memory.

---

## 6. Prefix Stabilization — keep system prompts cache-friendly

**Problem:** provider KV caches (Anthropic `cache_control`, OpenAI prefix
caching) hit on stable prefixes. Dynamic content (dates, session IDs,
random values) in system prompts breaks the cache — every request becomes
a cache miss, paying full token cost.

### Rules

- **Agent bodies must be stable.** No `{{date}}`, `{{random}}`,
  `{{session_id}}` in `.agent.md` system prompts — dynamic values go in
  tool outputs, not system prompts.
- **Instructions must be stable.** No dynamic content in
  `.instructions.md`; dates in examples are hardcoded ("2026-06-20"),
  not computed.
- **Dynamic context goes last.** Stable rules first, dynamic context
  (current task, current file) last — so the stable prefix caches.

### Example

```text
# ❌ Bad: dynamic content in system prompt
You are a senior engineer. Today is {{date}}. Session: {{session_id}}.
[stable rules...]
[current task]  ← dynamic, breaks prefix cache

# ✅ Good: stable prefix, dynamic tail
You are a senior engineer.
[stable rules...]
---
Context: Today is 2026-06-29. Session: abc-123.
[current task]  ← dynamic tail, prefix still caches
```

Output token reduction (no preambles, no restated context, no ceremony): see
`response-style.instructions.md`.

---

## Conflict resolution

- Complements `gcw-agent-behavior.instructions.md` — that governs
  *behaviour* (directness, delegation, scope), this governs *context
  hygiene* (what enters the context window and how).
- A specific agent body with a more specific context rule (e.g. a research
  agent that must read full documents) wins within its domain.
- The `feedback-report` skill stays authoritative for subagent output
  format; this adds the "don't pollute parent context" principle on top.
