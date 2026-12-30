---
name: dev-self-check
description: (GCW engineering) CR-089 pre-review self-check procedure — aux/freshness norms, the elementary-error checklist, the `self-check` pack grammar (v1), the leader gate, wave metrics.
version: 0.1.0

user-invocable: false
---

# dev-self-check

The procedure carrier of canon rule **CR-089** (the pre-review self-check
gate). The prohibitive doctrine lives in `lint-and-validate.instructions.md`
— the single source; this skill never duplicates it, exactly as skill
`test-integrity` does for CR-087: it says what a handoff must carry, who
signs it and how the class of trivial findings gets measured. Test-delta
discipline is a reference to skill `test-integrity`, never restated here.
Responsibilities run along the ORG axis (CR-088, `org-structure.yaml`): the
executor packs, the group leader re-runs and signs, the Tech Lead step-zeros,
the cascade reviews.

## Principle

The point of the gate is to stop the trivial class BEFORE the upper review
(owner 2026-12-28, issue #134: «исполнитель и его непосредственный
руководитель на первом этапе отлавливают основное и передают наверх
гарантированно качественный код»). Green by fix, never by suppression
(`lint-and-validate` §"Verification gate"). **No size exemption:** a
one-line diff carries a two-line pack; the trivial-finding flood the owner
named lives precisely in small careless diffs, so a size threshold would
open the gate exactly where the problem is.

## When to apply

- Every executor → group-leader handoff: the pack is filled and attached
  (fields up to and including `mutation:`; no `leader-sign:` yet).
- Every group-leader → Tech Lead slice submission: the pack is verified,
  re-run and signed (`leader-sign:`).
- A reviewer opening a diff: `code-review-core` §Gate returns a missing or
  invalid pack unreviewed as `gate-evasion` (CR-089).
- The Tech Lead at cascade step zero: every slice in the wave's scope
  carries a valid signed pack (`cascade-review` §The wave cycle).

## Auxiliary languages and freshness — the single home of the norm

Developer and leader bodies cite this section by name; they never restate it.

- **Auxiliary mastery.** json, yaml, xml, toml, html, css, sql and markdown
  are owned at the target-language bar, not "well enough": schema-valid,
  idiom-native, formatter-clean, diff-minimal. A hand that fakes YAML
  indents is not a language-developer of this roster.
- **Freshness duty.** Before choosing a dependency, version pin or pattern,
  check its current state (releases, docs, deprecations, best-practice
  shifts) with the research tools available. Record the choice in the pack:
  `freshness: name==version — why — checked <date>` (one line per choice;
  required when the diff introduces or bumps a dependency or picks a new
  pattern; optional otherwise).
- **Cross-language literacy** at stack seams is assumed by the body charter;
  this skill enforces only what is pack-visible.

## The checklist — the elementary class, closed `check:` vocabulary

Every item is exactly one `check:` key in the pack (the grammar below):
automatable items are proven by `cmd:` lines, manual items by reading the
diff hunk by hunk. The list is the definition of "trivial": a finding
matching one of these items is a trivial-class finding for all metrics.

1. `claim-vs-diff` — the report describes THIS diff: files named exist in
   it, no claimed work is absent, no unclaimed work smuggled in.
2. `anchors-regrepped` — every `path:line`, symbol or section anchor cited
   in the change or the report still resolves after the change.
3. `constants-bytes-cmp` — quoted constants, messages and hashes compared
   byte-for-byte against their source, not transcribed from memory.
4. `counters-from-source` — counts (tests, badges, records, lists) recounted
   from the tree, never copied from prose.
5. `dead-code` — no unused imports, vars, functions or branches introduced.
6. `error-paths` — every failure path of the new code handled and tested
   (null, exception, empty, timeout); no silent swallow.
7. `idiom-check` — naming and shape follow the module's existing idiom
   (grep one neighbour before writing a second).
8. `no-stubs-critical` — no stub, TODO or placeholder left on the critical
   path (a TEMP follows CR-019: issue + replace-condition, never naked).
9. `no-debug-left` — no debug prints, commented blocks, local hosts or
   scratch artifacts left.
10. `neighbor-regressions` — the modules this diff can affect were run, not
    only the touched files' tests (CR-016 discipline).
11. `doc-links` — links, docs and CHANGELOG lines the diff invalidates were
    updated or the deviation named.

## Evidence pack — the `self-check: v1` grammar

One greppable block, closed line vocabulary, fixed field order, one field
per line, lists joined with ` | `. A handoff commit also carries the
trailer line `self-check: v1 tree:<sha>`. The machine bearer is
`tests/test_dev_selfcheck.py` (CR-089 class line); a pack that does not
parse is an absent pack.

```text
self-check: v1
scope: code | code+tests | docs-only
tree: <git rev-parse --short HEAD of the verified state>
check: claim-vs-diff=ok | anchors-regrepped=ok | constants-bytes-cmp=ok | counters-from-source=ok | dead-code=ok | error-paths=ok | idiom-check=ok | no-stubs-critical=ok | no-debug-left=ok | neighbor-regressions=ok | doc-links=ok
cmd: ruff check . → rc=0 "All checks passed!"
cmd: pytest tests/ -q → rc=0 "187 passed, 4 xfailed in 96.11s"
freshness: requests==2.32.3 — CVE-2024-35195 fix — checked 2026-12-28
tests-touched: flagged(1)
test-change: expect-changed | cause: B:GH-134 (ADR-0045) | verdict:
mutation: shows-red-on-mutation: pre-fix run rc=1 "1 failed"
leader-sign: group-lead-backend senior-system-engineer transport=carrier:l2-4f2a rerun=match tree=9f3c1ab2
co-verify: group-lead-frontend senior-frontend-developer   # two-hand slices only (Rules)
```

Rules:

- `scope:` — `docs-only` packs may mark checklist keys `na` where the item
  cannot apply; a code-scope pack requires all eleven keys present and `ok`.
  `docs-only` still needs its one `cmd:` line (formatter/linter over the
  touched docs).
- `cmd:` — exact command, `rc=<n>`, and the verbatim tail of the real
  output: numbers, not adjectives. A number the re-run cannot reproduce is
  fabrication (P1 integrity class, §Metrics).
- `tests-touched:` — `none | new-only | flagged(N)`. Invariant
  `flagged(N) == count of test-change lines` — mismatch = mechanical
  refusal. If any `lint-and-validate` §"Never loosen" signal or test-path
  deletion/skip/re-expect is in the diff, `none` is false. Test-delta
  state is THIS field: the `test-change:` lines are the flagged set, so a
  separate `flagged-set:` field or a `test-deltas-flagged` check key is
  deliberately absent — one fact, one source (a parallel rendering would
  be a second truth to drift).
- `test-change:` — the marker grammar per CR-087 (closed vocabulary,
  cause A|B, verdict rules, self-issued invalidity): canonical home skill
  `test-integrity`, CR-087, `canon/registry.md` — referenced, never
  restated; this skill adds none of it. One acceptance hook, in the
  canonical terms: an EMPTY `verdict:` field is legal in the flagged state
  (awaiting the TL); slice acceptance requires a non-empty verdict —
  pending verdicts ride handoffs, never acceptances.
- `mutation:` — required when `new-only` or `flagged(N>0)`, at most one
  line per pack; `shows-red-on-mutation:` run line per new regression
  test (CR-087, skill `test-integrity`). When a slice has multiple new
  regression tests, their per-test run lines join into the single
  `mutation:` line with `" | "` (same join idiom as the `check:`
  vocabulary) — never as extra `mutation:` lines.
- `leader-sign:` — appended by the group leader only (§Leader gate);
  required on leader → TL submissions, at most one line, absent on
  executor → leader packs. When present, all five subfields (role, slug,
  transport, rerun, tree) are non-empty; `transport` is a closed domain
  (`carrier:l2-…`, `subagent-of:…` or `relay:tl`, CR-092). A `relay:tl`
  line additionally carries `rel=<link>` between `transport=` and
  `rerun=` — the carrier session, board claim or artifact that moved the
  brief; a missing link is FAIL, and `rel=` on any other transport is
  FAIL (one measurable leg carries one channel value). A `subagent-of:`
  line cannot attach dispatch evidence: no extra subfield is legal on
  `leader-sign:` beyond the listed five plus the conditional `rel=`,
  because an L3 instantiation never dispatches (structural, CR-092);
  role ids and agent slugs join against `org-structure.yaml` (the slug
  must be the agent of that role).
  `tree:`/`tree=` carry the short-sha form `[0-9a-f]{7,40}`. Grammar
  checks form and join only: the author↔signer binding is NOT
  machine-verified at grammar level — documented residual, the same
  class as R-10's "verdict authorship" (skill `test-integrity`); the
  GCW/P8 R-11 scoring treats a self-issued `leader-sign:` as FAIL, the
  TL step-zero grep and the human leader catch it until R-11 activates.
- `co-verify:` — second-signature field for TWO-HAND slices only: the
  non-UI mobile hot spots and the unowned seam surface case of the org
  amendment (ADR-0045, §Amendment) — the co-responsible group leader
  signs alongside the primary signer. Format `co-verify: <org-role>
  <agent-slug>`, at most one line, position after `leader-sign:`; the
  role must be a group-leader in `org-structure.yaml` and the slug its
  agent, and NEVER the same role+slug as the `leader-sign:` signer (the
  other group leader — separated signers); the co-verifier is NEVER the
  author of the fixed code (adjudicator ≠ executor ≠ beneficiary).
  A `co-verify:` line never substitutes for the leader signature or the
  TL verdict — it accompanies it. Grammar enforces form, position,
  uniqueness, the leaders join and signer separation; the single-hand/
  two-hand conditionality is the leader-gate and instruction contract (a
  pack cannot self-declare its hand count) — same split as the
  `leader-sign:` lifecycle.

## Leader gate

- **Default instantiation: the carrier leader** (group leader running as a
  session carrier) dispatches the group, reads the pack whole, **re-runs at
  minimum the test command** on the pack's `tree:` anchor, spot-reads the
  risk hot spots (its own Default standards + the `stack-profile` cards),
  then appends `leader-sign:` with `transport=carrier:l2-*`. Carrier is
  MANDATORY when the leg fans out to ≥2 leaves or the brief is expected to
  be refined while the leg runs (CR-092 threshold).
- **A subagent instantiation is verification-only**: legal to sign with
  `transport=subagent-of:<session>`, and that string must say so —
  otherwise "the leader delegated" is indistinguishable from "the leader
  was handed a stamp" (CR-088 executability). While the harness withholds
  the dispatch grant from L3 (CR-092 clause 1), a subagent leader NEVER
  dispatches: it stops per CR-001 or signs below through a labeled relay.
- **Labeled relay (`transport=relay:tl rel=<link>`)** — the below-threshold
  fallback: a single NON-ITERATIVE slice whose brief rode the TL carrier
  verbatim. The `rel=` link names the carrier session, board claim or
  artifact; the leg is marked in pack coverage and the wave metrics so the
  chain stays comparable. Iterative clarification on a relay is a defect —
  switch the leg to a carrier (CR-092).
- Missing, unparseable or count-inconsistent pack → **return unreviewed**,
  class `gate-evasion` (CR-089); never review around a pack.
- **Test-delta pass** (packs with `tests-touched: flagged(N>0)` or
  `new-only`): the leader (a) checks every `test-change:` line against the
  CR-087 marker grammar — pointer to skill `test-integrity`, nothing is
  restated here; (b) carries the flagged set upward in its own TL handoff
  as one summary table rendering the markers — the markers stay the source
  of truth, the table is a rendering (`test-integrity` §Slice table);
  (c) marks the mandatory QA-concur triggers it spots per CR-087
  (canonical home: skill `test-integrity` §QA-concur) as
  ESCALATIONS to the TL. The leader flags, the TL judges: a leader mark
  substitutes neither for a `verdict:` value nor for the TL's QA-concur
  call (adjudicator ≠ executor ≠ beneficiary).
- `rerun=mismatch` is honest grammar but blocks acceptance: fix and re-pack
  first; submitting a mismatch-signed slice upward is a `guarantee-breach`
  on the signer.

## Wave metrics

- Trivial finding = a finding matching a checklist item above — the closed
  definition; the list is its single source.
- Denominators come only from upper-cascade findings (never from
  self-reported gate catches — the leader is the beneficiary).
- Wave 1 is a **baseline**: no pre-set targets. Thresholds are set from
  wave 2 and ratcheted; a miss triggers cause analysis per CR-046, and
  every escape adds a checklist item or a `cmd:` line the same wave —
  never relaxes one.
- Panel: senior QA + product architect; the Tech Lead arbitrates.
  Adjudicator ≠ executor ≠ beneficiary (the CR-087 anti-Goodhart split).
- Classes: `gate-evasion` (missing/invalid pack → dispatch refused);
  `guarantee-breach` (trivial class surviving a signature; repeats strip
  the group's pre-gate per the leader bodies); **fabrication** (a pack
  output the re-run does not reproduce) is an integrity class P1 with
  first-strike escalation — same weight as CR-087 sabotage, not a
  process slip.

## Pointers

- Prohibitions (single source): `lint-and-validate.instructions.md`
  §"When tests fail", §"Never loosen", §"Verification gate".
- Test-delta procedure and the marker vocabulary: skill `test-integrity`
  (CR-087) — referenced, never mirrored.
- Org axis, role ids, duties and grants: `org-structure.yaml`,
  instruction `agent-org-structure` (CR-088); the dispatch-execution forms
  (carrier / labeled relay / threshold) and the runtime grants probe:
  CR-092, `make probe-grants`.
- Review hooks: `code-review-core` §Gate, `cascade-review` §The wave cycle.
- Report carrier: skill `feedback-report`; handoff reports and slice cards
  per CR-010/CR-068 conventions.
- Canon record: CR-089, `canon/registry.md` (always-on); live-adherence
  probe candidate `R-11` — deferred, `docs/proposals-gcw.md` GCW/P8.
