---
name: skill-authoring
description: (GCW) Discipline for authoring or editing a SKILL.md file. Defines frontmatter, directory contract, body structure (When to apply / Procedure / Output / Anti-patterns), and cross-plugin sharing rules.

user-invocable: false
---

# Skill authoring

Use this skill every time you create or edit a `SKILL.md`. Skills are
the unit of **reusable behaviour** that agents apply by name (e.g.
"Apply `gcw-senior-charter`"). They are tiny by design: one cohesive
procedure per skill.

## When to apply

- Creating a new skill.
- Editing an existing skill's frontmatter or body.
- Renaming or moving a skill.
- Sharing a skill between two or more plugins (vendoring).

## Directory contract

A skill lives at:

```text

plugins/<plugin>/skills/<name>/SKILL.md

```

and MUST exactly match the `name:` field in frontmatter.
The verifier enforces this — mismatched names cause the skill to fail
to load silently in VS Code.

The hub copy of every skill lives at `skills/<name>/SKILL.md`; each
plugin that uses it carries a copy under
`plugins/<plugin>/skills/<name>/SKILL.md`. Every copy must be
**byte-identical** to its carrier: the plugin directory for a plugin's
own skill, the flat file in `skills-canonical/` for a shared skill (see
"Sharing skills between plugins").

### Naming and the `gcw-` prefix

Skill names are kebab-case. The `gcw-` prefix is reserved for names that
denote GCW itself — a skill whose procedure only makes sense against GCW's
own layout or canon (`gcw-senior-charter`, `gcw-team-directory`,
`gcw-skill-creator`); a host-agnostic skill never takes the prefix,
whatever name it collides with — give it a distinct generic name instead.

## Frontmatter contract

```yaml
---
name:                    # MUST match the directory name
description: (GCW) One-line description of when and why to apply the skill.
user-invocable: false    # Skills are never user-invocable
---
```

- `description` — ≤ 1024 chars. Starts with `(GCW)` for GCW skills.

  Begins with **when to apply** ("Discipline for X." / "Standard format
  for Y." / "Procedure for Z."), not what the skill is metaphysically.

## Body structure

Skills follow a standard shape so agents can apply them consistently:

```markdown
# <Skill name>

<1–3 sentence purpose. What does applying this skill change about the
caller's behaviour or output?>

## When to apply

- <condition one>
- <condition two>

## Procedure

1. Step one.
2. Step two.
3. Step three.

## Output

<the artifact this skill yields>

## Anti-patterns  (optional)

- <anti-pattern → correction>
```

### Length budget

A skill should fit in **~200 lines** including the frontmatter. If
you're heading past 300 lines, you're describing a workflow that
should be split into:

- a tiny umbrella skill (the entry point), plus
- multiple atomic skills that the umbrella refers to.

## Sharing skills between plugins

When two or more plugins need the same skill it becomes a shared skill
of the base unit (`gcw-core`). The full procedure is in
`skills-canonical/README.md`:

1. Drop the canonical text at `skills-canonical/<name>.SKILL.md` and add
   `<name>` to `SHARED_SKILLS` in `scripts/sync_shared_skills.py`.
2. List the skill in each consuming `plugin.json` `skills:` array and in
   `plugins/gcw-core/plugin.json`.
3. Run `make sync-shared-skills`: it lands one byte-identical copy in
   every plugin that declares the skill.

The duplication is intentional: each plugin must be installable in
isolation. There is no central skill loader. Only the canonical file is
edited by hand — plugin copies and the hub copy
`skills/<name>/SKILL.md` are generated.

The flat form carries the `SKILL.md` text only. A skill that ships files
next to its `SKILL.md` cannot take it: the engine index refuses a flat
carrier next to directory carriers of one name (`NAME-DUP`). Such a
skill stays outside `SHARED_SKILLS`, and every file of its directory is
held byte-identical across its legs and the hub copy by
`scripts/check_catalog.py`.

When you update a shared skill:

1. Update the canonical file.
2. Run `make sync-shared-skills`.
3. Verify with `make catalog-gate` (also part of `make verify`).

## Wiring rule (wired or marked)

A skill ships **wired or marked**, in the same slice that adds it:

- **Wired** — at least one executor agent body cites the skill by name
  in its operating contract (the `Apply skill` line), so an agent can
  actually reach it.
- **Marked** — the frontmatter declares `user-invocable: true`, so the
  owner calls it from the picker and no agent body is needed.

A skill that is neither is unwired: it sits in the catalog, reachable
only through a description match. A citation of a skill owned by
another plugin is mirrored by the consumer — the consuming plugin lists
the skill in its `plugin.json` `skills:` array.

Shipped skill text carries **no internal-draft pointer and no
machine-specific path** (user or host): a draft never ships, and a path
that names one desk breaks on the next one. Paths stay generic or
harness-relative — `~/.gcw/…` is legal. Both are gated by
`scripts/check_catalog.py` (part of `make verify`). A trust-class glob
over the internal drafts or scratch area is a classification, not a
pointer, and passes that gate — but write the class in words, never the
pattern: the VS Code plugin build validator refuses even the glob form.

## Verifier checks every change must pass

1. `SKILL.md` exists and starts with `---`.
2. `name:` matches directory name exactly.
3. `name:` ≤ 64 chars.
4. `description:` present and ≤ 1024 chars.
5. Each `plugin.json` that lists the skill has a matching folder under

   `plugins/<plugin>/skills/<name>/`.

6. Shipped-text hygiene (`scripts/check_catalog.py`, part of
   `make verify`): no internal-draft or scratch pointer, no
   machine-specific path.

## Anti-patterns

- "I'll put a guide for using my whole plugin in one giant skill." →

  Split it. Skills are atomic. The plugin's `README.md` is the place
  for plugin-level overview.

- "I'll invent a multi-page skill with many H2 sections." → Either

  split it or accept it's actually an instruction (`*.instructions.md`)
  or an ADR.

- "I won't vendor — I'll just reference `skills/...` and rely

  on relative paths." → Plugins must be self-contained.
  Vendor explicitly.

- "I'll name the skill nicely as 'My Cool Skill' in `name:` and put it

  in a folder called `my-cool-skill`." → No. The exact-match rule is
  strict. Pick one canonical kebab-case name and use it everywhere.

- "I'll ship the skill now and cite it from an agent body in some later

  slice." → No. Wired or marked in the same slice: a skill no executor
  cites and the owner cannot call is dead on arrival.

- "I'll cite the internal draft this skill was written from." → No.

  Name the internal artifact without its path (internal artifact —
  never shipped), or cite the published canon. The catalog gate fails
  the build on a draft pointer.

## Output of this skill

A SKILL.md (or set of SKILL.md updates) ready for `make verify` — wired
or marked, and clean of internal-draft pointers and machine paths —
plus plugin.json updates for every consuming plugin, plus byte-identical
mirrors between `skills/` and `plugins/<plugin>/skills/` for shared
skills.
