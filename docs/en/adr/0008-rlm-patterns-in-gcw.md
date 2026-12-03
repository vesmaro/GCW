# ADR 0008: RLM patterns in GCW — applying Recursive Language Model concepts via instructions

- **Status:** Accepted
- **Date:** 2026-06-20
- **Related:** ADR 0007 (context loading architecture), `context-hygiene.instructions.md`

## Context

**Recursive Language Models (RLM)** is a paradigm proposed by Alex Zhang
(MIT OASYS lab, October 2025) where an LLM processes data through a Python
REPL and recursive sub-LLM calls, instead of stuffing everything into one
giant prompt.

- Paper: [arXiv:2512.24601](https://arxiv.org/abs/2512.24601)
- Blogpost: [alexzhang13.github.io/blog/2025/rlm](https://alexzhang13.github.io/blog/2025/rlm/)
- Library: [github.com/alexzhang13/rlm](https://github.com/alexzhang13/rlm)
- Russian overview: [habr.com/ru/articles/986836](https://habr.com/ru/articles/986836/)

RLM solves 10 well-known LLM application problems:

| # | Problem | RLM solution |
| --- | --- | --- |
| 1 | Context Rot | Data in REPL, not in prompt |
| 2 | Lost in the Middle | Data loaded on request |
| 3 | Goal Drift | Each sub-LLM gets goal fresh |
| 4 | Context Pollution | Only structured results returned |
| 5 | Credit Assignment | Explicit trace through hierarchy |
| 6 | Hallucinations | Verification through code |
| 7 | Catastrophic Forgetting | External memory (H-MEM) |
| 8 | Privacy Leakage | Data processed locally |
| 9 | Cost Explosion | 10-50× fewer tokens |
| 10 | Single Point of Failure | Isolated sub-LLM calls |

### Can GCW use the RLM library?

**No.** The RLM library (`rlms` / `rlm-toolkit`) replaces the LLM inference
loop with `rlm.completion()` instead of `llm.completion()`. VS Code Copilot
Chat controls the inference loop — we cannot replace it. Agents are
Markdown files (`.agent.md`), not Python programs. The `agent` tool
(`runSubagent`) is single-level from the chat, not recursive from Python
code.

### Can GCW use RLM patterns?

**Yes.** The behavioural patterns that make RLM effective can be applied
through instructions and skills, even without the RLM engine. GCW already
implements several RLM-equivalent patterns; this ADR documents the mapping
and the new `context-hygiene.instructions.md` that strengthens the gaps.

## Decision

Adopt RLM behavioural patterns in GCW through instructions, not through the
RLM library. Document the mapping so future contributors understand which
RLM concepts each GCW feature implements.

### RLM → GCW mapping

| RLM concept | RLM mechanism | GCW equivalent | Status |
| --- | --- | --- | --- |
| Sub-LLM with fresh context | `rlm.completion()` recursive call | `runSubagent` (agent tool) — subagent gets clean context, not chat history | ✅ Already works |
| Recursive calls | LLM writes code that calls sub-LLM | Tech Lead → Senior → Worker delegation chain | ✅ Already works |
| External memory | H-MEM (Hierarchical Memory) | Mnemos checkpoints, `~/.copilot/memory/`, AI-Brain MCP | ✅ Already works |
| Isolated failure | try/except around each sub-LLM | Subagent "blocked" → orchestrator reroutes, other subagents continue | ✅ Already works |
| Structured results | Only `result.summary` enters parent | `feedback-report` skill + `context-hygiene.instructions.md` rule 3 | ⚠️ Strengthened |
| Goal preservation | Goal passed fresh to each sub-LLM | Agent body + `gcw-agent-behavior.instructions.md` + `context-hygiene` rule 2 | ⚠️ Strengthened |
| Context rot prevention | Data in REPL, not prompt | `context-hygiene.instructions.md` rule 1 — use `search`/`execute` not full reads | ❌ New |
| Credit assignment | Explicit trace in hierarchy | `context-hygiene.instructions.md` rule 5 — trace in output contract | ❌ New |
| Hallucination grounding | Verify through code/KG | `lint-and-validate.instructions.md` — fix, don't suppress | ✅ Equivalent |
| Privacy leakage | Data local, LLM sees aggregates | `sensitive-data.instructions.md` — redact secrets | ✅ Equivalent |

### What was added

**`context-hygiene.instructions.md`** (`applyTo: '**'`) — always-loaded
instruction with 5 RLM-inspired rules:

1. **Context Rot** — don't read large files fully; use `search`/`execute`
2. **Goal Drift** — restate goal at start of every response
3. **Context Pollution** — only structured results from subagents, not raw traces
4. **Isolated Failure** — one subagent failure doesn't block others
5. **Credit Assignment** — explicit trace in output contract

### What was NOT added (and why)

| RLM feature | Why not in GCW |
| --- | --- |
| Python REPL with recursive sub-LLM from code | VS Code controls inference loop; agents are Markdown, not Python |
| `rlm.completion()` replacing `llm.completion()` | Cannot replace VS Code Copilot Chat inference engine |
| H-MEM hierarchical memory consolidation | Mnemos covers persistence; consolidation is manual via `GCW: Mnemos Curator` |
| Trained RLM models (RL fine-tuning) | Out of scope — GCW uses existing models (glm-5.2, Claude, GPT-5) |

## Consequences

- **Context efficiency improves** — agents will read less, search more,
  delegate with excerpts. Fewer tokens, better attention.
- **Goal drift reduces** — explicit goal restatement at every step.
- **Context pollution reduces** — orchestrators summarise subagent results
  instead of forwarding raw output.
- **Traceability improves** — output contract includes a trace of key steps.
- **Maintenance** — when updating RLM patterns, update both
  `context-hygiene.instructions.md` and this ADR.

## Verification

```bash
make verify
make health-check
ls ~/.copilot/instructions/context-hygiene.instructions.md
```

## References

- [RLM paper (arXiv:2512.24601)](https://arxiv.org/abs/2512.24601)
- [RLM blogpost](https://alexzhang13.github.io/blog/2025/rlm/)
- [RLM library](https://github.com/alexzhang13/rlm)
- [Habr overview (RU)](https://habr.com/ru/articles/986836/)
- `context-hygiene.instructions.md` — the always-loaded RLM patterns
- ADR 0007 — context loading architecture (instructions always, skills on-demand)
- `gcw-agent-behavior.instructions.md` — behavioural core (complements this)
