---
name: compaction-resilience
description: (GCW) Discipline for surviving conversation context compaction with minimal loss.

user-invocable: false
---

# Compaction resilience

VS Code Copilot conversations can be compacted. State that lives only in chat memory dies. State written via the Vesma
memory tools survives.

## Habits

1. **Externalise state early.** After any decision or plan, write a `vesma:checkpoint` (via `vesma_save_context`).
2. **Re-read, don't re-derive.** After a long sequence of tool calls, briefly summarise *to memory*, not to chat.
3. **Reference, don't restate.** Refer to memory keys (`see vesma:decision/cache-strategy`) instead of re-pasting content.
4. **Idempotent operations.** Phase steps should be safe to re-run after compaction.
5. **Resume protocol**: on detected resume (memory shows recent checkpoint but chat has lost detail), the agent should
   run `vesma_search` for the latest `vesma:checkpoint` and treat its `next` field as the resumption point.
6. **Auto-collect signal:** before compaction, call `vesma_auto_collect_status` to read the
   compaction-detection signal vector. If `compaction_recommended: true`, write a checkpoint via `vesma_save_context`
   before the harness compacts the conversation.

## Signs you may have been compacted

- The chat history begins with a `` block.
- Earlier tool outputs are unavailable.
- Variables / paths discussed earlier are not in your direct context.

## On detection

1. Recall context via `vesma_recall_context` (if not already done this turn).
2. Surface the recovery summary to the user briefly:

   `Resuming from checkpoint : focus=<...>, next=<...>.`

1. Continue from `next`.

## Discipline

- Don't dump full memory back into chat — defeats compaction.
- Don't restart the task from scratch after compaction — resume.
