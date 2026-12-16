# The method: seventeen rules, their causes, their instruments

The method of the whole-project cascade review on one page: the seventeen rules as contract text, the cause each one answers and the instrument that enforces it in step 1. Read it to know why a run is refused; the commands are in the entry of skill `cascade-review`. The canon record of the method is CR-052.

## 1. The rules, verbatim

The block below is the contract text of instruction `cascade-fullproject`, copied byte for byte between the same two markers. A change of wording is made in the instruction first, never in the copy. The owner's brief numbers the rules 2.1–2.15; here they are 1–15. Rule 2 carries the owner's amendment of 2026-12-04 — the cast grew to five specialists; rules 16–17 are the same directive's wave-cycle rules.

<!-- cascade-fullproject:rules-begin -->

1. full coverage is the deliverable — the repository is split into zones (production code and tests of a package are separate zones; docs, specs, infrastructure are their own zones), a wave counts only when every zone is closed by every specialist, the coverage table is mandatory, «partly read» or «not read» means «no verdict», a narrowed brief never yields a clean wave;

2. five specialists: security; quality and architecture; developer — development patterns and best practices, system design (component responsibility and boundaries, component contracts, evolvability); documentation and specifications; code review — line-level implementation quality;

3. three pass kinds — reading (whole zone, catalogue questions per component), probes (executable tests from the scenario matrix for every stateful component), independent verification (fresh reviewer without memory of earlier passes, critical zones line by line, all docs and specs checked against code);

4. clean counters are kept per zone — a zone is closed when it has three clean looks of each pass kind from each specialist at the final code state; a change to the zone's files resets its counters;

5. a finding never stops the pass — one pass collects everything, then one fix round; a critical defect may be fixed in parallel on the pinned commit without changing the object under review;

6. fix the class, not the instance — every finding obliges a search for the same pattern across the repository and the twin packages;

7. proof by a run — «dead / unreachable / harmless / by design» needs a run or an exact source citation, otherwise «needs verification» with a ready probe; a reviewer with a shell must write and run probes — a red probe is the finding's ready proof, a green one is a regression-test candidate;

8. resume, do not restart — coverage state lives in a file (zone × specialist × pass kind × commit × status), an interrupted pass continues from the stop point, unchanged zones keep their status, only changed zones are re-read (check: empty diff over the zone's files);

9. zone packs — one agent run = one specialist × one zone pack, in its own worktree at the pinned commit;

10. a control probe of the tools at the start of every run, and a control probe for analyzers too (check the scan statistics before writing «zero findings»);

11. the defect-class catalogue is maintained from the project tracker, every specialist runs its questions over every component; the scenario matrix is mandatory for every stateful component;

12. code analyzers are permanent build gates with a labelled baseline («by design» is labelled with a reason);

13. the fix side — a PoC test is red before the fix, a mutation check for every new guard, checkpoint commits (at most ~15 minutes of uncommitted work), parallel executors are split by file ownership and by CPU cores, an integrator merges the lanes, before the merge the diff passes the slice-level cascade (now with three or four roles, each in its own worktree), the Tech Lead personally re-runs the full test suite;

14. reporting — one findings format (identifier, severity P0–P3 with definitions, zone, file and line, mechanism, failure scenario and who can trigger it, proof, confidence, proposed fix, the same pattern elsewhere, duplicate check), the list of accepted decisions («not findings») with the right to dispute, deduplication against a tracker snapshot, disputes go to the owner or the Architectural Committee, openly;

15. token economics — briefs as files with short pointer prompts, read each file once, respect the concurrent-agent limit, after service failures and rate limits resume the agent from its actual state after backing up uncommitted work;

16. waves recurse to consecutive clean verdicts — a wave is one pass of every specialist over the full plan (all findings aggregate into one checklist), then one fix round that fixes every item of the checklist, then the changes land, the pin moves and the counter of consecutive clean waves resets to zero; a wave counts clean when every run of it closed, none of them opened a finding, at least one of its runs was credited, and the cumulative standing valid looks cover every cell of the board at the per-cell depth — `LOOKS_NEEDED`, three distinct credited runs per cell — at the current pin (`gcw-cascade verdict` exiting 0 with an empty aggregated checklist); the cascade ends no earlier than after two consecutive clean waves, and only with full coverage at the ratified look depth — the floor of two is additive to the three clean looks of each pass kind from each specialist, and the Tech Lead may raise it; if the same root cause re-appears after its fix landed in two consecutive waves, the Tech Lead stops the loop — cause analysis per CR-046 and escalation to the owner or the Architectural Committee;

17. the fix round fixes every finding — the checklist of the wave is fixed in full, P0 through P3: bugs, logic and functionality errors, inaccuracies, nothing left for later; severity orders the work and never creates a deferral lane; a finding closes only as `refuted`, `fixed` or `risk_accepted` (a ratified accepted decision, the authority its severity allows); «deferred to a task» is not a closure state, and «needs verification» is open.

<!-- cascade-fullproject:rules-end -->

## 2. Rule, cause, instrument

Causes per CR-046: **1** distribution — the rule did not reach the one who needed it · **2** formulation — the rule was unclear or incomplete · **3** tooling gap — nothing could execute it · **4** no enforcement — nothing checked that it was kept. Classes: **M** mechanically checkable (the named check) · **P** probe-checkable · **T** text-only, the accepted residual risk. The instrument is the one of step 1; what step 1 does not ship is named in the row. The stories behind the causes are in `pitfalls.md`.

| # | Rule | Cause | Instrument of step 1 | Class |
|---|---|---|---|---|
| 1 | full coverage | 4 | `zones` refuses an unclassified file; `init` refuses a zone in no pack or in two; verdict C2 | M |
| 2 | five specialists | 4 | five fixed worker profiles; C2 iterates the fixed leg set, not the legs that ran; `tests/test_cascade_roles.py` | M |
| 3 | three pass kinds | 4 | `open --pass {R,P,V}`; C2 iterates R, P and V; a test asserts a V brief carries no priors | M |
| 4 | clean counters | 4 | counters derived at `status` and `verdict`: three credited clean looks, distinct runs, file-list hash equal to the pin's; `reopen` | M |
| 5 | a finding never stops the pass | 4 | `close` credits only complete rows; edits outside the probe pattern void the run; `diff` refuses while runs are open | M |
| 6 | fix the class | 2, 4 | `same_pattern_elsewhere` is a mandatory finding field; `fix-brief.md`. No sweep helper in step 1: the search is the executor's, read from the brief | P |
| 7 | proof by a run | 3, 4 | red probes are harvested before the worktree is dropped; `proof` and `confidence` mandatory. No probe executor in step 1: a red run is `reported`; the Tech Lead runs the harvested probes of neighbouring zones by hand | P |
| 8 | resume, not restart | 4 | the ledger; `status`; `open --resume` starts at the first open zone; idempotent `diff` | M |
| 9 | one run, one pack, one worktree | 4 | `open` creates `wt/cas-<run-id>` at the pin; `close` removes it from outside; `--max-open` | M |
| 10 | control probes; analyzers | 4 | `attest` first and last, written by the instrument (`NO-SHELL`); analyzers declared in the rules file and run by `probe` | M |
| 11 | catalogue and matrix | 2 | the brief inlines the catalogue (id, name, question) and the matrix; the catalogue hash enters every `run_opened`; `catalogue-compiler-brief.md`. No tracker generator in step 1 | P |
| 12 | analyzers as gates | 3, 4 | verdict C6: a green `probe` of the current wave per declared analyzer; `init` refuses a baseline entry without a reason. No analyzer canaries in step 1: `probe` runs each declared analyzer over the pinned tree | M |
| 13 | the fix side | 4 | `fix-brief.md`, `integrator-brief.md`, `diff-cascade-brief.md` and the gates they cite. The cascade tests run under `make test`, and the standalone `make cascade-gate` runner runs the four cascade modules sequentially — not a VG gate, not wired into `verify`/`test`. The cast is CR-053 (this wave); the minimal slice-cascade ledger (promotion to M) is follow-up F5 | P |
| 14 | one findings format | 2 | `findings-format.md` is the parser contract; `decisions` closes a finding as `refuted`, `fixed` or `risk_accepted`, with authority levels; C4, C5; a leg cannot close a finding | M |
| 15 | token economics | 4 | one brief per run within the rules-file budget `[limits] brief_tokens` (default 13,000), refused above; pointer prompt of at most 6 lines (test); `open --resume` | M |
| 16 | waves recurse to consecutive clean verdicts | 4 | the wave-ledger block of every cascade report, counters derived from the ledger; the clean-wave streak, the wave list and the convergence floor derived by `verdict` from the ledger — the readout shipped in step 1 (follow-up F-A implemented) | M |
| 17 | the fix round fixes every finding | 4 | `decisions` writes only the three outcomes; verdict C4 refuses a wave with an open finding; «deferred» has no state in the ledger; the round covers P0–P3 (`fix-brief.md`) | M |

A leg never cites a rule by number. In its brief the rules appear as what it must do: the nine hard rules, the pass kinds, the situation matrix, the findings format (`leg-brief.md`).

## 3. Boundary with the slice cascade

Two procedures share a name and nothing else. This skill is the whole-project review; instruction `cascade-review` (CR-022) is the review of a diff, run by its own triggers.

| | Whole-project cascade (this skill) | Slice cascade (instruction `cascade-review`) |
|---|---|---|
| Trigger | the owner's explicit word | the triggers of CR-022: critical nodes and components |
| Object | every zone of the pinned tree, and probes | a diff |
| Price | millions of tokens per lap (ESTIMATE) | thousands per review |
| Cast | five workers, one per specialist | the Tech Lead and five auditors in six parts |
| Verdict | the exit code of `gcw-cascade verdict` | the verdicts of the auditors |
| State | the ledger | none |

A whole-project verdict holds for the pinned commit. The commits after it pass the slice cascade; before a release cut `diff --to <release commit>` and `verdict` are repeated. Every triggered slice cascade runs all six parts — the Tech Lead and five auditors (security; quality/architecture — code review; developer and system design in mode `diff`; QA; documentation), each auditor in its own worktree; the cast is CR-053 (this wave), the wave cycle of rules 16–17 is CR-054.

## 4. Trust model

The instrument protects against error, sloppiness and a narrowed brief: origin markers, `attest`, coverage arithmetic, the existence of citations, the comparison of the tree, the hash of the brief.

It does not protect against deliberate falsification by a process under the same account, against the Tech Lead's own actions, or against a blind spot shared by the model family. The ledger names the model of each look; the independent-verification pass moves first to a second family when the catalog has one with a shell.

## 5. The verdict

Only the instrument concludes "clean", and only from marked facts, `instrument` or `reported`. `verdict` exits 0 and prints `CLEAN` when all seven conditions hold and the convergence floor holds with them — at least two consecutive clean waves by the streak the ledger derives; any other outcome exits 1 with `NO VERDICT` and every reason printed:

- **C1** the pin is `HEAD`, and the zone table of the ledger equals the table recomputed from the rules and the pin;
- **C2** every non-empty zone has, per specialist and per pass kind, three credited clean looks from distinct runs at its final file state;
- **C3** no run is open; **C4** no finding is open; **C5** no closure carries an unsettled dispute;
- **C6** every declared analyzer is green of the current wave at the pin, and every baseline entry has a reason;
- **C7** no defer is live — an expired defer still refuses until it is undeferred (labelled expired); and no zone is empty that was not empty at `init`, without a recorded reason.

A broken chain or a changed instrument digest is `NO VERDICT` whatever the conditions say. A project where the plugin is not installed has no verdict at all: the instrument never ran. In step 1 the heading of a clean verdict is `TRIAL — not a releasing verdict`, and the verdict prints both figures: looks by evidence origin, and every closure with its outcome.
