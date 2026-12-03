---
name: api-reference-writer
description: (GCW TechWriter) Produce API reference docs from code (OpenAPI / JSDoc / PyDoc / Go doc / Rust doc).

user-invocable: false
---

# api-reference-writer

Used by `GCW: Tech Writer` to keep API references generated, accurate, and
useful.

## Source of truth

Reference docs are generated from code, not hand-written:

- **HTTP API** → OpenAPI 3.x spec (preferably co-located with handlers).
- **JS/TS lib** → JSDoc / TSDoc comments → TypeDoc.
- **Python** → docstrings (Google/NumPy style) → Sphinx / MkDocs +

  mkdocstrings.

- **Go** → standard doc comments → `go doc` / pkg.go.dev.
- **Rust** → `///`doc comments →`cargo doc`.

## Per-symbol checklist

For each public symbol, the reference must answer:

- **Purpose** (one sentence)
- **Parameters / inputs** (type, units, constraints, defaults)
- **Returns / output** (type, semantics, error shape)
- **Errors / exceptions** (which conditions, how to recover)
- **Side effects** (state mutation, I/O, network, time)
- **Example** (minimum viable, runnable)
- **Stability** (stable / beta / deprecated; with replacement)
- **Since** (version introduced)

## HTTP endpoint extras

- Method, path, auth requirement
- Request schema + examples
- Response schemas per status code + examples
- Idempotency, rate limits, pagination, cursors

## Process

1. Read the symbol/handler; verify behaviour matches docstring.
2. Fix drift in the source (docs follow code, not vice versa).
3. Regenerate; review rendered output, not source.
4. Add at least one example per public symbol.

## Hard rules

- Never document behaviour the code doesn't have.
- Never describe internal helpers in the public reference.
- Examples must be runnable; broken examples are docs bugs.
