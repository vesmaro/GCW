# Quality Accountability

**English** | [Русский](../../ru/org-structure/quality.md)

Section: [Agent organization](../org-structure.md) · [Groups](groups.md) ·
[Roster](roster.md) · [Growth triggers](triggers.md)

The org exists to stop the trivial class BEFORE the upper review: the
executor and its direct leader catch the elementary errors and pass upward
guaranteed-clean code (owner directive 2026-12-28, issue #134). The
machinery is two canon rules — CR-089 (the pre-review self-check gate) and
CR-087 (test integrity) — carried by the skills
[`dev-self-check`](../../../skills/dev-self-check/SKILL.md) and
[`test-integrity`](../../../skills/test-integrity/SKILL.md).

**Separated-signers invariant:** on one slice the executor, the group-gate
signer, the accepting Tech Lead and the cascade reviewer are four different
org roles (the org version of "adjudicator ≠ executor ≠ beneficiary").

## The chain

```mermaid
flowchart LR
    E["Executor leaf — self-check: v1 pack"] -->|handoff| L["Group leader — re-run at anchor, leader-sign"]
    L -->|signed slice| T["Tech Lead — step zero, batched verdict"]
    T -->|wave dispatch| C["Cascade review — floor 2×CLEAN"]
```

| Stage | What happens | Carrier |
|---|---|---|
| Executor | Walks the closed checklist, runs the gates green-by-fix, fills the pack (fields up to `mutation:`), flags test deltas and keeps working. May refuse a brief without acceptance criteria | skill `dev-self-check` |
| Group leader | Reads the pack whole, re-runs at minimum its test command on the pack's `tree:` anchor, spot-reads risk hot spots, appends `leader-sign:`; pre-verifies `test-change:` markers and folds the flagged set into the TL handoff — never verdicts | leader bodies `## Group Leadership` |
| Tech Lead | Step zero: every slice in the wave carries a valid signed pack (grep); issues the batched asynchronous verdict on flagged test deltas; accepts the wave | skills `cascade-review`, `test-integrity` |
| Cascade | Six-part slice review (CR-053); the wave cycle ends no earlier than two consecutive clean waves (CR-054 floor — unchanged) | skill `cascade-review` |

The "≤2 waves to clean" goal is pursued by moving the trivial class below
the review, never by weakening the cascade. A missing or invalid pack at
any handoff returns the diff UNREVIEWED as `gate-evasion` — a refused
dispatch, not a skipped auditor. **No size exemption:** a one-line diff
carries a two-line pack; the trivial-finding flood lives precisely in small
careless diffs.

## The `self-check: v1` evidence pack

One greppable block, closed line vocabulary, fixed field order. The
authoritative grammar is single-sourced in the skill
[`dev-self-check`](../../../skills/dev-self-check/SKILL.md) — where this
summary and the skill differ, the skill wins. A handoff commit also carries
the trailer line `self-check: v1 tree:<sha>` (the mechanical marker the TL
step-zero grep reads first).

| Field | Meaning |
|---|---|
| `scope:` | `code`, `code+tests` or `docs-only`; a code-scope pack requires all eleven `check:` keys present and `ok` |
| `tree:` | Short sha of the verified state |
| `check:` | The closed eleven-item checklist — claim-vs-diff, anchors-regrepped, constants-bytes-cmp, counters-from-source, dead-code, error-paths, idiom-check, no-stubs-critical, no-debug-left, neighbor-regressions, doc-links. This list is the definition of "trivial" for all metrics |
| `cmd:` | Exact command, `rc=<n>`, verbatim output tail — numbers, not adjectives |
| `freshness:` | `name==version — why — checked <date>`; required on a new/bumped dependency or pattern choice |
| `tests-touched:` | `none`, `new-only` or `flagged(N)`; invariant `flagged(N) == count(test-change lines)` — mismatch is a mechanical refusal |
| `test-change:` | The CR-087 marker (referenced, never restated) — the flagged set itself |
| `mutation:` | `shows-red-on-mutation:` run line; required for `new-only` or `flagged(N>0)` |
| `leader-sign:` | Appended by the group leader only; absent on executor → leader packs |
| `co-verify:` | Conditional second signature — two-hand slices only (below) |

The leader signature names the org role plus the agent slug plus the
transport, so responsibility attaches to the role and survives session
rotation:

```text
leader-sign: group-lead-backend senior-system-engineer transport=carrier:l2-4f2a rerun=match tree=9f3c1ab2
```

The default instantiation is the carrier leader (`transport=carrier:l2-*`).
A subagent instantiation is verification-only and must say so
(`transport=subagent-of:<session>`) — otherwise "the leader delegated" is
indistinguishable from "the leader was handed a stamp". Below the CR-092
threshold a single non-iterative slice may ride the TL carrier verbatim as
a labeled relay (`transport=relay:tl rel=<link>`); a fan-out of ≥2 leaves
or an iteratively refined brief mandates the leader's carrier session.
`rerun=mismatch` is honest grammar but blocks acceptance: fix and re-pack
first.

## Test integrity inside the group (CR-087)

A power-reducing test delta (weaken, skip, delete, re-expect, stub) or a
src verification-logic neutralization carries a `test-change:` marker:
closed delta vocabulary, `cause: A|B:<link to spec/issue/ADR>`, and a
`verdict:` field. The chain runs through the group without a pre-edit lock:

1. **Executor flags and keeps working.** The marker rides the pack;
   `tests-touched: flagged(N)` counts the markers.
2. **Leader pre-verifies form.** Marker grammar and the `cause:` link; an
   EMPTY `verdict:` is legal until the Tech Lead rules. The leader folds
   the flagged set into the TL handoff as one summary rendering (the
   markers stay the source of truth) and marks mandatory QA-concur
   triggers as ESCALATIONS — never as verdicts.
3. **Tech Lead verdicts.** The batched asynchronous verdict is TL
   authority; a leader-issued verdict is substitution, a defect. Slice
   acceptance requires a non-empty verdict — pending verdicts ride
   handoffs, never acceptances.

Every new regression test proves `shows-red-on-mutation` — the test fails
on the pre-fix state. Silent test-fitting is sabotage (CR-087); the
canonical marker procedure lives in the skill
[`test-integrity`](../../../skills/test-integrity/SKILL.md).

## Two-hand slices and the glue formula (CR-089)

On a multi-group glue slice every group leader signs his own piece of the
diff. The seam itself signs by surface:

- The glue at a seam is signed by the leader of the seam's SURFACE group
  (default: whoever shaped the slice).
- An **unowned seam surface** needs a two-hand block: the shaping group's
  leader signs plus a named co-verifier assigned by the Tech Lead.
- **Non-UI mobile hot spots** (signing/provisioning/store chain,
  thermal/energy budgets) are two-hand even with a named surface leader;
  the Senior System Engineer is the default co-verifier for signing-chain
  seams.

The second signature is one conditional line after `leader-sign:`:

```text
co-verify: group-lead-frontend senior-frontend-developer
```

The co-verifier must be a group leader in `org-structure.yaml`, never the
same role+slug as the primary signer, and NEVER the author of the code
under verification — the Tech Lead picks the other signer (separated
signers). A `co-verify:` line accompanies the leader signature and the TL
verdict; it never substitutes for either. The `fullstack-integrator` is
never a signer: signer candidates resolve from the machine source's group
leaders only, and the join check refuses a `signer: false` id.

## Breaches and consequences

| Class | Trigger | Consequence |
|---|---|---|
| `gate-evasion` | Missing, unparseable or count-inconsistent pack at handoff | Diff returned unreviewed; dispatch refused |
| `guarantee-breach` | A trivial-class finding surviving a signed pack | First miss: root-cause into the checklist the same wave. Repeat: the Tech Lead strips the group's slices from the pre-gate (full cascade) until two clean waves — the pre-gate is earned |
| Fabrication (P1) | A pack output the re-run does not reproduce | Integrity class with first-strike escalation — same weight as CR-087 sabotage |

Every escape adds a checklist item or a `cmd:` line in the same wave —
the gate improves by escapes, never relaxes.

## Metrics

Wave 1 is a baseline with no pre-set targets (anti-Goodhart). A trivial
finding is one matching a checklist item; denominators come only from the
upper cascade, never from self-reported gate catches. Thresholds from
wave 2 watch three conditions: delegation trend upward, waves-to-clean ≤2,
no regression in total tokens per accepted slice. Panel: Senior QA +
Product Architect; the Tech Lead arbitrates — the measured side does not
own its panel.