# 🔍 gcw-cascade

Whole-project cascade review: five specialists, three pass kinds, every zone of a
project at a pinned commit. Step 1 — a pilot set, zcode only, trial verdict.

## When it runs

Only on the owner's explicit word — never by default, never inferred from an
approaching release or a failed wave. The Tech Lead prints the price corridor of
one lap first and takes the word; then he opens, resumes and reports.

The slice cascade (instruction `cascade-review`, CR-022) reviews a diff on its
triggers. This plugin reviews the whole project. The two do not replace each
other: a whole-project cascade ends in a fix round whose diff passes the slice
cascade before the merge.

Canon: registry records CR-052, CR-053, CR-054, CR-056 (always-on), instruction
`cascade-fullproject` (the seventeen rules as contract text), decision record
ADR 0036.

## Agents

Five workers, not user-invocable, on `tool_profile: worker-executor`. One run =
one leg × one zone pack, in its own worktree at the pinned commit, from one brief
file.

| Agent | Specialist of rule 2 | `model_tier` |
| --- | --- | --- |
| `cascade-security` | Security — the security assets of the senior security engineer and the threat questions; the complete OWASP ASVS export where the rules file marks the pack `web_facing` | `flagship-reasoning` |
| `cascade-quality` | Quality and architecture | `flagship-reasoning` |
| `cascade-design` | Developer — development patterns and best practices, system design (boundaries, component contracts, evolvability). In mode `diff`: the fourth auditor of a slice-level cascade | `flagship` |
| `cascade-docs` | Documentation and specifications | `strong-writing` |
| `cascade-code` | Code review — line-level implementation quality (correctness, races, leaks, idempotency and retries, dead code and duplication, naming, API misuse, test smells) | `flagship` |

A leg returns coverage and findings. It never fixes the reviewed tree, never
closes a finding and commits nothing. Under zcode the five are addressed as
`gcw-cascade-security`, `gcw-cascade-quality`, `gcw-cascade-design`,
`gcw-cascade-docs`, `gcw-cascade-code`; there the model tiers do not act, and
the ledger names the model of each look as a reported value.

## Skill

- `cascade-review` — the procedure for the Tech Lead: the seventeen rules with
  their cause and instrument, the wave cycle, the situation matrix, the
  defect-class catalogue,
  five brief templates (review leg, fix lane, integrator, diff cascade,
  catalogue compiler), the report formats and the resume procedure. It carries
  the instrument `gcw-cascade` (Python, standard library only): the coverage
  ledger and the subcommands `zones`, `init`, `open`, `close`, `attest`,
  `status`, `diff`, `verdict`, `decisions`, `probe`, `defer`, `undefer`,
  `reopen`, `export`.

## Verdict

«Clean» is concluded by the instrument alone: `gcw-cascade verdict` exits 0 only
when every zone has three clean looks of each pass kind (reading, probes,
independent verification) from each leg at the pinned commit. Incomplete
coverage, a changed zone, the plugin not installed or a failed instrument check
all mean NO VERDICT. A green test suite and auditor verdicts are not verdicts.
The cascade ends no earlier than after two consecutive clean waves — a clean
wave is the verdict exiting 0 with an empty aggregated checklist — and the fix
round of a wave fixes the entire checklist: a finding is never deferred to a
task (CR-054).

A finding ends in one of three closures, recorded by the Tech Lead with
`decisions`: `refuted` (it was false), `fixed` (the fix commit is in the
reviewed history up to the pin) or `risk_accepted` (P0–P1: the owner only; P2:
the owner or the Architectural Committee; P3: the Tech Lead or a higher authority;
security class has a dedicated allocation per CR-091 D7: security-P0 owner|archcom, security-P1
the Tech Lead with a recorded reason and owner notification).

## Step 1 — pilot

- **zcode only.** No other harness is supported in this step; nothing enforces
  it yet.
- **Trial verdict.** `CLEAN` is headed «TRIAL — not a releasing verdict»: step 1
  ships no probe executor, so every probe result is a reported value. The
  release decision stays with the owner.
- **Outside `gcw-it-team`.** Membership in the bundle is step 2.

## Dependencies

- `gcw-code-review` — the leg brief inlines `stack-profile`; the fix round ends
  in the slice cascade of instruction `cascade-review`.
- `gcw-security` — that merge gate calls `senior-security-engineer`.

`includes: []` — the plugin bundles nothing.
