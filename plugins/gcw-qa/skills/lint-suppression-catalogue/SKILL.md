---
name: lint-suppression-catalogue
description: (GCW QA) Full per-language suppression token catalogue, cross-language examples, formatter/schema/IaC validator guidance. Load when you need the specific suppression token for a language or a cross-language example.
---

# Lint suppression catalogue

Load this skill when you need the specific suppression token for a language,
a cross-language ❌/✅ example, or guidance on formatters, schema/contract/IaC
validators, or security/SCA scanners.

This is the reference companion to
`.github/instructions/lint-and-validate.instructions.md`, which holds the core
rule (fix, don't suppress) and the verification gate.

---

## Per-language suppression token table

Non-exhaustive catalogue of forbidden defaults (forbidden unless §"When
suppression is acceptable" in the core instruction applies):

| Language / Tool | Suppression token (forbidden unless justified) |
| --- | --- |
| Python | `# noqa`, `# type: ignore`, `# pyright: ignore`, `# pylint: disable`, `# fmt: off`, `# isort: skip`, `# bandit: skip` |
| JavaScript / TypeScript | `// eslint-disable*`, `/*eslint-disable*/`, `// @ts-ignore`, `// @ts-expect-error`, `// @ts-nocheck`, `// prettier-ignore` |
| Go | `//nolint`, `//nolint:gosec,…`, `//lint:ignore`, `// staticcheck:ignore` |
| Rust | `#[allow(...)]`, `#[allow(dead_code)]`, `#[allow(clippy::…)]`, `#[ignore]` on tests |
| Ruby | `# rubocop:disable`, `# rubocop:todo` |
| Shell / Bash | `# shellcheck disable=SCxxxx`, `# shfmt: ignore` |
| C / C++ | `// NOLINT`, `// NOLINTNEXTLINE`, `#pragma warning(disable: …)`, `#pragma GCC diagnostic ignored …`, `__attribute__((unused))` (when added to hide a warning) |
| C# / .NET | `#pragma warning disable`, `[SuppressMessage(...)]`, `<NoWarn>` in csproj |
| Java | `@SuppressWarnings(...)`, `@SuppressFBWarnings`, `// CHECKSTYLE:OFF` |
| Kotlin | `@Suppress("…")`, `// ktlint-disable …`, `// detekt:disable` |
| Swift | `// swiftlint:disable …`, `@available(*, deprecated)` to hide warnings |
| Dart / Flutter | `// ignore: ...`, `// ignore_for_file: ...` |
| PHP | `// @phpstan-ignore-line`, `// @phpcs:ignore`, `// @psalm-suppress …` |
| SQL / dbt / sqlfluff | `-- noqa: …`, `-- noqa: disable=…` |
| Terraform / IaC | `# tflint-ignore: …`, `#checkov:skip=…`, `# tfsec:ignore:…` |
| Markdown / docs | `<!-- markdownlint-disable -->`, `<!-- vale off -->`, `<!-- cSpell:disable -->` |
| YAML | `# yamllint disable …` |
| Test skips | `@pytest.mark.skip`, `@pytest.mark.xfail`, `@unittest.skip`, `it.skip`, `xit`, `xdescribe`, `.only` (which silently de-runs everything else), `t.Skip()`, `#[ignore]`, `@Ignore`, `@Disabled`, `XFAIL` |
| Generic / cross-language | Lowering severity in config (`error → warn → off`), adding the file to an ignore list (`.eslintignore`, `.gitleaksignore`, `pyproject.toml: extend-exclude`, etc.), removing the rule, dropping the tool from CI |

---

## When formatters disagree with you

Run the formatter. Accept its output. Move on. Formatter wars are a waste of
time and produce diffs that obscure real changes.

If the formatter genuinely breaks correct code (rare) — open a config change,
don't fight it inline.

---

## When schema / contract / IaC validators fail

Same rule: **fix the schema or the code, do not disable the check.**

- OpenAPI / JSON Schema invalid → fix the schema or payload, do not add
  `additionalProperties: true` to hide drift.
- `terraform validate` / `tflint` / `checkov` fails → fix the configuration,
  do not add the resource to `tflint-ignore` without an issue link.
- `kubeconform` / `polaris` complains → fix the manifest, do not lower
  severity globally.
- `pip-audit` / `npm audit` / `cargo audit` finds a CVE → update the
  dependency or raise for review with justified risk, do not stay silent.

---

## Cross-language examples

### ❌ Wrong

```typescript
// eslint-disable-next-line no-unused-vars
const result = await fetch(url);
```

Variable unused → use it or remove the call.

```python
def parse(x):  # type: ignore[no-untyped-def]
    ...
```

Add a type annotation. Do not ignore the message.

```go
//nolint:errcheck
file.Close()
```

Handle the close error or use `defer` with an explicit
`if err := file.Close(); err != nil { ... }`.

```rust
#[allow(unused_must_use)]
some_fallible_call();
```

Either use `?`, or explicitly `let _ = some_fallible_call();` with a comment
why ignoring is safe — but handling it is more honest.

```ruby
# rubocop:disable Metrics/MethodLength

def huge_method
  # 200 lines...
end
```

Split the method. Do not disable the metric.

```python
try:
    risky()
except Exception:
    pass
```

Handle the specific exception with real recovery logic, or let it propagate.
`except: pass` is malpractice.

```yaml
# yamllint disable

some_key: badly: formatted: yaml
```

Fix the YAML. Do not mute the linter for the whole file.

```hcl
# tflint-ignore: aws_instance_invalid_type

resource "aws_instance" "x" { instance_type = "nonexistent" }
```

Use a valid instance type. If the type is debatable — open an issue and
reference it.

### ✅ Right

```typescript
const result = await fetch(url);
logger.info("fetched", { status: result.status });
```

```python
def parse(x: str) -> dict[str, Any]:
    ...
```

```go
if err := file.Close(); err != nil {
    return fmt.Errorf("close fixture: %w", err)
}
```

```python
try:
    risky()
except NetworkError as e:
    metrics.increment("network_error")
    raise UpstreamUnavailable() from e
```

---

## See also

- `.github/instructions/lint-and-validate.instructions.md` — core rule,
  suppression conditions, test-failure rules, verification gate.
- Skill `test-strategy` — when to fix the test vs fix the production code.
