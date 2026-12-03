---
applyTo: '**'
description: Agents MUST verify they work with current on-disk data, not cached/stale reads — especially before edit operations
---

# Data Freshness Policy

## Applies to all agents

This rule prevents a critical failure mode: an agent reads a file,
gets **stale or cached content**, makes decisions or edits based on
that stale content, and the edit silently fails or corrupts the file
because the `oldString` doesn't match the real on-disk content.

This is NOT a theoretical risk — it caused a multi-session regression
on 2026-08-10 where the Agent Architect could not see the real
`Makefile` content (it appeared empty via `read_file` while the real
file had 169 lines with all targets). Every `replace_string_in_file`
attempt to the `Makefile` silently failed because `oldString` was
built from stale content. The agent wasted dozens of tool calls
debugging a problem that didn't exist, because it trusted the stale
read over the real file.

---

## Core rule

**Before any state-changing operation (`replace_string_in_file`,
`multi_replace_string_in_file`, `edit_notebook_file`), the agent MUST
verify it is working with current on-disk content.**

The verification depends on the risk level:

| Risk | When | Verification |
|---|---|---|
| Low | File just read in the same turn, no other agent/process could have modified it | Proceed with the edit |
| Medium | File was read in a previous turn, or a subagent may have modified it | Re-read the relevant section via `read_file` before editing |
| High | File was read many turns ago, OR `replace_string_in_file` already failed once with a mismatch error, OR the agent suspects caching | Re-read via **terminal** (`sed -n 'N,Mp' file` or `cat file`) — terminal reads from disk directly, bypassing any cache layer |

---

## Why terminal is the ground truth

| Source | Reads from | Can be stale? |
|---|---|---|
| `read_file` tool | VS Code's file system provider | **Yes** — may return cached content if the file was modified externally and the provider hasn't invalidated |
| `grep_search` tool | VS Code's search index | **Yes** — index may lag behind disk |
| Terminal (`cat`, `grep`, `sed`, `awk`) | **Disk directly** | **No** — always current |

When in doubt, **terminal is the ground truth**. If `read_file` and
terminal disagree, terminal wins.

---

## Mandatory re-read triggers

An agent MUST re-read the target file (via terminal if High risk)
before editing if ANY of these conditions are true:

1. **Previous edit failed** — `replace_string_in_file` returned
   "oldString not found" or "multiple matches" — the file on disk
   may differ from what the agent has in context.

2. **Subagent may have modified the file** — if a `runSubagent` call
   returned and the subagent may have touched the same file, the
   agent's cached copy is stale.

3. **Many turns since last read** — if the file was read more than
   ~5 turns ago, external processes (git operations, other tools,
   user edits in the editor) may have changed it.

4. **Suspicious content** — if the file content seems wrong (empty
   when it should have content, missing expected sections, wrong
   format), the agent may have a stale read. Verify via terminal.

5. **Before commit** — before `git commit`, verify via `git diff`
   in terminal that the changes the agent thinks it made are
   actually present on disk.

---

## Self-verification protocol

Before reporting `✅ Done` on any file edit:

1. **Re-read the edited file** (via terminal for High risk, via
   `read_file` for Low/Medium) and confirm the change is present.
2. **If the change is NOT present** — report `blocked: edit did not
   persist to disk` and retry. Do NOT report `done` for an edit
   that didn't land.
3. **Cite the verification** — "Verified via `cat file`: line N
   contains the new content" or "Verified via `git diff --stat`:
   file shows +M -K changes".

This composes with `gcw-agent-behavior.instructions.md` §11b
(Subagent self-verification) — that rule governs verification
after state-changing actions in general; this rule adds the
**data freshness** dimension specifically.

---

## Anti-patterns

**❌ Wrong — trust stale read, attempt edit, fail silently:**

```text
Agent: read_file("Makefile") → returns empty/cached content
Agent: replace_string_in_file("Makefile", oldString="...", newString="...")
       → silently fails (oldString not in real file)
Agent: "Done!" → no actual change on disk
```

**✅ Right — verify via terminal, then edit:**

```text
Agent: read_file("Makefile") → returns suspicious content
Agent: terminal: head -20 Makefile → shows real content
Agent: replace_string_in_file("Makefile", oldString=<from terminal read>, ...)
       → succeeds
Agent: terminal: grep "new content" Makefile → confirmed
Agent: "Done — verified via terminal."
```

---

## Conflict resolution

- This instruction **composes with** `gcw-agent-behavior.instructions.md`
  §11b (self-verification) — that governs "verify after edit"; this
  governs "verify before edit that you have current data".
- This instruction **composes with** `context-hygiene.instructions.md`
  §1 (context rot) — that governs large content; this governs stale
  content specifically.
- If a more specific instruction (per-agent, per-skill) sets a
  stricter freshness rule, the more specific rule wins within its
  domain. This file is the default for every agent.
