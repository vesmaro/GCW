# Aspect: design

Ask all of this of every component. Every answer is "checked, holds" with its evidence, or a finding. A design finding names the requirement it breaks or the cost it adds, and the smallest change that removes the cost.

## Scope

The developer's leg: development patterns and best practices; system design. Judge design against the specifications and the decision records of the project. The line-level implementation quality — correctness, races, leaks, naming, duplication — is the code leg's (`legs/code.md`); residual overlap between the two is arbitrated at aggregation by the Tech Lead.

**Development patterns and best practices.** The patterns the project documents — for example fail-closed at construction, ceilings before allocation, drop-oldest event streams, one-way imports, counts not content — and the accepted practice of the language and its ecosystem.

**System design.** Component responsibility and boundaries; component contracts — the promise each interface makes and who keeps it; completeness of state machines; concurrency and shutdown model; protocol design and compatibility; failure modes; complexity and allocations on hot paths; observability; API evolution for the embedder; testability; evolvability.

## Detection questions

Development patterns and best practices

1. For each pattern the project documents: where is it kept here, and where is it skipped without a recorded reason?
2. Which error, resource or cancellation crosses a boundary without the discipline the pattern prescribes?

Component responsibility, boundaries and contracts

3. State the responsibility of the component in one sentence; which line of it belongs to another component, and which dependency points the wrong way?
4. What does a change here force a change in elsewhere?
5. Which side of an interface promise is not kept, and which contract is stated nowhere?

Completeness of state machines

6. List the states and draw every transition. Which transition, including close and cancel in each state, has no code — and what happens then?
7. Is the same state reachable by two paths that leave it differently?

Concurrency and shutdown model

8. Who owns what, and how does everything stop? Name the owner of every goroutine, thread, timer and shared field.
9. Is shutdown ordered: does anything outlive its owner, or stop before what depends on it?
10. Where two owners meet, which one wins, and is that written down?

Protocol design and compatibility

11. Is every frame, field and version rule defined once, and validated the same way on both sides?
12. What does a newer peer send to an older one: a clean refusal, or a silent misread?
13. What does the next extension cost: a new field, a new version, or a new protocol?

Failure modes

14. For each dependency and each peer: what happens when it is slow, wrong, absent or hostile? Is the degradation deliberate and recorded?
15. Which failure is silent — neither counted nor published?

Complexity and allocations on hot paths

16. For each per-operation loop: what is its cost as a function of what is stored?
17. How many copies and allocations does one operation make on its hot path, and what does a benchmark at capacity show?

Observability

18. Can an operator tell, from counts and events alone, why the component refused, dropped or reconnected?

API evolution for the embedder

19. Which exported identifier, parameter or behaviour would an embedder break on if it changed, and is that compatibility promised or accidental?
20. What is the smallest next requirement, and does the current shape admit it without a breaking change?

Testability

21. Can each behaviour be driven in a test without real time, a real network or a hidden global?
22. Which dependency has no seam: it cannot be replaced by a slow, failing or hostile double?

Evolvability

23. What will the next requirement cost — a file, a package, or a redesign — and which decision made today makes it dearer?
