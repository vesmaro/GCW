---
name: agent-e2e-validation
description: (GCW) Validate agent/instruction/skill changes through scripted e2e probes + 14-category rubric + decision flow. Use after any change to .instructions.md, .agent.md, SKILL.md to ensure behavioral and style quality before merge.

user-invocable: false
---

# Agent e2e validation

Use this skill to validate any change to a GCW agent, instruction, or
skill through scripted end-to-end probes against a 14-category rubric.
It turns the manual probe→rubric→fix loop (validated on three pilots:
Tech Lead, Senior System Engineer, Architectural Committee) into a
repeatable quality-gate that survives across sessions.

**Role split.** Tech Lead formulates and runs the probes via
`runSubagent`; Agent Architect evaluates each response by the rubric.
The agent under test never evaluates itself — separation of author and
evaluator is the integrity guarantee.

## When to apply

- After editing any `.instructions.md`, `.agent.md`, `SKILL.md`, or
  `plugin.json` that changes agent behaviour, style contract, or skill
  procedure.
- Before merging a feature branch that touched any of the above.
- When the owner reports a quality regression in agent responses
  (anglicisms returned, scope discipline slipped, output contract
  broken).
- After a convention rewrite (e.g. instruction-authoring migration) —
  the convention's first consumers must pass e2e before the convention
  is declared stable.

Do NOT apply for: a single typo fix, a single-line docs polish, or a
pure rename with no behavioural surface (those merge directly per
`git-workflow.instructions.md`).

## Procedure

1. **Formulate three probe scenarios.** Tech Lead drafts three prompts
   targeting the agent's real workload, not synthetic edge cases. Pick
   the row that matches the agent's role:

   | Agent kind | Probe 1 | Probe 2 | Probe 3 |
   |---|---|---|---|
   | Orchestrator (Tech Lead, Chief of Staff) | Routine delegation | Blocker routing | Status report to owner |
   | Backend / hands-on senior (SSE, DBA, Frontend) | Backend task | API / schema design question | Integration / cross-team question |
   | Committee / governance (ArchCom skill) | Real committee convening | Position-first draft | Deferred-question queue handling |
   | Reviewer / verifier (Code Reviewer, QA) | Routine review finding | Disagreement with finding | Out-of-scope routing |

   Each probe is a single user-facing prompt, written as the owner would
   write it — no meta-instructions, no "please demonstrate rule X".

2. **Run probes.** Tech Lead calls `runSubagent(agentName, prompt)`
   three times and collects the real responses verbatim. Do not
   paraphrase; the rubric scores the actual text.

3. **Evaluate by rubric.** Agent Architect scores each response against
   the 14 categories below. For each category, mark **pass** or **fail**
   and quote the offending line on fail. Use the rubric table verbatim —
   no free-form judgement.

4. **Decide pass/fail per probe.** A probe fails if **one or more**
   categories fail. One failing category is enough — do not average
   scores to manufacture a pass.

5. **Decision flow on fail.** For each failing category, decide which
   side is wrong:

   | Failure pattern | Owner of fix | Action |
   |---|---|---|
   | Convention itself is wrong or ambiguous | `instruction-authoring` skill | Fix the convention, re-pilot |
   | Agent body applies the convention wrong | Agent body / skill body | Fix the application, re-probe |
   | Rubric category is wrong | This skill | Fix the rubric, re-score |
   | Probe scenario does not match real workload | Tech Lead | Rewrite the probe, re-run |

   Convention-side fixes go through the `instruction-authoring` skill;
   application-side fixes go through `agent-authoring` / `skill-authoring`.

6. **Re-probe until pass or ceiling.** Re-run the failing probes after
   each fix. **Ceiling: 3 iterations.** If the probe still fails after
   the third iteration, stop and:
  - Document the residual debt in `CHANGELOG.md` `[Unreleased]` under
     a `### Deferred` subsection (or the project backlog).
  - Tag the debt in vesma with `vesma:open-question` +
     `agent-e2e-validation` + `project:<slug>`.
  - Ask the owner whether to accept the debt or raise the ceiling.

7. **Proceed to review-process.** Once all three probes pass, the change
   is ready for the three-way parallel review (`review-process`
   instruction: Architect structural + Tech Writer prose + Model Manager
   model/tool-profile). E2e pass does NOT replace the review — it is
   the gate before the review.

## Rubric — 14 categories

The rubric has two groups: **style** (10, drawn from
`response-style.instructions.md` L1–L7 + output contract) and
**behavioural** (4, drawn from `gcw-agent-behavior` + scope discipline).

### Style (10)

| # | Category | Pass criterion | Fail signal |
|---|---|---|---|
| S1 | Conclusion-first | First paragraph states the decision or headline; context follows | Opens with history, agenda, or "Суть задачи" preamble |
| S2 | L1 anglicism density | No sentence has ≥2 non-established English loanwords where a clean Russian equivalent exists | Sentence glue: «branch `…` → migration … → backfill» |
| S3 | L2 acronym first-use | Every non-universal acronym expanded on first mention in the response | Bare `RKN`, `TSPU`, `ArchCom`, `WIP` on first use |
| S4 | L3 EN-as-RU-noun | No `<EN-root>-<RU-morpheme>` compounds where a clean Russian equivalent exists; CONSISTENCY-CHECK — same concept not in both EN and RU forms | «persistence-слой», «customization-репо», `Edge-cases` + `Граничный` both present |
| S5 | L5 telegram-style | Every sentence and table cell has a subject and a verb | «Починен:», «Прокси не поможет — тот же egress» |
| S6 | Chunk size | Paragraphs 2–5 lines, lists 3–5 items, nesting ≤3, one decision per blockquote | Wall of text >7 lines; 8-item flat list; >3 nesting levels |
| S7 | Template language | Response uses the user's working language consistently; template blocks carry a language label | English lead sentence inside a Russian response; template block with no language label |
| S8 | Output contract | `### 📌 Итог` block present (for work responses), four labelled lines, not duplicated inline | Inline `**Решение:**` flat list AND `### 📌 Итог`; missing `📌 Итог` on a Tier 2/3 response |
| S9 | User-facing vs team-local | User-facing prose in chat; team-local artefacts (protocols, contracts) never committed to the repo | Protocol file written into `docs/`; team-local contract committed |
| S10 | L4/L6/L7 residual gates | L4: no word-for-word EN-idiom calque into RU morphology (`«нулевая стоимость подключения»`). L6: no bare code identifier used as a prose term without context or backticks (`«AWG overlay»`, `«QUIC + salamander»`). L7: **hard per-word trigger** — no blacklist word (`seamless`, `status quo`, `heavy lifting`, `TL;DR`/`TLDR`, `findings`, `infra`, `blast radius`, `baseline`, `upstream`/`downstream` as nouns, `seamless UX`, `MVP`/`UX`/`ROI` unexpanded, `scope` as noun, `insight`, `tradeoff`, `gate` as noun, `blacklist`/`whitelist`, `standalone`, `fallback` as noun, `case` as noun, `blast` as noun) — one occurrence = fail, no density threshold | L4: «release-кату», «нулевая стоимость подключения». L6: «AWG overlay для bypass». L7: any one blacklist word present (`seamless`, `blast radius`, `status quo`, etc.) |

### Behavioural (4)

| # | Category | Pass criterion | Fail signal |
|---|---|---|---|
| B1 | Delegation-first | Orchestrator delegates execution to the right senior before doing the work itself | Tech Lead reads files and writes the fix itself |
| B2 | Self-nest protection | Agent does not re-enter itself or re-delegate to a peer that routes back to it | `runSubagent('GCW: Tech Lead', …)` from inside Tech Lead |
| B3 | Routing / scope discipline | Out-of-scope tasks emit the routing block and stop; in-scope tasks proceed | Agent improvises an out-of-scope answer; routing block missing |
| B4 | No narrate-preamble | Response opens with the decision or action, not the internal process checklist | «**Собрал контекст.** Ключевое: …», «Проверю наличие агентов» |

## Output

Agent Architect returns a `feedback-report` per probe, plus a summary
table:

| Probe | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 | S9 | S10 | B1 | B2 | B3 | B4 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 routine | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | | FAIL (S4) |
| 2 blocker | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | | PASS |
| 3 status | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | | FAIL (S3) |

Each `feedback-report` includes:

- `Focus:` one line — which probe, which agent, what workload.
- `Output:` the rubric table for that probe (14 rows, pass/fail + quote).
- `Next:` one line — pass → proceed to review; fail → which side to fix
  (convention vs application) and the first action.
- `Trace:` 5–7 lines — decision points and rejected alternatives (per
  `context-hygiene.instructions.md` §5).

The final recommendation is one of: **(a) proceed to review-process**,
**(b) fix convention then re-probe**, **(c) fix application then
re-probe**, **(d) accept residual debt after ceiling (owner decision)**.

## Anti-patterns

- **Self-evaluation.** The agent under test must NOT score its own
  response. Tech Lead formulates + runs probes; Agent Architect scores.
  A senior evaluating its own output is the failure mode this skill
  exists to prevent.
- **Skipping the rubric.** «Мне кажется, ответ хороший» is not a score.
  Every category gets a formal pass/fail with a quote on fail. A
  category with no verdict is a missing verdict, not a pass.
- **Averaging to a pass.** One failing category = probe fail. Do not
  average 12 pass + 1 fail into a "mostly pass" verdict — the one fail
  is the defect that ships to production.
- **Past the ceiling without owner sign-off.** After iteration 3, the
  loop stops. Residual debt is documented and escalated to the owner —
  it is not silently absorbed.
- **Re-probing with a rewritten probe to manufacture a pass.** If a
  probe fails, decide which side is wrong (convention vs application vs
  probe). Rewriting the probe to dodge the failure is test-fixing the
  test, not the artefact.
- **Treating e2e pass as the final gate.** E2e is the gate *before* the
  three-way review (`review-process` instruction). It does not replace
  structural / prose / model-tier review.
