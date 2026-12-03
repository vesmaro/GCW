# Code Reviewer plugin

Multi-pass code review with a critic loop and an optional refactor pipeline.

## What you get

- **`code-reviewer`** — user-invocable orchestrator. Modes:`quick`,`standard`(default),`deep`.
- Specialist reviewer workers:
  - `cr-specialist-reviewer (security)` (OWASP Top 10, secrets, auth, injection)
  - `cr-specialist-reviewer (architecture)` (SOLID, layering, coupling)
  - `cr-specialist-reviewer (quality)` (readability, complexity, idioms)
  - `cr-specialist-reviewer (performance)` (algorithmic smells, hot paths)
  - `cr-specialist-reviewer (test)` (coverage of risky paths, missing cases)
- `cr-refactorer` — serial per-file refactor applier (deep mode).

The critic pass (dedupe, kill false positives, recalibrate severity, merge
 cross-category, flag meta-gaps) is no longer a separate worker: the
 `code-reviewer` orchestrator applies skill `cr-iteration-control` directly,
 holding the iteration state in session context.

## Skills

- `findings-schema` — canonical finding shape used across all workers.
- `clean-architecture-rules` — layering and dependency-direction rules.
- `stack-profile` — language detection + idiomatic sub-profiles (go, python, ts, rust, java, c#).
- `iteration-control`— convergence cap (`total*severity*score` stall → stop).
- `cr-iteration-control` — per-cycle critic procedure (dedupe / kill false
  positives / recalibrate / merge / flag gaps). Pairs with `iteration-control`.
- `merge-conflict-resolver` — refactor pipeline safety net.
- `refactor-triage` — which findings to auto-fix vs defer.

## Modes

| Mode | Reviewer passes | Critic cycles | Refactor | | --- | --- | --- | --- | | `quick`| security + quality | 1 | no | |`standard`| all 5 reviewers | 2 | optional | |`deep` | all 5, second pass after refactor | up to 5 | yes |

Output: `.cr/REPORT.md` plus a chat summary.

## Honest caveats

- Stack-agnostic ≠ stack-blind. Profiles for go/python/ts/rust/java/c# only; other stacks use universal rules.
- Convergence is capped; the report records when iteration was hard-killed.
- Refactor is serialised, not parallel — slower but avoids merge hell.
- `deep` mode is token-expensive. Use selectively.

Inspired by [wshobson/agents](https://github.com/wshobson/agents) `comprehensive-review` (security + architecture +
code-review bundle).

Recommends: `gcw-vesma` (persists `vesma:bug-pattern` and `vesma:learning` across reviews).
