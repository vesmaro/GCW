---
name: agent-authoring
description: (GCW) Discipline for authoring or editing a *.agent.md file. Defines frontmatter contract, body structure (English-only prose per project policy), model-tier and tool-profile selection, and the verifier checks every change must pass.

user-invocable: false
---

# Agent authoring

Use this skill every time you create or edit a `*.agent.md` file. It
encodes the contract that VS Code Copilot custom agents and the GCW
verifier expect. A single missing field will cause the agent to **fail
silently** in the picker.

For the cross-artifact quality standard this skill plugs into (charter
discipline, anti-pattern rationalization pattern, universal quality
bar), see `docs/en/canon-authoring-template.md`.

## When to apply

- Creating a new agent (senior or worker).
- Editing an existing agent's frontmatter or body.
- Renaming or moving an agent file.
- Auditing the agent surface.

## Frontmatter contract

```yaml

---

# Overview

name: "GCW: Senior X"               # seniors: quoted "GCW: Title Case"
                                    # workers: plain kebab-case == filename stem
description: (GCW) One-line domain summary visible in the picker and listings.

argument-hint: "[arg | mode | ...]" # OPTIONAL but recommended for seniors with modes
model_tier: strong # flagship | strong | fast | cheap

tool_profile: senior-architect      # one of the names in tool-profiles.yaml
tools: ['file', 'search', 'agent']  # OPTIONAL — overrides tool_profile when present
agents: ['cr-specialist-reviewer', 'GCW: Tech Lead']  # OPTIONAL — orchestrator only; entries are the target's exact name: values; requires 'agent' in tools
model: ['Claude X (copilot)']       # OPTIONAL — explicit pin; overrides model_tier

## user-invocable: true                # true for seniors, false for workers

```

### Field rules

- **`name`** — first line the user sees in the agent picker.
  - Seniors: `"GCW: "` (quoted, capitalised after the colon).
  - Workers: plain kebab-case matching the filename stem (e.g.
    `cr-specialist-reviewer.agent.md`→`name: cr-specialist-reviewer`).
  - No exception: a worker that has an A2A card (`a2a/agents/*.json`)
    keeps the bare kebab-case `name:` too — the card carries its own
    display name, and an `agents:` allowlist entry must equal `name:`.

- **`description`** — single line, starts with`(GCW)` for GCW agents, ends

  with a period. ≤ 1024 chars. No multi-line, no Markdown formatting.

- **`argument-hint`** — only for seniors that take structured args.

 Quoted, brackets indicate placeholders, `|` separates alternatives.

- **`model_tier`**— REQUIRED unless`model:` is pinned. See**Model tier

  decision tree** below.

- **`tool_profile`**— REQUIRED unless`tools:` is pinned. See**Tool

  profile decision tree** below.

- **`tools`** — explicit list. When present,`tool_profile` is ignored at

  install time. Use only when no profile fits.

- **`agents`** — delegation allowlist: the subagents this orchestrator can
  call. Each entry MUST be the target's exact `name:` value — `"GCW: Tech Lead"`
  for a senior, or the bare stem only when the target's `name:` equals its
  filename stem (e.g. `cr-specialist-reviewer`). The VS Code runtime matches
  the invoked `agentName` against the target's `name:` field, not its
  filename: a filename slug parses fine but fails at runtime with
  "Requested agent 'X' is not allowed by the current agent". When present,
  `tools` MUST include `agent`. The verifier enforces both rules.

- **Extension-provided tools** (Pi runtime) — when an agent's `tools` list
  contains tools provided by a Pi extension (e.g. the `ctx_*` family from
  `npm:context-mode`), the Pi frontmatter MUST carry a matching
  `subagentOnlyExtensions` entry naming that extension. Without the field
  the tools are ambient-only: foreground Pi children fail to see them and
  calls die with "tool not found" (incident 2026-09-05). In the GCW repo
  the bridge generator owns this — `integrations/pi/build-bridge.py`
  injects both the tools and the field; never hand-edit generated Pi agents
  for this concern, extend `EXTENSION_TOOLS` in the generator instead.

- **`user-invocable`** —`true`for the chat picker,`false` for workers

  invoked only via `runSubagent`. VS Code respects this flag.

### Forbidden fields

These are NOT supported by VS Code custom agents and the verifier will
reject them:

- `source:`
- `rules:`
- `skills:`(skills live in`plugin.json`, not in agent frontmatter)

### Model tier decision tree

| Tier | Use when | | --- | --- | | `flagship`| Architectural / security-critical / hard-to-reverse reasoning. Wrong output propagates across many other agents (e.g.`GCW: Agent Architect`,`GCW: Senior Security Engineer`). | |`strong`| Default for senior agents. Implementation, planning, code review. | |`fast`| Bounded subagents — verifiers, repro-testers, hypothesis-verifiers. | |`cheap`| Bulk readers / summarisers —`research-summarizer`-class workers. |

Never hardcode `model: [...]` unless you can justify it against a
`Model Manager audit`. Pinning bypasses the tier discipline.

### Tool profile decision tree

(Authoritative list in `tool-profiles.yaml`. Common picks:)

| Profile | Use for | | --- | --- | | `senior-architect`| Decision-makers / orchestrators that read code and dispatch (Tech Lead, Code Reviewer, Agent Architect). | |`senior-implementer`| Hands-on coders (Senior System Engineer, Senior Frontend Developer). | |`senior-reviewer`| Read-only reviewers (no`edit`/`terminal`). | |`senior-writer`| Content / docs / instruction authors (with`file`,`edit`). | |`senior-analyst`| Product / data / QA analysts (with`terminal`for queries). | |`worker-readonly`| Bounded read-only workers. | |`worker-executor`| Bounded mutating workers. | |`worker-research`| Web research workers (`fetch`+`search`). |

## Model tier rule

Agents declare `model_tier:` in frontmatter, not raw `model:` arrays. The installer resolves tier → primary model. See skill `model-tier-resolver` for the full 7-tier system.

## Tool profile rule

Agents declare `tool_profile:` in frontmatter, not raw `tools:` arrays. The installer resolves profile → tools list. See skill `gcw-tool-profiles` for the full profile system.

## Body structure

### Language rule (project policy, 2026-09-15)

Agent bodies are written in **English** — the user does not read them,
models parse English more reliably, and English prose is cheaper in
tokens. New body sections are English-only, including their examples.
The one exception: fill-in **template blocks** agents copy into
user-facing responses stay in the user's working language and are
labelled with a heading naming the language (per
`instruction-authoring.instructions.md`). Legacy Cyrillic prose in
agent bodies migrates opportunistically — one file per slice; replace
the fragment you touch with English, do not expand Cyrillic.

### For seniors (user-invocable: true)

```markdown

# GCW

<1–3 sentence intro: what the agent owns, who it serves, what it does NOT do>

## Operating contract

1. Apply skill `gcw-senior-charter` — behavioural baseline.
2. Apply skill `gcw-scope-discipline`.
3. Apply skill `clarifying-questions` when intent is ambiguous.
4. Apply .

## Modes

###

###

...

## Routing

-

## Hard rules

-

## When NOT to invoke

-

## Output contract  (optional, for agents whose output shape is structured)

```

### For workers (user-invocable: false)

Workers can shorten the structure but MUST keep:

```markdown

#

## Scope

## Input contract

## Procedure

## Output contract

```

### Environment-specific paths (capability-conditional bodies)

When an agent gains an environment-specific path (pipeline, conveyor,
external service, cluster tool), the body MUST contain all four:

1. **Probe** — one cheap detection, remembered for the run.
2. **Enhanced path** — use the accelerator when detected.
3. **Baseline path** — certified plain-tools procedure; the baseline is
   the contract, the accelerator an optimization.
4. **Fallback-with-disclosure** — on accelerator failure, run the
   baseline and note the fallback in the report.

Enhanced-path-only bodies fail review (canon §2a, `gcw-agent-behavior.instructions.md`).

## Plugin manifest synchronisation

Whenever you add or rename an agent:

1. Add the stem to `plugins/<plugin>/plugin.json` `agents:` array.
2. Add the agent's row to `skills/gcw-team-directory/SKILL.md`

   (if user-invocable) or to the workers section (if worker).

1. If the agent appears as a subagent of an orchestrator, ensure that
   orchestrator's `agents:` field references the new agent's exact `name:`
   value (not its filename stem).

## Verifier checks every change must pass

Mentally run `make verify` before declaring done:

1. Frontmatter starts with `---` and parses.
2. `name:`is correct shape (seniors quoted with`GCW:`; workers plain

   kebab-case matching filename stem).

1. No forbidden fields (`source`,`rules`,`skills`).
2. `agents:` entries equal the exact `name:` of an existing agent file —
   filename slugs are rejected by the verifier.
3. If `agents:`present,`tools:`includes`agent`.
4. The plugin's `plugin.json`references this agent in`agents:`.
5. An agent body that teaches an environment-specific path contains all
   four — probe, enhanced path, baseline path, fallback-with-disclosure
   (see "Environment-specific paths"); an enhanced-path-only body fails
   review.

## Anti-patterns

- "I'll reference a subagent by its filename slug — `agents:

  ['troubleshooter']` is shorter." → No. The runtime matches `agentName`
  against the target's `name:` field, so the slug form compiles but fails
  at dispatch with "Requested agent 'troubleshooter' is not allowed by the
  current agent". Use the exact `name:` value: `['GCW: Troubleshooter']`.

- "I'll add a `skills:` field to the frontmatter so the agent autoloads

  skills." → No. Skills are declared at the plugin level
  (`plugin.json`).

- "Let me invent a new tool `web`." → No. Tool vocabulary is fixed:

  `file`,`search`,`fetch`,`terminal`,`agent`,`edit`. Extending it
  is a `tool-profiles.yaml` change owned by Model Manager.

- "I'll just `model: ['Claude X']` directly, it's easier." → That

  bypasses the tier system and breaks the global swap mechanism. Use
  `model_tier:` instead.

- "I'll set `user-invocable: true` on a worker so I can debug it from

  the picker." → No. Workers stay hidden. Test workers via their
  orchestrator or a temporary scratch chat with an explicit invocation
  helper.

## Output of this skill

When invoked by Agent Architect, this skill produces (or validates) a
complete `*.agent.md`ready for`make verify`and`make install-all`,
plus the matching `plugin.json` update and team-directory update.
