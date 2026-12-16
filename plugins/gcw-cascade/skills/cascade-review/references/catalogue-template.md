# The defect-class catalogue: template and seed

A class is a mechanism with the question that exposes it; the catalogue is the list a specialist runs over every component of a pack. The seed below is the starter set of a new project: the twelve classes the owner named, in his order, then two that the data of the reference project added. A project keeps two files, both compiled from its tracker (`catalogue-compiler-brief.md`): the source of the catalogue, `<state>/catalogue-entries.md`, with every field of a class; and the instance, `<state>/catalogue.md`, a projection of the source that carries the id, the name and the question of every class and is the only part a brief inlines.

## 1. How to use

- **Per component, in every pass.** For each class whose "Where it hides" matches the component, ask the questions under `Ask`. Every answer is "checked, holds" with its evidence — the exact lines, or a run — or a finding.
- **The catalogue adds to the scenario matrix; it does not replace it.** A situation of the matrix is a hostile condition; a class is a mechanism. `Matrix` names the situations a class relates to.
- **Fix the class, not the instance.** A class found once is searched for across the repository and the sibling packages; one finding reports every site.
- **Ids are local to one catalogue.** A `DC-NN` id means a class of one project's catalogue; the hash of its instance enters every run, so inside one ledger an id is unambiguous. Across projects, and in any text that does not name the catalogue, compare classes by name, never by id.
- **One primary class per issue:** the mechanism the fix must change. Other classes an issue touches are listed under `Examples` as related.

## 2. The template

The entry of one class in the source of the catalogue; every field is one physical line, in this order.

```markdown
## DC-NN · <name>
Origin: owner-named | from data, not owner-named — and what the data changed, if anything
Definition: <one sentence — the mechanism, not the symptom.>
Ask: (1) <question> (2) <question> (3) <question> — asked of EVERY component; each answerable by reading or by a run.
Prove: <the evidence or the probe shape that settles it.>
Where it hides: <file kinds, code shapes.>
Matrix: <the situations of the scenario matrix it relates to, by number; or "—".>
Analyzers: <the rules of the project's analyzers that catch it, or "none".>
Not this class: <the by-design exceptions: what is NOT this class.>
Examples: <tracker issues, serious first.>
Counts: <n issues, s serious; serious is P0–P2.>
```

Rules for adding or changing a class:

1. At least one filed issue whose root mechanism is the class. An item inside a batch of observations is evidence, not a member.
2. A detection question that can be answered by reading or by a run — never "is the code good?".
3. A `Not this class` line. Without one the class is probably two classes.
4. If the data contradicts an owner's name or definition, keep the name as an alias and say so under `Origin`.
5. A class with one member is marked so; a class the project's own data does not support is dropped or merged by the catalogue compiler, with the reason in the file.

## 3. The seed

Fourteen classes. The seed leaves `Analyzers`, `Examples` and `Counts` to the project catalogue: they are filled from the project's own analyzers and tracker.

### Owner-named classes, in the owner's order

#### DC-01 · typed nil

Origin: owner-named
Definition: A nil of a concrete type — or a nil function, map or slice — sits behind an interface-typed parameter, option or field, passes an `== nil` guard, and is dereferenced at first use.
Ask: (1) For every interface-typed parameter, option and field: what happens when the caller passes a nil of the concrete type, and where is it first used? (2) For every function-typed option: refused at assembly, or a panic at the first call? (3) Is the guard `== nil` where only a reflective check would see the nil?
Prove: per constructor and option, a typed nil gets a refusal at assembly, never a later dereference.
Where it hides: constructors and option setters; interface fields (sink, metrics, handler, resolver); panic-recovery paths that call a sink; the nil-check helper itself.
Matrix: 13.
Not this class: a nil documented as optional (a no-op sink) stays legal; a functional type, where no typed nil can exist.

#### DC-02 · dead branches and predicates that never fire

Origin: owner-named
Definition: A branch or guard whose condition is constant in practice — a comparison that never matches a real input — so the protection a comment promises does not exist; or, the other way round, code called "dead" that is in fact the live enforcement.
Ask: (1) For each comparison that recognises a special case: which real input makes it true — run that input; does the branch fire? (2) Who builds the value compared against — this code, or a dependency that adds a prefix or wraps the type? (3) Which branch is called "dead" or "unreachable", and which run proved it?
Prove: a run of the special case with the branch covered, or a mutation: remove the branch and see whether a test goes red.
Where it hides: error classifiers built on text; close and shutdown special cases; wrappers named for a discipline they do not provide.
Matrix: 8, 15.
Not this class: a defensive check kept as the structural guarantee, with a comment saying that it is live.

#### DC-03 · ignored context

Origin: owner-named
Definition: A function that receives a cancellation signal or a deadline blocks at a point that does not observe it — a lock wait, a read or write, a handshake, a child wait — so cancelling does not shorten the wait; or a handler gets a signal that nothing ever cancels.
Ask: (1) At every blocking call: is the cancellation or the deadline observed there, not only before it? (2) Which signal do handlers get — one tied to the component's lifetime, or one that is never cancelled? (3) Does a cancel midway abort the operation, or only its result?
Prove: a test that cancels, or lets the deadline expire, at each await point with a peer that stalls; assert a return within a bound.
Where it hides: handlers started in goroutines; lock waits before writes; handshake code that takes only a deadline; a never-cancelled signal in a request path.
Matrix: 6, 7, 8.
Not this class: a library that documents "the caller's deadline bounds it" and does so on every path.

#### DC-04 · narrowing conversions without a bound

Origin: owner-named
Definition: A value of a wider type is converted to a narrower one with no range check before it, so an out-of-range input wraps silently or two inputs collapse into one.
Ask: (1) For every conversion to a smaller type: where is the range check, and is it made in the wide type first? (2) Who controls the input — the peer, the operator, the code? (3) Is the result a size, a ceiling or an identity, and does it hold on a 32-bit platform?
Prove: a test with the last in-range value and the first out-of-range one: refused, never wrapped.
Where it hides: frame decoders; length prefixes; command-line flags; a sibling grammar whose validation lacks the ceiling.
Matrix: 14, 19.
Not this class: widening conversions; conversions after a range check, or of a value bounded by construction (say why it is bounded).

#### DC-05 · a resource freed only by Close

Origin: owner-named
Definition: A resource created per operation — buffers, a socket, a file, a slot — is released only on the component's close path; when the operation is abandoned or fails, nothing releases it.
Ask: (1) For each allocation per request, call or connection: which line releases it when the request is abandoned? (2) Which resources have no release path but close? (3) If the caller walks away N times, what does the owner hold, and at which N is new work refused?
Prove: open, consume part, abandon; measure the retained bytes or count after a delay; repeat N times.
Where it hides: send queues; per-call streams; dispatch slots; example code.
Matrix: 10, 20, 21.
Not this class: bounded retention that a ratified decision declares to be backpressure; the defect is retention without release when an honest caller abandons an operation.

#### DC-06 · races on timestamps

Origin: owner-named
Definition: A decision compares a stored timestamp with an interval where the timestamp was stored a few moments after the event that should anchor it, so the outcome depends on timer lateness — a coin flip under identical conditions.
Ask: (1) List every comparison of "now" against a stored time inside a timer loop: is the timestamp stored before or after the tick's own work? (2) Can the timer's lateness be smaller than that storage delay? (3) Is the timestamp needed at all — would a count of events since the last tick be deterministic?
Prove: a test at the scaled default ratio, idle for more than three times the deadline; the real pair once as the control.
Where it hides: keep-alive and ping loops; watchdogs; idle eviction; lease renewal — any two timers whose periods are compared.
Matrix: 9, 14.
Not this class: a timer that is merely late; timestamps used only for logs and metrics.

#### DC-07 · error classification by negation

Origin: owner-named
Definition: An error's kind is derived from what it is not, or from its text, instead of from a typed sentinel or type — so an error the author did not anticipate is filed under the wrong class.
Ask: (1) For every negative classification: list every error the callee can return — which fall into the negative branch wrongly? (2) For every comparison on an error's text: who builds that text? (3) Is each outcome the caller must tell apart represented by its own typed value?
Prove: one test per outcome — a stalled peer, a cancelled caller, a real rejection, a closed listener — asserting the typed error and the published audit class.
Where it hides: dial and handshake classifiers; close special cases; classifiers shared by siblings; exported errors that are plain text.
Matrix: 15, 6, 7.
Not this class: classification by text where the stack exports no typed value, with the real forms pinned by tests; an unknown error that stays "unclassified".

#### DC-08 · no failure at assembly

Origin: owner-named
Definition: Invalid configuration or dependencies — out of range, malformed, unknown — are accepted by the constructor or the validator and fail later, at first use or on the first connection, or behave wrongly.
Ask: (1) For every option: its documented range, and what the constructor does at each boundary — zero, negative, tiny, huge, wrong format? (2) Which failures happen in a goroutine where nobody can catch them? (3) Does the validator refuse unknown keys, or check only the empty and the duplicate case?
Prove: boundary tests per option; the constructor returns an error that names the field.
Where it hides: normalisation helpers that replace only some values; option structs without validation; sibling constructors that validate different subsets.
Matrix: 12, 14.
Not this class: a zero documented as "use the defaults"; a nil documented as optional.

#### DC-09 · empty tests

Origin: owner-named
Definition: A test that passes whether or not the guarded behaviour is present: no assertion; a tautological check, its inputs read after the action; a peer that fails at once, so the mechanism under test plays no part; an assertion over one entry of a set; parameters that never reach the default configuration.
Ask: (1) For each test that guards a property: disable the guarded code — does the test go red? (2) Is every "before" value read before the action? (3) Does the fixture behave as the scenario says — silent is not the same as closed? (4) Does the test run the default configuration, or a more comfortable one?
Prove: a mutation run per guard, with the red and the green recorded.
Where it hides: liveness and watchdog tests; exact-count tests; table-driven tests over maps; tests with polling helpers.
Matrix: 2, 9.
Not this class: a test that fails for the right reason; an exploratory probe kept out of the suite.

#### DC-10 · sleep as a correctness condition

Origin: owner-named
Definition: A test's verdict depends on real time — a sleep, a fixed poll window, a negative assertion that has to time out — rather than on a synchronised signal; it flakes under load, or it waits instead of asserting.
Ask: (1) List every sleep, fixed timeout and negative assertion in the tests: can scheduling change the verdict? (2) Does an exact-count assertion share its counter with another leg? (3) Is the package stable at twenty repetitions under load?
Prove: the package at twenty repetitions or more, under load; the sleep replaced by a signal.
Where it hides: test rigs with one shared sink; polling helpers; negative assertions with seconds-long timeouts.
Matrix: — (the test run is the evidence; 11 and 14 by analogy).
Not this class: a sleep that only paces a load generator and is never asserted on.

#### DC-11 · a blocked writer

Origin: owner-named
Definition: A goroutine blocks on a write or a send into a full buffer or a socket nobody reads, with no bound and no cancellation, while holding a lock or being the component's only reader or driver — one slow or non-reading peer stalls every operation behind it.
Ask: (1) Which lock or write can block on the peer's behaviour? (2) Who else needs that lock or buffer — the read loop, every caller? (3) What bounds the wait: a write deadline, a progress watchdog, a non-blocking send with drop and count? (4) Is a peer that is merely slow told apart from one that has stopped?
Prove: a rig with tiny socket buffers and a peer that keeps writing but never reads; every operation returns within a bound.
Where it hides: send paths run on the caller's goroutine; pushes from the read loop into per-call streams; handlers holding slots.
Matrix: 1, 11, 6, 7.
Not this class: bounded backpressure by design — a stall bounded in time and memory is the property; the defect is a stall without a bound.

#### DC-12 · session ownership

Origin: owner-named
Definition: It is not unambiguously defined who owns and closes a session, a connection or a piece of state: two owners race, an owner's obligations are not written down, or a release is not idempotent — so a shutdown hangs, state is published after close, or a double release corrupts the accounting.
Ask: (1) Name the ONE owner of each session. For close in each state of the loop — before start, connecting, ready, failed — who closes, who waits, what may still be published? (2) After close has returned, is the state consistent with the getter? (3) Is every release idempotent — what does a second call do?
Prove: interleaving tests with a handshake held by a signal; close called in each state and from two goroutines; a double release with the count observed.
Where it hides: supervisor loops; close methods; exported low-level connection types; release and receive pairs.
Matrix: 8, 6, 20, 21.
Not this class: a settled decision that names the owner and its obligations — for example, the owner of a connection must keep reading.

### Classes from data, not owner-named

#### DC-13 · missing or bypassed bound

Origin: from data, not owner-named — it holds three of the thirteen severe defects of the reference project, among them a P1.
Definition: A wait, a queue, a count, a rate or a pool has no ceiling — or the cap is taken after the expensive or dangerous step, or holds per source but not in aggregate.
Ask: (1) For everything that grows with the input: name its ceiling, on every path, exempt and error paths included. (2) Is the cap taken before the work — parsing, cryptography, audit, allocation? (3) Does a per-source limit hold in aggregate when the source is attacker-chosen? (4) Which sibling, direction or leg has the bound, and which has not?
Prove: flood probes — calls with a peer that never reads; datagrams from many distinct source addresses with a slow verifier — asserting a bounded count and a bounded time.
Where it hides: schedulers; the public front end; dial legs where the listener leg has the bound; error paths exempt from the byte ceilings.
Matrix: 5, 1, 11, 3, 7.
Not this class: a ratified bound and its trade-off, recorded as a decision.

#### DC-14 · shared state without synchronisation

Origin: from data, not owner-named — one of the thirteen severe defects of the reference project; the data widened it to a write inside a dependency.
Definition: A field or a configuration object is written by several goroutines without synchronisation — often inside a dependency that does not clone what it is given; or a callback or sink is invoked while a lock is held, or its locking contract is not written down.
Ask: (1) Which objects are shared between goroutines and handed to a dependency that may mutate them? (2) What are the concurrent-use shapes of the exported type — has each run under the race detector? (3) Is any callback or sink called under a mutex, and is its locking contract written down?
Prove: the concurrent shape under the race detector — the detector is the assertion; a test that the sink runs outside the lock.
Where it hides: configurations handed to dialers; sinks in listeners; scheduler callbacks; registries.
Matrix: 16, 8.
Not this class: a type that shares no configuration — confirmed with the same probe.

## 4. The project catalogue: source and instance

**The source**, `<state>/catalogue-entries.md`: one entry per class in id order, in the grammar of section 2. The Tech Lead and the compiler read it; no brief does.

**The instance**, `<state>/catalogue.md`: a projection of the source. A brief inlines the whole file, and nothing else of the catalogue, so the file holds only what a leg asks — the id, the name, the question:

```markdown
# Catalogue: <project> — <n> classes — from the tracker snapshot of <date> (<m> issues)

- DC-01 — typed nil · owner-named
  Ask: (1) <question> (2) <question> (3) <question>
- DC-13 — missing or bypassed bound · from data, not owner-named
  Ask: (1) <question> (2) <question> (3) <question> (4) <question>
```

- The id is the first token of the class line, after the bullet. The instrument reads the ids of a run's catalogue from these lines, and a finding whose `class` names anything else is refused at `close`.
- The cap of the whole file is 1,800 tokens (6,624 bytes). The questions are the few that expose the mechanism; a project with many classes keeps each `Ask` short. The seed, projected this way, measures about 1,400 tokens for fourteen classes.
- The hash of the instance enters every `run_opened`. A finding's `class` cites an id of the instance of its run.
- The catalogue is maintained after every fix round, from the project tracker (rule 11): the source is updated, the instance projected again. The id of an existing class never changes.
