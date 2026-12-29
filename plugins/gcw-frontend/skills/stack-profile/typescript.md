# TypeScript / JavaScript profile

## Prefer

- `strict: true`in`tsconfig`.
- `readonly`/`as const` for immutable data.
- Discriminated unions over enums for variant types.
- `async/await` over raw promise chains.
- `unknown`over`any` at boundaries.

## Flag

- `any` types (escape hatch leakage).
- `// @ts-ignore` without comment justifying it.
- Unawaited promises (floating).
- Mixing CJS and ESM imports in the same module.
- Mutating function arguments.
- `==`instead of`===` (unless intentional null-check idiom).
- React: missing key on list; effects without dependency array; setState in render path.
- Node: blocking sync I/O on request paths.

## Tooling (informational)

- `tsc --noEmit`,`eslint`,`prettier`,`vitest`/`jest`.
