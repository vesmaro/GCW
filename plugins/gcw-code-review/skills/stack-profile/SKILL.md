---
name: stack-profile
description: (GCW) Detect the repo's primary language/stack and load the appropriate sub-profile for idiomatic rules.

user-invocable: false
---

# Stack profile

Detect the dominant stack and apply matching idiomatic rules. Profiles live alongside this SKILL.md:

| Profile | Trigger files | Sub-doc | | --- | --- | --- | | Go | `go.mod`|`go.md`| | Python |`pyproject.toml`,`setup.py`,`requirements.txt`|`python.md`| | TypeScript/JS |`tsconfig.json`,`package.json`|`typescript.md`| | Rust |`Cargo.toml`|`rust.md`| | Java |`pom.xml`,`build.gradle`|`java.md`| | C# / .NET |`*.csproj`,`*.sln`|`csharp.md` |

## Detection algorithm

1. Look at trigger files at repo root and 1-2 levels deep.
2. Count source files per language.
3. Pick the language with both a trigger file AND the largest source-file count.
4. If ambiguous, treat as `polyglot` and load multiple profiles (the reviewer should run per file with the file's

language profile).

1. If no profile matches, fall back to **universal** rules: SOLID, DRY, naming, complexity, error handling.

## Per-profile contract (what every sub-doc covers)

- Idiomatic patterns to prefer.
- Anti-patterns to flag.
- Standard tooling (linter, formatter, test runner) — used only as informational.
- Top language-specific bug classes (e.g. Go: shadowed errors; Python: mutable default args; TS: `any` leakage).

## Sub-profile files

See alongside this SKILL.md:

- [go.md](go.md)
- [python.md](python.md)
- [typescript.md](typescript.md)
- [rust.md](rust.md)
- [java.md](java.md)
- [csharp.md](csharp.md)

## Discipline

- Don't apply Go conventions to Python code.
- If you can't detect with confidence, say so and use universal rules.
