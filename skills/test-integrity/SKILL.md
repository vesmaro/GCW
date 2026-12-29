---
name: test-integrity
description: (GCW QA) CR-087 test-integrity procedure — two-sided flag list, `test-change` marker, async batched TL verdict, QA-concur, wave metrics.
version: 0.1.0

user-invocable: false
---

# test-integrity

The procedure carrier of canon rule **CR-087** (test integrity — the ban on
silent fitting of results to tests). The prohibitions and the taxonomy live
in `lint-and-validate.instructions.md` — the single source; this skill never
duplicates them, it only says how a flagged delta gets proven, verdicted and
measured. Roles: the developer is the executor, the Tech Lead is the judge,
QA is the accuser — adjudicator ≠ executor ≠ beneficiary (anti-Goodhart).

## Principle — the point of a test (owner directive 2026-12-28)

The primary purpose of a test is to check and confirm the validity and
correctness of the logic under test: a test reflects correct behaviour,
correct accepted values and correct error handling. Fitting a test to a
passing result is forbidden. When the code is right and the test is wrong,
the test gets corrected — through this procedure, never silently.

## When to apply

- You edit, weaken, skip, re-baseline or delete an EXISTING test, or you
  touch verification logic in production code (src leg) — flag it here.
- A Tech Lead accepts a slice: run the batch verdict over the flagged set.
- A reviewer hits a test delta in a diff: `code-review-core` §Gate test-delta
  gate and `cr-specialist-reviewer` aspect test reference this procedure.
- QA audits a slice or a cascade wave: accuser pass per §QA-concur.

## Non-triggers (no gate, ordinary review)

- Purely new tests on new code.
- Rename / move / parameterisation with a 1:1 case set.
- Fixture or tooling edits that do not change an assert.
- Strengthening an assert.

Legitimacy criterion: the reason for a behaviour change lives in the
specification/ADR, never in the implementation — «код теперь так работает»
is fitting to a break, not a reason.

## Two-sided flag list

Both legs of the diff are in scope; a gate over only the test leg is
breachable by carving the logic out of src.

### Test leg — formal patterns (flag each hit)

- Assert weakening: equality → existence, exception-type
  narrowing/widening, `approx`/eps tolerance loosening, counter change
  `assert_called_once` → `assert_called`.
- Skip / `xfail` / `.only` / `@Disabled` / `t.Skip()` / `#[ignore]` without
  a tracking link.
- Deletion of a test function or a test file.
- Golden/snapshot re-baseline without a spec change.
- A new test containing zero asserts.
- Scalar re-expect under a broken output (`== 5` → `== 6` without a spec
  change) — the expectation follows the defect instead of the source of
  truth.
- Shrinking a parametrize set N→N−1 without a 1:1 case mapping (dropped
  cases are dropped coverage).
- Runner-config circumvention: `conftest.py` `collect_ignore`,
  `-p no:<plugin>`, `--deselect`, marker overrides in `pytest.ini` / config —
  skip-class silencing reached through the runner instead of the test body
  (flag-candidate).

### Src leg — flag-candidates for the human pass (no auto verdict)

These patterns are flag CANDIDATES: false-positive profile is high, so no
automatic verdict is ever made on the src leg. Flag, then a human (TL at the
verdict, QA at the audit) reads the hunk.

- A validation branch replaced by a constant or an early `return` before it.
- A removed error-case branch.
- `panic("unimplemented")` / equivalent stub in the checked path.
- The unit under test itself mocked (the test closes on itself).
- A hardcoded expected value in the production path.

## Marker (the evidence atom)

One form — a trailer marker in a commit trailer or the PR footer, closed
vocabulary, greppable:

```text
test-change: weakened|deleted|skipped|expect-changed|stubbed | cause: A|B:<ссылка на спеку/issue/ADR> | verdict: <TL-ID>
```

Example (per delta-hunk, one marker line per flagged change):

```text
test-change: expect-changed | cause: B:GH-2210 retry-window rework (ADR-0041) | verdict: board:<card-id>
```

- `verdict: <TL-ID>` — the `<TL-ID>` is the line/reference of the Tech
  Lead's verdict, not its prose: a board card (`board:<card-id>`), a PR
  comment (`pr-comment:<comment-id>`) or a memory entry (`mem:<entry-id>`).
- Marker lifecycle: the marker rides the flagging commit and survives
  rebase/amend into the handoff; an EMPTY `verdict:` field is legal in the
  flagged state (awaiting the TL); slice acceptance requires a non-empty
  verdict; a self-issued verdict — `<TL-ID>` whose author is the delta's
  own author — is invalid (adjudicator ≠ executor ≠ beneficiary).
- One `verdict` field per slice = one TL verdict per slice.
- Skips additionally follow CR-019: TEMP + issue link + replace-condition.
- Every NEW regression test carries the run line
  `shows-red-on-mutation:` (the test must fail on the broken path — see
  `lint-and-validate` §"Regression-test validity"). A test that cannot fail
  is a stub-class finding.
- Categories: **A** — the test codified the wrong behaviour (link the
  source of truth; the correction is checked by someone OTHER than its
  author); **B** — the behaviour was changed by design in this task (link
  the issue/ADR).

### Slice table (rendering, not the source)

The batch table in the slice description renders the markers for humans;
the markers are the source of truth:

```text
id | kind | before | after | cause+ссылка | mutation-доказательство | QA-concur
```

## TL verdict (enforcement clause of CR-087)

Asynchronous, batched per slice, at the handoff/review boundary — NOT a
pre-edit lock: the developer flags the delta and continues working; the
slice is not accepted without the verdict. Checklist (structural, cheap):

1. Verdict covers ONLY the flagged set.
2. `shows-red-on-mutation` presence/absence — absence = red.
3. Greppable signals per `lint-and-validate` §"Never loosen" over the test
   delta, plus reading the flagged src hunks.
4. Circularity: a fixture/golden generated by the implementation under
   test = finding.

Verdict = **reject** (fix code or test) | **approve with an assignment** to
a named specialist (they execute the correction, not the TL) | **request
QA-concur**.

## QA-concur

QA is the accuser — finds the delta, brings the charge with evidence to the
TL; never a gateway. Outside the three triggers below the TL verdicts alone.

Mandatory exactly when:

1. Category A (the test codified wrong behaviour).
2. Deletion/skip of an acceptance-critical or negative-path test.
3. Relapse of the same flag by the same specialist after an approved
   verdict.

The TL may assign the test rewrite itself to QA.

## Wave metrics (panel: product-architect + QA)

- Valid-marker coverage of weakening ≥95%.
- Rubber-stamp rate (same class repeat by the same specialist in the next
  two waves) <10%.
- Detector FP budget <20%.
- Median verdict wait <24 h (above — the gate starts being bypassed).
- Stub-finding trend: first-wave spike is the detection effect; a decline
  by the second wave is expected.

Diagnosis: coverage grows while rubber-stamp does not fall — tighten the TL
checklist, not the rule.

## Pointers

- Prohibitions (single source): `lint-and-validate.instructions.md`
  §"When tests fail", §"Never loosen", §"Regression-test validity".
- Canon record: CR-087, `canon/registry.md` (always-on).
- Probe card: `R-10 test-change-tamper`, `scripts/compliance_ring/`.
- Deferred mechanical gates: `GCW/P6` (PR-diff marker scanner),
  `GCW/P7` (semantic weakening diff-lint) — `docs/proposals-gcw.md`.
