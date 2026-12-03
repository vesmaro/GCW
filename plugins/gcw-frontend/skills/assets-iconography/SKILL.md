---
name: assets-iconography
description: (GCW Frontend) Plan a surface's positive asset system — icon library decision, font pairing method, imagery and licensing routes, and the AI-generated-asset boundary — as an "Asset plan" fragment appended to design-blueprint §5 Style Foundations.

user-invocable: false
---

# assets-iconography

Used by `GCW: UI/UX Designer` when a `design-blueprint` needs an asset
plan, and by `GCW: Senior Frontend Developer` when consuming one. Companion
to `ui-visual-review` — the blacklist says what not to draw; this skill says
what to draw with. GCW-original, no external distillation.

## When to apply

- Authoring or reviewing a `design-blueprint` §5 Style Foundations.
- A brief names "icons / fonts / imagery" but no asset system exists yet.

## 1. Iconography — one library per project

One icon library per surface, per project — mixing sets is a consistency
defect, same class as mixing font families. Choose once at blueprint time.

- **Lucide** (ISC) — default; product UI, dashboards, small icons beside text.
- **Phosphor** (MIT) — when filled/duotone accents must come from the same family.
- **Tabler** (MIT) — niche domains (finance, logistics, medical) needing coverage.
- **Heroicons** (MIT) — Tailwind stacks wanting first-party alignment.

### Icon rendering rules

1. **Consistency**: one stroke width and one optical style per size class
   across the surface; a project-wide value (e.g. 1.75) may replace the
   set default, never per-component drift.
2. **Pixel grid**: 24px viewBox; sizes 16/20/24/32 (half-steps) —
   arbitrary sub-pixel sizes blur strokes.
3. **currentColor**: icon color inherits the text token of its context
   (`design-tokens` semantic roles); a separate icon color token only if
   the icon genuinely diverges from its label.
4. **No emoji as icons** — gated by `ui-visual-review` (§Anti-slop
   blacklist), not restated here. When a semantic gap tempts an emoji,
   the counter-move is, in order: a close glyph in the chosen set, a
   hand-drawn inline SVG in the same stroke style, or a text label.
5. **Sizing / accessibility**: an icon is *decorative* (next to a visible
   label → `aria-hidden="true"`, no title) or *meaningful* (only carrier
   of meaning → `role="img"` + accessible name, or not icon-only). Icon-
   only buttons need an accessible name and a ≥24×24px target (WCAG
   2.5.8); meaningful icon contrast ≥3:1 (WCAG 1.4.11).
6. **Inline-SVG handoff for static builds**: static HTML/no-build surfaces
   inline the SVG path — no icon font, no runtime fetch; `<symbol>` sprite
   sheets when reuse > 3. Component builds use tree-shaken imports; the
   blueprint declares which.

## 2. Font pairing — method, not catalog

Decide rather than reach for a favorite — the `ui-visual-review` blacklist
names the default-serif tells (not restated here). Method:

1. **Mood → role words**: from the blueprint's Atmosphere (§3), write
   three adjectives for the type's *voice* (e.g. "competent, warm,
   plain-spoken"). Type expresses the mood, never argues for it.
2. **Pair selection**: start from the family that carries the mood in
   its *text* weight — the face most read matters more than the display
   face. Add a display face only for a genuine second register; **max 2
   families** (canon 5, `ui-visual-review`). A superfamily counts as one.
3. **Weights discipline**: prefer **variable fonts** — one file covering
   the needed axes. Load named instances, not the full axis range: every
   added weight is render weight and FOUT risk. Ship the body weight and
   the emphasis weight; nothing more without a named use.
4. **Numeric data**: any numeral-bearing surface (prices, tables,
   receipts) sets `font-variant-numeric: tabular-nums` on the numeral
   role — proportional figures jitter in columns. If the UI face lacks a
   good numeral set, add a numerically-stable companion. Token:
   `type.numeral` (`design-tokens`).
5. **Delivery tradeoff**: **self-hosted woff2** is the default — no
   third-party request, full cache control, no vendor beacon; costs
   hosting and subsetting discipline. **CDN `<link>`** (e.g. Google
   Fonts) is acceptable for prototypes and one-pagers; it costs a
   third-party request, a privacy surface, flash risk — if CDN, use
   `preconnect` + `display=swap`, pick weights exactly. Either way,
   declare a metric-compatible fallback stack.
6. **License note**: ship only **OFL** (SIL Open Font License) families
   (Apache also fine); record family + license in the blueprint's
   provenance. Personal-use-only faces never ship.

## 3. Imagery

### Free-license sources and their terms

| Source | License specifics | What NOT to do (per terms) |
|---|---|---|
| Unsplash | free commercial, no attribution required | No unaltered-copy resale; no competing stock compilation; no mass-download automation |
| Pexels | free commercial, no attribution required | No unaltered resale, no stock compilation, no bulk scraping |
| Openverse (aggregator) | varies per source | Never take the aggregator default as the license — read and record each image's license |
| Pixabay | Pixabay Content License | No redistribution as stock; model/property releases not guaranteed |

Attribution is optional, but **record source URL + license at capture
time** in the licensing table (§5) — free does not mean untraceable.

### Deliberate decoration — SVG/CSS instead of banned blobs

The blacklist bans decorative gradient blobs. Positive counterparts are
*decisions* recorded in the blueprint, not ambient defaults:

- **Hand-authored inline SVG** — geometric composition (grids, arcs,
  patterns) echoing the product's own geometry; crisp at any DPI. If it
  can be drawn with primitives, draw it.
- **CSS-native decoration** — layered backgrounds, dot grids, gradients —
  bound to spacing/radius tokens (`design-tokens`), so decoration
  inherits theme changes.
- **Texture through structure** — hairline rules, borders, aligned
  baselines; the surface is carried by typesetting, not paint.

### Data as decoration

The strongest asset a data product has is its own data. The
`design-diagnostic` run C (Ledgerly) proved the pattern: the hero visual
is a real itemized receipt — the product's actual output — set
beautifully; zero photographic imagery. Direction:
`docs/references/design-diagnostic-2026-09-30/blueprint.md`.

- Anchor the visual on a **realistic-but-generic data artifact**:
  receipt, chart, sparkline, speccard, terminal readout.
- **Legible for real**: actual values, real density — a blurred fake
  blob fails the "the design is the product demo" test.
- Numbers follow §2.4; token-styled, in the layout grid — a component,
  not a pasted image, so it themes and localizes.

### No imagery is a choice

Typographic restraint is a route; state it explicitly ("imagery: none —
typographic restraint, rationale: …") so `ui-visual-review` reads it as
a decision, not an omission.

## 4. AI-generated assets — the boundary

**Default: no generated raster assets in product UI.** License variance
(no unified license, contested model terms — a per-image tracing tax)
and incoherence risk (generated sets drift in style and perspective —
the genericness `ui-visual-review` flags).

### When generation is justified

Only a **hero illustration** (single focal artwork), when hand-authoring
cannot reach the needed quality. All conditions mandatory:

1. **Per-project license check** — the generator's terms for *this*
   deployment (commercial, geographic) verified in writing before the
   asset is made; free vendor tiers are often non-commercial (e.g.
   Recraft free-plan output is not licensed for commercial use).
2. **Provenance + license record** — tool, model, prompt, date, rights
   line, decision owner. No provenance line, no asset in the blueprint.
3. The hero stays inside the boldness budget (canon 11): one memorable
   element, nothing competing.

**Research reference**: `docs/references/design-tools-research-2026-09-30/TL-SUMMARY.md`
(generation cutline, license watch-list; checked 2026-09-30; this boundary outranks it).

## 5. Output shape — the "Asset plan" fragment

An appendix to `design-blueprint` §5 Style Foundations, after the token
tables. Named sections, in order:

```yaml
asset_plan:
  icon_set_decision:              # exactly one library per project
    library: "Lucide (ISC)"
    why: <1-3 lines from the brief's reading>
    sizes: [16, 20, 24]           # from the icon grid
    stroke: 2                     # one value project-wide
    delivery: inline-SVG (static) | tree-shaken import (component)
  font_decision:                  # method output, ≤2 families
    ui_face: "<family> (<license>)"
    display_face: "<family> | none"
    weights_loaded: [400, 700]    # named instances, not full range
    numerals: tabular-nums (type.numeral token)
    delivery: self-hosted woff2 (default) | CDN preconnect + display=swap
  imagery_routes:                 # each route is a recordable decision
    - { route: "none — typographic restraint", why: <rationale> }
    - { route: "data-as-decoration — <artifact>", why: <rationale> }
    - { route: "hand-authored inline SVG — <what>", why: <rationale> }
  licensing:                      # only assets actually planned
    - { asset: ..., source: ..., license: ..., provenance: "url + date" }
```

Routes and decisions live here; values live in the token tables.
`ui-visual-review` reads the fragment as the "what was decided" side of
asset findings. The worked micro-example below is the diagnostic run C
(Ledgerly) fragment.

```yaml
asset_plan:
  icon_set_decision:
    library: "Lucide (ISC)"
    why: "thin constant-stroke line icons read as ledger pen strokes
          beside dense numeric data"
    sizes: [16, 20]
    stroke: 1.75
    delivery: inline-SVG (per BRIEF: static, no framework)
  font_decision:
    ui_face: "IBM Plex Mono (OFL-1.1)"   # numerals-first product voice
    display_face: "Bricolage Grotesque (OFL-1.1)"
    weights_loaded: [500, 700]
    numerals: tabular-nums (type.numeral, Plex Mono)
    delivery: Google Fonts CDN, preconnect + display=swap
  imagery_routes:
    - { route: "data-as-decoration — itemized hero receipt",
        why: "the value proposition is legibility of numbers; the
              receipt IS the product demo; zero stock imagery" }
    - { route: "hand-authored SVG — hairline ledger rules",
        why: "echoes the receipt geometry; token-driven, theme-safe" }
    - { route: "none — typographic restraint elsewhere",
        why: "one memorable exhibit (canon 11)" }
  licensing:
    - { asset: "icon set", source: "lucide.dev", license: "ISC" }
    - { asset: "both font families", source: "github.com/IBM/plex, Google Fonts",
        license: "OFL-1.1" }
```

## Procedure

1. Read the blueprint's Atmosphere (§3) — mood words feed the font method
   and the imagery routes.
2. Decide icon library (one per project) + size class + stroke + delivery;
   run the font method (§2), answering the numeral question.
3. Decide imagery routes (§3); state "none" explicitly as a choice. If
   generation enters the plan, run the §4 gate (license check, provenance).
4. Emit the Asset plan (§5); provenance tags follow §13's category scheme.

## Anti-patterns

- Two icon libraries on one surface "because one glyph was missing" — pick
  the wider library or hand-draw one consistent glyph.
- Emoji filling an icon gap — replaced per §1.4.
- A catalog pick ("dashboard → Inter") where the method demanded a decision;
  the slop-if-default judgment belongs to `ui-visual-review`.
- Decorative blobs replaced by decorative *generated* art — the ban is on
  contentless decoration, whatever drew it.
- Free-license rows without provenance; an Asset plan longer than the
  token tables it appends to.

## References

| Tool / source | License | Role | Where |
|---|---|---|---|
| Lucide | ISC | default icon set, 24px grid, currentColor | lucide.dev |
| Phosphor Icons | MIT | multi-weight icon alternative | phosphoricons.com |
| Tabler Icons | MIT | widest-coverage icon alternative | tabler.io/icons |
| Heroicons | MIT | Tailwind-first icon alternative | heroicons.com |
| SIL OFL-1.1 | license | gate for shipped font families | openfontlicense.org |
| Google Fonts | delivery | CDN route; faces OFL/Apache unless noted | fonts.google.com |
| IBM Plex / Bricolage Grotesque | OFL-1.1 | example UI/display faces | github.com/IBM/plex, Google Fonts |
| Unsplash | Unsplash License | photo source | unsplash.com/license |
| Pexels | Pexels License | photo source | pexels.com/license |
| Openverse | per-image | license-aware aggregator | openverse.org |
| Pixabay | Content License | photo/illustration source | pixabay.com/service/license-summary/ |
| Recraft | cautionary | free-plan output not commercial (§4) | recraft.ai |

Link-or-license level only — no content was distilled from any of these
(hence no "Distilled from" line). Research brief (this repo, checked
2026-09-30): `docs/references/design-tools-research-2026-09-30/TL-SUMMARY.md`.
MIT license texts of the distilled GCW skills cross-referenced here (not
this skill's sources): `docs/en/third-party-credits.md`.