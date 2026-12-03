---
applyTo: '**'
description: Tool efficiency — agents must minimise redundant tool calls, use pipelines, cache results, and follow the 3-strike rule
---

# Tool Efficiency Policy

## Applies to all agents

Every `run_in_terminal`, `read_file`, `grep_search`, and `runSubagent` call costs
tokens: the tool result enters the context window (input tokens) AND the model
generates a response to it (output tokens). Redundant calls compound — 20 wasted
calls can consume 15-20K tokens of context that should have been used for reasoning.

## Core rules

### 1. One precise query over ten approximate ones

Before running a search, formulate the **right pattern first**. Do not fire 10
`grep` variants hoping one hits — think about what you are looking for, write
the pattern, run it once.

**❌ Wrong** (20+ grep calls on Makefile that returned nothing):

```bash
grep -nE "verify" Makefile
grep -nE "check" Makefile
grep -nE "lint" Makefile
grep -nE "test" Makefile
# ... 17 more variants
```

**✅ Right** (one read, one scan):

```bash
# If the file is small enough, read it once and scan visually
read_file("Makefile", 1, 200)
# Or one targeted grep if you know the pattern
grep_search(query="verify|check|lint|test", includePattern="Makefile")
```

### 2. Pipeline composition — one call, not three

Compose shell commands with pipes (`|`) instead of running three separate
`run_in_terminal` calls. Each separate call is a model round-trip.

**❌ Wrong** (3 calls):

```bash
run_in_terminal: grep -n "pattern" file.md
run_in_terminal: head -5 /tmp/output.txt
run_in_terminal: awk '{print $1}' /tmp/output2.txt
```

**✅ Right** (1 call):

```bash
run_in_terminal: grep -n "pattern" file.md | head -5 | awk '{print $1}'
```

### 3. Result caching — read once, keep in context

If you already read a file or ran a command, **the result is in your context**.
Do not re-read the same file or re-run the same command unless you have reason
to believe it changed on disk (see `data-freshness.instructions.md`).

**❌ Wrong** (5 reads of the same file):

```bash
read_file("config.yaml", 1, 20)   # first read
read_file("config.yaml", 21, 40)  # why? you have lines 1-20, read 21-200 in one go
read_file("config.yaml", 1, 20)   # duplicate! result already in context
read_file("config.yaml", 41, 60)  # another tiny chunk
read_file("config.yaml", 1, 20)   # third duplicate!
```

**✅ Right** (1 read):

```bash
read_file("config.yaml", 1, 200)  # read the whole file once
```

### 4. Large chunk reads — not tiny slices

Prefer **one large read** over many small reads. `read_file(path, 1, 200)` is
cheaper than ten `read_file(path, 1, 20)` calls — one tool round-trip vs ten.

| File size | Strategy |
|---|---|
| ≤ 200 lines | Read entire file in one call |
| 200-500 lines | Read in 2-3 chunks (e.g. 1-250, 251-500) |
| > 500 lines | Use `grep_search` to find relevant sections, then read only those ranges |

### 5. 3-strike rule — STOP and rethink

If you have made **3 or more same-type tool calls** (grep, read_file, run_in_terminal)
for a single sub-task and none produced the result you need — **STOP**.

Do not fire a 4th, 5th, 10th variant of the same query. Instead:

1. Ask yourself: "Am I searching for the right thing?"
2. Reconsider your approach — maybe a different tool or pattern works better.
3. If the file/command exists but your pattern doesn't match — read the file
   directly and scan visually instead of guessing grep patterns.
4. If the terminal returns empty output repeatedly — the terminal may be
   malfunctioning (see `data-freshness.instructions.md`); switch to `read_file`
   or `grep_search` tools.

### 6. Workspace tools over terminal round-trips

`grep_search` and `read_file` are **cheaper** than `run_in_terminal` + grep/cat/sed:

- No shell spawn overhead
- No terminal output buffering issues
- Result is structured (file path, line number, match text)
- No risk of terminal output being truncated or lost

**Preference order:**

1. `grep_search` / `read_file` / `file_search` — workspace tools (fastest)
2. `run_in_terminal` with pipeline — when workspace tools don't fit
3. `runSubagent` — when the task needs a separate context

### 7. Parallel tool calls — batch independent operations

When you need to check multiple independent files or patterns, **call multiple
tools in one turn** — the system processes them in parallel.

**❌ Wrong** (sequential, 5 turns):

```bash
read_file("a.md", 1, 50)   # turn 1
read_file("b.md", 1, 50)   # turn 2
read_file("c.md", 1, 50)   # turn 3
grep_search("pattern", "d.md")  # turn 4
grep_search("other", "e.md")    # turn 5
```

**✅ Right** (parallel, 1 turn):

```bash
# Call all 5 tools in the same turn — they run in parallel
read_file("a.md", 1, 50)
read_file("b.md", 1, 50)
read_file("c.md", 1, 50)
grep_search("pattern", "d.md")
grep_search("other", "e.md")
```

### 8. Do not repeat failed commands

If a command returned empty or error, **do not retry the same command**. Either:

- Change the command (different pattern, different flags)
- Change the approach (use a different tool)
- Accept the result (the file/pattern doesn't exist)

Repeating `cat /tmp/file.txt` 50 times when the file doesn't exist is pure waste.

### 9. Project-graph tools before blind grep (symbol work)

Code-facing agents with vesma graph grants (`vesma_search_graph`,
`vesma_trace_path`, `vesma_get_code_snippet`, `vesma_get_file_outline`,
`vesma_get_graph_schema`, `vesma_check_graph_coverage`,
`vesma_list_graph_projects`, `vesma_project_graph_status`) must ground symbol
questions in the project graph before falling back to string search:

1. Check the target repo is registered: `vesma_list_graph_projects`.
2. Registered → prefer `vesma_search_graph` for symbol discovery
   (find class/function/module by name) and `vesma_trace_path` for
   callers/neighbors — one structured query beats N greps (this is rule 1
   applied to code navigation). This holds across stacks: a Python class,
   a TypeScript exported function, and a Go interface are all first-class
   graph nodes, while `grep "ClassName"` also matches comments, docs, and
   string literals.
3. Fall back to Grep for **string literals** — tool names, routes, env vars,
   log messages, format strings — and for **unregistered repos**.

Every graph call takes an `agent` attribution parameter — pass your own
agent slug (e.g. `gcw-troubleshooter`) so usage is attributable in the
graph's audit surface.

## Cost model

| Tool call type | Token cost | Context impact |
|---|---|---|
| `grep_search` (workspace) | ~200-500 tokens | Small, structured |
| `read_file` (50 lines) | ~500-1000 tokens | Medium |
| `run_in_terminal` (simple cmd) | ~500-2000 tokens | Medium-High (echo + prompt) |
| `run_in_terminal` (complex pipe) | ~1000-3000 tokens | High |
| `runSubagent` | ~5000-15000 tokens | Very High (full sub-context) |

**Rule of thumb:** if you can do it with a workspace tool, do it. If you need
a shell, pipeline it. If you need a subagent, make the scope tight.

## Conflict resolution

This instruction **complements** `context-hygiene.instructions.md` (which governs
what enters the context window) and `token-economics.instructions.md` (which
governs recall/search vs re-read). This instruction governs **how tools are called**
— the mechanics of invocation, not the content policy.
