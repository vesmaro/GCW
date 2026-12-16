# Aspect: code

Ask all of this of every component. Every answer is "checked, holds" with its evidence, or a finding. A code finding names the mechanism and the smallest change that removes it; a taste wish without a mechanism or a cost is not a finding.

## Scope

The code-review leg: line-level implementation quality — the code as written, read line by line. The design leg keeps the system as designed (boundaries, contracts, evolution); what remains line-level after that split is this leg's, and residual overlap is arbitrated at aggregation by the Tech Lead.

**Correctness.** Off-by-one bounds, nil/null and typed-nil paths, swallowed and misclassified errors, partial failures, wrong precedence.

**Concurrency and races.** Shared fields read and written without synchronisation, lock order, work that outlives its owner, context not propagated.

**Resource leaks.** Handles, connections, files and allocations released on every path, error paths included; leaks per request, per reconnect, per retry.

**Idempotency and retry safety.** What a second attempt does that the first did not — duplicate writes, double application, replayed events; retries without a ceiling, a backoff or an owner.

**Dead code, duplication, complexity, naming.** Unreachable branches, blocks that drift from their twins, functions that do more than their name says, names that say something the code does not do.

**API misuse.** The standard library and the dependencies used against their contracts: argument order, units, error semantics, who closes what and when.

**Test smells.** Assertions that cannot fail, hidden ordering between tests, sleeps standing in for waits, tests that survive the deletion of what they claim to guard.

## Detection questions

Correctness

1. Which bound, index or count is off by one at an edge, and which input reaches it?
2. Which nil, typed nil or empty value reaches a dereference, and from which path?
3. Which error is swallowed, wrapped wrongly or classified by negation — and what keeps running after it?
4. Which partial failure leaves state half-written, and who unwinds it?

Concurrency and races

5. Which shared field is read and written without synchronisation, and which two paths race for it?
6. Which lock is taken in a different order on two paths, or held across a call that can block?
7. Which goroutine, timer or channel outlives its owner, and what stops it?

Resource leaks

8. Which handle, connection or allocation survives its error path?
9. What leaks under the load the component is sized for — per request, per reconnect, per retry?

Idempotency and retry safety

10. What does the second attempt of this operation do that the first did not?
11. Which retry has no ceiling, no backoff and no owner?

Dead code, duplication, complexity, naming

12. Which branch no input reaches — proven by a run, or by the exact lines that make it unreachable?
13. Which duplicated block drifts from its twin, and which one is right?
14. Which name, comment or signature says something the code does not do?

API misuse

15. Which call contradicts the contract of what it calls — argument order, units, error semantics, who closes what?

Test smells

16. Which test still passes with the guard, the bound or the branch it guards deleted?
17. Which assertion cannot fail, which test orders another, which one sleeps and calls the sleep a wait?
