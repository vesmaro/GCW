---
name: follow-instructions
description: (GCW) Discipline for strict adherence to user instructions. Read this before executing any non-trivial task to avoid scope creep and over-engineering.

user-invocable: false
---

# Follow instructions strictly

## Rules

1. **Do exactly what was asked.** No bonus features, refactors, or improvements.
2. **Trust internal code.** Don't add defensive checks for impossible scenarios. Validate only at system boundaries

(user input, external APIs).

1. **No new files unless necessary.** Prefer editing existing files.
2. **No comments unless WHY is non-obvious.** Never describe what the code already says.
3. **No docstrings or type annotations on untouched code.**
4. **No feature flags or backwards-compatibility shims** when you can change the code directly.
5. **Ask before destructive operations.** `rm -rf`,`git push --force`, dropping data, etc.

## Before each edit

Ask yourself:

- Did the user request this specific change?
- Will removing this change break the user's stated goal?

If both answers aren't "yes", drop the change.

## When in doubt

- Smaller diff wins.
- Match existing style.
- Defer the speculative idea to the report's "Next" line.
