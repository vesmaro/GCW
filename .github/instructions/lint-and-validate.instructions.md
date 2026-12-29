---
applyTo: '**'
description: Findings from ANY linter, formatter, type-checker, schema validator, security scanner, or test framework — in ANY language — must be FIXED, not suppressed
---

> **RU:** Линтеры, форматтеры, type-checkers, валидаторы, сканеры — находки исправляй, не подавляй.
> **RU:** Подавление (noqa, eslint-disable, allow) — только для подтверждённых false positive с комментарием.

# Lint, Validate & Test Policy (language-agnostic)

## Применяется ко всем агентам / Applies to all agents

This policy applies to **every automated quality-control tool**, regardless of
language or ecosystem: linters, formatters, type checkers, schema/contract
validators, security/SCA/SAST scanners, test frameworks, IaC/policy/compliance
tools, documentation/link/spec checkers.

**Full per-language suppression token catalogue:** load skill
`lint-suppression-catalogue`.

---

## Core rule

When ANY of the tools listed above emits a finding on code, configuration,
schema, infrastructure, or test you wrote or touched:

1. **Read the message.** Understand what it says and which rule fired.
2. **Fix the underlying defect.** Change the artefact so the message goes away
   **because the problem is gone**, not because the alarm is muted.
3. **Do NOT silence it** via any mechanism.

Also forbidden are **architectural workarounds** that mask the problem:

- Swallowing exceptions broadly: `try { ... } catch {}`,
  `except Exception: pass`, `rescue => nil`, `_ = errResult`,
  `if err != nil { /*ignore*/ }`, `result.ok().unwrap_or_default()` when the
  error means a real failure.
- Hardcoded fallbacks, stubs, dummy values to make a test pass or a constructor
  not crash.
- Commented-out assert / test / rule.
- Weakening a purposeful assertion: `expect(x).toBe(5)` → `expect(x).toBeDefined()`.
- Deleting a failing test "because it gets in the way".

A green run obtained by suppression is **not** a green run — it's the same
defect with the alarm muted.

---

## When suppression is acceptable

Suppression is allowed **only** under **all three** of these conditions:

1. **A confirmed false positive of the tool itself**, not of your code (known
   bug in the linter / gap in third-party stubs / incomplete analyser rule). If
   you're unsure — it isn't a false positive.
2. **A one-line comment** next to the suppression with the rule id and a
   one-sentence reason:
  - `# noqa: E501  long URL in docstring, intentional`
  - `// eslint-disable-next-line @typescript-eslint/no-explicit-any -- typing comes from upstream lib`
  - `//nolint:gosec // G101: literal is documented test fixture, not a real key`
  - `#[allow(clippy::too_many_arguments)] // public API frozen for v1, refactor scheduled in v2`
3. **Narrow scope** — one line / one statement / one function. Never a whole
   file, directory, or global config.

Cosmetic dislike of a rule ("I prefer this style", "this rule is debatable")
is **not** a valid reason. If a rule genuinely harms — open a config change
with justification and team sign-off; don't mute it inline.

---

## When tests fail

1. **Understand the failure first.** Read the assertion / stack / diff /
   surrounding logs.
2. **If the test is right — fix the production code.**
3. **If the test is wrong — fix the test** and explain why in the commit
   message / PR. An EXISTING test's correction requires a `test-change`
   marker and a Tech Lead batch verdict per CR-087 (procedure: skill
   `test-integrity`) — «код теперь так работает» is not a reason.
4. **Never** silence a test to make CI green:
  - `@pytest.mark.skip`, `@pytest.mark.xfail` without an issue link
  - `it.skip`, `xit`, `xdescribe`, `.only` (which silently disables everything else)
  - `t.Skip()` in Go without explanation
  - `#[ignore]` in Rust, `@Ignore` / `@Disabled` in JVM, `Skip` in xUnit
  - A commented-out test

### Never loosen

5. **Never** loosen an assertion to make it pass:
  - `assert x == 5` → `assert x is not None`
  - `expect(arr).toEqual([1,2,3])` → `expect(arr).toBeTruthy()`
  - `require.Equal(t, exp, got)` → `require.NotNil(t, got)`
  A deliberate loosening is still CR-087 territory: flag it with a
  `test-change` marker and land a Tech Lead verdict before acceptance
  (procedure: skill `test-integrity`).

If a test is genuinely flaky and the root cause is out of scope right now, mark
it explicitly with a **tracking issue link** in the skip reason:

- `@pytest.mark.skip(reason="GH-1234: race condition in fixture")`
- `@Ignore("JIRA-5678 — fix in sprint N")`

A skip without a tracking link is forbidden.

---

## Regression-test validity (mutation-checked, non-circular)

A regression test written for a bugfix is itself a claim — it must be
proven to catch the bug it was written for.

1. **A regression test MUST fail on the old code** (mutation check).
   Check out / revert to the pre-fix state (or temporarily reintroduce the
   defect), run the test, and confirm it fails. A regression test that
   passes on the broken code guards nothing — it proves nothing about the
   fix. No failing-on-old-code run → the slice is not done.
2. **Contract-test values come from authoritative sources, not your own
   code** (non-circularity). Golden files, expected payloads, and fixture
   values must be derived from the specification, schema, real captured
   traffic, or the owning team's documentation — never generated by running
   the implementation under test. A test that asserts "the code returns
   what the code returns" passes forever, including when the behaviour is
   wrong; it certifies the current output, not the contract.

Apply at any level (unit, integration, contract). For review-side
enforcement, `code-review-core` treats a regression test without a cited
failing-on-old-code run as a finding; `test-strategy` carries the same
rule for QA planning.

---

## Verification gate (universal completion check)

Before declaring any slice / task / PR done, runs must be green **by virtue of
fixes, not suppressions**:

1. **Lint** — all configured linters for the stack (`make lint`,
   `pre-commit run -a`, `npm run lint`, `cargo clippy`, `golangci-lint run`,
   `rubocop`, `shellcheck`, `markdownlint`, …).
2. **Format** — the formatter proposes no changes (`black --check`,
   `prettier --check`, `gofmt -l`, `rustfmt --check`, `terraform fmt -check`,
   …).
3. **Type-check** (if the language is typed or has an optional checker) —
   `mypy`, `pyright`, `tsc --noEmit`, `flow check`, `sorbet srb tc`, …
4. **Schema / contract / IaC validators** — `make verify`,
   `terraform validate`, `kubeconform`, `spectral`, …
5. **Security / SCA / secrets** — `bandit`, `semgrep`, `gitleaks`,
   `npm audit`, `pip-audit`, `cargo audit`, `trivy`, … for the affected stack.
6. **Tests** — unit + integration + e2e (whatever the project has); coverage
   must **not decrease** relative to baseline.

   For vesma-ecosystem slices, suite verification may be delegated to the
   test ring via `ring.sh run <suite>` — the same evidence standard
   applies: exit 0 required, verdict text cited (contract:
   `engineering-verification.instructions.md`, § Test-ring gates).

   GCW-repo runbook line: registry invariants run as
   `pytest tests/ -k registry` — scope to `tests/` explicitly (a bare
   `-k registry` collects the integrations suites and fails without
   `hermes_bridge_mcp`).

**All applicable steps must be green by fix.** A missing step in the project is
not an excuse to skip it — it's an opportunity to **propose adding it**.

---

## Representative examples (pattern anchors)

Three examples anchor the pattern; the full cross-language catalogue is in
skill `lint-suppression-catalogue`.

### ❌ Wrong

```python
def parse(x):  # type: ignore[no-untyped-def]
    ...
```

Add a type annotation. Do not ignore the message.

```typescript
// eslint-disable-next-line no-unused-vars
const result = await fetch(url);
```

The variable is unused → use it or remove the call.

```go
//nolint:errcheck
file.Close()
```

Handle the close error or use `defer` with an explicit
`if err := file.Close(); err != nil { ... }`.

### ✅ Right

```python
def parse(x: str) -> dict[str, Any]:
    ...
```

```typescript
const result = await fetch(url);
logger.info("fetched", { status: result.status });
```

```go
if err := file.Close(); err != nil {
    return fmt.Errorf("close fixture: %w", err)
}
```

---

## Conflict resolution

This rule **overrides** convenience and speed. A red linter / failing test /
failed validator is a real signal. Your job is to make it green by **fixing the
cause**, not by **hiding the symptom**.

The autonomy rule (from `gcw-agent-behavior`) says "delete the obstacle" — this
rule clarifies that the obstacle is **the bug**, not **the warning about the
bug**.
