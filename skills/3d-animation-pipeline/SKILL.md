---
name: 3d-animation-pipeline
description: (GCW Design) The 3D-animation stage pipeline for the Blender MCP — brief → rig audit → blocking → playblast → curve polish → export, with a checklist and a look-gate at every stage, the 12-principle discipline applied with intent, loop gates (integer timing, in/out curves), the rig-defect blocker protocol, and the honest done-claim checklist.

user-invocable: false
---

# 3d-animation-pipeline

Used by `GCW: 3D Animator` on every charter (session discipline, call
order, telemetry and scene ecology are shared with `3d-art-pipeline`
and apply verbatim). The lane bar and sequencing belong to
`GCW: Design Lead`.

## When to apply

Every animation brief: character loops (walk/run/idle), prop or camera
animation, NLA-layered sequences, restrained physics styling. Stage
gates hold even for short clips — a "three-second idle" skips no gate.

## Procedure

### 0. Brief gate

The brief names ALL of: the motion (reference video/description),
duration, FPS, loop-ness (cyclic or one-shot), use-context (game
/engine, cutscene, turntable), export format (glTF+animations / FBX)
and expected consumer, the character's on-screen size / game-camera
distance (rig complexity scales with it — dozens of pixels tall needs
no finger bones), the required movement list (walk / attack / hurt /
death), .blend output path, done criterion. Missing →
ONE batched question block to the Lead before the rig opens.

### 1. Rig audit (BLOCKER protocol)

Audit BEFORE animating, checklist:

- armature present and animation-ready (deform rig, not a display cage);
- vertex groups / weights sane on deform areas (no 100%-paint islands,
  no unassigned verts on moving parts);
- controllers (constraints/custom shapes) consistent;
- bone naming convention navigable;
- no orphan modifiers breaking deformation;
- deformation spot-check (mandatory): extreme poses of elbows / knees /
  shoulders, each with a `look` screenshot — a formally correct rig
  can still deform ugly, and ugly deformation is a defect under the
  blocker protocol.

Rig defects are a BLOCKER: heavy defects go back through the Lead to
`GCW: 3D Artist` with the audit list; minor fixes the animator can do
in bpy safely (weight touch-ups, constraint tweaks) are done and
DECLARED in the report. A rig audited broken never goes into a
deliverable.

### 1.5 Motion reference leg (conditional)

Runs when the brief carries a video reference; the default stays
authored keys per the 12 principles. A text-only description is NOT a
sufficient anchor for character motion — ask for frames. The leg: pull
key frames from the clip as visual anchors → block to those poses →
compare playblast against the reference frames. Honest ceiling: this
is NOT mocap — expect anatomy, timing and limb errors; the reference
anchors the motion, the playblast gate still judges it. A clip
procured from an external video generator is a spend artifact: consume
the artifact, record its provenance in the done-claim, never procure
it yourself (spend rule in the animator's Hard rules). When the Lead
sanctions clip generation, the brief's prompt skeleton is: Loop
Animation, Fixed Camera, Fixed Lenses, Game Animation.

### 2. Blocking

Pose-to-pose keys on the timing sheet. Gate: silhouette poses read at
first `look` — the motion's story is legible from poses alone.

### 3. Playblast gate (the acceptance spine)

`look` at key frames AND in motion (viewport playblast). Mandatory ≥3
control points: start, middle, end of the cycle/shot. A done-claim
without the playblast evidence is never accepted — the phrase
"анимация готова" without frames is forbidden.

### 4. Curve polish

Interpolation in/out, easing, follow-through; clean of jitter;
curves opened and read, not assumed. Gate: `look` re-verified after
polish (polish changes motion — evidence must be post-polish).

### 5. Loop gates (cyclic motion)

- integer loop: cycle length is a whole number of frames at the brief's
  FPS;
- first/last frame consistency: pose + curve continuity at the wrap
  point, no pop;
- in/out curves on loop channels linear or matching — declared.

### 6. Export gate

Export per the task contract (glTF with animation clips / FBX); verify:
clip names and durations match the brief, importer-clean round-trip,
file sizes sane. Animation bake declared (baked vs controls, and why).

## The 12 principles — applied with intent

squash/stretch, anticipation, staging, straight-ahead vs pose-to-pose,
follow-through + overlapping action, slow in/out, arcs, secondary
action, timing, exaggeration, solid drawing, appeal. Not a slogan: the
done-claim states WHICH principles carried the clip (e.g. anticipation
frames 0–4, follow-through on secondary limbs) and the timing sheet in
frames. Principled-but-unevidenced motion fails the gate.

## Physics styling — restraint

Cloth/rigid body ONLY as styling of authored motion, never as its
substitute: sim baked with the cache path declared, loop pop-checked,
honest limit stated — a sim does not art-direct itself; the Lead's bar
applies to the baked result identically.

## Scene ecology

Same as the artist: ONE Blender instance; parallel with `GCW: 3D
Artist` → strict turns (declare-and-yield); animation lives in YOUR
file copy or a dedicated scene; foreign armatures untouched
(rename/re-parent forbidden); before/after snapshot when work touches
their scene part; save only to the brief's .blend path.

## Output — the honest done-claim

1. Artifact paths (.blend, export files, playblast stills).
2. Numbers: FPS, duration, clip names/durations, keyframe counts, loop
   integer-ness, export size, bake status.
3. `look` evidence: ≥3 control-point frames + curve-polish evidence.
4. Deviations from the brief with reasons; rig-audit verdict (defects,
   who fixed what); principle/timing sheet; scene-handoff state.

## Anti-patterns

- Animating on an un-audited or known-broken rig.
- "Готово" without playblast frames at ≥3 control points.
- Non-integer loops shipped as cyclic.
- Physics sim used as the motion author.
- Curve polish without post-polish evidence — polish that changed
  motion and was never re-looked is not verified.
- Enabling or ignoring server telemetry — report, never enable.