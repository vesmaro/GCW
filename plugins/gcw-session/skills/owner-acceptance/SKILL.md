---
name: owner-acceptance
description: (GCW Session) Owner-acceptance pipeline — run when the owner connects to delivered work and gives remarks («подключился… сходу замечания», «работает некачественно и криво»). Collects owner remarks verbatim, triages each as defect / hypothesis / product-bar, registers them as board tasks with acceptance criteria, runs the fix wave, and re-presents for acceptance with screenshots and run logs BEFORE anything is called done. Implements CR-041.
user-invocable: false
---

# Owner acceptance

Implements CR-041 (`canon/registry.md`) and project policy
2026-10-30 (max-pain episodes: the owner connects to a delivered slice and
at once sees defects and sloppy work — precedent 2026-10-30).

The owner connects to a delivered slice and immediately sees defects.
This skill converts that moment into a fixed pipeline instead of the
observed failure modes: arguing with screenshots, silent partial
fixes, or marking the work done after one unverified pass. The
acceptance loop closes when the OWNER accepts — not when the executor
believes it is finished.

## When to apply

- The owner connects to delivered work and gives remarks — in any
  form: a defect list, a quality complaint («некачественно и
  криво»), or a single sharp observation.
- Proactive: a wave report invites owner acceptance; the executor
  prepares the acceptance material (walkthrough, screenshots, run
  logs) as part of the report, per product-grade bar.

## Procedure

1. **Collect verbatim.** Capture every owner remark WORD-FOR-WORD —
   quotes, never paraphrase. The paraphrase is where remarks get
   softened and lost; the verbatim list is the acceptance backlog.
2. **Triage each remark.** Exactly one label per remark:
   - **Defect** — reproducible mismatch with the agreed criteria;
     verified by personal inspection of the actual code/run (the
     Tech Lead reads the code, not the summary).
   - **Hypothesis** — plausible but unconfirmed; gets a check task,
     not a fix task.
   - **Product-bar** — works as specified but violates «пользователь
     получает максимально качественный результат с минимальным
     погружением»; becomes a bar-raising task.
   Disputed remarks get the Tech Lead's PERSONAL verification before
   labeling — never a relayed verdict.
3. **Register on the board.** Every triaged remark becomes a board
   task with explicit acceptance criteria; the verbatim quote rides
   in the task. No remark stays chat-only.
4. **Fix wave.** Tasks go to executors per role contracts; executors
   fix, they do not debate the owner's sensation.
5. **Verify and RE-present.** After the fix wave, re-run verification
   personally (numbers must match), then re-present for acceptance
   with screenshots and run logs — walking the owner's journey from
   the entry point. Only the owner's explicit acceptance (or a
   proven «не воспроизводится» with reproduction steps the owner saw)
   closes a remark.

## Anti-goals

- Arguing with the owner's sensation using screenshots instead of
  fixing — the sensation of the product owner is data; disprove it
  only with a working product, never with counter-evidence about the
  old build.
- Closing a remark without the owner's explicit confirmation or a
  demonstrated non-reproduction — «fixed on our side» is not closure.
- Marking the work done after the first pass — one fix wave without
  re-acceptance leaves the loop open.
- Absorbing remarks into the current slice silently — unregistered
  remarks are lost remarks; the board is the memory.

## Output

- A verbatim remark list mapped to board tasks (triage label +
  acceptance criteria each).
- A fix-wave report in the standard envelope (`progress-reporting`):
  remark → resolution → evidence (screenshot/run log/numbers).
- Re-acceptance result per remark: accepted / fixed-awaiting-owner /
  non-reproducible (with proof).

## Routing

- Tech Lead owns the pipeline: triage verification, board
  registration, fix-wave dispatch, personal re-verification.
- Executors receive tasks, never the owner's raw sensation — the
  triaged task IS the contract.
- Remarks that change product direction (not quality) escalate to
  the owner's decision lane, not into the fix wave.
