# Pass kinds: R, P, V

One pass kind per run (`--pass`). A zone earns one clean look per kind, per specialist; three looks of one kind come from three distinct runs.

**R — reading.** Every file of every zone of the pack read in full; the question of every catalogue class and each situation of the matrix asked of every component. No new test is written; existing tests and analyzers may be run. Evidence: the coverage row and, per finding, the quoted lines.

**P — probes.** Every stateful or concurrent component put through the situation matrix with executable tests you write and run. A red probe is a finding's ready proof; a green one is a proposed regression test. Pass P owes a mutation run for every test guarding a liveness or availability property; a race-detector run for every concurrent-use shape of an exported type. Evidence: the probe file, its command and its output.

**V — independent verification.** A fresh reviewer: you have no memory of earlier passes, and no brief carries them. Read every file in full for coverage, the critical zones line by line, all documents and specifications against the code, in an adversarial frame: "how do I make this break?" Reachability claims ("dead", "unreachable", "live") take a run. Evidence: the run, or the exact source lines.

**Timers.** Scale the clocks, keep the DEFAULT ratio of every pair of timers; a test at a more comfortable ratio is not evidence.
