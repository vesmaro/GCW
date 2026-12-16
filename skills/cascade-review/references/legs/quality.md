# Aspect: quality

Ask all of this of every component: the scope, the question of every catalogue class, the situations of the matrix. Every answer is "checked, holds" with its evidence, or a finding.

## Scope

Correctness against the intent of the specifications; error handling and error classification (positive classification by type, operational outcome versus verdict about the peer); concurrency (ownership, blocked goroutines, context honoured, leaks); API contracts (doc comment versus behaviour, invariants, idempotency); dead or contradictory code and comments; resource lifetime; test quality (tests that cannot fail, sleeps as correctness conditions, missing tests for every guard); architecture consistency (one-way dependencies, the declared import boundaries between packages, duplication between sibling components that implement one interface and between parallel implementations of one role).

## Detection questions

Correctness

1. For each requirement the specifications place on this component: which line implements it, and which test fails if that line changes?
2. Which behaviour is implemented that the specifications forbid, or never describe?

Error handling and classification

3. Is each error path classified positively, by type? Which outcome is operational (a timeout, a cancel, a local close) and which is a verdict about the peer — and does the audit trail say the same?
4. Is every error the callee can return handled: typed, wrapped, or ignored with a reason?
5. Where two conditions share one action, do both mean the same?

Concurrency

6. Who owns each goroutine, and how does it stop?
7. Which wait can block without a bound, or ignores the cancellation?
8. What leaks when an operation is abandoned, or fails midway?

API contracts

9. Does the doc comment equal the behaviour — parameters, defaults, return values, panics, safety for concurrent use?
10. Which operations are documented as idempotent, and are they?
11. What happens at each boundary value: zero, negative, the maximum?

Dead or contradictory code

12. Which branch, name or comment contradicts the code next to it?
13. Which comment gives a reason that no longer holds?

Resource lifetime

14. Who releases each resource, on every path, the error paths included?

Test quality

15. Which test cannot fail? A mutation run answers: disable the guarded code.
16. Which sleep or timeout is a correctness condition?
17. Which guard has no test that goes red when the guard is removed?

Architecture consistency

18. Do the dependencies run one way, as the package documents?
19. For each sibling and twin: is every difference deliberate, a documented residual, or drift? Does a fix, a test or a document of one have its counterpart in the other?
