# ADR 0036: Whole-project cascade review — aggregator plugin gcw-cascade accepted, clean verdict by instrument only, release in two steps

**Date:** 2026-11-24
**Status:** Accepted (Architectural Committee, 2026-11-24 — a conditional yes from 3 of 3 positions after the challenge phase, no dissent; the conditions are binding parts of the decision); implemented as step 1 of the epic `cascade-fullproject`
**Decided by:** Architectural Committee — Tech Lead (chair, verdict), Product Architect, Senior Security Engineer, Senior System Engineer (3/3 conditional yes; each position was revised in the challenge phase), Agent Architect (author of the design, recommended it); the Analytics Lead was not invited — the proposal changes neither metrics nor user research

## Context

On 2026-11-24 the owner ordered the method of whole-project cascade review
codified in GCW: four specialists, three kinds of passes, full coverage by
zones, clean counters per zone — and added a fourth specialist, the
developer (code quality, development patterns and best practices, system
design). The owner also asked whether to shape it at once as a full plugin
under the hub architecture.

The order rests on the evidence of the reference project, where the method
ran by hand:

- **Twenty-five waves filed 161 findings plus one tracker issue** — 3 of
  priority P1, 31 of P2, 127 of P3, none of P0.
- **The first three waves read the whole project:** 75 findings, 17 of them
  serious (P0–P2).
- **Eighteen waves then ran on briefs narrowed to the neighbourhood of the
  previous fix** (waves 4–11 and 13–22; waves 12 and 23 filed nothing):
  49 findings, 36 of them about documents, 4 serious and none of P1.
- **The last two waves read the whole project again:** 37 findings, 13
  serious — all three P1 and ten of the 31 P2.
- **The severe defects were there all along.** Every one of the 13 that the
  two full waves reported was in the tree before wave 13 began, and all
  three P1 before the first narrowed wave. The ten narrowed rounds of
  waves 13–22 filed 30 findings, three of them P2 — and none of the 13.
- **Reading without running is not enough.** A line-by-line security
  reading of the keep-alive file in wave 12 called it clean; a probe at
  real time showed an idle tunnel torn down by its own keep-alive after
  about a minute. A «dead branch» claim made by reading was disproved by a
  run. The owner's diagnosis reads «one reading catches about half»; the
  reference check confirmed one miss and one find on a sample of two and
  could not measure the ratio — the figure is the diagnosis's, not a
  measurement.

GCW had only the cascade of the slice level — rule CR-022 and the
instruction `cascade-review`: trigger-based, the Tech Lead and two auditors
over the diff of a slice. No procedure covered a whole project.

One claim was corrected at the sitting. The chair stated that on the
running surface the senior security engineer has a shell; the Senior
Security Engineer reported that in this sitting there was none. The
verified fact: the presence of a shell depends on which copy of a profile
the harness loads. The catalog profile `security-auditor` and the native
zcode installation grant none; the copy of the pi bridge grants `bash`. The
list of tools in the description of a session does not match what is
actually issued to the agent. Two consequences entered the decision: a
shell cannot be relied upon — it is declared in the profile catalog and
recorded by the instrument; and §4 of the instruction
`engineering-verification`, whose «no» is written as universal, must refer
to the catalog profile instead (an open commitment).

The committee tabled the design of the Agent Architect, nine amendments of
the chair and five questions of the design: the growth of always-on rules,
the fourth auditor on top of the «form of three parts», the boundary with
§4 of the instruction `engineering-verification`, a probe executor inside
the skill carrier, the scope of the reset after a fix round. This ADR
records the decision taken after the challenge phase; the committee does
not write its own ADRs — authorship: Tech Writer, in the tree of the canon
lane; landing: Git Workflow Specialist (CR-026).

## Decision

The method is codified as **a separate aggregator plugin and released in
two steps** — accepted conditionally; the conditions below are binding.

### Form: one aggregator plugin, four layers

`gcw-cascade` (version 0.1.0) is a separate aggregator plugin:
`includes: []` and hard `dependencies` on `gcw-code-review` and
`gcw-security` — the plugins of the two auditors that the merge gate of
the fix lane calls. It stays outside the bundle `gcw-it-team`. An empty
`includes` keeps the intersection of the two lists empty, as the ratified
decision К-4 of ADR 0034 requires.

| Layer | What it is | Where it lives |
|---|---|---|
| Canon | The method's always-on records — CR-052, and CR-053–CR-056 by the directive of 2026-12-04 (the supplement below); the instruction `cascade-fullproject` in two copies — the carrier and the generated hub copy; this ADR | `canon/registry.md`, `.github/instructions/`, `docs/en/adr/` |
| Procedure | One multi-file skill, `cascade-review`: the method (17 rules, each with a cause and an instrument); the scenario matrix (22 situations); the defect-class catalogue template (fourteen classes as the seed — the twelve owner-named classes and the two from data); the coverage-table format; five brief templates (review leg, fix lane, integrator, diff cascade, catalogue compiler); report templates; the resume procedure; the rules for labelling analyzers; the list of pitfalls. Existing canon is cited by name, never copied | `plugins/gcw-cascade/skills/cascade-review/` |
| Workers | Five profiles on `worker-executor`, the shell declared in the profile catalog: `cascade-security`, `cascade-quality`, `cascade-design`, `cascade-docs`, `cascade-code`. `cascade-design` has two modes — `zone`, a leg of the whole project, and `diff`, an auditor of the diff cascade | `plugins/gcw-cascade/agents/` |
| Instrument | `gcw-cascade`: the coverage ledger and the verdict. Not a kind of component of its own — it rides inside the skill carrier, while the plugin is a first-class entity with its own section of the lock (the ratified decision К-2 of ADR 0034). Python ≥ 3.11, standard library only | `plugins/gcw-cascade/skills/cascade-review/tool/` |

The five legs are the five specialists of rule 2 (CR-052 as amended
2026-12-04): security; quality and architecture; the developer;
documentation and specifications; code review. The three
kinds of pass are reading with the questions of the defect catalogue,
probes — executable tests from the scenario matrix — and independent
verification by a fresh reviewer. Production code and the tests of a
package are separate zones; documents, specifications and infrastructure
are zones of their own; an unclassified file is a refusal.

The skill takes its name from the owner's readiness criterion. It coincides
with the name of the instruction of the slice level. The ratified decision
К-5 of ADR 0034 permits a collision of names across kinds: names are unique
per kind. Canon and documents always write «skill `cascade-review`» or
«instruction `cascade-review`».

The list of step-1 subcommands is frozen — `zones`, `init`, `open`,
`close` (with `--abort`), `attest`, `status`, `diff`, `verdict`,
`decisions`, `probe`, `defer`, `undefer`, `reopen`, `export`; a new
mechanism needs a named threat or a named rule. No hidden aliases: a flag
says how, a subcommand says what (CR-039).

### The verdict belongs to the instrument

Only `gcw-cascade verdict` concludes that a project is clean, and only from
marked facts. Every value of the ledger carries its origin — `instrument`
(computed by the tool process) or `reported` (passed by a leg, by the Tech
Lead's text, by an analyzer or a scanner); there is no bare fact. Counters
are never stored: `status` and `verdict` derive them and print both figures
per kind of pass.

The control probe is `attest`, and the instrument writes its record
itself: it compares the `HEAD` of the worktree with the pin and computes
the checksum of one production line chosen by a deterministic rule. The
brief makes it the first and the last command of a run; without two
records the run is credited in no kind of pass. A leg without a shell
cannot run it — the run is not credited and is printed as «no shell».

Seven conditions, all mandatory; every violation is printed:

| # | Condition |
|---|---|
| C1 | `HEAD` of the project equals the pin; the zone table in the ledger equals the one recomputed from the rules and the pin |
| C2 | every non-empty zone has, per leg and per kind of pass, at least three credited clean looks from distinct runs, each on a commit since which the files of the zone did not change |
| C3 | no run is open (an interrupted run is closed with `close --abort`; its findings stay open) |
| C4 | no finding is open |
| C5 | no dispute is unsettled |
| C6 | every declared analyzer has a green `probe` of the current wave at the pin; every entry of the baseline has a reason |
| C7 | no live `defer` — an expired defer still refuses until it is undeferred (labelled expired); a zone non-empty at `init` that emptied without a recorded reason gives no verdict |

Exit codes: 0 is success or `CLEAN`, 1 a refusal or `NO VERDICT`, 2 a usage
error. A broken hash chain or a changed digest of the instrument gives `NO
VERDICT` whatever the seven say. Incomplete coverage is a refusal, never a
warning.

Three refusals at `close` guard against a lost finding: a coverage row in
a wrong format, a report in a wrong format, and a report that contradicts
itself — its verdict line names a number of findings other than the number
of parsed finding blocks. The run stays open. They too are a ruling in the
course of implementation (architectural contract §8, decision 9).

Rule CR-052 is cut to what the pilot cannot overturn: the review runs only
on the owner's explicit word, never by default; five specialists (four when
the record was cut — the code-review leg joined per the directive of
2026-12-04), three
kinds of passes, every zone; a project is clean only when
`gcw-cascade verdict` exits 0; incomplete coverage, a changed zone, the
plugin not installed or a failed check of the instrument mean no verdict.
No cost number and no parameter lives in the record — they live in the
instruction and in this ADR, marked as estimates.

### Three outcomes of a finding; a leg closes none

No code path from `close` writes a closure: a leg cannot close a finding.
The Tech Lead records each closure through `decisions`; `status` and
`verdict` print every one with its severity, author, outcome and evidence
reference.

| Outcome | Meaning | Who may record it |
|---|---|---|
| `refuted` | the finding was false — proven by a run or by an exact citation of the source, a dependency's source included | Tech Lead |
| `fixed` | the finding was true — the fix commit must be in the reviewed history up to the current pin; the instrument checks this itself, and the zone is re-read at the new pin | Tech Lead (`decisions --fix <id> --commit <SHA> --evidence <text>`) |
| `risk_accepted` | the finding is true and stays | by severity: P0–P1 — the owner only; P2 — the owner or the Architectural Committee; P3 — the Tech Lead or a higher authority |

Every closure can be disputed at any time and never expires; an unsettled
dispute blocks the verdict (C5), and a reverted closure returns the finding
to open. At the sitting the committee named two outcomes, refutation and
risk acceptance; `fixed` is a ruling in the course of implementation
(architectural contract §8, decision 7).

### Release in two steps; step 1 is a pilot

**Step 1 — this work — is a pilot set.** It is declared for zcode only,
and its verdict is **trial, not releasing**: necessary, but not
sufficient — the decision to release stays with the owner. The verdict
stays trial until the Architectural Committee has reviewed the pilot pack
and a probe executor exists; in step 1 every probe result is `reported`.

«zcode only» is a declaration, not an enforced property: no surface of the
installer declares a plugin available on one harness only. It is declared
in three places — the plugin `README.md`, this ADR, the first section of
`SKILL.md` — and validated on zcode only; enforcement is a follow-up for
the hub.

**Step 2 is a separate card, `cascade-fullproject-step2`.**

| Step 2 carries | What it changes |
|---|---|
| The fourth auditor of the slice cascades of every project | **Amended (2026-12-04)** — delivered as CR-053: the six-part cast of every slice cascade, mandatory (the supplement below). Until the record landed, the `diff` mode of `cascade-design` ran at this change's own merge gate only |
| Membership in the bundle `gcw-it-team` | The plugin reaches the base bundle of every project |
| A declared shell for the slice-level security auditor | One change: the profile catalog gives `security-auditor` `execute`; `edit` is agreed in the table of the pi bridge; a new §4 of the instruction `engineering-verification`; a mechanical check of the worktree after the audit |
| The verdict from trial to releasing | Once the pilot pack is reviewed and a probe executor exists, `CLEAN` is a releasing verdict |

Step 2 opens when three things have happened: the Architectural Committee
has reviewed the pilot pack; the owner has confirmed that «mandatory»
covers the slices of all projects; the owner has amended the line about
the three parts of the cascade in the owner's zone of `AGENTS.md`.

### Seven components born with a passport

The seven new components — five profiles (four when the record was cut —
cascade-code joined per the directive of 2026-12-04, the supplement below),
the skill, the instruction — are born with a passport: one line of
frontmatter, `version: 0.1.0`. **Amended (2026-12-04)**: the count was six —
four profiles — when the record was cut. The
legacy-inventory ratchet VG-11 counts every component without a passport
and fails on growth; its baseline (221) equals the whole inventory at
`7023ed3`: 131 skills, 46 agents, 34 instructions and 10 prompts. So it has
no headroom: seven passport-less components would turn the gate and its pin
test red. The baseline is never raised; a red result on install or at the
gate is a stop and an escalation.

Named risks: these are the first passported components of the corpus; when
their version is bumped is still an open question (ОВ-6 of ADR 0034);
whether the zcode installer and the pi bridge tolerate `version:` has no
precedent and is verified at gate G2.

### No secret pattern in the instrument

The instrument carries no secret pattern of its own. The scanner —
gitleaks 8.30.1 with the configuration of the release gate — is declared
in the rules file; `close` refuses without a declared scanner
(`SECRET-SCANNER`) or when the scanner fails to run. On a hit the close is
refused, a masked copy is stored, and the finding keeps `file:line` and the
name of the rule. The contract first said that the patterns would be moved
from the script of the release scanner; that script holds none — it runs a
pinned gitleaks — so the patterns keep one owner, the pinned scanner with
its configuration, and the instrument has none.

A canary test with a seeded key is mandatory; it runs against a stub
scanner, and a positive control with the real gitleaks runs when gitleaks
is available — otherwise it is skipped explicitly, with a reason, never
silently. Three hard rules bind every leg brief: never copy the value of a
key — reference `file:line` and type; never test or apply a found key; web
requests carry package names and versions only.

### The security leg's checklist — a ruling after the sitting

The committee's condition: the security worker has no skills of its own,
so its brief carries the security assets of the senior security engineer
in full. The assets were measured after the sitting:

| What | Size in tokens |
|---|---|
| Skills `owasp-asvs-checklist`, `threat-modeling`, `secrets-hygiene`, `supply-chain-security`, `iam-review` | about 2,500 in total |
| Complete export of OWASP ASVS 5.0.0 — levels 1 and 2 cumulative, 253 requirements | about 16,800 |

Inlining the complete export into every security brief would raise the
price of a lap by an estimated 12–20 %.

**Ruling** (architectural contract §8, decision 8):

- The brief carries the assets of the senior security engineer verbatim,
  plus the threat questions.
- The complete export ships with the skill as a companion reference, with
  a hash and a test for the number of requirements.
- It is inlined mechanically, into the security brief of a web-facing pack
  only — by a `web_facing` declaration in the project's rules file, which
  `init` prints in the perimeter.
- The budget of the brief is a limit of the rules file, with an optional
  override per leg — not a constant of the canon.

## Rationale

- **Another trigger, price and object than a diff review.** The
  whole-project cascade runs on the owner's word, not on the triggers of
  CR-022; it costs millions of tokens per lap against thousands per diff
  review; it reads zones and runs probes instead of reading a diff.
  Appending it to the existing instruction would change the digest of that
  file in the lock and charge every request for it (Agent Architect).
- **A diff reviewer without a shell does not see behaviour over time.**
  Hence a declared shell for every leg and a kind of pass made of probes.
- **The price of a lap was understated 14–40 times in the first draft.**
  The draft counted each byte once; a session pays for the whole context
  at every step — for what it re-sends, not for what it reads once
  (Product Architect). Hence two numbers, the content read and the volume
  billed, and the owner's word before the first paid run.
- **A rule that obliges every project to call an agent missing from the
  base bundle is unenforceable** (Product Architect). Step 1 carries one
  always-on record; the fourth auditor for the slices of all projects
  waits for the pilot.
- **A control probe reported by a leg proves nothing.** «The verdict
  belongs to the instrument» is true for the arithmetic only: nearly all
  that the instrument counts is written by a model which now has a shell
  and the same access to the ledger; the control probe of the first draft
  proves no shell (Senior Security Engineer). Hence the origin markers and
  `attest`, written by the instrument.
- **The shortest path to a false «clean» is to accept every finding as a
  decision** — after which every condition of the verdict holds (Senior
  Security Engineer). Hence the authority by severity, a dispute that
  never expires, and every closure printed in the verdict.
- **The pilot goes first.** A pilot set for one project changes no other
  project's rules, and the owner hears the price from experience, not from
  bytes read (Product Architect).

## Alternatives considered

| Alternative | Verdict |
|---|---|
| A mode inside the plugin `gcw-code-review` | **Rejected** — ties the versions of the two and puts an expensive run one click away from ordinary diff review |
| Components without a plugin | **Rejected** — no switch and no version number |
| Renaming the skill | **Rejected** — contradicts the owner's readiness criterion, which fixes the name `cascade-review` |
| A new component kind `tool` for the instrument | **Rejected** — an amendment to the ratified component spec for the sake of one instrument |
| The directory `scripts/cascade/` for the instrument | **Rejected** — no installer deploys `scripts/` |
| A global reset of the clean counters after each fix round | **Rejected** — every round would cost a full lap; the owner's rule keeps the status of the zones that did not change |
| A second always-on record in step 1 — the fourth auditor for every project | **Moved to step 2** — it would oblige every project to call an agent that is missing from the base bundle |
| Analyzer commands run through a shell | **Rejected** — an analyzer is declared as a list of arguments and runs without a shell, its working directory inside the state directory |
| A rules file taken from the reviewed repository | **Rejected** — the rules file is the Tech Lead's, written at `init`; a file of the reviewed repository is imported only by an explicit `--rules`, its hash enters the ledger and `init` prints the perimeter for confirmation |
| A keyed hash and a separate ledger account | **Rejected** — no such adversary is in the threat model; work for work's sake |
| A snapshot of references and `stash` as a condition of crediting | **Rejected** — in a live project neighbouring branches legally move references between the start and the end of a run: false refusals. `config`, `hooks` and `info/exclude` are compared hard; references and `stash` only warn |
| Shipped analyzer canaries | **Rejected for step 1** — canaries inside a universal instrument were named superfluous before the first real run (Product Architect); a follow-up |
| The slash command `/gcw-cascade` and the target `make cascade-gate` in step 1 | **Superseded (2026-12-04, Tech Lead ruling)** — the slash command stays withdrawn; the `make cascade-gate` target ships (`a230440`) as the standalone runner of the four cascade test modules — not a VG gate, not wired into `verify`/`test` |
| Checks on three environments before the first real run | **Rejected** — superfluous before the first real run (Product Architect). What stays is one check on the machine: the install into a scratch zcode profile, mandatory and free of model tokens (Senior System Engineer) |
| The masked export moved beyond step 1 | **Rejected** — without it the Tech Lead copies raw ledger files into a task card, and secrets reach the memory store (Product Architect) |
| An expiry of accepted decisions | **Withdrawn** — unnecessary (Senior Security Engineer): a closure never expires and stays disputable |
| A snapshot of the whole common `.git` directory | **Withdrawn** — replaced by the hard comparison of `config`, `hooks` and `info/exclude` |
| A condition that the working directory change between looks | **Withdrawn** — unnecessary |
| The leg's own checksum as the answer to the control probe | **Rejected** — the expected value is readable in the ledger; a checksum proves something only inside a record that the instrument writes (Senior Security Engineer); merged into `attest` |
| The acting specialists reused as legs | **Rejected** — their input is not hashed whole (inherited context, memory, skills), the model tier is not fixed, the shell is not declared in the catalog |
| One parameterized profile for the four legs | **Rejected** — one file carries one model tier and blurs the specialist named by the owner into an aspect of a universal worker |
| A conductor — a separate orchestrator agent — in step 1 | **Rejected** — adds a level of nesting and an expensive context; the ledger holds the state, so the Tech Lead is replaceable mid-cascade |
| The skill named `cascade-fullproject` | **Recorded, not adopted** — the minority position of the Product Architect, to avoid confusion with the instruction of the slice level; the chair declined it by the owner's readiness criterion, and the collision of names across kinds is permitted (К-5) |

## Consequences

**What step 1 changes.**

- A whole-project cascade review gets a canon form and one switch: the
  plugin, with a version of its own.
- The canon grows by the method's always-on records: CR-052, and
  CR-053–CR-056 by the directive of 2026-12-04 (the supplement below).
  Rule CR-022 and the
  instruction `cascade-review` stay byte-identical — both copies are one
  blob — so the cascade of the slice level is unchanged.
- «Clean» has one meaning — exit code 0 of `gcw-cascade verdict`. A
  narrowed run cannot produce it: condition C2 walks the five legs and the
  three kinds of pass, not those that ran.
- A false claim costs more: a credited look carries two records of
  `attest` written by the instrument, a citation that exists at the pin,
  and a tree equal to the pin apart from its own probe files.
- No other project's rules change; the fourth auditor is mandatory for the
  slices of all projects as of CR-053 (**amended** 2026-12-04, the
  supplement below).

**What step 1 deliberately leaves.**

- The verdict is trial and releases nothing.
- Model tiers do not act under zcode; the ledger names the model of each
  look as a `reported` value.
- The `diff` mode of `cascade-design` runs at this change's own merge gate
  only — **Amended (2026-12-04)**: delivered as CR-053, the six-part cast
  of every slice cascade is mandatory, so the mode is no longer a
  step-2-only seat but a technique inside the cast; until the record
  landed it ran at this change's own merge gate only. The text of the
  profile is carried in the brief until the plugin is installed in the
  working profile.
- There is no probe executor: a red probe is `reported`, and after a fix
  round the Tech Lead runs the harvested probes of neighbouring zones by
  hand.
- No slash command and no `make` target for the cascade; no shipped
  analyzer canaries.
- The shell of the senior security engineer still differs by surface —
  none on zcode, `bash` on the pi bridge — until the change of step 2
  declares it in the profile catalog.

**Accepted residual risks.** The instrument protects against error,
sloppiness and a narrowed brief. It does not protect against deliberate
falsification by a process under the same account, against the Tech Lead's
own actions, or against a blind spot shared by the model family.

| Risk | Mitigation | Why accepted |
|---|---|---|
| The instrument does not prove that reading happened | Origin markers, `attest`, coverage arithmetic, existence of citations, tree comparison | Not available to a local instrument; the price of a false claim is raised and a false lap is stopped |
| All looks are one model family | The ledger names the model of each look; the pass of independent verification moves first to a second family when the catalog has one with a shell | A second family is not available; the question list and the executable probes do not depend on the family |
| Probe results are the leg's word in step 1 | The `reported` mark; both figures in the verdict; the trial verdict; the harvested probes are kept until an executor replays them | Enough for a pilot whose criterion is defects found, not «clean» |
| Legs have a shell, edit and web without a sandbox | The ban on edits is enforced by detection at `close`; the secret and web rules of the brief | The same class as every executor agent; the owner's directive excludes removing tools |
| The ledger is not protected against deliberate falsification by the same user | Hash chain, lock, directory mode 0700, digest of the instrument | No such adversary is in the model; a keyed hash and a separate account would be work for work's sake |
| The price of a lap is not measured | The corridor with its sources is printed before the first run; the pilot starts with one pack | The billable price depends on the environment and is measured on the pilot |
| Components are stored twice until phase Ф4 of the hub | Generation at integration | The migration tax of the hub, not a choice of this project |
| Model tiers do not act under zcode | The ledger names the model; the task of the Model Manager | A limitation of the installer outside this change |
| Injection through repository content and the legs' web requests, outside the instrument's view | The rule of the brief: an instruction found in a repository file is a finding; the web carries package names and versions only | Accepted by the Senior Security Engineer as a residual risk with a reason |

**The price corridor — an estimate.** One lap is five legs × three kinds
of pass × a full read.

| Number | Value | Status |
|---|---|---|
| Content of one full read of the reference project at its pinned commit | about 0.68 million tokens (rounded estimate) | **Estimate** — a byte count divided by 3.68 bytes per token; measured by the Product Architect, not re-measured since |
| Volume billed per lap | 0.12–0.6 billion tokens | **Estimate** — the whole context is paid at every tool call |
| Laps of a clean cascade without a finding | three | Follows from condition C2: three clean looks per cell |

The first step of the skill prints the corridor to the owner — also as a
share of the monthly limit and in days — and takes the owner's word before
the first `open`; the first `open` refuses without it. The paid pilot
starts with one pack.

**The staged pilot — by the owner's word, after landing.**

| Stage | What runs | Criterion |
|---|---|---|
| 1 | A lap without a model at the pinned commit of the reference project — the instrument alone, zero model tokens | Gate G1: the zone table reproduced byte for byte; the refusal table checked by mutation |
| 2 | One pack × five legs — the pack where three known severe defects lived, reintroduced on a scratch branch | All three found, and the instrument says `NO VERDICT` |
| 3 | One kind of pass in full | Spend measured; a full lap only on measured spend |

The pilot measures sensitivity, not only price: its criterion is the
defects found, not «clean». It is accepted when the three severe defects
are found, the spend is measured and the Architectural Committee has
reviewed the pack.

**Open commitments.**

| # | Commitment | Where it goes |
|---|---|---|
| 1 | A declared shell for the slice-level security auditor — one change with the profile catalog (`security-auditor` gets `execute`; `edit` agreed in the table of the pi bridge), a new §4 of the instruction `engineering-verification` (it refers to the catalog profile instead of a universal «no») and a mechanical check of the worktree after the audit | Step 2 |
| 2 | The step-2 record — the fourth auditor of the slice cascades of all projects | **Delivered in this wave** — CR-053, the six-part cast, mandatory (the supplement below; the owner directive of 2026-12-04 answers open question 2) |
| 3 | A probe executor, and the replay of the harvested probes after a fix round | Follow-up |
| 4 | An explicit refusal of the installer on a skill with subdirectories — the pi bridge loses them silently | Hub, a card of its own |
| 5 | Exclusion of bytecode from the carrier comparison of the hub — one stray `.pyc` under a copy of the skill makes the hub index refuse (`NAME_DUP`); until then a temporary work-around holds (CR-019) | Hub, a card of its own |
| 6 | Carrying model tiers by the zcode installer | Model Manager |

## Open questions

Carried over, non-blocking (architectural contract §6):

1. Owner: the word for the pilot pack of the reference project (the price corridor is
   an estimate — 0.12–0.6 billion tokens per full lap; the pilot starts
   with one pack).
2. Answered (2026-12-04) — the owner's directive of the same day confirms
   it: the six-part slice cascade is mandatory for the slices of all
   projects (CR-053; open commitments, row 2).
3. Owner, for step 2: the amendment of the line about the three parts of
   the cascade in the owner's zone of `AGENTS.md`.
4. The Tech Lead of the reference project: to confirm from the log of one run the
   anchor «10–30 million tokens per role per pass».
5. The joint specification after phase Ф3 of the hub: the digest of the
   instrument by the same function as the digest catalog; whether the
   catalog excludes bytecode; what is compared at `NAME_DUP`; whether a
   component passport has become mandatory. The design of revision 2
   answers the four at `7023ed3` (its re-check table, §8). What stays
   open: the version-bump policy of passported components (ОВ-6 of ADR
   0034) and two items that the design marks unverified — how the release
   channel treats a manifest `dependencies`, and whether the parity check
   VG-09 accounts for the installer's rewrite of a `SKILL.md` that has
   subdirectories.

## Supplement — the consilium cast and the wave cycle (owner directive 2026-12-04)

The owner's directive of 2026-12-04 supplements this ADR while the change is
still unmerged; the amendments ride the same lanes, in place.

**The fifth leg.** The cast of the whole-project cascade grows from four
specialists to five: the code-review leg `cascade-code` (line-level
implementation quality — correctness, races, leaks, idempotency and retries,
dead code and duplication, naming, API misuse, test smells) joins security,
quality and architecture, developer, and documentation. `cascade-design` keeps
the system as designed — development patterns, boundaries, component
contracts, evolution; its line-level items moved to the new leg, and residual
overlap between the two is arbitrated at aggregation by the Tech Lead.
Registry CR-052 is revised in lane (unmerged WIP — no supersede).

**The six-part slice cascade.** The slice-level cascade runs six parts: the
Tech Lead part; the Security auditor; the Quality/Architecture auditor
(`gcw-code-reviewer`, the code-review leg); the Developer & System-design
auditor (`cascade-design`, mode `diff`); the QA auditor (`gcw-senior-qa-engineer`);
the Documentation auditor (`gcw-tech-writer`). The two new auditors' scopes
are defined in the slice addendum of instruction `cascade-fullproject`;
CR-053 states the cast and stays the pointer. Every auditor sits in its own
worktree; no size threshold exempts an auditor.

**The wave floor.** A cascade recurses in waves, and every wave is one
sequence: all specialists review the full scope, everything found aggregates
into ONE checklist, the fix round fixes the ENTIRE checklist P0–P3, the
changes land, the pin moves and the clean-wave counter resets to zero. A
cascade ends no earlier than after two consecutive clean waves — a clean wave
is `gcw-cascade verdict` exiting 0 with an empty aggregated checklist.

**Reconciliation with the ratified look depth.** The two-consecutive-clean
floor is ADDITIVE to the ratified depth of three clean looks of each pass kind
from each specialist per zone; the depth itself is unchanged, so a single
clean verdict still takes three laps in practice and the floor doubles the
tail. Lowering the depth to two looks is a registered owner option, discussed
and NOT done in this wave.

**Closure states.** A finding closes only by a fix with its evidence or by a
ratified accepted decision (owner-visible, the authority its severity allows);
«deferred to a task» is not a closure state, and «needs verification» is open.

**Convergence guard.** If the same root cause re-appears after its fix landed
in two consecutive waves, the Tech Lead stops the loop: cause analysis per
CR-046 and escalation to the owner or the Architectural Committee.

**Follow-up register.** F-A — the instrument's wave-convergence readout
(clean-wave counter, per-wave convergence status computed from the ledger by
`verdict`) — closes as implemented (Tech Lead ruling, wave 1 of the G5 review,
2026-12-04): `verdict` derives the clean-wave streak and the per-wave
convergence status and gates CLEAN on the floor of two consecutive clean
waves (`CONVERGENCE_FLOOR = 2`). CR-054 is promoted from class P to class M
(registry, same edit). F5 — a minimal slice-cascade ledger: the promotion
path of CR-053/CR-054's slice-level class P to M — the Tech Lead's report
block names per-leg verdicts mechanically (one ledger row per auditor per
wave). Registered on the board; open.

**The canon-asset consilium.** The same decision casts the consilium for a
canon-asset slice — a change whose product is GCW's own prompts, instructions,
skills, agents, canon records, ADRs, or a plugin ship (CR-056): the Agent
Architect (normative content — structure, frontmatter contracts, prompt
engineering; protected by the review-process intervention boundary, no other
leg rewrites normative text), the Tech Writer (docs↔code truth on every
documented behaviour plus prose/style), the Security auditor (secrets,
de-personalization, public-surface exposure — GCW publishes publicly), the
contract-QA auditor (validators, contract tests, e2e probes — the asset must
behave as written), plus the Model Manager when tiers, tool profiles, model
catalogs or counts are touched (absent otherwise, reason logged); the Tech
Lead is the supreme judge. The wave mechanics of this supplement apply by
reference. The light three-way review of instruction `review-process` stays
for minor instruction/skill edits below the cascade triggers.

**Records.** CR-052 (amended), CR-053, CR-054, CR-056 — `canon/registry.md`;
contract
text: instruction `cascade-fullproject`, rules 16–17; procedure: skill
`cascade-review`, § The wave cycle. CR-053, CR-054 and CR-055 were verified
free on origin/main as of 2026-12-04 (highest remote record CR-051); the
consilium record was later renumbered CR-055 → CR-056 (Tech Lead ruling
2026-12-10 — main canonized its own CR-055, secrets-in-text).

## Amendment 2026-12-10 — diff-only default (CR-059)

The owner's directive of 2026-12-08 («в дальнейшем ревьюить надо будет
только ДИФФЫ — сэкономит время и деньги», session transcript card `6ebb6f8f`)
makes diff-only the default review mode (CR-059). The committee package: fork
A — a major structural change widens the scope of an already open cycle and
never opens the whole-project cascade (CR-052's trigger stays the owner's
word); the full-scope floor of the first cycle; the decay guard over three
consecutive diff-only cycles; the secret scanner as a declared analyzer, a
secret-class baseline never labelled "by design". Contract text: instruction
`cascade-fullproject`, §1 (outside the frozen rules block); procedure: skill
`cascade-review`, § The wave cycle. Committee protocol and contract
`2026-12-10-cascade-diffmode-cr059{,-contract}.md` (team-local committee
archive); committee decision record `35a0b320` (vesma, project:gcw, tag
`committee`); the rejected alternatives — protocol § Отклонённые
альтернативы.

## References

- ADR 0033: `docs/en/adr/0033-hub-architecture.md` — the hub architecture
  under which the plugin is built
- ADR 0034: `docs/en/adr/0034-hub-architecture-ratification.md` — К-2 (a
  plugin is a first-class entity), К-4 (`includes ∩ dependencies = ∅`),
  К-5 (collisions of names across kinds are allowed)
- ADR 0035: `docs/en/adr/0035-shared-shelf-byteform.md` — the ruling on
  the byte-form of shared skill names on the shelf; the hub copy of the
  skill `cascade-review` is a shared name under it
- Rules CR-052, CR-053, CR-054: `canon/registry.md` — the always-on records
  (CR-052 amended in lane, CR-053 and CR-054 added by the supplement of
  2026-12-04)
- Instruction `cascade-fullproject`: the carrier
  `.github/instructions/cascade-fullproject.instructions.md` and its hub
  copy `instructions/cascade-fullproject.instructions.md`, generated at
  integration
- Skill `cascade-review`: `plugins/gcw-cascade/skills/cascade-review/SKILL.md`
  and its reference files — the procedure
- Architectural Committee decision of 2026-11-24 — memory card `d248a984`
  (project `gcw`, tag `vesma:decision`)
- Architectural contract of 2026-11-24, with the decisions of the Tech Lead
  at gate G0 (§8) — memory card `80803a8b`
- Design, revision 2 — team-local:
  `the cascade fullproject design draft (team-local drafts archive; path omitted for the public mirror)`
- Reference example of the reference project — the evidence of the Context;
  team-local: `the cascade fullproject reference draft (team-local drafts archive; path omitted for the public mirror)`
- Positions digest of the sitting — a team-local working aid kept beside
  the committee decision
- Cards: the epic `cascade-fullproject` (board GCW) and the card of step 2,
  `cascade-fullproject-step2`
- Related: CR-022 (the trigger-based cascade of the slice level, untouched);
  CR-026 (the number against fresh `origin/main` — 0036 follows 0035, the
  highest at `7023ed3`); CR-045 (the pipeline of the registry: the Agent
  Architect writes, the Tech Lead gates, the Git Workflow Specialist
  publishes)
