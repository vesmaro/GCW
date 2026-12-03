# ADR 0028: Design department — own lead + 3D squad; Design Studio demoted to the UI-lane pipeline

**Date:** 2026-10-06
**Status:** Accepted (lands with the `feat/design-department-3d` wave)
**Decided by:** owner mandate on the design-department board card
(gcw-design-department-3d) — mirrored on the organizational pattern of
ADR 0027 (ml-department)

## Context

The design domain grew one agent too far. `GCW: Design Studio` carried
TWO jobs at once: the department entry point for design («make the
visual for X») AND the 7-stage UI-surface pipeline machine. At the same
time the team had no 3D competence at all — the Tech Lead covered 3D
asks by improvising outside any ratified charter («ТЛ самодеятельничал
в дизайне»): no lane sequencing, no acceptance gates, no craft
discipline. The concrete triggers:

- Owner briefs that mix UI and 3D («визуал для игры: сцена + меню»)
  have no addressee that owns BOTH lanes and can gate the seam between
  them.
- The studio's specialists are UI-only: UI/UX Designer and the frontend
  developer have zero Blender/3D-pipeline competence, and their
  contracts should stay that way — a multi-domain charter was starting
  to pull the pipeline agent's context into domains it cannot judge
  (the exact " размазанный контекст" failure the department pattern
  exists to prevent).
- 3D work on this box has hard, non-obvious constraints (ONE Blender
  instance served over MCP, no dedicated GPU — Intel iGPU only, paid
  generation surfaces, per-asset asset licenses). A charter with no
  department lead would re-learn these per case.

Constraints framing the decision: reuse the department pattern
(ADR 0027 precedent), zero new always-on canon, honest hardware
framing, and the release discipline — no counters churn beyond what
the department actually adds.

## Decision

Adopt a design department with its OWN lead under the
Tech-Lead/PM organizational pattern (NOT a pipeline machine): the lead
briefs, cuts a brief into lanes, sequences them, gates the seams, and
hands back one verdict. A 3D squad (artist + animator) joins the
plugin as senior workers keyed to the Blender MCP.

### 1. Agents

| Agent | Mission | model_tier | tool_profile |
|---|---|---|---|
| `gcw-design-lead` | department entry point: lane sequencing, seam gates, department-level art-direction verdicts | `flagship` | `design-lead` |
| `gcw-3d-artist` | 3D asset artifact: blockout → detail → UV → PBR → shade → light → render/export | `strong-coding` | `worker-3d-artist` |
| `gcw-3d-animator` | animation artifact: rig audit → blocking → playblast → polish → export | `strong-coding` | `worker-3d-artist` |

Existing seats keep their charters with a narrowed frame:

- `GCW: Design Studio` — the 7-stage pipeline FOR THE UI SURFACE; it
  runs as the Lead's UI-lane instrument, no longer the department
  entry point. Its specialists are unchanged.
- `GCW: UI/UX Designer` — unchanged: the design lead AND quality gate
  for per-surface UI work (the Lead's art-direction right is
  department-level: «каким быть визуалу» across surfaces sits with the
  Lead; per-surface direction stays with the designer).

### 2. Skills (plugin-local, not the shared canon)

- `3d-art-pipeline` — the 3D-art stage contract: per-stage checklists
  (brief → reference → blockout → detail → UV → texture → shade →
  light → render/export), the Blender-MCP call-order discipline
  (`get_addon_status` first; `get_scene_info` before foreign-scene
  mutations; small `execute_blender_code` steps with print-verification;
  `look` at every content step), call economy (batch fact-gathering
  prints in one call, never batch mutations), the asset-library license
  grid (polyhaven CC0, polypizza CC0/CC-BY, Sketchfab per-asset;
  `unknown license = deny`), the honest done-claim checklist.
- `3d-animation-pipeline` — the animation stage contract: rig-audit
  blocker protocol, blocking → playblast (≥3 control points) → curve
  polish → loop gates (integer loop, wrap-point continuity) → export;
  the 12 principles applied with intent (stated timing sheet, not a
  slogan); physics-as-styling restraint.

### 3. Profiles and catalog

- `tool-profiles.yaml` v3 gains TWO profiles: `design-lead` (the
  design-studio grant set — dispatch + vesma graph reads, no edit) and
  `worker-3d-artist` (worker-implementer base + NINE `blender/*` MCP
  singles + minimal read-only vesma graph reads). Blender singles
  follow the vesma single-tool rule: listed even where a wildcard
  would cover them, so revoking a grant is a loud edit.
- `models.yaml` role_defaults gains `design_lead: flagship` (registry
  symmetry; the 3D squad sits on `strong-coding` via their frontmatter
  pins like the ML engineers).
- `integrations/zcode/install_zcode.py` generalizes the MCP bridge from
  the single `vesma/` prefix to a prefix map: `vesma/<tool>` →
  `mcp__vesma__vesma_<tool>`, `blender/<tool>` →
  `mcp__blender__<tool>`; wildcards (`vesma/*`, `blender/*`) are never
  concretized — adapter-note-covered, as before.

### 4. Wiring

- Tech Lead: the Design lane's primary entry becomes `GCW: Design
  Lead` (UI waves, acceptance gates, 3D/animation lanes); Design
  Studio is referenced as the Lead's internal 7-stage UI-surface
  pipeline. Mirror boundary added to the TL's hard denials: «ты не
  решаешь дизайн-вопросы сам — брифишь Design Lead». The Lead-side
  boundaries are untouched.
- Concierge routing: the design-department line points at Design
  Lead; UI/UX Designer keeps the single-design-question line.
- `gcw-team-directory`: +3 user-invocable rows; the Design Studio row
  rewritten as «пайплайн-механика UI-сурса под Design Lead»; the TL
  hub list and the senior↔senior seam updated.

## Alternatives considered

- **«Просто расширить design-studio»** (keep one agent, add 3D
  competencies to its charter) — REJECTED: one agent owning the UI
  pipeline mechanics AND two 3D crafts AND department sequencing is
  the smeared-context failure mode; the pipeline agent's per-stage
  gates would share context with Blender craft it cannot verify. The
  department split keeps each charter's context load bounded, matching
  the ADR 0027 committee reasoning.
- **Гейм-дизайнер сейчас** (a fourth seat for game mechanics/balance) —
  DEFERRED: no battle-tested game task has passed through the team yet,
  so the charter would be speculation. Deferred with a trigger: the
  first real game-design brief that the Lead escalates creates the
  requirement evidence; until then the Lead records game-design
  questions as an open competency and escalates to the owner.
- **3D squad as workers under the Studio** (artist/animator as
  non-invocable pipeline workers) — REJECTED: 3D lanes run outside the
  UI pipeline (their gates are look/playblast evidence, not blueprint
  stages), and making them Lead-briefed seniors keeps the studio's UI
  pipeline contract untouched.

## Consequences

- Every design ask — UI-only, 3D-only, or mixed — has exactly one
  accountable entry point and one reporting line
  (Lead → TL/owner).
- The Tech Lead loses the temptation (and the right) to adjudicate
  design questions; the mirror boundary is a hard denial, not advice.
- The 3D squad inherits the MCP discipline once, in skills — the agent
  charters reference the pipeline skill instead of duplicating it.
- Parallel 3D work is sequence-gated by the single Blender instance:
  the declare-and-yield rule is enforced at the lead's gate, not hoped
  away.

## Honest ceilings

- **ONE Blender instance.** The MCP serves a single live scene;
  artist/animator parallelism is turn-based, not concurrent.
- **No dedicated GPU.** Intel iGPU only: EEVEE/viewport for
  iteration; Cycles finals run minutes–hours per frame and every
  estimate says so honestly.
- **`generate_3d` is a spend surface.** Generation is sanctioned only
  by the owner's explicit order in the brief; library assets are
  license-gated (`unknown license = deny`).
- **Game design is an open competency.** Mechanics/balance verdicts
  are recorded by the Lead and escalated to the owner — no Game
  Designer seat exists (see alternatives).
- **Rigging depth.** The animator rigs deliberately-simple cases
  (bpy-rigify); complex character rigs are handoff-blocking defects
  routed back through the Lead.