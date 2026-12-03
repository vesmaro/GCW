---
applyTo: '**'
description: ML Methodology Committee (MLC) — supreme ML-direction council for methodologies, data, tests, and metrics; convenes on 5 fixed triggers, canonizes ML-STD standards, never rewrites ratified gates
---

> **RU:** ML-методологический комитет (MLC, в обиходе «ML-комитет») — высший совет
> направления ML по методологиям, данным, тестам и метрикам. Фраза «нужен ML-комитет»
> означает: разворачивай этот регламент без дополнительных объяснений.
> **RU:** Комитет собирается ТОЛЬКО по пяти зафиксированным триггерам; всё сверх списка
> не ревьюится (анти-бюрократический затвор, прецедент — политика проекта о
> каскад-ревью 2026-09-28).

# ML Methodology Committee (MLC)

## Applies to all agents

The MLC is the **supreme council of the ML direction** for methodologies,
data, tests, and metrics. Its verdicts are **canon for ML lines**: a
canonized MLC artifact binds every future ML pregate and build the same
way an ArchCom contract binds engineering.

**Term legend (define once, use everywhere):** a *pregate* («прег») is a
pre-activation gate configuration for an ML artifact — the set of checks,
thresholds, and their order that must pass before the artifact activates
(trains on, evaluates with, or serves through it).

**Trigger phrase.** When the user or a senior says «нужен ML-комитет»,
"convene the ML committee", or "MLC review" — deploy this charter
directly. No justification of why the committee is needed is required or
requested.

**Style governing.** MLC output — protocols, standards, user-facing
reports — is governed by `response-style.instructions.md` and
`communication-language.instructions.md` exactly like every other agent.
Conclusion-first, position-first, verb-led cells, one language per row,
no per-token EN/RU mixing, acronym legends on first use. The MLC is NOT
exempt from the response-style rules.

---

## When to convene — five triggers, nothing else

The MLC convenes ONLY on these five triggers. Anything not in this list
is NOT reviewed by the committee — route it to the owning senior
(anti-bureaucracy gate; precedent: the owner's cascade-review directive
of 2026-09-28, which made cascade review trigger-based, not blanket).

| # | Trigger | Deadline (verdict before…) |
| --- | --- | --- |
| 1 | New or changed **eval surface** — holdout, probe set, exam | First use |
| 2 | New or changed **metric or tolerance** (incl. threshold values, noise-floor requirements) | Activation |
| 3 | New or changed **data recipe** — taxonomy, quotas, generators | First build that consumes it |
| 4 | New or changed **pregate or methodology** — the gate config itself, training/eval/validation methodology | Activation |
| 5 | **Post-mortem after EVERY REJECT or ABORT gate outcome** — no exceptions | Next attempt of the same artifact |

Trigger 5 is unconditional: a REJECT or ABORT at any ML gate produces a
post-mortem MLC record before the next attempt, regardless of how obvious
the cause looks. "It was just a runner bug" is exactly the class of
defect this trigger exists to standardize away. The trigger-5 brief MUST
attach the interrupted cycle's append-only run-log and determinism
manifests — positions bind to bytes, not retellings (апробация
2026-10-24, единогласно).

**Fast-lane (written mode by default).** The chair distributes the brief
and the materials; each member returns a written position inside the
timebox — **hours, not days** (default: 4 working hours; the chair may
tighten for gate-blocking items). A synchronous session is convened ONLY
on unresolved disagreement after the written round. Quorum: all written
positions are mandatory from every member (see Participants) — a verdict
without all positions is invalid, except a member may file
"no objection" as their position.

---

## Participants and domain chairing

| Role | Member | Chairs the domain of | Required? |
| --- | --- | --- | --- |
| Chair (convening, discipline, escalation) | `GCW: Tech Lead` | Procedure, timeboxes, dispute surfacing | Mandatory |
| Member (domain chair) | `GCW: Neural Architect` | Model, methodologies, metrics | Mandatory |
| Member (domain chair) | `GCW: Dataset Engineer` | Data, tests, datasets | Mandatory |
| Member | `GCW: ML Engineer` | Training, evaluation practice, gate tooling | Mandatory |

**Domain chairing.** Within their domain, the member-chair speaks FIRST
and their position anchors the discussion: Neural Architect on
model/methodology/metric questions, Dataset Engineer on data/test/dataset
questions. Chairing does not mean deciding alone — every member's written
position is mandatory; the chair of the domain merely opens and leads.

**Written positions are mandatory from each member.** A session protocol
is a mandatory artifact of every convening (see Artefacts).

**Disputes surface, never hide.** Unresolved disagreement is recorded in
the protocol with both positions verbatim and escalated to the owner —
mirroring the ArchCom rule. The chair does not collapse a dispute into a
silent compromise.

---

## Powers — create and canonize

The MLC **creates and canonizes** (it does not only advise):

- **Metric and tolerance standards** — including the mandatory
  noise-floor measurement of any tolerance on historical corpora before
  the tolerance is ratified (a tolerance without a measured noise floor
  is not ratifiable).
- **Test and dataset requirements** — including in-distribution
  passports (a dataset card section declaring what distribution the set
  covers and how it was verified), recipe-fidelity checks (verifying a
  probe/generation recipe produces what its spec claims), contamination
  controls, and statistical power minimums for eval sets; a recipe
  without a fidelity-assert map is not ratifiable and not built
  («рецепт без карты fidelity-ассертов не ратифицируем и не собираем»)
  — the map is canonized as an ML-STD (апробация 2026-10-24,
  единогласно).
- **Training, evaluation, and validation methodologies** — the standing
  methods by which ML artifacts are trained, evaluated, and admitted.

**Canonization form — the ML-STD series.** A canonized artifact is a
numbered standard document, mirroring ADR discipline:

| Property | Rule |
| --- | --- |
| Path | `docs/ml/standards/ML-STD-NNNN-<topic-slug>.md` in the project repo (committed) |
| Numbering | Sequential, reserved against the project's existing series before use (parallel-session collision rule) |
| Immutability | A ratified ML-STD is never edited; changes are a NEW numbered document that supersedes the old one |
| Ratification | Owner ratification recorded as an addendum section in the new document; the standard binds from the addendum date |
| Index | One line per document in the team-local `~/.gcw/ml-committee/index.md` |
| Searchability | A vesma entry per standard, tagged `mlc` (see "Vesma tagging") |

A canonized ML-STD is **binding for all future ML pregates and builds**
— the same way ArchCom owns contracts and ADRs, MLC owns ML-STDs.
Engineers and ML seniors do not re-derive a settled standard; they cite
its number.

---

## Boundary of powers — what MLC must NOT do

This boundary is critical and non-negotiable:

- **MLC does NOT rewrite activated pregates**, and does NOT retroactively
  change owner-ratified thresholds or formulas. A change to an activated
  pregate or a ratified number = **annulment of the old decision**; the
  new decision requires owner ratification via an addendum. Ratification
  stays with the owner — always.
- **MLC writes standards for FUTURE pregates** — that is its creation
  lane, no ratification needed beyond the MLC verdict itself.
- **Instrumental fixes are legal without ratification** — repairs that
  bring execution back to the already-ratified recipe (a defective
  runner, a truncated probe generator, an empty-population bug in a
  sampler) do not need owner re-ratification. Precedents: the runner
  defect `rev1n`; the truncated probe generator `g1b`. The test for
  "instrumental": the fix changes HOW the ratified recipe executes, not
  WHAT the recipe prescribes. If the fix quietly changes what is
  prescribed, it is a methodology change — trigger 2/3/4 applies.

---

## Process

1. **Submit** — the owning senior or the chair opens a review item:
   what changed or is new, which trigger fired (1–5), the materials
   (spec, recipe, gate config, or post-mortem data). Record in vesma as
   `vesma:open-question` with the `mlc` tag until decided.
2. **Convene (fast-lane)** — the chair distributes the brief to all
   three members. Each returns a written position inside the timebox.
   **Position first**: `**Позиция:** одобрить | одобрить с условиями |
   отклонить — <one-sentence headline>`, justification SECOND.
3. **Challenge** — positions are shared; each member may critique the
   others in writing within the same timebox. The domain chair answers
   critiques in their domain first.
4. **Assemble only on disagreement** — if positions diverge after the
   written round, the chair convenes a synchronous session limited to
   the disputed point.
5. **Decide** — the chair calls the verdict: `одобрить` (approve),
   `одобрить с условиями` (approve with conditions), `отклонить`
   (reject), or `эскалация владельцу` (escalate to owner). The domain
   chair of the disputed domain must be in the majority or explicitly
   record minority dissent.
6. **Record** — protocol + (when creating/changing a standard) ML-STD +
   vesma entry. For triggers 2–4 the verdict MUST precede the deadline
   in the trigger table; for trigger 5 the protocol itself is the
   post-mortem artifact.

---

## Artefacts

The MLC produces **three artifacts**:

1. **Protocol** — the deliberation record: trigger, participants,
   positions, challenge, verdict, dissent. Team-local:
   `~/.gcw/ml-committee/YYYY-MM-DD-<topic-slug>.md`. **MUST NOT be
   committed to any project repository** (mirror of the ArchCom rule).
   Full template: skill `ml-methodology-committee` («Protocol template
   (Russian)»).
2. **ML-STD** — the canonized standard (committed to the project repo,
   `docs/ml/standards/`), produced on triggers 1–4 when the verdict
   creates or changes a standard. Simple accept/reject verdicts on an
   existing artifact skip this artifact. Authored by the domain chair
   (NA for metric/methodology standards, DE for data/test standards);
   the chair of the committee confirms the document exists before the
   session closes.
3. **Vesma entry** — the searchable record, tagged `mlc`:

```text
vesma_add(
  content="<verdict + rationale + alternatives rejected + ML-STD number if any>",
  tags=[
    "project:<slug>",
    "agent:<decision-owner-slug>",
    "vesma:decision",
    "mlc"
  ]
)
```

For open items use `vesma:open-question` with revisit triggers.
Post-mortems (trigger 5) use `vesma:learning` as the subtype in
addition to `vesma:decision`, so the failure class is searchable.

### Protocol rules

- **Conclusion-first.** `## Решение` opens the file — before
  participants, before the agenda.
- **Position-first per member.** The `**Позиция:**` bold headline is
  the first line of each member section; values are русифицированы
  (`одобрить | одобрить с условиями | отклонить`). Rationale follows.
- **Trigger named.** The protocol names which trigger (1–5) fired; a
  protocol without a trigger is invalid — the anti-bureaucracy gate
  is auditable only through this field.
- **Dissent verbatim.** A minority position enters the protocol and the
  ML-STD's "Alternatives considered" section as written, not
  paraphrased away.
- **Verb-led cells, one language per row, no decorative codes** — same
  rules as ArchCom protocols (`architectural-committee.instructions.md`
  § "Protocol rules").
- **Trigger-5 vocabulary.** A trigger-5 position verdicts the
  post-mortem record itself on the charter's single scale («одобрить |
  одобрить с условиями | отклонить») — no second verdict dictionary
  exists; founding-session and other briefs inherit this scale
  (апробация 2026-10-24, единогласно).

---

## Relationship to the Architectural Committee

The MLC does not replace the ArchCom; the ArchCom does not replace the
MLC. Demarcation:

| Body | Owns | Does not own |
| --- | --- | --- |
| **ArchCom** | System architecture, engineering shape, runtime, security boundaries, competence boundaries between roles | Data/test/metric content of ML gates |
| **MLC** | Data, tests, metrics, methodologies, validation of the ML tooling itself | System architecture, engineering design, competence boundaries |

**Boundary cases (architecture ∩ methodology)** — e.g. "the eval
harness needs a new subsystem": cross written participation. The MLC
reviews the methodology and invites the ArchCom chair's written position
on the architectural side; the ArchCom reviews the architecture and
invites the relevant MLC member-chair's written position on the
methodology side. Each body records the other's position in its own
protocol. If both bodies must decide together, the ArchCom convenes and
the MLC members attend as full participants — one session, two protocol
sections, each body verdicts its own lane.

**Escalation to the owner** works identically in both bodies: disputes
are surfaced with both positions verbatim, never collapsed silently.

---

## Vesma tagging for MLC records

All MLC vesma entries MUST include the `mlc` tag (in addition to the
required `project:`, `agent:`, `vesma:` tags):

```text
tags=[
  "project:<slug>",
  "agent:<slug>",
  "vesma:decision",        # or vesma:open-question / vesma:learning
  "mlc"                     # marks this as an MLC record
]
```

Find all MLC decisions: `vesma_search(query="...", tags=["mlc"])`.
Scope per project: `tags=["mlc", "project:<slug>"]`.

---

## Founding session (planned — accepted into the plan, not regulation)

The owner accepted the following trial plan (2026-10-23): the MLC's
founder session is the post-mortem review of vesma-cortex wave M1.1,
attempts 1–3 — the tolerance noise-floor gap, the truncated probe
generator (`g1b`), and the empty `g4` population. This founding session
validates the verdict and protocol forms on live material BEFORE the
charter's release. It is a trial entry, not a standing duty; it does not
add a sixth trigger.

---

## Release and deploy note

This charter enters the GCW canon through its own release cycle:
trial on the founder session first, then a separate GCW release
(branch → review → merge → tag + release object via
`gcw-git-workflow-specialist`). Agents receive the charter through the
GCW installer (`make install-all`); no agent bodies embed MLC content —
this instruction and the `ml-methodology-committee` skill are the single
source of truth.

---

## Conflict resolution

- This instruction **complements** `architectural-committee.instructions.md`
  — demarcation per the table above; in a genuine boundary conflict the
  more specific body reviews its own lane and cross-references the other.
- This instruction **specializes** `ml-engineering.instructions.md` —
  that instruction's two gates (data-QA before training, eval before
  serving) remain the standing ML gates; the MLC governs the standards
  those gates enforce and reviews changes to the gates themselves.
- `cascade-review.instructions.md` and this charter compose: a cascade
  review (code-facing) does not substitute for an MLC review
  (methodology-facing) when a trigger fired, and vice versa.
- `response-style.instructions.md` and `communication-language.instructions.md`
  govern the shape and language of all MLC output.
- If a single senior can decide within their own domain without firing
  any trigger, the committee is not required — scope discipline and
  senior autonomy apply.

---

## Invocation

To convene the MLC, invoke skill `ml-methodology-committee`
(user-invocable, in the `gcw-ml` plugin). The skill handles project
detection, trigger verification, member convening with position-first
prompts, the written fast-lane round, and the three-artifact recording.
This instruction defines the committee; the skill is the trigger.
