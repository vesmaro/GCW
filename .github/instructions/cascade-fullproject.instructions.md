---
applyTo: '**/*cascade-fullproject*'
description: Whole-project cascade review — only on the owner's word; the seventeen rules as contract text with their cause and instrument, the boundary with the six-part slice cascade, the panel seats of CR-091, the canon-asset consilium, the trust model and the verdict semantics (CR-052, CR-053, CR-054, CR-056, CR-059, CR-091)
version: 0.2.0
---

# Whole-Project Cascade Review Policy

> **RU:** Полнопроектное каскадное ревью — только по явному слову владельца: пять специалистов, три вида проходов, каждая зона. «Чисто» — только когда `gcw-cascade verdict` выходит с кодом 0; неполное покрытие, изменённая зона или неустановленный плагин — вердикта нет. Каскад не заканчивается раньше двух чистых волн подряд; откладывать находки «в задачу» нельзя. Вердикт шага 1 — пробный, не выпускающий. Волны по умолчанию читают дельту по новым коммитам (CR-059); полный охват — только по явному слову владельца или при крупном структурном изменении.

## Applies to a whole-project review opened on the owner's word

Read this instruction when a whole-project cascade review is opened, resumed
or reported — by the Tech Lead under skill `cascade-review` (plugin
`gcw-cascade`), or by one of its five legs. It does not govern diff review or
the trigger-based slice cascade (CR-022, instruction `cascade-review`); §4
draws the boundary and names the six parts of a slice cascade.

## 1. Scope and trigger

- **Trigger — the owner's explicit word, and nothing else.** A whole-project
  cascade review never starts by default and is never inferred: not from an
  approaching release, not from a failed wave, not from the words «review the
  project», not by an agent's own decision. The word is evidenced: the first
  `open` of a ledger refuses without `--consent REF` (`CONSENT-MISSING`), and
  the reference enters `run_opened`.
- **Price before the word.** Before the first `open` the Tech Lead prints the
  owner the corridor of one lap with both numbers — 0.12–0.6 billion tokens
  per lap (ESTIMATE), also as a share of the owner's monthly limit and in days
  — and takes his word. One lap = five legs × three pass kinds × a full read;
  one clean wave is three laps, and the cascade ends no earlier than after two
  consecutive clean waves. The paid pilot starts with one pack.
- **Object.** The whole project at a pinned commit, every zone: the production
  code and the tests of a package are separate zones; docs, specs and
  infrastructure are their own zones. `zones` refuses an unclassified file;
  `init` refuses a zone that lies in no pack or in two.
- **Default scope — diff-only (CR-059).** The waves of a cascade read the delta
  over the new commits since the reviewed base by default — a cycle being one
  opened cascade instance, from its first wave to its termination floor
  (rule 16); the Tech Lead states the base and the mode in the review brief:
  the dispatch of a slice cascade, the wave-ledger block of a whole-project
  cycle's report. The stated base is checkable, not narrative: it is either the
  closing pin of the project's previous reviewed cycle or the merge-base with
  the integration branch; any other base stands next to the owner's word that
  authorized it. The scope narrows the reading surface, never the gates
  (rule 13 — the full test suite re-run; at slice level, the Tech Lead part's
  re-run; rule 12 — analyzer probes at the pin, whole tree). Full scope — every
  zone at the pinned commit — opens only on (a) the owner's explicit word,
  given before or during the cycle, or (b) a major structural change (the
  definition below). A full-scope declaration widens the current cycle only;
  the next cycle returns to diff-only. Opening the cascade itself stays under
  the trigger above. The clean-wave arithmetic is unchanged (rule 16):
  `CLEAN` is pronounced only over the full board at the current pin, and
  unchanged zones keep their credited looks while the pin moves (rule 8).
- **Full-scope floor of the first cycle.** The first cascade opened for a
  project runs full scope: its reviewed base is the repository's first commit,
  and the first waves earn the board's first coverage (rule 16); the Tech Lead
  never invents a base where none exists. The slice cascade keeps its own
  object — the diff of instruction `cascade-review` (CR-022) — and takes no
  base.
- **Full-scope decay guard.** After three consecutive cycles whose waves all
  ran diff-only, without a full-scope wave between them, the Tech Lead opens
  the next cycle by putting the full-pass question to the owner, and the owner
  decides; a cycle containing a full-scope wave resets the count. The count
  and the last full-scope pin are named in the review brief, and the
  wave-ledger block of each cycle's final report states the count.
- **Major structural change (the full-scope widening signal).** A major
  structural change is any of: the delta redraws zones or packs — a zone or a
  pack appears, disappears, or its boundary moves in the rules file; introduces
  a subsystem — a new top-level component the rules file must gain a zone or a
  pack for; or moves the architecture — a change the ADR lane must record.
  Mechanical predicates, computed from the instrument: a zone the zone table
  gains, loses or renames at the new pin (C1 «zone table differs»), a zone
  crossing the `web_facing` boundary, a class entering or leaving the
  perimeter, or a pack introduced. For a canon-asset slice there is no
  mechanical changed-zone signal: a major structural change is a new plugin or
  agent shipping, the registry schema or amendment policy changing, an
  always-on record being superseded, or a ratified verbatim contract block
  being amended — the declaration is the Tech Lead's, recorded in the brief.
  At the whole-project level the changed-zone refusal is the mechanical signal
  and obliges the Tech Lead to put the full-scope question to the owner with
  the signal attached; in slice-level cycles the Tech Lead declares the
  widening from the same signal; the owner may overrule in both directions.
- **The secret scanner is a declared analyzer (rules 10, 12).** The project's
  rules file declares its secret scanner among the `[[analyzer]]` entries —
  the scanner's report goes to stdout as JSON, the control probe of
  `analyzers.md` §2 runs on it before the first green wave, and the scan
  configuration excludes worktree directories (`wt/**`). Its probe covers the
  whole tree at the pin every wave — the reading scope of CR-059 does not
  narrow it. A `[[baseline]]` entry over a secret rule is never labelled
  "by design": a secret hit is `risk_accepted` at the authority of its
  severity (P0–P1 — the owner only, §6; security class follows CR-091 D7: P0
  owner|archcom, P1 the Tech Lead with a recorded reason + owner notification), and the reason names the acceptance
  decision, not the rule's text. The scanner's report lands masked; its
  findings cite `file:line` and the secret's type, never the value (CR-055
  applies unchanged).
- **Cast.** The Tech Lead opens, resumes and reports. Five legs read, one per
  specialist of rule 2: security — `cascade-security`; quality and
  architecture — `cascade-quality`; developer (development patterns and best
  practices, system design) — `cascade-design`; documentation and
  specifications — `cascade-docs`; code review (line-level implementation
  quality) — `cascade-code`. Under zcode the same workers are
  addressed as `gcw-cascade-security`, `gcw-cascade-quality`,
  `gcw-cascade-design`, `gcw-cascade-docs`, `gcw-cascade-code`. One run = one
  leg × one zone pack in its own worktree at the pinned commit.
- **Verdict.** Only the instrument `gcw-cascade` concludes «clean», and only
  from marked facts; §6 gives the semantics.
- **Step 1.** A pilot set: zcode only. The verdict is trial and non-releasing —
  necessary, not sufficient; the release decision stays with the owner. Under
  zcode the model tiers and the `agents:` allowlist do not act; the ledger
  names the model of each look as a `reported` value.
- **Writing rule.** The skill is written «skill `cascade-review`» and the
  slice-cascade instruction «instruction `cascade-review`» — never a bare
  `cascade-review`.

**Wrong:** a Tech Lead opens a whole-project cascade because a release is
near, or reads one pack himself «with a fresh glance» and reports the wave
clean. **Right:** the whole-project cascade waits for the owner's word; a
narrowed brief never yields a clean wave (rule 1).

**Wrong:** the plugin is not installed in the project, and the report says
«clean» or «nothing found». **Right:** the report says that there is no
verdict, because the instrument is not installed (CR-052).

## 2. The seventeen rules — contract text

The owner's brief of 2026-11-24 numbered the rules 2.1–2.15; here and in the
table of §3 they are 1–15. Rules 1–15 are the owner-ratified method of
2026-11-24, verbatim as amended by the owner directive of 2026-12-04 (rule 2:
five specialists); rules 16–17 are that directive's wave-cycle rules. The
block between the two markers is copied byte-for-byte into
`references/method.md` of skill `cascade-review`, and a contract test asserts
the equality: a change of wording is made in this file first, never in the
copy.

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

## 3. Rule → cause → instrument

Causes per CR-046: 1 distribution · 2 formulation · 3 tooling gap · 4 no
enforcement. The instrument is the one of step 1; what step 1 does not ship is
named in the row.

| Rule | Cause | Instrument of step 1 | Class |
|---|---|---|---|
| 1 full coverage | 4 | `zones` refuses an unclassified file; `init` refuses a zone in no pack or in two; verdict C2 | M |
| 2 five specialists | 4 | five fixed worker profiles; C2 iterates the fixed leg set, not the legs that ran; `tests/test_cascade_roles.py` | M |
| 3 three pass kinds | 4 | `open --pass {R,P,V}`; C2 iterates R, P and V; a test asserts a V brief carries no priors | M |
| 4 clean counters | 4 | counters derived at `status` and `verdict`: three credited clean looks, distinct runs, file-list hash equal to the pin's; `reopen` | M |
| 5 a finding never stops the pass | 4 | `close` credits only complete rows; edits outside the probe pattern void the run; `diff` refuses while runs are open | M |
| 6 fix the class | 2, 4 | `same_pattern_elsewhere` is a mandatory finding field; `fix-brief.md`. No sweep helper in step 1 — the search is the executor's, read from the brief (follow-up) | P |
| 7 proof by a run | 3, 4 | red probes are harvested before the worktree is dropped; `proof` and `confidence` mandatory. **No probe executor in step 1**: a red run is `reported`; replay after the fix round is a follow-up; meanwhile the Tech Lead runs the harvested probes of neighbouring zones by hand | P |
| 8 resume, not restart | 4 | the ledger; `status`; `open --resume` starts at the first open zone; idempotent `diff` | M |
| 9 one run, one pack, one worktree | 4 | `open` creates `wt/cas-<run-id>` at the pin; `close` removes it from outside; `--max-open` | M |
| 10 control probes; analyzers | 4 | `attest` first and last, written by the instrument (`NO-SHELL`); analyzers declared in the rules file and run by `probe` | M |
| 11 catalogue and matrix | 2 | the brief inlines the catalogue (id, name, question) and the matrix; the catalogue hash enters every `run_opened`; `catalogue-compiler-brief.md`. No tracker generator in step 1 | P |
| 12 analyzers as gates | 3, 4 | verdict C6: a green `probe` of the current wave per declared analyzer; `init` refuses a baseline entry without a reason. **No analyzer canaries ship in step 1** — `probe` runs each declared analyzer over the pinned tree; canary fixtures per analyzer are a follow-up | M |
| 13 the fix side | 4 | `fix-brief.md`, `integrator-brief.md`, `diff-cascade-brief.md` and the existing gates they cite. The cascade tests run under `make test`, and **the standalone `make cascade-gate` runner** runs the four cascade modules sequentially — not a VG gate, not wired into `verify`/`test`. The cast is CR-053 (this wave); the minimal slice-cascade ledger (promotion to M) is follow-up F5 | P |
| 14 one findings format | 2 | `findings-format.md` is the parser contract; `decisions` with authority levels; C4, C5; a leg cannot close a finding | M |
| 15 token economics | 4 | one brief file per run within the budget declared in the rules file (`[limits] brief_tokens`, with a per-leg override), refused above; pointer prompt ≤ 6 lines (test); `open --resume` | M |
| 16 waves recurse to consecutive clean verdicts | 4 | the wave-ledger block of every cascade report, counters derived from the ledger; the clean-wave streak, the wave list and the convergence floor derived by `verdict` from the ledger — the readout shipped in step 1 (follow-up F-A implemented) | M |
| 17 the fix round fixes every finding | 4 | `decisions` writes only the three outcomes; verdict C4 refuses a wave with an open finding; «deferred» has no state in the ledger; the round covers P0–P3 (`fix-brief.md` of skill `cascade-review`) | M |

## 4. Boundary with the slice cascade

Two levels of the cascade exist; they do not replace each other. Instruction
`cascade-review` (CR-022) stays byte-identical and is not amended here.

| | Slice cascade — instruction `cascade-review`, CR-022 | Whole-project cascade — this instruction, CR-052 |
|---|---|---|
| Trigger | the triggers of CR-022 | the owner's word only |
| Object | a diff | zones and probes |
| Price | thousands of tokens per review | millions of tokens per lap |
| Cast | six parts (the slice addendum below) | five legs |
| Verdict | auditor verdicts | the exit code of the instrument |
| State | none | the ledger |

Rule 13 names «three or four roles» — the verbatim wording of 2026-11-24,
kept byte-identical; CR-053 states the current cast. The wave rules 16–17 of
the owner directive 2026-12-04 govern a cascade at both levels (CR-054).

### The slice addendum — the six parts of a slice cascade

Every triggered slice cascade runs six parts, each auditor in its own
worktree; there is no size threshold below which an auditor is skipped
(CR-053, the pointer record; the scopes of parts 1–4 are instruction
`cascade-review`'s own):

1. **The Tech Lead part** — the invariants, the dispatch, the arbitration and
   the personal re-run of the full test suite.
2. **The Security auditor** — `GCW: Senior Security Engineer`.
3. **The Quality/Architecture auditor** — the code-review leg,
   `GCW: Code Reviewer`; since CR-091 the seat reads as **Process/Critic**:
   dispatch mechanics, dedup with a written kill rationale, the convergence
   cap and the wave ledger — domain verdict authority lives with the panel's
   language peer (CR-091).
4. **The Developer & System-design auditor** — `cascade-design`, mode `diff`:
   the branch diff and the code it touches, judged as designed; verdict
   `MERGE-compatible` or `MERGE-blocker`, plus findings.
5. **The QA auditor** — `GCW: Senior QA Engineer`: acceptance-criteria
   traceability; edge/boundary/negative-case review; independent repro of the
   other auditors' findings; regression-risk assessment of the fix batch;
   test-quality review (assert strength, flakiness, ordering).
6. **The Documentation auditor** — `GCW: Tech Writer`: docs↔code truth on
   every documented behaviour the diff touches; style/format canon
   compliance; completeness (README, CHANGELOG, counts); stale references;
   EN/RU navigation rules where applicable.

**Review panel seats (CR-091).** On a slice that has already received a
CR-022 cascade trigger, the six parts above convene as a panel over the
CR-089 group gate: the panel re-attributes the cast over the gate and never
replaces it, and a routine slice without a CR-022 trigger gets no cascade and
no panel at all. Seat composition per slice_type is machine-readable in the
`review:` section of `org-structure.yaml` — the single source; the panel
table is rendered into the generated managed block of instruction
`agent-org-structure`, and this prose introduces no seat the section does not
carry. The `domain-peer` seat (a non-author language peer per the `review:`
peer ladder) is advisory-required with mandatory disposition on every
triggered slice; a seam slice adds the second per-side peer plus
`integrator-advisory`, and a multi-hand slice adds the `co-verifier` — both
mandatory advisory seats, and the absence of a mandatory advisory seat fails
the wave («absent, reason logged» being the only legal form, the CR-056
MM proviso). The Security seat is always-on in a triggered cascade: there is
no size threshold below which an auditor is skipped, and it resolves to a
named senior role only — never to a fast aspect. The author's group leader
signs the veto layer
(block without sole ACCEPT); slice acceptance and the wave verdict are the
Tech Lead's.

### The canon-asset consilium

A canon-asset slice — a change whose product is GCW's own prompts,
instructions, skills, agents, canon records, ADRs, or a plugin ship — reviews
as a cascade with an asset-typed cast (CR-056), not the light three-way
review: up to six domain specialists, the Tech Lead as supreme judge. The
wave rules 16–17 govern it verbatim (CR-054): one aggregated checklist, one
fix round for everything P0–P3, land, the counter resets, the floor of two
consecutive clean waves.

| Leg | Owns | Protected boundary |
|---|---|---|
| `GCW: Agent Architect` | normative content: structure, frontmatter contracts, prompt engineering | the intervention boundary of instruction `review-process` — no other leg rewrites normative text |
| `GCW: Tech Writer` | docs↔code truth on every documented behaviour; prose/style | the review-process ownership of prose and style |
| `GCW: Senior Security Engineer` | secrets, de-personalization, public-surface exposure | none — GCW publishes publicly |
| `GCW: Senior QA Engineer` | validators, contract tests, e2e probes — the asset must behave as written | none |
| `GCW: Model Manager` | tiers, tool profiles, model catalogs and counts | joins only when its objects are touched; absent otherwise, the reason logged |

The per-leg discipline — the intervention boundary, SEMANTIC-LOSS/OVER-TRIM
as blocker categories, the compactness invariant, the Architect veto — is
carried from instruction `review-process` by reference and is not restated
here.

**Triggers** — a canon-asset slice meets a cascade trigger: an always-on
canon record changes or is added; a new agent/skill/instruction/plugin ships;
an ADR is created or amended; a public-surface change; or the owner's
explicit word.

**Boundary.** The light three-way review of instruction `review-process`
stays for minor instruction/skill edits below the cascade triggers; the
consilium is not a default for every edit.

## 5. Trust model

**The instrument protects against** error, sloppiness and a narrowed brief:

- **Origin markers.** Every fact in the ledger is `instrument` (computed by
  the tool process: git plumbing at the pin, hashes, counts, clocks, ledger
  arithmetic) or `reported` (arrived from outside: leg output, the Tech Lead's
  text, analyzer and scanner output). There is no bare fact, and `status` and
  `verdict` print both figures per pass kind.
- **`attest`.** The first and the last command of a run, written by the
  instrument. A run is credited only with at least two `attestation` records
  since its latest opening; otherwise `close` refuses `NO-SHELL`; a `close`
  or an `attest` of a run that is no longer open refuses `RUN-NOT-OPEN`.
  Neither the
  commit nor the control line is printed to the leg.
- **Coverage arithmetic.** A look is credited only for a fully read zone; a
  zone is closed only by three credited clean looks of each pass kind from
  each leg, from distinct runs, with a file-list hash equal to the zone's
  hash at the pin.
- **Existence of citations.** A finding's `file:line` must exist at the pin
  and inside the file, else `close` refuses `CITATION-INVALID` — an invalid
  citation never makes a finding disappear.
- **The report contract.** `close` parses the leg's three files —
  `coverage.tsv`, `findings.md`, `report.md` — against the formats the brief
  carries and refuses fail-closed on `COVERAGE-ROW-MALFORMED` (a coverage row
  that breaks the grammar), `REPORT-MALFORMED` (a verdict line of another
  shape, or the terminator of another run) and `REPORT-INCONSISTENT` (a verdict
  line that disagrees with the coverage rows or with the findings file). Each
  leaves the run open and credits nothing.
- **Tree comparison.** At `close` the run's worktree is compared with the
  pin; the only allowed difference is new files whose names carry the run id.
  Any other difference voids the whole run (`TREE-DIRTY`).

**It does not protect against:**

- deliberate falsification by a process under the same account — the chain,
  the lock and the instrument digest raise the price of a false claim and
  stop a false lap; they do not make one impossible;
- the Tech Lead's own actions;
- a blind spot shared by the model family — in step 1 every look is one
  family;
- a look that did not read: the instrument does not prove that reading
  happened; it makes an untrue claim expensive and detectable.

## 6. Verdict semantics

`gcw-cascade verdict` is the only way to say «clean». It evaluates seven
conditions over the ledger, all mandatory:

| # | Condition | Source |
|---|---|---|
| C1 | `HEAD` of the project equals the pin; the zone table recorded in the ledger equals the table recomputed now from the rules and the pin | instrument |
| C2 | Every non-empty zone has, per leg and per pass kind, at least three credited clean looks from distinct runs whose file-list hash equals the zone's hash at the pin | arithmetic over `look_credited` |
| C3 | No run is open | ledger |
| C4 | No finding is open | ledger |
| C5 | No closure carries an unsettled dispute | ledger |
| C6 | Every declared analyzer has a green `probe_result` of the current wave at the pin; every baseline entry has a reason | `probe_result`, rules |
| C7 | No live `defer` — an expired defer still refuses until it is undeferred (labelled expired); no zone non-empty at `init` is empty at the pin without a recorded reason | `zone_deferred`, `pin_moved` |

- All seven hold, and the convergence floor holds with them — at least two
  consecutive clean waves by the streak `verdict` derives from the ledger —
  → `CLEAN`, exit code 0. Any one fails → `NO VERDICT`, exit
  code 1, every reason printed (each uncovered cell of C2 is one line). A
  broken chain or an instrument digest mismatch is `NO VERDICT` regardless of
  C1–C7.
- **Outside the instrument there is no verdict.** The plugin not installed or
  the instrument never ran means no verdict (CR-052). An interrupted pass, a
  narrowed brief, a report written by hand, a green test suite and auditor
  verdicts are not verdicts either.
- **TRIAL in step 1.** `CLEAN` is headed `TRIAL — not a releasing verdict`:
  step 1 ships no probe executor, so every probe result is a `reported` value
  and the figures read `instrument 0 / reported N`. The verdict holds for the
  pinned commit only; later commits pass the slice cascade, and before a
  release cut `diff --to <release commit>` and `verdict` are repeated.
- **Closures.** `status` and `verdict` print every closure — severity, author,
  outcome, evidence reference, disputes. A leg cannot close a finding: the
  Tech Lead records each closure with `decisions`, in one of three outcomes.

  | Outcome | The finding | What the closure needs |
  |---|---|---|
  | `fixed` | was true | the fix commit is in the reviewed history up to the current pin — otherwise `FIX-NOT-IN-PIN` (`FIX-NOT-A-COMMIT` when the reference is not a commit of the repository), and nothing is written; the evidence is the proof by a run of rule 7: the probe red before the fix and green after it, the mutation check for every new guard. The looks of the changed zone were reset by its file change and are earned again at the new pin |
  | `refuted` | was false | proof by a run or an exact source citation |
  | `risk_accepted` | is true and stays | authority by severity: P0–P1 — the owner only; P2 — the owner or the Architectural Committee; P3 — the Tech Lead or a higher authority. Security class has a dedicated allocation (CR-091 D7): a security-P0 `risk_accepted` is owner or Architectural Committee only; a security-P1 one is the Tech Lead with a recorded reason plus owner notification in the report |

  A closure never expires and carries the right to dispute. «deferred to a
  task» is not a closure state (rule 17): the wave is not clean while a
  checklist item stands, and «needs verification» is open.

**Wrong:** «the cascade is clean: all auditors accepted and the suite is
green», or a trial `CLEAN` is written in a report as a release verdict.
**Right:** «`gcw-cascade verdict` exits 0 at `<pin>` — TRIAL, not a releasing
verdict», or «NO VERDICT» with the printed reasons.

## 7. Conflict resolution

- The registry record CR-052 wins over this instruction, over skill
  `cascade-review` and over ADR 0036. Where they differ, the lower document
  carries a defect and is fixed there; the record itself changes only through
  the CR-045 pipeline.
- This instruction is the contract text of the seventeen rules. Skill
  `cascade-review` and its references apply the rules and never reword them.
- Instruction `cascade-review` and this instruction govern different objects
  (§4); neither amends the other. When both apply — the owner's word for the
  whole project, then a merge — the whole-project cascade runs first and the
  slice cascade runs over the later diff.
- A rule FAIL is classified against the four-cause model of CR-046 before any
  fix wave; the cause of each rule stands in §3.
