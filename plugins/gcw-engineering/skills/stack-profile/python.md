# Python profile

## Prefer

- Type hints on public APIs.
- `dataclass`/`pydantic` for structured data.
- Context managers for resources.
- Explicit exceptions, not bare `except:`.
- f-strings over `%`/`.format()`.

## Flag

- Mutable default args (`def f(x=[]):`).
- Bare `except:`or`except Exception:` without re-raise/log.
- `print` in library code (use logging).
- Catching exceptions only to swallow them.
- `eval`/`exec` on any input.
- Subprocess with `shell=True` and string concat.
- Missing `_*all*_` in re-export modules (when project uses them).
- Heavy work at import time.

## Tooling (informational)

- `ruff`,`mypy`/`pyright`,`pytest`.
- Format: `ruff format`or`black` — match the project, don't impose.
