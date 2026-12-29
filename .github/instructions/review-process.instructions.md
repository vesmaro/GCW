---
applyTo: '**'
description: Review process for instruction/skill/plugin/agent changes — Architect + Tech Writer + Model Manager review team, run before release
---

> **RU:** Процесс ревью изменений в инструкциях, скиллах, плагинах и агентах — команда из трёх специалистов (Architect + Tech Writer + Model Manager), запускается перед релизом.
> **RU:** Кодифицирован после инцидента 2026-07-19: до этой сессии НИКТО не ревьюил то, что produces Agent Architect.

# Review Process for Instruction/Skill/Plugin/Agent Changes

## Применяется ко всем агентам / Applies to all agents

Codified 2026-07-19, after 7 unreviewed Architect-authored commits
(`0.11.0`–`0.11.6`) turned out to hold 10 findings (2 blockers, 5
medium, 3 low): duplicate catalogues, a stale `L1–L6` cross-ref
dropping `L7`, jargon in headings, verbose examples. The review runs
**automatically on every release**, not only when the owner remembers
to ask. The owner added `@GCW: Model Manager` for purity, objectivity,
and quality reinforcement — the neutral third party who owns
`models.yaml` + `tool-profiles.yaml` + agent frontmatter contracts
and catches model-tier/tool-profile drift the other two miss.

---

## When to run the review

| Trigger | Run review? |
| --- | --- |
| PR touches `*.instructions.md`, `*.agent.md`, `SKILL.md`, `plugin.json`, `models.yaml`, `tool-profiles.yaml` | Yes — before merge |
| Release (version bump in `CHANGELOG.md`) that includes any of the above files | Yes — before tag |
| Owner asks for a full review | Yes — on demand |
| Single typo fix or single-line docs polish | No — trivial, commit directly per `git-workflow.instructions.md` |
| Pure code change in `scripts/` with no agent/skill/instruction surface | No — covered by existing test/lint gates |

**Panel form (CR-091).** A slice that has already received a CR-022 cascade
trigger reviews in the CR-091 panel form (the `Review panel seats` addendum of
instruction `cascade-fullproject` §4; seat composition lives in the `review:`
section of `org-structure.yaml`). The light three-way review described in this
instruction stays BELOW the cascade triggers — it is the form for asset changes
that never meet one, and a panel never demotes a triggered cascade to three-way.
The intervention boundary, the compactness invariant and the Architect veto on
`SEMANTIC-LOSS` / `OVER-TRIM` carry into the panel legs by reference; this
instruction is not rewritten for them.

---

## Review team — three specialists, parallel

**Three specialists review in parallel**, each scoped to their own
domain — the three-perspective structure catches finding classes a
single reviewer misses.

| Role | Specialist | Focus | Why included |
| --- | --- | --- | --- |
| Structural review | `@GCW: Agent Architect` | Duplicates, contradictions, cross-file consistency, frontmatter contracts, `plugin.json` validity, skill sync, **integrity of invariants / triggers / PASS-FAIL lists / normative lists** | Owns structure AND normative content of rules; catches `DUP`, `CONTRA`, `SEMANTIC-LOSS` class issues |
| Prose/style review | `@GCW: Tech Writer` | Verbosity, unclear prose, redundant examples, jargon-in-rules, compactness — **subject to the intervention boundary below** | Owns prose quality; catches `JARGON`, `VERBOSE` / `COMPACT`. May NOT rewrite normative content (invariants, triggers, PASS-FAIL lists) even under a `COMPACT` finding |
| Model/tool-profile review | `@GCW: Model Manager` | `models.yaml` / `tool-profiles.yaml` consistency, frontmatter `model_tier:` vs `model:` vs `tool_profile:` correctness, tier-vs-explicit-model and profile-vs-explicit-tools drift | Owns model + tool catalogs; catches `MODEL-DRIFT`, `PROFILE-DRIFT` (e.g. `model_tier: strong-coding` plus unjustified explicit `model:`; `tool_profile:` pointing at a non-existent profile) |

## Intervention boundary — what each reviewer may NOT touch

Each reviewer has a **hard boundary** on what they may rewrite. The
boundary prevents the owner-flagged 2026-08-03 failure mode: a Tech
Writer «optimising» a rule into one **full of holes** — an invariant
lost, a trigger weakened, a PASS-FAIL list trimmed. The review must
**strengthen** instructions, not **hole** them. Style serves logic;
logic does not serve style.

### Normative content (Architect-protected — NO other reviewer may rewrite)

Only `@GCW: Agent Architect` may rewrite the following **normative
content**. Tech Writer may flag them `VERBOSE`/`COMPACT`, but the fix
is Architect's — and it must preserve the normative content exactly.

| Normative element | What it is | Why Tech Writer may NOT touch |
| --- | --- | --- |
| Invariants | A statement of a hard constraint the agent must hold ("Never X", "Always Y when Z") | Rewording can soften "never" → "should not", which is a different rule |
| Triggers | The condition that activates a rule ("if you are drafting X, stop") | Compactness can drop the condition, making the rule fire too broadly or never |
| PASS / FAIL / CALQUE-EXEMPTION lists | Enumerated terms with their verdict (e.g. `root cause` → `корневая причина` is FAIL; `deploy` is PASS) | Trimming the list removes a covered case; the next agent hits the trimmed case and has no rule |
| Blacklists / whitelists | Hard-trigger word lists (L7 anglicism blacklist) | Removing a word from the blacklist is a silent policy change |
| Severity definitions | What counts as blocker / medium / low | Softening a severity lets a defect ship |
| Acceptance criteria | "Done when …" statements in skills / tasks | Rewording can change what "done" means |
| Conflict-resolution clauses | Which rule wins when two compose | Rewording can flip the winner |
| Frontmatter fields | `applyTo`, `description`, `model_tier`, `tool_profile`, `user-invocable` | These are parsed by tooling, not prose |

### Prose / style (Tech Writer-owned — Architect does not rewrite)

Only `@GCW: Tech Writer` may rewrite the following **prose / style**.
Architect may flag a change that **crossed into normative content**
(`SEMANTIC-LOSS`), but does not author the prose fix — it returns to
Tech Writer with the constraint.

| Prose element | What it is |
| --- | --- |
| Sentence density | 10 words where 5 do (no loss of meaning) |
| Paragraph length | 7-line wall → 2 paragraphs of 3 lines each |
| Word choice (non-normative) | «использовать» → «применять» (synonym, no semantic shift) |
| Anglicism in prose | «deployment» → «выкладка» (when no PASS-FAIL verdict is involved) |
| Example verbosity | 70-line example → 10-line example (when the example proves the same point) |
| Heading clarity | «Spacing rules» → «Отступы и пустые строки» (when the heading is not a normative label) |

### The compactness invariant (the rule that prevents holing)

**Compactness must never remove normative content.** A `COMPACT` finding
is actionable ONLY if the rewritten version preserves every
invariant, every trigger, every PASS-FAIL verdict, every blacklist
entry, every severity definition, every acceptance criterion, every
conflict-resolution clause of the original. If the rewrite drops or
softens any of these, the finding is reclassified from `COMPACT` to
`SEMANTIC-LOSS` (blocker) and routed back to Architect for the fix.

Test: read the original rule, then the rewritten one, and ask «would an
agent following the rewritten rule ever behave differently than an
agent following the original?». If yes — the rewrite is
`SEMANTIC-LOSS`, not `COMPACT`. This test is mandatory for every
`COMPACT`/`VERBOSE` fix Tech Writer proposes.

---

## Process — parallel review, Tech Lead synthesizes

1. **Tech Lead triggers** the review (any trigger above) and delegates
   to all three specialists **in parallel** via `runSubagent`,
   read-only: `@GCW: Agent Architect` (structural), `@GCW: Tech Writer`
   (prose), `@GCW: Model Manager` (model/tool-profile).
2. **Each specialist returns** a findings table
   (`# | File | Section | Type | Severity | Issue | Recommended fix`)
   plus a one-paragraph summary and a release recommendation.
3. **Tech Lead consolidates** — dedupes overlaps, classifies by
   severity, resolves contradictions. **Cross-cutting conflict check
   (MANDATORY):** for every `COMPACT`, `VERBOSE`, or `UNCLEAR` finding
   from Tech Writer, the Tech Lead runs the compactness invariant test
   («would an agent following the rewritten rule behave differently
   than one following the original?»). On failure the finding is
   reclassified to `SEMANTIC-LOSS` or `OVER-TRIM` (blocker) and routed
   to Architect for the fix — NOT to Tech Writer. This is the step
   that prevents the review from holing instructions.
4. **Tech Lead decides** fix vs defer — a routine engineering call,
   NOT escalated to the owner. Fix blockers + medium; defer low to a
   follow-up.
5. **Tech Lead delegates fixes** to the domain owner — **respecting
   the intervention boundary**: structural fix → Architect; prose fix
   (non-normative) → Tech Writer; `SEMANTIC-LOSS` / `OVER-TRIM` fix →
   Architect (the fix restores the invariant; Tech Writer may propose
   a prose reshape AFTER the normative content is restored, passing
   the compactness invariant again); model/tool-profile fix →
   Model Manager.
6. **Tech Lead runs `make verify` + `make install-all`**, commits as a
   `refactor` or `fix` commit (semantic commit grouping per
   `git-workflow.instructions.md`). The PR is now release-ready.

---

## Finding classification

| Type | What it means | Example |
| --- | --- | --- |
| `DUP` | Same rule/example appears in two places | Two anti-pattern catalogues (B1, 2026-07-19) |
| `CONTRA` | One section says X, another says not-X | `L1–L6` cross-ref vs `L1–L7` gate (B2, 2026-07-19) |
| `REDUND` | Could be removed without losing meaning | Flat Output Contract restated inline after `0.11.5` (B5) |
| `COMPACT` | Verbose; could be shorter with no loss — **subject to the compactness invariant above** | 70-line example that proves a 10-line point (B7) |
| `VERBOSE` | Prose uses 10 words where 5 do — **subject to the compactness invariant** | (Tech Writer scope) |
| `UNCLEAR` | Hard to parse on first read | (Tech Writer scope) |
| `JARGON` | Rules use anglicisms they themselves forbid | «Spacing rules» heading (B6) |
| `SEMANTIC-LOSS` | A stylistic edit (proposed or applied) dropped or softened an invariant, trigger, PASS-FAIL verdict, blacklist entry, severity, acceptance criterion, or conflict-resolution clause | Compacting a trigger from 7 lines to 2, dropping the «if you are drafting X, stop» condition (2026-08-03) |
| `OVER-TRIM` | A `COMPACT`/`VERBOSE` fix removed normative content under the guise of brevity | A PASS-FAIL list loses a FAIL entry after «compaction» (2026-08-03) |
| `MODEL-DRIFT` | Agent `model_tier:` vs `model:` vs `tool_profile:` inconsistency | Agent declares `model_tier: strong-coding` AND explicit `model:` — escape-hatch pin without justification (Model Manager scope) |
| `PROFILE-DRIFT` | `tool_profile:` points to a non-existent profile | `tool_profile: dba` when `tool-profiles.yaml` has no `dba` profile (Model Manager scope) |

**`SEMANTIC-LOSS` and `OVER-TRIM` prevent the review from holing
instructions** — raised by Architect against Tech Writer's
`COMPACT`/`VERBOSE`/`UNCLEAR` fixes that crossed the intervention
boundary. Both are **blockers** by default: a stylistic edit that
changes agent behaviour is not style, it is a silent policy change.

---

## Severity

| Severity | What it means | Action |
| --- | --- | --- |
| High (blocker) | Correctness issue — agents will apply inconsistent standards or miss a rule | Fix before release |
| Medium | Compaction/alignment — improves density, no semantic loss | Fix before release if budget allows, else follow-up |
| Low | Cosmetic — polish | Defer to follow-up, do not block release |

---

## Release recommendation

Each specialist returns exactly one of:

- **(a)** release as-is
- **(b)** fix blockers then release
- **(c)** compact then release

**Tech Lead synthesis rule:**

- If ANY specialist says **(b)** → fix blockers, then release.
- If all specialists say **(a)** or **(c)** → owner decides **(c)** vs **(a)**.
- A single **(b)** overrides any number of **(a)** votes — blockers
  block release by definition.
- **Architect veto on `SEMANTIC-LOSS` / `OVER-TRIM`:** if Architect
  raises either against any `COMPACT`/`VERBOSE`/`UNCLEAR` finding
  (proposed OR applied), Architect's **(b)** overrides Tech Writer's
  **(a)** or **(c)** on that finding — logic wins over style. Tech
  Writer keeps authority over pure-prose fixes that pass the
  compactness invariant; Architect keeps veto over any fix that
  crosses the intervention boundary.

---

## Conflict resolution

This instruction **composes with** (does not override):
`git-workflow.instructions.md` (PR for `main`, semantic grouping,
Tech Lead commits the synthesised fixes); `gcw-agent-behavior.instructions.md`
§8 (each specialist stays in lane — structural reviewer does not
rewrite prose, prose reviewer does not touch `models.yaml`);
`destructive-actions.instructions.md` (review is read-only; the fixes
that follow are edits, not destructive ops); `lint-and-validate.instructions.md`
(findings are **fixed, not suppressed** — `DUP` is resolved by removing
the duplicate, not by commenting "intentional duplicate"). A stricter
per-plugin/per-skill instruction wins within its domain; this file is
the default for every change that does not declare its own.

---

## Evidence

2026-07-19 origin review: 7 commits (`0.11.0`–`0.11.6`) → 10 findings
(2 blockers B1/B2, 5 medium B3–B7, 3 low B8–B10) → 8th commit
`0a71432` (+47/−119, ~72 duplication lines removed without losing
meaning). Without it, B1 (duplicate anti-pattern catalogues) and B2
(stale `L1–L6` cross-ref dropping `L7`) would have shipped to `main`;
this file ensures the next batch is caught **before** release.
