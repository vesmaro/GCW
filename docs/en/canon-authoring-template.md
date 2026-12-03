# Canon authoring template

This document is the **unified authoring standard for GCW canon artefacts**:
instructions, skills, structured rule tables, prompts, and ADRs. For each
artefact type it fixes the required fields, the body skeleton, the quality
bar, the common defects (with BAD → GOOD micro-examples), and the pointer to
the authoritative skill or file. Agent files (`*.agent.md`) are out of scope
here — `agent-authoring` owns them; the pointer table in this document
connects the two.

Project policy, 2026-09-15: instructions, skills, rules and prompts are a
niche of their own — their formatting is the Agent Architect's call, held to
a quality standard of their own rather than to the general prose style. This
document IS those standards,
stated once so every artefact type stops carrying its own ad-hoc style notes.

The patterns in this document are not new conventions. Each is extracted from
an existing GCW artefact that already passes review; the document names the
exemplar so the pattern stays traceable.

## Scope — what is canon

| Artefact | File format | Lives in | Authoritative contract |
| --- | --- | --- | --- |
| Instruction | `.github/instructions/*.instructions.md` | repo root `.github/` | skill `instruction-authoring` + `instruction-authoring.instructions.md` |
| Skill | `plugins/<p>/skills/<name>/SKILL.md` | per plugin (+ canonical copies) | skill `skill-authoring` |
| Agent | `plugins/<p>/agents/*.agent.md` | per plugin | skill `agent-authoring` (pointer only, see below) |
| Prompt | `plugins/<p>/prompts/<name>.prompt.md` | per plugin | this document (§ Prompts) |
| Rule table | section inside an instruction or skill body | varies | this document (§ Rule tables); the rule+reason discipline lives on in `scripts/check_memory_handoff.py` allowlists |
| ADR | `docs/en/adr/NNNN-*.md` | docs tree | skill `adr-writer` |

## Universal quality bar

Every canon artefact, regardless of type, is held to the owner's four
principles: **technical, professional, clear, terminology without excess.**

1. **Technical** — the artefact states a contract (fields, sections,
   verifier checks), not an opinion. If a statement cannot fail, it does not
   belong in canon.
2. **Professional** — no marketing, no filler ("this skill is awesome at…"),
   no apologia. Write what the artefact decides, what it produces, when to
   route elsewhere.
3. **Clear** — one idea per section; a reader who has never seen the file
   type before can apply it without asking.
4. **Terminology without excess** — every term is either defined at first
   use or resolves from context. Never introduce a second name for a concept
   that already has one in the repo.

The **jargon-resolves-from-context test**: for every term of art in the
artefact, one of the following must hold — (a) the artefact defines it at
first use, (b) the term is a repo-canonical identifier the verifier knows
(`tool_profile`, `applyTo`, `user-invocable`), or (c) the meaning is
unambiguous from the sentence it appears in. A term that needs its own
side-document to parse is a defect: expand it or drop it.

## Universal hard rules (all artefact types)

These live in `instruction-authoring.instructions.md` and apply across
instruction, skill, agent, and prompt prose; they are referenced here, not
restated:

1. **Normative prose is English-only** (project policy, 2026-09-15);
   fill-in template blocks that agents copy into user-facing responses are
   the one exception and carry a language-labelled heading.
2. **Canon describes behavior, not product versions** — capability gates are
   probed in the environment, never pinned to release numbers (Rule 7).
3. **No bilingual headings** — pick one language per heading.
4. **Every artefact must pass its verifier checks** (§ Scope table) before
   the slice is declared done.

---

## Instructions (`*.instructions.md`)

### (a) Required fields

| Field | Requirement |
| --- | --- |
| `applyTo` | required; `'**'` for global rules, narrow glob for scoped ones; prefer narrower, widen later |
| `description` | required; one line, imperative or declarative headline, no marketing |

Filename suffix `.instructions.md` is what the verifier keys on — a rule
file with any other suffix is invisible to the runtime.

### (b) Body skeleton

```markdown
# <Title> Policy
## Applies to all agents            — or a scoped equivalent; 1 paragraph of why
## Core rule                        — the rule itself, numbered if composite
## When                             — triggers; and the explicit NOT-triggers
## Examples                         — ❌ Wrong / ✅ Right pairs
## Conflict resolution              — which rule wins when two collide
```

### (c) Quality bar

The pattern to imitate is **rule formatting** from
`response-style.instructions.md`: numbered core rules, each normative
sentence standalone, and every Wrong example paired with a Right example of
the *same content* so the reader sees that only the form changed. Rules
about tools or stacks prove universality with examples from **at least three
stacks** (Python + TypeScript + Go), never one.

### (d) Common defects

**BAD** — bilingual heading, version gate, single-stack example:

```markdown
## Когда созывать / When to convene
Convene when architectural (added in v0.10.0). Пример: только Python-сервисы.
```

**GOOD** — single-language heading, behavior-first, no version pin:

```markdown
## When to convene
Convene when a proposal is architectural — it changes system shape,
runtime stack, data model, or security boundary.
```

### (e) Authoritative pointers

Skill `instruction-authoring` (frontmatter contract, scoping table, verifier
checks, anti-patterns) and the rules of
`instruction-authoring.instructions.md` (language layers, Rule 7). This
document does not restate them.

## Skills (`SKILL.md`)

### (a) Required fields

| Field | Requirement |
| --- | --- |
| `name` | required; must exactly match the directory name; ≤ 64 chars |
| `description` | required; `(GCW)` prefix; starts with **when to apply** ("Discipline for X.", "Procedure for Y."); ≤ 1024 chars |
| `user-invocable` | `false`; skills are never user-invocable |

### (b) Body skeleton

```markdown
# <Skill name>
<purpose>            — 1–3 sentences: what applying this changes
## When to apply     — trigger list
## Procedure         — numbered steps
## Output            — what the caller gets back
## Anti-patterns     — optional; quoted rationalizations refuted
```

### (c) Quality bar

Skills are atomic: **one cohesive procedure per skill, ~200 lines
including frontmatter**; past 300 lines, split into an umbrella plus atomic
skills. The protocol-grade exemplar is `team-workflow-protocol`: it opens
with a **This IS / This is NOT** contrast (what the protocol is, and the
three misreadings of it), then routes by **situation table** (`Situation |
Route to | Why`). Use that shape when a skill defines a multi-party
workflow; use plain numbered steps when it is a single procedure.

### (d) Common defects

**BAD** — a skill that describes what it is, not when to apply it:

```yaml
description: The skill is about task decomposition philosophy and best practices.
```

**GOOD** — when-to-apply first, `(GCW)` prefix, bounded:

```yaml
description: (GCW) Procedure for cutting a feature request into assignable tasks with acceptance criteria and size estimates.
```

### (e) Authoritative pointers

Skill `skill-authoring` (directory contract, length budget, sharing and
vendoring rules, verifier checks). Shared-skill mechanics live in
`skills-canonical/README.md`.

## Agents (`*.agent.md`) — pointer

`agent-authoring` owns the full contract: frontmatter fields and forbidden
fields, `model_tier` / `tool_profile` decision trees, senior vs worker body
skeletons, the English-only body rule, the environment-specific-paths
four-part requirement (probe / enhanced / baseline / fallback-with-disclosure),
and the verifier checks. Two GCW-specific additions this document contributes
to every agent author: behavioural contracts follow the **charter
discipline** of `gcw-senior-charter` (numbered behavioural sections, an
explicit override statement where the agent deviates from a global cap, and
a "never ask about" list beside every "ask about" list), and **anti-patterns
are written as quoted rationalizations** ("I'll reference a subagent by its
filename slug — it's shorter.") each followed by the reason it fails.

## Rule tables (tag-contract style)

When a rule is enumerable — a whitelist, a tag contract, a routing matrix —
write it as a table, never as a prose paragraph. The style originated in the
memory-operations canon, which moved to the Vesma integration pack
(`vesma integration setup`); the same rule+reason discipline lives on in the
closed allowlists of `scripts/check_memory_handoff.py`.

### (a) Shape

```markdown
## <N>. <Contract name> — required composition
<1-paragraph statement of what the contract governs and why it exists>
### Required elements      — table: Element | Format | Cardinality | Purpose
### Enumeration/whitelist  — table: Value | When to use
### Backward compatibility — prose: what legacy data is accepted, what to stop creating
### Optional elements      — table: Element | Format | Purpose
<enforcement statement>    — what happens on unknown/invalid values
```

### (b) Quality bar

Every table row carries **format, cardinality (for required), and purpose**
— a whitelist row that names the value but not when to use it forces every
reader to guess. Alias and deprecation semantics are stated as behavior
("accepted for reading; do not create new ones"), per Rule 7. The table ends
with the rejection statement so the strict-mode behavior is explicit.

### (c) Common defects

**BAD** — enumeration as prose, no cardinality:

```markdown
Tags must be valid. The project and agent tags are required, and you should
also have at least one vesma tag. Other tags can sometimes be added too.
```

**GOOD** — table with format, cardinality, purpose:

| Tag | Format | Cardinality | Purpose |
| --- | --- | --- | --- |
| `project:{slug}` | `[a-z0-9]` + `[a-z0-9\-_]*` | exactly 1 | Binds entry to a codebase |
| `vesma:<subtype>` | see whitelist | at least 1 | Cognitive category |

### (d) Authoritative pointer

The original reference implementation (the retired memory-operations
instruction, § 3) moved to the Vesma integration pack; copy its table
grammar (columns, compatibility subsection, rejection statement), not its
content — for the same rule+reason shape in-repo, see the closed
allowlists in `scripts/check_memory_handoff.py`.

## Prompts (`*.prompt.md`)

Prompts are the `/gcw-*` user-invoked workflow entry points. They had **no
authoring guide** before this subsection; this is the seed contract.

### (a) File contract

| Rule | Value |
| --- | --- |
| Location | `plugins/<p>/prompts/<name>.prompt.md` |
| Name | the file stem IS the slash command (`gcw-tasks.prompt.md` → `/gcw-tasks`) |
| Manifest | if the owning `plugin.json` declares a `prompts:` array, the stem is listed in it (optional — the installer copies every `*.prompt.md` by glob; today only 1 of 9 prompt-bearing plugins declares the key) |
| Install | the installer copies every `*.prompt.md` of a plugin on install |

### (b) Body skeleton

```markdown
# /<command-name>
<purpose>            — 1–2 sentences: what workflow this starts
<argument router>    — optional; bulleted map of argument → operation
<Steps> or <Output>  — numbered expectations
<routing line>       — which agent receives the parsed command
```

Prompts **route, they do not teach**. The current corpus is 10–17 lines per
prompt; a prompt that grows past ~25 lines is describing a skill — move the
procedure into a skill and leave the entry point.

### (c) Argument-hint usage

Argument syntax (convention established by this document): square brackets
mark optional parts, angle brackets mark fill-in placeholders, `|` separates
alternatives, quoted strings mark free-text values. State the router (which
agent or mode each argument maps to) directly under the H1, one bullet per
invocation shape — `gcw-tasks.prompt.md` is the reference for the router
shape, `gcw-research.prompt.md` for the simple steps shape.

### (d) Placeholder hygiene and the corruption class (issue #78)

Prompt files are edited as prose, so their argument examples rot like any
copy-pasted text. The known corruption class: **argument examples losing
their placeholder values**, leaving silent gaps plus a non-ASCII artifact —
the actual defect in `gcw-tasks.prompt.md` (issue #78, fix rides the next
prompt-file touch):

**BAD** (actual, from issue #78 — arguments stripped, UTF-8 ellipsis):

```markdown
- `/gcw-tasks create  "" owner= acceptance="<…>" size= priority=` → add a task
```

**GOOD** — every placeholder visible, self-describing, ASCII:

```markdown
- `/gcw-tasks create "<title>" owner=<slug> acceptance="<criteria>" size=<s|m|l> priority=<P0|P1|P2|P3>` → add a task
```

Rules:

1. Every placeholder is a visible token (`<slug>`, `"<title>"`) — never a
   bare gap a reader must reconstruct.
2. Placeholders are self-describing: the token names what goes there.
3. Alternatives use `|` inside the brackets, never a free-form ellipsis.
4. After editing any prompt, re-read the argument examples byte-level:
   stripped arguments and mojibake (`<…>`, `M-bM-^@M-&`) are the defect
   signature of this class.

### (e) Authoritative pointer

`docs/en/prompts-vs-skills.md` — when a prompt is the right layer at all
(decision tree: user-visible command shortcut → prompt; reusable logic →
skill; role with tools → agent; always-on constraint → instruction).

## ADRs

Short section; the full format is owned by the `adr-writer` skill
(Michael Nygard's lightweight template).

- Location: `docs/en/adr/NNNN-short-title.md`, zero-padded sequential ID;
  imperative title ("Do X", not "Consideration of X").
- Skeleton: Status/Date/Deciders → Context (forces, 1–3 paragraphs) →
  **Decision (stated affirmatively — "We will use X")** → Consequences
  (positive, negative, neutral — honest about the negative) → Alternatives
  considered (each with the reason rejected) → References.
- Quality bar: a reader five years later must learn **why**, not just what;
  if the Consequences section has no negative entry, it has not been written
  honestly.
- Defect to avoid: a decision recorded as a wish ("we might consider a
  queue at some point") — an ADR records a decision made, or it is a note,
  not an ADR.

## Pattern vocabulary — which exemplar to imitate

| Pattern | Exemplar | Use when |
| --- | --- | --- |
| Charter discipline | `gcw-senior-charter` | behavioural contracts with override semantics (a global cap this role explicitly exceeds) |
| Tag-contract tables | the Vesma pack tag contract (§ § 3 of its memory-operations canon) | enumerable rule sets: whitelists, tag contracts, matrices |
| Protocol shape | `team-workflow-protocol` | multi-party workflows: This IS / This is NOT contrast, situation→route tables, mandatory-vs-optional asymmetric pairing |
| Rule formatting | `response-style.instructions.md` | numbered core rules; ❌/✅ pairs with identical content; loanword Use-X/Not-X tables |
| Anti-pattern rationalization | `agent-authoring` | defects written as the author's quoted excuse + why it fails |
| Layered language split | `instruction-authoring.instructions.md` | separating normative prose from fill-in template blocks |
| Capability-conditional body | `gcw-agent-behavior.instructions.md` §2a | any rule that depends on an environment accelerator (probe / prefer / baseline / fallback) |

## Pre-commit checklist

1. Required fields present (per the artefact's table above); verifier
   contract for the artefact type passes (`make verify`).
2. Body skeleton matches the canonical section order for the type.
3. Quality bar: jargon test passes; no marketing; no second name for an
   existing concept; examples prove universality where the rule is
   universal.
4. Universal hard rules hold: English-only prose (template blocks the one
   labelled exception), behavior-not-versions, no bilingual headings.
5. BAD → GOOD self-check: for every rule you added, could a reader
   reconstruct the wrong version and see why yours is right? If not, add the
   pair.
6. Markdown lint green for every touched file (`make lint-docs`), and the
   fixer is a fixpoint (`scripts/fix-markdown.py --dry-run .` proposes zero
   changes).
7. Wiring: the artefact is reachable from the § Scope table's authoritative
   contract (skill updated in the same slice if a new artefact type was
   added).