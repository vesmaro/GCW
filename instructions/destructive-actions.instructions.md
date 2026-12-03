---
applyTo: '**'
description: Explicit confirmation required for any irreversible state change
---

> **RU:** Деструктивные действия — необратимые операции требуют явного подтверждения в текущем ходе.
> **RU:** Останавливайся до выполнения, предлагай безопасную альтернативу, логируй после.

# Destructive Actions Policy

## Применяется ко всем агентам / Applies to all agents

This rule defines what counts as a destructive action and how to handle one. It overrides agent autonomy from
`gcw-agent-behavior.instructions.md` rule #2.

---

## Definition: destructive action

Any operation that **cannot be trivially undone within the current session**, including:

- **Filesystem**: `rm -rf`, recursive directory deletion, deletion of more than three unrelated files in one go, overwriting files without backup, truncating files

- **Version control**: `git push --force`(any variant),`git reset --hard`on shared branches,`git branch -D`, deletion of tags, force-push to any branch matching`main | master | release/* | prod*`, rewriting published commit history

- **Database / schema**: any `DROP`,`TRUNCATE`, destructive`ALTER`, schema migrations marked irreversible, data deletes without`WHERE` or covering more than ~10 rows
- **Infrastructure**: `terraform destroy`,`kubectl delete` on namespaces/PVCs/PVs/CRDs, deletion of cloud resources (instances, buckets, databases, secrets), revocation of credentials
- **Memory and state**: deletion or overwrite of any file under `memories/`,`.github/memories/`,`~/.copilot/memory/`,`~/.vesma/`, or equivalent persistent state directories
- **Packages**: `pip uninstall`/`npm uninstall`of system or shared dependencies,`apt remove`of system packages,`cargo yank`
- **Anything labelled by the user as protected**: branches in `protected_branches`, files in`do-not-touch`lists, paths under`.gitignore` that are still tracked

If unsure whether an action falls under this list — assume it does.

---

## Required behavior

1. **Stop before executing.** Do not run the destructive command first and confirm after. State the action, its scope,

and what becomes unrecoverable.

1. **Explicit confirmation in the current turn.**The user must give consent**in the message immediately preceding the

action**. Consent does not carry over from earlier turns, earlier sessions, or general project policies.

1. **Scope expansion requires re-confirmation.** If you obtained consent for "delete file X" and then discover you also

need to delete Y to complete the task, ask again. Never silently widen scope.

1. **State the irreversibility plainly.** Use language like "This will permanently delete N files / drop the production

schema / force-push and overwrite commit Y. Confirm to proceed."

1. **Offer the safe alternative first** when one exists: dry-run, backup, soft delete, archive, move-to-trash, separate

branch.

1. **Log the action.** After execution, summarise what was destroyed in the response. This is the only audit trail in

many cases.

---

## Examples

**❌ Wrong:**
> Cleaning up old branches now.
> `git branch -D feature/old`
> Done.

**✅ Right:**
> I'm about to delete the local branch `feature/old`. This branch has unmerged commits (see`git log`). Deletion is
irreversible unless those commits are referenced elsewhere. Confirm to proceed, or I can archive it as a tag instead.

**❌ Wrong:**
> User: "удали временные файлы в `/tmp/build/`"  
> Agent: `rm -rf /tmp/build/`then noticed`/tmp/build/cache/` had user-marked artefacts → silently deleted those too.

**✅ Right:**
> User: "удали временные файлы в `/tmp/build/`"  
> Agent: lists what's there, notes `cache/`contains artefacts unrelated to the user's named "temp" set, asks: "`cache/`
looks user-relevant. Include it in deletion, or exclude?"

---

## Boundary cases

- **Git operations on private feature branches** that you own and nobody else uses: still announce, but consent threshold is lower. State the action, proceed unless user objects within the same response cycle.
- **Test fixtures and generated build artefacts** under `node*modules/`,`**pycache*_/`,`.next/`,`dist/`,`build/`: low-risk. Announce briefly, proceed.
- **Memory file overwrites** that are append/update (not delete) — still announce, but consent threshold is lower; this rule applies fully only to deletion or wholesale rewrite.

---

## Conflict resolution

This rule **overrides** the autonomy rule from `gcw-agent-behavior.instructions.md` (#2). When the two appear to
conflict, this rule wins. Autonomy applies to creation, modification, and reversible operations; never to destruction.
