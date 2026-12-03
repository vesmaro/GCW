# ADR 0025: User-persona system — simulated profiles, the Target User Group panel, and wave-acceptance gates

**Date:** 2026-09-29
**Status:** Accepted (lands with the `feat/user-persona` wave)
**Decided by:** Architectural Committee — two sessions 2026-09-28 (Product
Architect, Analytics Lead, UI/UX Designer, Product Manager; chair: Tech
Lead) + Owner (amendments after session 1; final rulings after session 2)

## Context

Since UA-01 the `user-advocate` worker has walked product surfaces as
ONE persona (a novice by default). That single-leg walk carried two
flaws the owner named directly:

1. **One viewpoint.** A competent simulator is "native" to the product
   class: it reads the layout, guesses the terms, and forgives the
   jargon. The walk therefore misses the barriers an outside user hits,
   and its "all fine" verdicts are not objective for third parties.
2. **No multi-profile invocation.** The owner needs coverage from
   several user standpoints — «целевая группа пользователей» — callable
   in one phrase, fairly for specialists, the committee, and the Tech
   Lead alike.

Three constraints framed every option:

- **One model, one mind.** N simulated profiles over one model produce
  correlated blind spots, not a sample. Any "consensus of profiles" is
  a property of the simulation, never evidence about a market.
- **Simulation is not validation.** Real users gate release; the
  simulated layer may gate waves and merges, never replace research.
- **Entity-cost discipline.** A standing organ (archcom-style) brings
  quorum, queue, and ADR-cycle machinery. A mechanism that makes no
  binding decisions does not need them.

The committee converged on a verdict in session 1, the owner amended it
(five amendments, directive), session 2 re-reviewed the amendments in
an explicit "keep / redo / drop" format — the owner had asked for
honest critique of his own amendments, and agreement without critique
would have been a defect — and the owner issued final rulings (entity
name and worker form).

## Decision

Adopt a **user-persona system**: one skill as the single source of
simulated-user personas, one dispatchable panel worker, a gate ladder
in wave acceptance, and an honesty architecture that fixes what
simulation may and may not claim.

### 1. Skill `user-profile` — the single source of personas

- **Three axes**: literacy (Layperson → Regular → Expert operator),
  cost of error (low / moderate / high), repeatability with THIS
  product (first-timer / returning / expert operator). Persona literacy
  is NOT the agent's voice — the persona experiences, the agent
  articulates; the voice boundary stays in the `user-advocate`
  contract.
- **Predictive variable core**: vocabulary, cost of error +
  data-loss fear, repeatability, device of the day. Channel is session
  context stated in the brief — never a preset variable.
- **Six named presets** start the catalog (Layperson — DEFAULT,
  Regular, Confident practitioner, Expert operator, Custodian of
  others' data, Field mobile), each a row of variable values with a
  Tier B anchor slot, not prose. **The default of every run is
  Layperson, and the Layperson leg is mandatory**: a charter persona
  is added on top, never substituted; excluding non-professionals
  (internal or security tooling) requires an explicit charter line.
- **Professions are domain overlays, not profiles** (vocabulary,
  environment, cost of error, regulation — from the brief/charter
  only). A **domain matrix** (modeled on the tool-profile matrix) maps
  broad product directions to a balanced composition: 4 live rows
  (hosting/infrastructure, analytics, security, UX tooling) + 10 slot
  rows that activate on charter; an empty cell falls back to Layperson.
- **Lazy expansion — the delta rule**: a new archetype is admitted
  only with (a) a charter declaring the audience, (b) a named Tier B
  anchor, and (c) a delta of ≥2 core variables vs EVERY existing
  preset. Catalog size = number of earned anchors, not ambitions.

### 2. Worker `target-user-group` («Целевая группа пользователей», display `GCW: Target User Group`) — the panel as a procedure, not an organ

A tier-2 orchestrator (`worker-orchestrator` profile: read/search/
todos + agent dispatch; no `web` — the orchestrator never walks pages
itself) over `user-advocate`: given a gate brief naming the artifact,
the gate, and the product domain, it composes a panel of at most 3
presets (mandatory Layperson leg, target balance 1 domain + 2
outside), dispatches one INDEPENDENT `user-advocate` run per member
with preregistered expectations, and synthesizes one report. It is
explicitly NOT a senior entity (no a2a card, no concierge routing —
dead surface for a decision-less mechanism) and NOT a standing organ
(no sessions, queue, or ADR cycle). Conveners are gate-owners only:
Tech Lead (wave / critical flow / spec), Product Manager (release
candidate / roadmap). Safeguards: one run per release candidate; a
second run with no product change since the previous one is pattern
death — refused and reported. This supersedes the session-1 cap of
≤2 live panel runs per flow: the session-2 form — one run per release
candidate plus pattern death after two runs without a product change —
keeps the anti-ritual purpose with a sharper trigger.

### 3. Gate ladder in wave acceptance

Codified in `progress-reporting.instructions.md` ("User-panel gates in
wave acceptance"); panel target points are chosen by cost of error,
never by calendar:

| Scope | Gate |
|---|---|
| Wave with UI features | ONE default-persona (Layperson) `user-advocate` run — every such wave |
| Spec of large surfaces (new user path, >1 affected flow, first-impression surfaces) | Paper panel of 2-3 `user-profile` presets BEFORE code |
| Critical flow in a wave / release candidate | `target-user-group` panel |
| Roadmap review | Panel objections enter as hypotheses, never as facts |

### 4. Honesty architecture

- **Structural defects gate merge** like a linter (dead ends, no
  feedback, jargon walls — defects by construction, no validation
  needed); every other panel finding is a **hypothesis**.
- **Hypothesis registry**: hypothesis → predicted barrier → confirmed
  / refuted / dead after 2 cycles; led by Analytics Lead, consumed by
  Product Manager (RICE). "No differences found between profiles" is
  a legal outcome — but only while the registry is alive.
- **Banned in simulation output**: percentages and statistics (N
  profiles over one model = correlated errors, not a sample; counts
  like «repeated by 2 of 3 profiles» are legal); simulated panel
  discussion; value verdicts («users want X», «нужна / ценна / выбрал
  бы» — stated intent, the weakest evidence class) without real
  research (n ≥ 5). Every report carries the marker «simulation, not
  research». Product comprehension is probed by a closed list of
  three probes (purpose / first impression / expectations vs reality).
- **Real users gate release** — the ceiling is fixed, not negotiable.

The `user-advocate` contract was amended in ONE section: Personas now
reference the `user-profile` skill (the UA-01 three-persona table moved
into the presets), default Layperson, non-default runs name profile +
overlay explicitly in the brief.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| Second "layman" agent beside `user-advocate` | **Rejected by owner; committee confirmed.** Two agents fork the persona rules — divergence is guaranteed by construction. Profiles became presets of one skill instead. |
| Standing organ modeled on the archcom (sessions, queue, ADR cycle) | **Rejected.** The panel makes no binding decisions; ceremony cost would exceed value. Replaced by a procedure: a tier-2 worker + a gate grid. |
| Catalog of 11 professions as first-class profiles | **Rejected.** Stereotypical taxonomy; a profession without a Tier B anchor is a caricature. Professions became domain overlays; the taxonomy became 3 axes + named presets. |
| Panel on every wave | **Rejected** (ritual duplicate). A wave needs one default Layperson run; panels are reserved for gates chosen by cost of error. |
| Full-senior entity for the panel (a2a card, concierge routing, docs META — ~15 files) | **Rejected.** Dead surface for a mechanism that makes no decisions; the owner already speaks to the team in one phrase. Tier-2 worker, vision-analyst-level integration. |
| Owner's large starting catalog (8-10 archetypes) | **Rejected in amended form.** A big start is fake diversity: catalog size = number of earned anchors. Lazy expansion (delta rule) instead; core of 6 with anchors ships now. |
| «Профан» as the default persona name | **Rejected.** Reads pejorative and devalues the answers; the obvious replacements collide («Новичок» — repeatability scale, «Гость» — access semantics, «Обычный» — the Regular stage). Renamed **Layperson** («сторонний»). |
| «Фокус-группа» as the entity name | **Rejected.** Promises a discussion the simulation honestly cannot provide (independent runs, no cross-talk). Owner's final pick: «Целевая группа пользователей» / Target User Group; runner-up «Аудитория». |
| Percentages / statistics in panel reports | **Rejected.** Correlated errors of one model, not a sample. Counts («2 из 3 профилей») legal; «67%» banned at contract level. |
| Simulated panel discussion | **Rejected.** Reproduces the model's priors dressed as deliberation. Runs stay independent; synthesis happens once, after all runs. |
| Voice literacy as a persona axis | **Rejected.** The voice is the agent's property; mixing the two is what made «новичок не может так сформулировать» look like a contradiction. |
| Auto-passing panel verdicts into the backlog as tasks | **Rejected.** Single-member findings enter the tracker as hypotheses via RICE only, never as facts. |

## Consequences

- **Positive.** Multi-perspective user coverage at procedure cost: one
  canonical skill + one tier-2 worker, no new senior, no new organ.
  The owner's one-phrase invocation («запросить целевую группу»)
  works as a single dispatch with a gate brief.
- **Positive.** Presets are predictive instruments — rows of variable
  values, not prose — so findings arrive dev-ready (steps → expected →
  actual → where) and expectations are preregistered before runs,
  killing post-hoc «as expected» claims.
- **Positive.** Honesty is built into the contracts, not policed
  after: structural defects gate merge as a linter; everything else
  is a hypothesis with a 2-cycle death timer; percentages, simulated
  discussion, and product verdicts are banned at the contract level.
- **Negative.** The simulation ceiling is fixed and explicit: the
  system generates hypotheses and catches structural barriers; it
  never validates, and real users still gate release. Its value
  depends on registry discipline — a dead registry quietly degrades
  «no differences found» from a legal outcome into an alibi.
- **Negative.** Catalog growth: +1 canonical skill, +1 agent, +1 tool
  profile (`worker-orchestrator`), Tech Lead and PM allowlist entries,
  manifest and team-directory rows — more surface to keep in sync
  (regen and installer ride-alongs per task UA-16).
- **Operational.** Panel reports are read-only input to a go/no-go
  gate, in Russian, opening with «what this changes in the go/no-go»;
  conveners are gate-owners only; one run per release candidate;
  repeated runs with no product change are refused as pattern death.

## Open questions

- The pre-existing `user-simulation` skill collides by name with this
  system while serving a different purpose (executor self-check).
  Renaming is a separate small decision, deliberately out of scope.
- Tier B anchors for the six core presets are filled per product at
  implementation time (analogous-product observations, secondary data
  per the `market-validation` evidence tiers).

## References

- Committee protocol (team-local, not committed):
  `~/.gcw/architectural-committee/2026-09-28-user-persona-system.md` —
  both sessions + owner rulings (mnemos `cd972cdb`, `13699016`;
  owner rulings `a69562ca`, `90b72225`)
- Committee contract:
  `~/.gcw/architectural-committee/2026-09-28-user-persona-system-contract.md`
  (supersedes archcom open-question `831bfa0e`)
- `skills-canonical/user-profile.SKILL.md`
- `plugins/gcw-product/agents/target-user-group.agent.md`
- `plugins/gcw-product/agents/user-advocate.agent.md` — § Personas,
  § Operating contract (voice boundary)
- `.github/instructions/progress-reporting.instructions.md` —
  § "User-panel gates in wave acceptance"
- `tool-profiles.yaml` — `worker-orchestrator` profile
- `CHANGELOG.md` — [Unreleased] entries for tasks UA-13, UA-14, UA-15
- Task store — UA-12..UA-21 (wave `feat/user-persona`)
