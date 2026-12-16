---
name: instruction-authoring
description: (GCW) Discipline for authoring or editing a *.instructions.md file. Defines frontmatter (applyTo, description), bilingual policy structure, scoping rules, and how global vs targeted vs per-agent rules differ.

user-invocable: false
---

# Instruction authoring

Use this skill every time you create or edit a file under
`.github/instructions/*.instructions.md`. Instruction files are
**rules that apply by file-glob**, not by explicit application from an
agent body. VS Code injects them into the system prompt for every
matching workspace context.

For the cross-artifact quality standard (unified quality bar,
BAD → GOOD micro-examples, rule-table pattern, pointer registry), see
`docs/en/canon-authoring-template.md`.

## When to apply

- Adding a new global behavioural rule (applies to all agents).
- Adding a scoped rule (applies to certain files or agents).
- Editing an existing instruction file.
- Translating a behavioural pattern observed across multiple agents

  into a single shared rule.

## Frontmatter contract

```yaml
---
applyTo: '**'      # glob; '**' = everywhere
description: One-line rule headline visible in instruction listings
---
```

- **`applyTo`** — required. Use:
  - `'**'` for global rules every agent must follow.
  - A narrow glob like `'src/api/**/*.py'` or `'plugins/gcw-*/agents/*.agent.md'`

    when the rule is scoped to certain files.

  - When unsure, prefer narrower scope and widen later.
- **`description`** — required. One line. Imperative or declarative

  ("Match user language for responses", "Lint findings must be fixed,
  not suppressed"). No marketing.

## Body structure

Instruction files follow this canonical shape:

````markdown
---
applyTo: '...'
description: <one-line rule headline>
---

# <Policy Name>

## Applies to all agents
<!-- OR a scoped equivalent header -->

<1-paragraph statement of the rule and why it exists>

---

## Core rule

---

## When

---

## Examples

**❌ Wrong:**
```

<violating example>

```

**✅ Right:**
```

<compliant example>

```

(For language-agnostic rules: show examples in at least 3 stacks —
e.g. Python + TypeScript + Go — so the rule reads as universal, not
stack-specific.)

---

## Conflict resolution
````

### Bilingual policy

Instructions that already exist in the bilingual EN/RU format keep
that format. New instructions:

- **Default to English-only** for technical/universal rules that don't

  depend on the user's working language.

- **Keep RU + EN** when the rule includes Russian-specific examples,

  team-cultural conventions, or directly addresses the user
  ("обращайся в твоём языке").

- Do not auto-translate every paragraph. Mix English-only sections

  with bilingual headers where useful.

## Scoping rules

| Scope | How to express |
| --- | --- |
| Global (every agent, every file) | `applyTo: '**'` |
| Only when editing agent files | `applyTo: 'plugins/**/agents/*.agent.md'` |
| Only when editing skills | `applyTo: '**/SKILL.md'` |
| Only in a specific plugin | `applyTo: 'plugins/gcw-engineering/**'` |
| Only when editing code in a project subdir | `applyTo: 'src/api/**'` |
| Per-agent intrinsic rule | Don't write an instruction file at all — put the rule in the agent's body. |

### When to NOT write an instruction file

- The rule is intrinsic to **one** agent and not generalisable → put it

  in that agent's body, in `## Hard rules`.

- The rule is about **shape of output** of a specific skill → put it

  in the skill's `## Output` section.

- The rule is a **one-off project convention** that doesn't affect agent

  behaviour → put it in `README.md` or a dedicated project doc.

## Same-name instruction and skill pairs

Five names exist twice on purpose — a **rule** and the **procedure** that
applies it: `architectural-committee`, `instruction-authoring`,
`ml-methodology-committee`, `report-forms`, `specialist-feedback`. The
`*.instructions.md` file is the rule: injected by `applyTo:`, it states
what must hold and why. The `SKILL.md` of the same name is the procedure:
applied by name, it is the step-by-step run of that rule. When editing
one, check the other — a change in obligation goes to the rule, a change
in steps goes to the skill; the skill restates no obligation and the rule
carries no step-by-step.

## Cross-language example rule

When writing a rule about tools, languages, or stacks, show examples
from **at least three different stacks** (Python + TypeScript + Go,
or Java + Rust + Ruby, etc.). The rule must read as universal, not as
a Python-only convention written for hidden generality. The
`lint-and-validate.instructions.md` policy demonstrates this — it
covers ~20 stacks explicitly.

## Wiring rule (wired or marked)

An instruction is **wired** by its `applyTo:` glob: the harness injects
the rule into every context the glob matches. Write the glob for the
files where the rule must act — a glob that matches nothing ships a rule
no agent ever sees, and `applyTo: '**'` ships it to every agent. When
the rule needs a procedure, the same-name skill carries it and follows
the skill rule (wired by a citation in an executor agent body, or
marked `user-invocable: true` — see `skill-authoring`).

Shipped instruction text carries **no internal-draft pointer and no
machine-specific path** (user or host): a draft never ships, and a path
that names one desk breaks on the next one. Paths stay generic or
harness-relative — `~/.gcw/…` is legal. Both are gated by
`scripts/check_catalog.py` (part of `make verify`) over `instructions/`
and `.github/instructions/`. A trust-class glob over the internal drafts
or scratch area is a classification, not a pointer, and passes that
gate — but write the class in words, never the pattern: the VS Code
plugin build validator refuses even the glob form.

## Verifier checks every change must pass

1. Frontmatter starts with `---` and parses.
2. `applyTo:` field present.
3. `description:` field present.
4. File is named `.instructions.md` (the verifier picks them up

   by this suffix).

5. Shipped-text hygiene (`scripts/check_catalog.py`, part of
   `make verify`): no internal-draft or scratch pointer, no
   machine-specific path.

## Anti-patterns

- "I'll put behavioural rules inside `README.md`." → No. README is for

  humans browsing the repo. Behavioural rules need `applyTo:` so
  Copilot loads them into context.

- "I'll write a 50-line instruction with only Python examples and call

  it universal." → No. A universal rule needs proof in multiple stacks
  inside the file itself.

- "I'll set `applyTo: '**'` for a rule that's actually project-local."

  → No. Narrow scoping prevents pollution of unrelated workspaces.

- "I'll create one instruction file per agent." → No. That belongs in

  the agent body. Instructions are for **cross-agent** rules.

- "I'll fix anglicisms in agent responses by tightening the

  instruction-authoring convention." → No. The convention regulates
  **file authoring** (instruction prose EN, templates user-language,
  no bilingual headings). Anglicisms in agent **runtime responses**
  (L1 density, L3 English-as-Russian-noun) are a separate debt layer —
  response-style debt, not convention debt. Fix them in
  `response-style.instructions.md` (the L1–L7 pre-flight gate and the
  anglicism blacklist) and in the agent's own `## Hard rules` /
  `## Pre-flight language gate` section, not by rewriting the
  convention. Confusing the two layers was the trap Tech Lead hit on
  e2e phase 2a (2026-07-27): the convention was already green
  (convention-structural 3/3 pass) while L1/L3 still failed in live
  responses. The convention is structural; response-style is runtime.

- "I'll cite the internal draft this rule was derived from." → No. A

  draft is never shipped: name the internal artifact without its path
  (internal artifact — never shipped), or cite the published canon. The
  catalog gate fails the build on a draft pointer.

## Output of this skill

A `*.instructions.md` file ready for `make verify`, with valid
frontmatter, an `applyTo:` glob that reaches the files it governs, no
internal-draft pointer or machine path, proper scoping, and (where
applicable) cross-stack examples that prove universality.
