# C# / .NET profile

## Prefer

- `record`/`record struct` for value semantics.
- Nullable reference types enabled (`enable`).
- `async`/`await`end-to-end;`ConfigureAwait(false)` in libraries.
- `IAsyncEnumerable` for streaming.

## Flag

- `async void` outside event handlers.
- `.Result`/`.Wait()` on tasks (deadlock risk).
- `catch (Exception)` swallow.
- `string`concat in loops (use`StringBuilder` or interpolation).
- Disposable not in `using`.
- Tasks not awaited (compiler warning ignored).
- Static mutable state without synchronisation.

## Tooling (informational)

- Roslyn analyzers, `dotnet format`, xUnit/NUnit.
