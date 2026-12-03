---
name: test-automation
description: (GCW QA) Build maintainable automated tests — naming, fixtures, isolation, determinism, CI integration.

user-invocable: false
---

# test-automation

Used by `GCW: Senior QA Engineer` to write tests that survive months,
not days.

## Principles

- **AAA**: Arrange / Act / Assert structure; one logical assertion per test.
- **Names describe behaviour**: `it("rejects login with wrong password")`,

  not `it("test1")`.

- **Isolated**: no order-dependency; each test owns its data; tear down what

  you create.

- **Deterministic**: control time (`vi.useFakeTimers`), randomness (seed),

  network (mocks/fixtures); never depend on real wall-clock or live URLs.

- **Fast**: unit < 100 ms each; integration < 1 s; e2e < 30 s/journey.
- **Self-explanatory failure**: assertion message tells you what broke

  without reading the code.

## Fixtures and data

- Prefer **factories**(build varied instances on demand) over**fixtures**

  (static blobs).

- Seed data at the right scope: function (per-test) > class (per-suite) >

  module. Avoid global seeding.

- Externalise large blobs (golden files) only when human-readable.

## Page Object / Component Object (e2e)

- Selectors centralised in objects, not scattered in specs.
- Methods describe user intent (`signIn(user)`), not clicks.
- No assertions inside page objects — assertions live in specs.

## CI integration

- Tests run on every push and PR.
- Parallelise by file or shard; respect total wall-clock budget.
- Flaky test policy: fail PR on first flake; quarantine + ticket.

## Hard rules

- No `sleep`/ arbitrary waits — use explicit conditions (`waitFor`,

  `expect.poll`).

- No tests against production endpoints.
- No `--no-verify`, no skipped tests committed without ticket reference.
