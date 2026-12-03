# Java profile

## Prefer

- Records / value objects for immutable data (Java 17+).
- `Optional` for absence at API boundaries (not as field).
- `try-with-resources` for closeables.
- Constructor injection.

## Flag

- Returning `null`instead of`Optional` / empty collection.
- Catching `Exception`(or`Throwable`) and swallowing.
- Mutable static state.
- Raw types (pre-generics).
- `==`on objects where`.equals()` was intended.
- `Thread.sleep` in business logic.
- Reflection on hot paths.
- `System.out.println` in library code (use logger).

## Tooling (informational)

- SpotBugs, Error Prone, Checkstyle, JUnit.
