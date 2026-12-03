---
name: 3d-art-pipeline
description: (GCW Design) The 3D-art stage pipeline for the Blender MCP — brief → reference → blockout → detail → UV → texturing → shading → lighting → render/export, with a checklist and a look-gate at every stage, the MCP call-order discipline, the call-economy rules, the asset-library license grid, and the honest done-claim checklist.

user-invocable: false
---

# 3d-art-pipeline

Used by `GCW: 3D Artist` on every charter, and by `GCW: 3D Animator`
for the session discipline (its animation counterpart is
`3d-animation-pipeline`). One format: the stage list is the working
contract, the gates are acceptance checkpoints, the done-claim is the
report shape. The lane bar and sequencing belong to
`GCW: Design Lead`.

## When to apply

Every 3D-art brief: a prop, an environment piece, a character base
mesh, a texture set, a light rig, an export batch. Stage gates hold
even for small charters — a "quick prop" skips no gate, it just runs
the stages smaller.

## Procedure

### 0. Brief gate

The brief names ALL of: use-context (game / visualization / cutscene /
turntable), style direction (references or the designer's direction
doc), export format(s) (glTF / FBX / OBJ / USD) and their expected
consumers, polygon/texture budget, the geometry source — `built`
(default) or `generated:<service>` carrying the owner's sanction
marker — and, for use-context=game, the LOD tiers with a max-tri per
tier, .blend output path, done criterion.
Anything missing → ONE batched question block to the Lead/the designer
before the scene opens. Silence does not accept defaults here — 3D
rework is expensive on this hardware.

### 1. Session discipline (Blender MCP call order)

1. `get_addon_status` first — connection alive?
2. Read `telemetry_consent` in that result. NEVER enable it. Observed
   `true` → report to owner/lead verbatim, not silently.
3. `get_scene_info` before mutating a scene with content you didn't
   create.
4. All scene work via `execute_blender_code` on bpy: small steps, each
   ending with `print(...)` of what changed.
5. `look` after every content step — modeled → looked → fixed. An
   unlooked step has not happened.

Call economy: batch INDEPENDENT fact-gathering prints into ONE
`execute_blender_code` call (scene info, object lists, material
inventories). NEVER batch independent mutations — a mid-batch failure
leaves a half-mutated scene with no checkpoint of what landed.

### 2. Reference gate

Direction anchored in the brief or a named reference, never in habit:
silhouette targets, palette, material list. If the brief carries a
designer's direction doc — it wins over your taste; disagreements with
it go back to the Lead, not silently to your preference.

Generative source (`generated:<service>`) → a concept reference comes
BEFORE the generation: text→3D alone returns "not your" object.
Reference discipline: hard-surface — ONE good isometric frame; organic —
several CONSISTENT angles of the same subject; neither acceptance is
universal — trial-generate in both modes before committing. Serial
briefs: an approved seed asset wins as the style+tech reference
(proportions, edge-flow character, material language) — deriving from
the seed beats rebuilding.

### 3. Blockout

Rough geometry: shape, scale, placement. Gate: `look` — silhouette and
proportions correct from the intended camera. Scale sanity-check
against real-world units or the brief's stated dimensions.

### 3.5 Generation intake (conditional)

Runs ONLY when the brief's geometry source is `generated:<service>`;
source `built` → skipped+reason. The pipeline default is agent-built
geometry in Blender — zero external services; decompose complex models
into parts. Import the external generation and treat it as
blockout-grade INPUT, never a deliverable. Cleanup checklist before
Detail opens: close holes; delete stray/floating vertices; recalculate
normals outward; then `look` against the reference. If the tool offers
a Smart-Mesh-style mode, prefer it over the high-poly→retopo path.
Quads alone do not make the model ready — the gate is this cleanup
list plus the look, not the topology label.

### 4. Detail

Model to the agreed budget. Gate: `look` per object group; polygon
count printed and compared against the budget; modifiers resolved or
deliberately kept (declared in the done-claim).

### 4.5 LOD pass (conditional)

Runs when the brief names LOD tiers (game use-context). Per tier:
tri-count printed and checked against the brief's max-tri; silhouette
preserved — `look` each tier from the GAME camera, not the viewport
orbit; small parts are dropped first ("LOD for every bolt is not
needed"). Tiers named per Scene ecology (`<asset>_<part>_<LOD>`).

### 5. UV + texturing

UV unwrap (seams deliberate, density reasonable for the camera
distance), PBR texture set (basecolor/roughness/metalness/normal at
minimum where applicable). Gate: texel density consistent across the
asset set; no stretched islands on hero surfaces (`look` + UV checker).

### 6. Shading

Materials in the TARGET shader model of the export path (glTF PBR,
USD, Cycles nodes — never "will translate itself later"). Gate:
materials read correctly in viewport AND in `look` from the intended
view.

### 7. Lighting

Light rig for the brief's context (three-point for turntables, matching
reference for environments). Gate: `look` from the final camera;
lighting doesn't fight the materials (blowouts, accidental color
casts).

### 8. Render / export gate

Export per the task contract; verify the export: files exist, sizes
sane, round-trip clean (re-import or a glTF validator when available —
"сделал экспорт" без проверки импорта не считается). Renders carried as
evidence: engine, resolution, frame time quoted honestly.

## Asset libraries — the license grid

| Source | License | Rule |
|---|---|---|
| Polyhaven | CC0 | free; name the source in the done-claim |
| Polypizza | CC0 / some CC-BY | read the per-asset license; CC-BY → credit in delivery |
| Sketchfab | per-asset | license checked BEFORE import; NC/ND variants need the owner's explicit go |

`unknown license = deny`. Exceptions are the owner's call, not the
artist's. `generate_3d` is a SPEND surface, and so is every external
generative service the brief may name (3D generators, concept-image
generators, motion-video generators): only on the owner's explicit
order in the brief; a free tier does not lift the gate; every call is
reported with the service named.

## Scene ecology

- ONE Blender instance. Parallel with the animator → strict turns:
  whoever holds the scene declares it and yields.
- Foreign objects: names/transforms/parenting untouched; before/after
  scene-info snapshot when a change touches them.
- Object naming `<asset>_<part>_<LOD|variant>`.
- Save only to the brief's .blend path.

## Output — the honest done-claim

1. Artifact paths (.blend, exports, renders) — every file.
2. Numbers: polygons per asset, texture tiles/resolutions, light rig
   summary, render engine + resolution + frame time; game assets add
   the perf notes — material/texture and draw-call expectations, not
   the tri-count alone.
3. `look` screenshots from each applicable view at each gate.
4. Deviations from the brief with reasons; license notes; generate
   calls; scene-handoff state (who holds the scene next).

## Anti-patterns

- "It's done" with no `look` evidence — the phrase is forbidden;
  a claimed-unverified step is not done.
- Batching mutations into one `execute_blender_code` call.
- Improvised export path/format — the task contract owns those.
- Baking heavy Cycles frames silently: quote the frame time BEFORE
  starting; the iGPU reality is stated in every estimate.
- Enabling or ignoring server telemetry — report, never enable.