---
name: test-strategy
description: (GCW QA) Decide the right test mix for a change — unit / integration / e2e / contract / property / exploratory.

user-invocable: false
---

# test-strategy

Used by `GCW: Senior QA Engineer` to choose what to test, at which level,
with which tools.

## Decision matrix

| Risk area | Best level | Why | | ---------------------------- | ------------------- | -------------------------------------- | | Pure logic, branching | unit | fastest, cheapest | | Module composition | integration | catches wiring bugs | | Critical user journeys | e2e (1-2 paths) | proves the whole thing | | Service↔service shape | contract | prevents broken integrations | | Wide input space, invariants | property | finds edge cases mass-produced | | New unknown UI/feature | exploratory + e2e | learn before automating |

## Pyramid sanity

- Unit:integration:e2e roughly 70:20:10. Inverted pyramids are slow and

  flaky.

- One e2e per critical journey, not per branch.

## Procedure

1. Identify changed code's risk surface (logic / integration / contract / UI).
2. Map to test levels using the table.
3. List the minimal new tests needed; mark existing tests that should be

   updated or deleted (deleted intentionally if behaviour changed).

1. Specify environment (containers, fixtures, seeded data).
2. Emit plan:

```yaml

tests:

  - level: unit

    target:
    cases: [happy, error-X, boundary-Y]

  - level: e2e

    journey: "sign-up → email-verify → first-login"
    tool: playwright

```

## Hard rules

- No "100% coverage" goals — coverage is a smell-detector, not a target.
- Never duplicate the same assertion at multiple levels.
- Flaky tests are bugs; quarantine + ticket, do not retry-loop.
- A regression test MUST be shown to fail on the old code (mutation
  check) — see `lint-and-validate.instructions.md`
  § "Regression-test validity".
- Contract/golden values come from authoritative sources (spec, schema,
  captured traffic), never from running the implementation under test.
