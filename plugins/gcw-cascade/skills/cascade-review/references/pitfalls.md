# Pitfalls: what happened, which rule it caused, what stops it now

Every entry is a fact of the reference review — a Go network component reviewed in 25 waves — and the part of the method that answers it. The rule numbers are those of `method.md`.

## 1. Ten narrowed passes came back clean while three severe defects sat in the code

Waves 4 to 23 were briefed to look at the last fix and take a fresh glance around. They filed 49 findings, 73 % of them about documents, and not one of the three defects of the worst kind. The two full passes that followed filed 37 findings, all three among them. All three had been in the tree before the narrow passes began.

Rules 1 and 3. Every zone is in a pack or the render is refused; `zones` refuses a file no class takes; the verdict counts fifteen cells per zone.

## 2. A pass was interrupted at its first findings, and the rest was never read

Wave 25 stopped after about 12 of 67 zones. The team went to fix what had been found; the other zones were never read; a restart would have read the first 12 again.

Rule 8. A leg writes its coverage row after each zone. `close --abort` keeps the findings; `open --resume` starts at the first zone without a row.

## 3. The instance was fixed, not the class

About 17 % of the findings repeated the class of an earlier fix at a site that fix had left untouched — the diagnosis's figure; a retrospective on the tracker counts 18 such tails strictly and 41 with the drift a fix induced. Three of the thirteen severe defects were tails of earlier fixes, and only the full passes found them.

Rule 6. `same_pattern_elsewhere` is a mandatory field of every finding; the fix lane sweeps the class before it fixes.

## 4. One reading catches about half

A security reviewer read the liveness controller line by line and called it clean. A quality reviewer later found the most severe defect of the file. The retrospective on the tracker could document one miss and one find: the sample is two, and the figure is an estimate.

Rules 2 and 3. Four specialists, three pass kinds, three looks of each: no single habit of reading stands between a defect and the release.

## 5. Reading without running misses behaviour over time

Two of the thirteen severe defects needed a run to be found: a data race inside a dependency, and a typed nil on a failure path. Of eight claims made by reading and then checked by a run, one was refuted and three came back broader than described.

Rule 7. `proof` and `confidence` are mandatory; pass P writes the probes; red probes are harvested before the worktree is dropped.

## 6. "Dead", "unreachable" and "live" are reachability claims: they take a run

Of the three such claims that a run checked in that history, two were wrong. A reviewer declared a branch dead; the run showed it live. A code comment called a check "dead in practice"; it was the live enforcement. A judgement made on a comment — "the twin comments it correctly" — was no judgement at all.

Rule 7. A leg never writes one of these words without a run or the exact source lines; the source that builds the value counts, standard library or dependency.

## 7. Some auditors had no shell

A subagent without a shell cannot run a probe. It says nothing, reads, and returns a verdict that looks like the others under a brief that demanded runs.

Rule 10. `attest` is the first and the last command of every run, written by the instrument; a run without two records does not count (`NO-SHELL`).

## 8. The shell of an agent depends on which copy of its profile the harness loads

One harness gave the senior security engineer a shell and another did not: the profile catalog and one bridge disagreed about the grant. The same agent, the same brief, two different powers — and no error on either side.

Rule 10. Confirm the shell with `attest`; never assume it from the name of the agent or from the last run.

## 9. Static analyzers found nothing new after a long cleaning — and were cheap, and caught a class across the repository

After the triage the two analyzers of the project reported what was known. One rule of one of them still pointed at every narrowing conversion in the tree in a single run: eleven hits, two of them already filed.

Rule 12. Analyzers are declared in the rules file, run by `probe`, gated by C6; their findings are baselined with a reason.

## 10. An interrupted leg without a coverage table is no verdict

Executors lost up to an hour and a half of uncommitted work to service failures and rate limits. What survived was what had been written down; what had merely been read was lost.

Rules 8, 13 and 15. Coverage is written as the leg goes, never at the end; an executor commits at every checkpoint.

## 11. An agent that does not commit every few minutes loses an hour to a usage limit

It happened while this skill was being written: the first author was cut off by a usage limit after a milestone. What was committed was resumed by the next author; nothing else survived.

Rule 13. Checkpoint commits at most about 10 minutes apart (`fix-brief.md`).

## 12. A shared `time.After` channel is read once

`time.After` returns a channel that delivers one value. Two readers of one such channel race for that single value; the loser waits forever, and its deadline silently protects nothing.

Situations 6, 7 and 16. Every await point gets its own timer; a deadline is tested by making it expire at each await.

## 13. Negative globs in search

A negated pattern is not one thing across search tools: one ignores it, one matches it literally, one honours it. A sweep written with a negative glob reads a different set than intended — and reports that it swept.

Rule 6. A sweep states how it searched: `same_pattern_elsewhere` carries the sites, or `none - searched: <how>`. Where an exclusion is needed, run two searches and subtract by hand.

## 14. gosec JSON keys are capitalised

The report has `Issues` and `Stats`. A reader that asks for `issues` finds nothing and reports zero findings. In the reference run the report held 81 entries for 27 findings: the analyzer had walked three trees.

Rule 12, and the control of `analyzers.md`: a report is read by a reader that knows its shape, and the count is compared before "zero findings" is written.

## 15. A handoff is stale the moment it is received

A handoff describes a state — a tree, a branch, a list of open items — as its author last saw it. The first command of the reader changes it. The fuller the handoff, the more it is trusted.

Rule 8. The state lives in the ledger. A new session runs `status` first and derives the stop point from it (`resume.md`).

## 16. The existing test hid the defect

The keep-alive test ran two timers at a ratio of three to one, where the race never shows. At the default ratio of two to one the idle tunnel was torn down by its own watchdog after about a minute.

Situation 9. Scale the clocks and keep the DEFAULT ratio of every pair of timers; a test at a more comfortable ratio is not evidence.

## 17. A zone born from a fix was read by nobody for twenty-one waves

A fix created a package. From wave 3 to wave 24 it stood in no brief and produced no finding — and the defect it carried was the worst of the review, found at last by a full pass.

Rules 1 and 4. `diff --to <sha>` recomputes the zone table at every new pin; a zone no pack holds refuses `init` (`PACK-COVERAGE`), and a changed zone loses its looks.

## 18. The clock was comfortable, and so was the verdict

A watchdog test passed in 0.00 seconds: its silent peer failed at once, so the mechanism under test played no part. With the watchdog removed, the test still passed.

Rule 7; classes `empty tests` and `sleep as a correctness condition`. Pass P owes a mutation run for every test that guards a liveness or availability property.

## 19. One clean wave was read as «the project is clean» — an anti-pattern of the wave cycle

The tempting stop: one verdict `CLEAN`, and the cascade is declared done. One clean verdict proves the looks it counted — and one reading catches about half (entry 4); the defect the whole family shares comes back in the very next commit. The owner's directive of 2026-12-04 makes the floor explicit.

Rules 1–4 and 16. The cascade ends no earlier than after two consecutive clean waves — a clean wave is `gcw-cascade verdict` exiting 0 with an empty aggregated checklist — and only with full coverage at the ratified look depth; the floor of two is additive to the three clean looks of each pass kind from each specialist, and the Tech Lead may raise it. The counter resets to zero whenever a fix lands.

## 20. A finding was «deferred to a task» — an anti-pattern of the wave cycle

The tempting exit: file the finding to the tracker, close the wave, promise the fix for later. The deferred defect sits in the tree at the release cut, and its class spreads — the tails of entry 3 are what an unfixed class costs. The owner's directive of 2026-12-04: the fix round covers the entire checklist, P0 through P3; severity orders the work, it never creates a deferral lane.

Rule 17 and the closures of `findings-format.md`. A finding closes only as `refuted`, `fixed` or `risk_accepted`; «deferred to a task» is not a closure state, and «needs verification» is open — the wave is not clean while it stands.
