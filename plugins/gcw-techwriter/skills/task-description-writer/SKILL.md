---
name: task-description-writer
description: (GCW TechWriter) Turn a request into a well-scoped task ticket with context, acceptance criteria, and out-of-scope notes.

user-invocable: false
---

# task-description-writer

Used by `GCW: Tech Writer`and`GCW: Task Manager` to produce tickets
that an engineer can pick up without a second meeting.

## Required sections

1. **Title** — imperative, specific. Bad: "Login bug". Good:

   "Reject login when password is empty after trim".

1. **Context / Why** — 2-4 sentences. Link to the source request, user

   report, metric, ADR.

1. **Acceptance criteria** — checklist of observable conditions.

   Each must be testable and pass/fail unambiguously.

1. **Out of scope**— what this ticket does**not** cover (prevents

   scope creep).

1. **Dependencies** — links to blocking tickets / PRs / decisions.
2. **Hints** — pointers to relevant files, modules, prior art.

   Optional; do not over-prescribe.

1. **Size** — XS (≤1 h) / S (≤½ d) / M (≤2 d) / L (>2 d, split if

   possible).

## Acceptance-criteria style

- Behavioural and observable: "Submitting empty password shows error

  'Password required' and form does not submit."

- Each line independently testable.
- No solution prescriptions ("use regex X") — those go in Hints.

## Example

```markdown

### Title

Reject login when password is empty after trim

### Context

Users report being signed in with no password (issue #421). Root cause:
client trims input but server skips the check. Affects all auth backends.

### Acceptance criteria

- [ ] POST /api/login with body `{password: "   "}` returns 400 with

      code `password_required`.

- [ ] UI shows inline error "Password required" and keeps focus on

      the password field.

- [ ] New integration test under `tests/auth/test_login.py`.

### Out of scope

- Password complexity rules (separate ticket).
- Rate limiting on login (already covered by #312).

### Size

S

```

## Hard rules

- No tickets without acceptance criteria.
- No "fix it" tickets — name the observable change.
- L-sized tickets get split before assignment.
