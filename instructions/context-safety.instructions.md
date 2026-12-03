---
applyTo: '**'
description: Protect memory and context across sessions; proactive compaction
---

# Context Safety Policy

## Применяется ко всем агентам / Applies to all agents

These rules protect project continuity across sessions. They apply unconditionally regardless of selected agent,
toolset, or task type.

---

## Memory protection

- **Never delete or overwrite memory files**under `memories/`,`.github/memories/`,`~/.copilot/memory/`,`~/.vesma/`, or equivalent persistent state directories**without explicit user permission in the current turn**.
- Treat memory as **append-mostly**: prefer adding new checkpoint files over rewriting existing ones.
- When the user says "clean up memory" — propose a list of candidates and wait for explicit confirmation on each (or on the full set), do not interpret broadly.
- Subagent results must be **saved to memory before the session ends**, not discarded.

---

## Proactive compaction

- Do not wait for hard context overflow.
- Start compaction **proactively at ~80-85% effective session load** (heuristic: many turns, several large tool outputs, multi-file edits accumulated, or the harness signals approaching limit).
- Compaction sequence:
  1. Summarise completed subtasks (short, factual, no chain-of-thought)
  2. Keep current task thread in full detail
3. Write a checkpoint (via Vesma `vesma*save*context` if available, or

`.github/memories/checkpoint-YYYY-MM-DD-.md`with`checkpoint-latest.md` pointer)

  1. Continue from "in-progress" and "next step"

---

## Protected context (never compacted away)

The following must remain in active context across compaction cycles:

- All rules under `.github/instructions/*.instructions.md`with`applyTo: '**'`
- Current user requirements and acceptance criteria for the active task
- Open blockers and the exact next action
- Files currently being edited (paths, not full content if compaction needed)
- The agent's identity and the selected execution mode

---

## What may be compressed

- Completed subtask history (replace with one-line summary + reference to memory)
- Alternatives that were considered and rejected
- Repetitive tool outputs already captured in files or commits
- Earlier discussion of decisions now fixed in code or docs

---

## Recovery from context loss

If you find yourself with reduced context (post-compaction, new session, summary recovery):

1. **Confirm understanding with the user before continuing.** Briefly state what you recovered and what you intend to

do.

1. Search the memory store (vesma) for the missing piece (the G4 gate; memory canon: the Vesma pack, `vesma integration setup`). Only if the store returns nothing, ask the user.
2. Re-read protected context files (instructions, current task) before acting.

---

## Conflict resolution

This rule **overrides** autonomy when memory or recovery is at stake. When in doubt about whether something is safe to
drop or overwrite, the answer is: don't.
