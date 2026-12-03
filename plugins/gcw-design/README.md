# 🖌️ gcw-design

Design department of the GCW IT team: **Design Lead** — the department
entry point that briefs, cuts into lanes, sequences and gates design
waves (department-level art-direction verdicts); **Design Studio** —
the 7-stage UI-surface pipeline the Lead runs UI lanes through;
**UI/UX Designer** — the design lead and quality gate between product
intent and UI implementation (specs and findings only, never UI code);
plus the **3D squad**: 3D Artist (assets) and 3D Animator (motion) on
the Blender MCP — ADR 0028.

## Agents

| Agent | Role | Tier | Model |
|---|---|---|---|
| **GCW: Design Lead** | Design department lead and entry point: briefs, cuts into lanes, sequences and gates UI/UX waves (through Design Studio's pipeline), 3D-art and animation lanes; the only design senior with department-level art-direction verdicts; escalates game-design questions to the owner. Never draws, models, animates or implements. | 1 | `flagship` |
| **GCW: Design Studio** | UI-surface pipeline mechanics under the Lead: briefs, sequences, collects, and gates the design specialists through the 7-stage pipeline — intake (design-interview + graph grounding) → direction → blueprint → implementation → visual acceptance (mandatory loop) → user-panel leg → handback. Never designs, judges aesthetics, or implements itself. | 1 | `flagship` |
| **GCW: UI/UX Designer** | Design lead and design gate: per-brief art direction, design-token authorship, WCAG 2.2 AA design-time planning, state matrices, responsive strategy, motion choreography, UX microcopy, anti-slop review — specs and findings only, never UI code. | 1 | `strong` |
| **GCW: 3D Artist** | 3D asset artifact via the Blender MCP: blockout → detail → UV → PBR texturing → shading → lighting → render/export (glTF/FBX/OBJ/USD); `look`-acceptance at every stage; asset-library license gate; honest done-claims with polygon/texture/light numbers. | 1 | `strong-coding` |
| **GCW: 3D Animator** | Animation artifact via the Blender MCP: rig audit (blocker protocol) → blocking → playblast (≥3 control points) → curve polish → loop gates → export; 12-principle discipline with a stated timing sheet. | 1 | `strong-coding` |

## When to use which entry point

- **`@GCW: Design Lead`** — the department entry for the owner / Tech
  Lead / Concierge: any multi-lane design ask («сделай визуал для X» —
  UI + 3D + анимация), a UI wave where the pipeline gates should be
  enforced, a department-level visual-language question, game/interactive
  briefs. The Lead sequences the lanes and owns the seam gates.
- **`@GCW: Design Studio`** — the UI-surface pipeline itself; normally
  reached THROUGH the Lead as his UI-lane instrument, not invoked as a
  department entry.
- **`@GCW: UI/UX Designer`** — a single design question: art direction
  for one surface, a design review, a UX-copy pass. Direct invocation
  skips orchestration overhead when no pipeline is needed.
- **`@GCW: 3D Artist` / `@GCW: 3D Animator`** — a single grounded
  3D-art / animation task (brief already clear); the Lead owns
  sequencing when lanes interact (single Blender instance —
  declare-and-yield).

## Skills

Senior charter, design-direction (art direction under a brief), design-blueprint
(13-section spec format), motion-choreography, redesign-protocol, ui-visual-review
(15-rule visual canon + anti-slop), ux-heuristics (NN/g review rubric), ux-copy
(microcopy pass), design-interview (Stage-0 intake + revision axis protocol),
clarifying questions, model routing, feedback report; the 3D squad adds
3d-art-pipeline (stages, MCP call-order discipline, license grid, done-claim
checklist) and 3d-animation-pipeline (rig audit, playblast gates, loop gates).

`design-tokens` stays in `gcw-frontend` — both roles consume it; the designer
proposes semantic tokens, the frontend developer implements them.

## Status

Active. Extracted as a department plugin in the design-reinforcement wave (2026-09):
agent moved from `gcw-ops`, decision skills (design-direction, design-blueprint,
motion-choreography, redesign-protocol, ui-visual-review, ux-heuristics, ux-copy)
moved from `gcw-frontend`. Design Studio coordinator added in wave H1 (2026-09/10,
charter task gcw-design-studio-charter) — the owner-approved name names the entry
point / coordinator, not a separate plugin; the department remains one plugin.
Design department (ADR 0028, 2026-10-06): Design Lead added as the department
entry point with department-level art direction, the 3D squad (3D Artist,
3D Animator) joins on the Blender MCP with two plugin-local pipeline skills,
and the Studio row was reframed as the UI-lane pipeline under the Lead.