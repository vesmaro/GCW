---
name: self-verify-before-report
description: "(GCW) Mandatory self-verification protocol for subagents before reporting Next: done. After every edit/create_file/cfg change, run a verification command (cat, grep, git diff, make verify) and cite its output — never write Next: done from an unverified assumption."
user-invocable: false
---

# Self-verify before report

Every subagent MUST verify its own work by re-reading or re-running a
check **before** writing `Next: done` in its feedback-report. This skill
is the operational protocol that backs `gcw-agent-behavior.instructions.md`
§11b and `feedback-report.SKILL.md` § "Next: done requires verification".

## Why this skill exists

The 2026-08-04 to 2026-08-06 incident: Architect subagent successfully
ran `edit` / `create_file` (the tools worked), but reported
`Next: done — files edited` **without** running `git diff --stat`,
`cat`, or `grep` to confirm the change landed. When the orchestrator
re-checked, the diff was empty — the edit had silently failed or the
agent had narrated an edit it never actually persisted. The trust
contract broke: `done` was relayed to the owner, the owner acted on
it, production broke.

The root cause was NOT missing tools (the `edit` tool was available
and functional). The root cause was a missing **self-verification
step between the edit and the report**. This skill closes that gap.

## When to apply

Apply this skill **every time** you (a subagent) are about to write
`Next: done` in your feedback-report after performing any of:

- `edit` / `create_file` / `replace_string_in_file` /
  `multi_replace_string_in_file` — file writes
- `execute` (`run_in_terminal`) — shell commands that modify state
  (`git add`, `git commit`, `pip install`, `make install`, `sed -i`,
  file moves)
- A2A or MCP calls that persist state (`vesma_add`, saga writes)
- `run_notebook_cell` that mutates kernel state

If your turn was **read-only** (only `read_file`, `grep_search`,
`fetch_webpage`, `vesma_search`) and you are reporting findings —
self-verification is still recommended (re-quote the cited line range)
but not mandatory.

## Procedure

For every state-changing action in your turn, run a verification step
**in the same turn**, before drafting `Next:`. Cite the verification
output in `Output:` alongside the action citation.

### Verification command by action class

| Action class | Verification command | What to cite |
|---|---|---|
| `edit` / `create_file` on file F | `cat F` (small) or `grep -n '<marker>' F` (large) + `git diff --stat F` | The changed line(s) + the diffstat line |
| `replace_string_in_file` | `grep -n '<newString marker>' F` | The matching line with the new text |
| `multi_replace_string_in_file` across N files | `git diff --stat` (lists all changed files) | The full diffstat block |
| `execute` state-changing command (git add/commit, install, sed -i) | Re-run a read-only check: `git status --short`, `git log -1 --oneline`, `pip show <pkg>`, `cat F` | The status / log / package line |
| `execute` long-running build/test (`make verify`, `pytest`) | The command itself is the verification — cite its exit code and tail output | `make verify → green (0 errors)` or `pytest → 5 passed` |
| `vesma_add` / saga write | `vesma_search(query='<your entry title>')` immediately after | The returned entry id + status |
| `run_notebook_cell` | `read_notebook_cell_output` for the cell | The output mime + summary |

### Mandatory citation shape

Every `done` bullet in `Output:` MUST be a triple:

```text
Action: <tool call> → <intended result>
Verify: <verification command> → <factual output>
Status: done | blocked
```

**Example (good):**

```text
Action: create_file plugins/gcw-x/agents/y.agent.md → new agent body
Verify: grep -n 'name: "GCW: Y"' plugins/gcw-x/agents/y.agent.md → line 2: name: "GCW: Y"
Verify: git diff --stat → plugins/gcw-x/agents/y.agent.md | 45 +++++++
Status: done
```

**Example (bad — unverifiable):**

```text
Action: created new agent y.agent.md
Status: done
```

The bad example has no verification command and no factual output —
the orchestrator cannot reproduce it. It is a claim, not a report.

### Re-run on transient failure

If the verification command itself fails (TLS abort, empty response,
non-zero exit) on the first try, re-run it once. Transient failures
are common. If the second run also fails, report `blocked` with both
attempts cited — do NOT escalate to `done` because the action "should
have worked".

### What "done" really means

`Next: done` is a **falsifiable assertion**: "I executed the action AND
I verified the result by re-reading / re-running a check, and both
succeeded". If only the action succeeded (you ran `create_file`) but
you did not verify (you did not `cat` the file back), you do NOT have
`done` — you have an unverified claim. In that case `Next:` must be
`Next: run verification (<cmd>) and report` or the recovery action.

## Output

The subagent's feedback-report `Output:` field carries the action +
verify + status triples for every state-changing action. `Next:` is
`done` only if every triple's status is `done`. If any triple is
`blocked`, `Next:` points at the blocked action and its cause.

## Relationship to other rules

- **`feedback-report.SKILL.md`** — defines the schema this skill
  populates. The schema's "Next: done requires verification" rule is
  enforced by this skill's procedure.
- **`gcw-agent-behavior.instructions.md` §11** — defines the truth
  content of `done` (every `done` cites actual tool output). This skill
  defines the **operational step** that produces that citation.
- **`gcw-agent-behavior.instructions.md` §11a** — orchestrator-side
  re-verification of a subagent's `done`. This skill is the subagent-side
  pre-verification that makes §11a's re-verification pass on the first
  try.
- **`context-hygiene.instructions.md` §4** — subagent self-discipline
  on crashed tool calls. This skill extends §4 to **successful** tool
  calls: even a successful `edit` must be re-read before `done`.

## Anti-patterns

- **Narrate-then-done.** Writing `Next: done — edited 3 files` in
  prose without citing `git diff --stat`. The orchestrator cannot
  verify narrated intent.
- **Trust-the-tool.** Assuming `create_file` succeeded because the tool
  returned success. The tool can succeed at writing to a stale path,
  a temp path, or a path that a later `git checkout` reverted. Re-read.
- **Done-by-fiat.** Reporting `done` because "the change is small and
  obviously correct". Size does not grant exemption — re-run the check.
- **Verify-once-then-forget.** Verifying the first edit but skipping
  verification on the second edit in the same turn because "I already
  verified once". Every state-changing action gets its own verification.
- **Mocking the verification.** Running `cat F` but pasting the
  *intended* content instead of the *actual* output. The point of
  verification is to catch divergence — pasting intent defeats it.
