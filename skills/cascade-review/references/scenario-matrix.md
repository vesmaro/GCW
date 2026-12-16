# Situation matrix

Pass P: every stateful or concurrent component goes through every situation with a test you write and run. Passes R and V: ask each situation while reading. Each answer is "checked, holds" with the evidence named, or a finding. The peer is the other end of the connection; read it as "the other party" wherever the component has none.

1. **The peer writes but never reads** — outbound progress stalls. Evidence: what bounds each outbound wait, or a run in which every operation returns within a bound.
2. **The peer reads but never writes** — inbound silence. Evidence: what detects silence, and after how long.
3. **The peer accepts the connection and stalls mid-handshake.** Evidence: the time bound of each handshake step, and what it frees on expiry.
4. **A peer with valid credentials violates the protocol at each step:** malformed, oversized, zero, duplicate, replayed, out of order. Evidence: the line that refuses each shape, before any allocation.
5. **Floods — frames, calls, pings, connections — from MANY source addresses.** The source may be chosen by the attacker: rotation, spoofing, a shared prefix. Evidence: the ceiling per path, exempt and error paths included, and a flood run with bounded memory and CPU.
6. **The cancellation is triggered at every await point** — context, token, deadline. Evidence: the await that observes it, there and not only before it.
7. **The deadline expires at every await point.** Evidence: as in 6, and the typed error returned.
8. **The close or shutdown is called in every state** — before start, mid-connect, ready, mid-call, after failure; twice; from two threads at once. Evidence: a run per state: it returns in bounded time and publishes nothing after it.
9. **Idle for a long time at the default configuration** — scale the clocks, keep the DEFAULT ratio of every pair of timers; a test at a more comfortable ratio is not evidence. Evidence: a run over many periods at the scaled default.
10. **A request is abandoned at every step of its life.** Evidence: the line that releases what it holds, and a measurement after the abandonment.
11. **A slow consumer or producer** (backpressure) — and one that is merely slow, not stopped. Evidence: a run that tells the slow one from the stopped one.
12. **Configuration: zero, negative, tiny, huge, empty, conflicting values.** Evidence: the refusal at construction, naming the field — or the documented meaning of the value.
13. **Dependencies: nil, a typed nil, a nil function, a closed channel, a panicking callback.** Evidence: the refusal at assembly, never a later dereference or an uncaught panic.
14. **Time and numbers:** timer lateness, non-positive intervals, counter and duration overflow, narrowing conversions on 32-bit platforms. Evidence: the bound in the wide type before each conversion, and a run at the boundaries.
15. **Errors: is each error path classified positively (by type), and is the audit trail telling the truth about it?** Evidence: the list of what the callee can return, and one run per outcome.
16. **Concurrency: every shared field, lock ordering, a mutex held across blocking I/O, callbacks under a lock, a channel or signal closed twice, a send after close.** Evidence: the owner of each field, and the race-detector run of each concurrent-use shape.
17. **A dependency fails mid-operation** — is it surfaced, and is the state consistent afterwards? Evidence: the failure injected at each step, and the state observed after it.
18. **Observability: every refusal and drop countable without content; nothing secret or payload-bearing in logs and errors.** Evidence: the counter or event of each refusal path, and the log lines checked.
19. **Everything from the wire is validated before use or allocation; encodings canonical; version negotiation fails closed.** Evidence: the validation line before each allocation and each use.
20. **Reconnect or restart mid-operation** — no stale state reused: sessions, caches, rotated pins. Evidence: what is dropped and what is kept, by a run.
21. **Lifetime: every thread, file, connection, ticker and timer has one owner and a bounded life** — the count returns to its baseline. Evidence: the count before and after.
22. **Peer-controlled text that reaches logs or error values is bounded and printable.** Evidence: the bound, and the escaping or refusal.
