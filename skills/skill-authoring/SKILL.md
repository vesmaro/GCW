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

and ``MUST exactly match the`name:` field in frontmatter.
The verifier enforces this — mismatched names cause the skill to fail
to load silently in VS Code.

The canonical copy of every skill lives at `skills/<name>/SKILL.md`;
each plugin that uses it carries a copy under
`plugins/<plugin>/skills/<name>/SKILL.md`. The copies must be
**byte-identical** to the canonical.

### Naming and the `gcw-` prefix

Skill names are kebab-case. The `gcw-` prefix is reserved for names that
denote GCW itself — a skill whose procedure only makes sense against GCW's
own layout or canon (`gcw-senior-charter`, `gcw-team-directory`,
`gcw-skill-creator`); a host-agnostic skill never takes the prefix,
whatever name it collides with — give it a distinct generic name instead.

## Frontmatter contract

```yaml

---

# Overview

name:                    # MUST match the directory name
description: (GCW) One-line description of when and why to apply the skill.

## user-invocable: false                # Skills are never user-invocable

```

- `description`— ≤ 1024 chars. Starts with`(GCW)` for GCW skills.

  Begins with **when to apply** ("Discipline for X." / "Standard format
  for Y." / "Procedure for Z."), not what the skill is metaphysically.

## Body structure

Skills follow a standard shape so agents can apply them consistently:

```markdown

#

<1–3 sentence purpose. What does applying this skill change about the
caller's behaviour or output?>

## When to apply

## -

-

## Procedure

1. Step one.
2. Step two.
3. Step three.

## Output

## Anti-patterns  (optional)

## -

```

### Length budget

A skill should fit in **~200 lines** including the frontmatter. If
you're heading past 300 lines, you're describing a workflow that
should be split into:

- a tiny umbrella skill (the entry point), plus
- multiple atomic skills that the umbrella refers to.

## Sharing skills between plugins

When two or more plugins need the same skill:

1. Place the canonical copy at `skills/<name>/SKILL.md`.
2. Vendor a byte-identical copy into each consuming plugin under

   `plugins/<plugin>/skills/<name>/`.

1. List the skill in each consuming `plugin.json` `skills:` array.

The duplication is intentional: each plugin must be installable in
isolation. There is no central skill loader.

When you update a shared skill:

1. Update the canonical copy first.
2. Mirror to every vendored copy in one batch.
3. Verify with `diff skills/<name>/SKILL.md plugins/<plugin>/skills/<name>/SKILL.md`

   for every consumer.

## Verifier checks every change must pass

1. `SKILL.md`exists and starts with`---`.
2. `name:` matches directory name exactly.
3. `name:` ≤ 64 chars.
4. `description:` present and ≤ 1024 chars.
5. Each `plugin.json` that lists the skill has a matching folder under

   `plugins/<plugin>/skills/<name>/`.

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

## Output of this skill

A SKILL.md (or set of SKILL.md updates) ready for `make verify`, plus
plugin.json updates for every consuming plugin, plus byte-identical
mirrors between `skills/` and `plugins/<plugin>/skills/` for shared
skills.
