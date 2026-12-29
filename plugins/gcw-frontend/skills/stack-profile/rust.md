# Rust profile

## Prefer

- `Result`with proper error enums (`thiserror`for libs,`anyhow` for bins).
- Newtypes around primitive ids.
- Iterators over index loops.
- `#[must_use]` on important return types.

## Flag

- `unwrap()`/`expect()` in non-test code without justification comment.
- `clone()` in hot paths where a borrow would suffice.
- `unsafe` blocks without a safety comment.
- `Arc>`when a channel or`RwLock` is more idiomatic.
- Blocking calls inside async runtime (`std::thread::sleep` in async fn, etc.).
- Returning `&str`from owned`String` paths (lifetime trap).

## Tooling (informational)

- `cargo clippy -- -D warnings`,`cargo fmt`,`cargo test`.
