# Go profile

## Prefer

- Small interfaces, defined where consumed.
- Explicit error returns + wrapping with `%w`.
- `context.Context` as first arg for any I/O / cancellable op.
- Table-driven tests.

## Flag

- Ignored errors (`_ = foo()` without justification).
- Shadowed `err` in nested scopes.
- Goroutine leaks (no cancellation / wait path).
- Mutex on unexported field but copied struct.
- `panic` in library code (only acceptable at process boundary or truly impossible state).
- Naked returns in long functions.
- `interface{}`/`any` when a concrete type would do.

## Tooling (informational)

- `go vet`,`staticcheck`,`golangci-lint`.
- `gofmt`/`goimports` is canonical; do not propose alternative formatters.
