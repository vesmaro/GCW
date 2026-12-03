---
name: clean-architecture-rules
description: (GCW) Layering and dependency-direction rules used by cr-specialist-reviewer (architecture).

user-invocable: false
---

# Clean architecture rules

A minimal, stack-agnostic checklist. Detect violations; don't enforce a specific framework.

## Layer model (typical)

```json

[entry/UI/CLI] → [application/use-cases] → [domain] ← [adapters/infrastructure]

```

Inner layers (`domain`) must not depend on outer layers. Outer layers depend on inner via interfaces.

## Violations to flag

1. **Inward-out dependency**: `domain`imports`infrastructure` or framework code.
2. **Skip-layer**: `entry`calls`infrastructure`directly, bypassing`application`.
3. **Cyclic dependency** between modules at the same layer.
4. **Framework leakage**: framework types (e.g. HTTP request, ORM row) flow into `domain`.
5. **God module**: one module pulled in by >N (heuristic ~10) unrelated modules — signal of SRP failure.
6. **Stable-volatile inversion**: stable abstractions depending on volatile concretes.

## How to read the codebase

- Look at imports, not folder names. Folders can lie; imports don't.
- Detect layer roles heuristically: `*/domain/*`,`*/usecase*`,`*/handler*`,`*/repo*`,`*/db*` — but verify by content.

## Suggestion templates

- "Introduce interface `IPort` in domain; let infrastructure implement it."
- "Move framework-specific mapping from `domain/X`to`adapters/X-mapper`."
- "Break cycle by extracting shared types into a third module both depend on."

## Anti-patterns to avoid in suggestions

- Forcing hexagonal/onion vocabulary on codebases that don't use it.
- Recommending huge restructures when a small interface extraction would do.
