---
name: findings-schema
description: (GCW) Canonical schema for code-review findings. All cr-* workers must emit findings in this shape.

user-invocable: false
---

# Findings schema

Every finding emitted by any `cr-*` worker MUST match this shape (JSON-like; emit as a YAML block per finding or a JSON
array — either is fine, but be consistent within one worker's output).

## Fields

| field | type | required | notes | | --- | --- | --- | --- | | `id`| string | yes |`-`e.g.`security-3`. Worker-local uniqueness. | |`severity`| enum | yes |`critical | high | medium | low | info`| |`category`| enum | yes |`security | architecture | quality | performance | test | meta`| |`file`| string | yes | repo-relative path;`*`if cross-file | |`line`| int or`int-int`| when known | line or range | |`title`| string | yes | ≤80 chars | |`message`| string | yes | what is wrong + why it matters | |`suggestion`| string | yes | concrete fix, smallest change | |`confidence`| enum | optional |`high | med | low`— defaults to`med`| |`cwe`| string | optional | for security findings | |`breaking-change`| bool | optional | true if suggestion is non-backward-compatible | |`auto-safe` | bool | optional | true if cr-refactorer can apply mechanically |

## Severity definitions

- **critical**: data loss, RCE, auth bypass, production-blocking bug present in code path.
- **high**: real bug or vuln likely to fire in normal use.
- **medium**: latent bug, scaling cliff, maintainability cost growing.
- **low**: readability, minor inefficiency.
- **info**: heads-up, no action required.

## Example finding (YAML)

```yaml

- id: security-2

  severity: high
  category: security
  file: api/handlers/login.py
  line: 42-58
  title: SQL query built with f-string from user input

 message: |

    The username field is interpolated into an f-string SQL query, allowing
    injection. Even though the password is hashed, the username path is exploitable.
  suggestion: Use parameterised query with `cursor.execute("... WHERE username = %s", (username,))`.
  confidence: high
  cwe: CWE-89
  breaking-change: false
  auto-safe: true

```

## Anti-patterns

- Missing `suggestion` ("just review this code"). Always propose a fix.
- Vague `file: src/`. Be specific or use`*` only for cross-cutting.
- Inflating severity to be noticed.
