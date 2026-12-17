# VS Code Plugin Marketplace Integration

## Navigation / Навигация

- EN: this page
- RU: [docs/ru/vscode_plugin_integration.md](../ru/vscode_plugin_integration.md)

## What this integration is

A **producer**: it does not deploy anything into a runtime home. It assembles a
self-contained **agent-plugin marketplace distribution** from the canonical GCW
sources, ready to be published as the `Korrnals/vscode-plugins` repository and
installed from the VS Code plugin UI (**Chat: Open Customizations** →
**Plugins** → **Configure Marketplaces**).

Format source of truth: the shipped `github/awesome-copilot` default
marketplace (Claude Code plugin spec; manifests under
`plugins/<name>/.github/plugin/plugin.json`; marketplace index
`.github/plugin/marketplace.json` with `metadata.pluginRoot`).

## What gets built

```text
integrations/vscode-plugin/dist/          (gitignored)
├── .github/plugin/marketplace.json       marketplace index (generated)
├── README.md                             marketplace page (EN)
└── plugins/gcw/
    ├── plugin.json                       manifest (root copy)
    ├── .github/plugin/plugin.json        manifest (byte-equal copy)
    ├── agents/gcw-*.md                   46 agents, translated + portable frontmatter
    ├── skills/<name>/SKILL.md            133 skills: 124 workflow skills (deduped) + 9 slash skills made from the canon prompts
    ├── assets/icons/gcw.svg              plugin artwork (shown in README pages)
    ├── docs/en/third-party-credits.md    license texts + attribution of the design skills' sources
    ├── README.md / README.ru.md          plugin pages with live counters
    └── LICENSE                           MIT
```

Sources → outputs:

| Source (canonical repo) | Output | Transformation |
|---|---|---|
| `agents/*.agent.md` | `plugins/gcw/agents/gcw-<role>.md` | engine translator `mc._resolve_agent_text`: `model_tier` → `model` (tier primary, scalar), `tool_profile` → `tools` (array); then the portability policies of the engine module `installer/vscode_plugin_build.py` (below) |
| `plugins/gcw-*/skills/<name>/` | `plugins/gcw/skills/<name>/` | whole dir, first-wins dedup (shared copies are byte-identical, the build dies on divergence) |
| `plugins/gcw-*/prompts/gcw-*.prompt.md` | `plugins/gcw/skills/<name>/SKILL.md` | generated, one skill per canon prompt: `name` = the file stem, then the prompt's frontmatter and body verbatim (`installer/vscode_plugin_build.py:prompt_skill`); no `commands/` ships — prompt files run only in Local harness sessions |
| `CHANGELOG.md` latest release | manifest `version` | never invented; the plugin version tracks the GCW release |
| `LICENSE`, `assets/icons/gcw.svg` | plugin assets | verbatim |
| `docs/en/third-party-credits.md` | `plugins/gcw/docs/en/third-party-credits.md` | verbatim, same path: the design skills distilled from MIT / Apache-2.0 sources cite it as the carrier of their license texts — the published v0.45.0 shipped them without it |

Not packaged (open, see [Plugin rules](#plugin-rules-custom-instructions-status-and-probe)):
the instruction canon (`.instructions.md`, 34 files). The plugin is built in
the legacy Copilot format, which has no documented folder for plugin rules.

### Agent frontmatter: translation, then portability

VS Code does not recognize the GCW keys `model_tier:` / `tool_profile:` and
shows warnings ("unknown fields ignored"), so agents would arrive without a
model and without tool restrictions. The build runs the same engine translator
the copilot profile uses at install time
(`installer/translations.py:_resolve_agent_text`), so the shipped
agents carry concrete `tools:` lists.

Translation alone is not enough for a plugin: the translator resolves
`model_tier` to the **primary model of the desk's catalog** — a model on the
owner's private provider that no other user has — and `tool_profile` to a
**Copilot-CLI `tools:` list** VS Code cannot resolve. The portability
policies (the engine module `installer/vscode_plugin_build.py`; the `validate.py` shim re-exports them, `build.sh` delegates)
decide what may reach a published agent:

| Frontmatter key | Verdict | Handling |
|---|---|---|
| `name`, `description`, `tools`, `model`, `user-invocable` | documented by the [custom agent file reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference), no harness restriction | kept (with the `tools:` and `model:` handling below) |
| `argument-hint`, `agents`, `handoffs` | documented, but Local-harness-only: "These coordinator controls are Local-only", and "Copilot doesn't accept handoffs, agents, argument-hint, or advancedOptions" | kept — they are what GCW orchestrators delegate with today; see the harness note below |
| `model` (pin) | documented | **dropped in every build** — the VS Code output never pins a model: a pin outside VS Code's model picker silently becomes the default model, and every pin the GCW catalog produces sits outside it (owner directive 2026-12-05, live test). The user picks the model in the UI |
| `tools` (list) | documented | **rewritten through the GCW→VS Code tool map** (one table in the engine module; rewritten 2026-12-17 to the current grammar — the 2026-12-05 map emitted the retired .chatmode.md-era names, which current VS Code silently ignores, card `501e416c`): the current grammar's [built-in aliases](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference) are `execute`, `read`, `edit`, `search`, `agent`, `web`, `todo` — so `read`/`search`/`edit`/`execute`/`web` map one-to-one, `todos` → `todo`, and `agent` maps to the built-in delegation tool (orchestrators delegate natively again); `browser` → the integrated-browser quartet `browser/openBrowserPage`/`navigatePage`/`readPage`/`screenshotPage`; the extension families the canon grants qualify to `<extensionId>/<tool>` — `ms-python.python/*` (4 tools), `ms-toolsai.jupyter/*` (3 tools), `ms-azuretools.vscode-containers/containerToolsConfig` (verified in the monorepo's `extensions/vscode-containers/package.json`: toolReferenceName `containerToolsConfig`, canBeReferencedInPrompt true). Dropped (no doc-verified reference — an invented name is the same silent-ignore defect): `vscode` (the bare form does not exist), the `dbclient-*` family (extension id unverifiable from a primary source), and every MCP entry (`vesma/*`, `a2a-orchestrator/*`, `blender/*` — none is a VS Code MCP server today). Nothing is appended (the legacy `changes`/`terminalLastCommand`/`problems` trio has no verified current-grammar form). A tool the map does not classify fails the build. Support surface: the emission targets the current stable VS Code grammar (references read 2026-12-17) — on older VS Code builds the new names may not resolve, the mirror starvation of the same defect class |
| agent body | — | a body that mandates delegation through subagents gets the **VS Code adapter note** appended (one paragraph: in VS Code the agent works WITH you — it plans, specifies, reviews and verifies; you perform the edits and commands it names) — but only when the agent's shipped tools list both exists and carries no `agent` tool (an omitted `tools:` — or one whose every tool the map drops — grants ALL tools, delegation included): such an agent delegates natively and takes no note. The note XOR delegation capability is the invariant, and the dist validator enforces it in BOTH directions: a delegation-mandating body without the note must be able to delegate, and a noted body must carry no delegation capability |
| `tier` | GCW-internal (read by `scripts/gen_registry.py`, `scripts/generate_a2a_cards.py`), not a VS Code key | dropped in every build |
| anything else | neither documented nor classified | the build fails — nothing unclassified reaches a plugin |

Measured on the v0.48.0 canon: `model:` pins 46 → 0, `tier:` keys 46 → 0,
tools lists remapped 46, delegation bodies adapted 36; `argument-hint` on 25
agents, `agents` on 15, `handoffs` on none. (Under the 2026-12-17 grammar the
note targets only agents without the `agent` tool: fresh build on the current
canon — 51/51 tools lists remapped, delegation bodies adapted 11.)

On model pins the reference is precise: the default `model-policy: preferred`
lets the user "select any other available model", and only `required` blocks
sending when none is available. A pin the user does not have is therefore
never an error message — the agent silently starts on a model its author
never chose.

> **Harness note (open, for the Tech Lead).** The same reference scopes the
> delegation allowlist `agents:`, `handoffs` and `argument-hint` to the
> **Local harness**, which VS Code marks deprecated for removal in **February
> 2027**; the Copilot harness does not accept them, and prompt files run only
> in Local sessions. GCW's delegation model rides on that harness; its nine
> commands no longer do — the plugin ships them as skills (next section).
> The delegation *mandate* in the agent bodies is replaced at build time by
> the VS Code adapter note (above). What replaces the delegation keys in the
> Copilot harness is a design decision outside this integration.

There is no public/private build distinction (owner directive 2026-12-05):
the model-pin drop applies to every build.

### Slash skills: the canon prompts as skills

The nine `gcw-*.prompt.md` files are reusable prompt files elsewhere — the
flat install (`~/.copilot/prompts/`) and the zcode integration (frontmatter
carried over by `convert_prompt`) ship them as they are. A prompt file would
reach no Copilot session: VS Code states "Prompt files run only in Local
harness sessions", marks the Local harness deprecated for February 2027 and
advises to "convert existing prompt files to skills". The plugin therefore
generates one skill per canon prompt, `skills/<name>/SKILL.md`:

| Piece | Comes from | Rule |
|---|---|---|
| `name` | the prompt's file stem | plain kebab-case, at most 64 characters, equal to the directory — the agent skills reference: "Names with invalid characters cause the skill to silently fail to load" |
| `description`, `argument-hint` | the prompt's own frontmatter, verbatim | `description` is required (≤ 1024 characters); `argument-hint` is a documented skill key — "Hint text shown in the chat input field when the skill is invoked as a slash command" |
| any other key | — | the build fails: a prompt file also takes `model`, `agent` and `tools`, and none of them may reach a public plugin unnoted |
| body | the prompt body, verbatim | must not be empty |

A value the conversion cannot read back as text is refused too (an unquoted
`description` with `: ` or ` #`, a scalar wrapped onto the next line without a
YAML block marker): the parser would silently drop the key, and the skill
would ship without its description.

The validator recomputes every skill from the canon (`--src`, `$GCW_SRC` or
the repository it sits in) and compares byte for byte; a skill that is
neither a canon skill nor a canon prompt fails the build, as does a prompt
whose stem equals a canon skill's name (VS Code keeps one skill per name and
silently drops the other). Without a canon tree the validator fails;
`--no-canon` skips the check and says so.

Nothing is unquoted and re-quoted on the way, so the conversion has no
value-corruption class at all; the zcode `convert_prompt` (which does
re-quote) is a different code path — see its tests for the shapes it supports.

## Usage

```sh
# from the repo root
make build-vscode-plugin        # assemble dist/
make verify-vscode-plugin       # freshness (--check) + structure + portability validation
make vscode-plugin-rules-probe  # LOCAL experiment for plugin rules — see below
```

The build is deterministic (no timestamps); `--check` rebuilds into a temp dir
and diffs against `dist/` without writing — the drift gate for CI and pre-release.

| Variable | Meaning |
|---|---|
| `GCW_SRC=/path/to/repo` | build from a non-standard source tree (used by the pytest suite) |
| `GCW_PLUGIN_OUT=/path` | alternative output directory (guard refuses canon paths) |

## Engine profile (`python3 -m installer --profile vscode-plugin`)

Since S2a-v1 (2026-12-04) the engine delivers this whole surface itself —
build → publish → consume — as the profile `vscode-plugin`. `--home` is the
user-home ROOT (the paths below derive from it; the VS Code user settings
live at `<home>/.config/Code/User/settings.json`, the ground truth of the
marketplace UI writes):

```sh
python3 -m installer install all --profile vscode-plugin --home <HOME-ROOT>
#   = publish (see below) + register the consumer:
#     clone/pull  <HOME>/.vscode/agent-plugins/github.com/Korrnals/vscode-plugins
#     settings    <HOME>/.config/Code/User/settings.json: "chat.plugins.marketplaces" += "Korrnals/vscode-plugins"
#     registry    <HOME>/.vscode/agent-plugins/installed.json: entry {pluginUri, relativePath, marketplace}
python3 -m installer update     --profile vscode-plugin --home <HOME-ROOT>   # same flow, delta
python3 -m installer verify     --profile vscode-plugin --home <HOME-ROOT>   # A/B/C/D checks, rc!=0 on drift
python3 -m installer remove     --profile vscode-plugin --home <HOME-ROOT>   # consumer registration ONLY
```

- **Idempotent (no-op doctrine)**: a re-run with nothing changed writes zero
  bytes — no commit, no push, no clone write, no settings/registry rewrite.
  The publish is byte-compared against the remote `main` tree; byte-equal →
  no commit, no push. One canon change = exactly one commit
  ("GCW v<version> marketplace distribution") pushed fast-forward, then the
  consumer clone fast-forwards to it.
- **Ownership (Г-1)**: the engine owns the consumer — the clone, the
  settings key and the installed.json entry are recorded in the shared
  ownership registry (`<state-root>/ownership.json`, surface
  `vscode-plugin`). Foreign keys in the shared JSON files are never touched
  (surgical merge); a diverged registration entry, a foreign/dirty clone, or
  a corrupt JSON file is REFUSED (fail-closed), never clobbered.
- **Adoption**: an existing hand-made installation (clone + settings key +
  installed.json entry with matching fields — the reference hand-made consumer
  layout) is
  recognized as installed: the first engine run is a byte-level no-op that
  only records ownership. `--dry-run` prints the adoption verdict without
  touching anything.
- **remove** tears down ONLY the consumer registration (settings key,
  installed.json entry, clone) — the marketplace remote is never touched
  (unpublishing is a separate owner/Git Workflow Specialist decision).
- **Never-pin rule**: the engine drops every agent `model:` key from every
  build (owner directive 2026-12-05 — a pin outside VS Code's model picker
  silently becomes the default model), so there is no private-build lane and
  nothing to gate; a `model:` key in any dist output is a validator finding.
- **Tests use no network**: `GCW_PLUGIN_MARKETPLACE_REMOTE` accepts a local
  bare repo (the pytest suite does exactly that), `GCW_PLUGIN_SETTINGS`
  redirects the settings path, `GCW_PLUGIN_HOME` overrides `--home`,
  `GCW_PLUGIN_COMMIT_NAME` / `GCW_PLUGIN_COMMIT_EMAIL` pin the publish
  commit identity.
- State lives in `<state-root>/vscode-plugin/` (`GCW_STATE_ROOT`, default
  `~/.gcw`). This profile does not write a `gcw.lock`: it has no per-component
  deployments (the consumer receives the plugin through the marketplace
  clone), so the lock's Г-2 invariant does not apply.

Refusal codes of this profile (machine-readable, `CODE: message` on stderr):

| Code | Stage / cause |
|---|---|
| `VSP-BUILD` | the dist build or the validator refused (policy violation, invalid canon) |
| `VSP-PUBLISH` | marketplace-side git failure: remote unreachable, push denied, remote moved, no commit identity |
| `VSP-CONSUMER` | consumer-side state: foreign/non-git clone, wrong origin, local commits, dirty tree, diverged `installed.json` entry, consumer git failure |
| `VSP-REGISTRY` | fail-closed shared JSON: unreadable, invalid (jsonc), duplicate keys — the engine never rewrites a file it cannot parse losslessly |

Open question (recorded, not acted on): the `pluginUri` field of the
`installed.json` entry is compared by string equality with the value the
engine serializes (the `file://` URI of the clone path) — whether VS Code's
own serializer always writes the identical spelling requires verification on
real VS Code serialization.

## Publication

Published: **2026-12-01, release v0.45.0** — <https://github.com/Korrnals/vscode-plugins>
(public, fresh init without GCW repo history; anonymity-verified via the
GitHub API before the release was cut). Publication is a **Git Workflow
Specialist** movement (push + repo creation), owner-gated. The `dist/`
content maps 1:1 to that repository root. Installation for any VS Code user:

1. **Chat: Open Customizations** → **Plugins** → **Configure Marketplaces** →
   **Add Marketplace** → `https://github.com/Korrnals/vscode-plugins`.
2. Find **gcw** → **Install**.
3. Agents and skills appear under the Copilot customizations UI; in the chat
   input `/gcw:` lists the nine slash skills (a plugin skill is prefixed with
   the plugin name).

> The published marketplace is the v0.45.0 build and predates the portability
> lane: it still carries the model pins, the `tier:` keys, nine prompt files
> without frontmatter under `commands/` (prompt files run in Local sessions
> only) and the split table of them. The current `dist/` differs from it;
> republishing is a Git Workflow Specialist movement with the next release.

## Coexistence and migration

### Two ways to get GCW into VS Code

| | Flat install (`make install-all`, installer engine) | Plugin (`Korrnals/vscode-plugins`) |
|---|---|---|
| Agents | `~/.copilot/agents/<stem>.agent.md` | `agents/gcw-<stem>.md` inside the plugin |
| Skills | `~/.copilot/skills/<name>/` | `skills/<name>/` inside the plugin |
| The nine GCW workflows | `~/.copilot/prompts/gcw-*.prompt.md` — prompt files, `/gcw-<name>`, Local sessions only | `skills/gcw-<name>/SKILL.md` — slash skills, `/gcw:gcw-<name>` |
| Instruction canon | `~/.copilot/instructions/*.instructions.md` | not shipped — rules have no documented home in the legacy plugin format |
| Model pins | kept (the desk's catalog) | never shipped — the user picks the model in the UI |
| Update | `python3 -m installer update` | **Chat: Update Plugins** after the marketplace repo is rebuilt |

### Precedence rule

Components are looked up in a fixed order — user `~/.copilot/`, project
`.github/`, parent folders, then plugins — and the **first found wins**: a
plugin component that collides with a personal or project one is silently
ignored ([CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)).
Skills collide by the `name` in `SKILL.md`, agents by their ID (file name).
While a same-name flat copy stays in the user zone, the plugin's copy does
nothing. The VS Code skills page adds that both skills appear on the Skills
page in that case and does not say which one the agent loads — the honest fix
is to remove the copy.

Agents need a separate note: the flat file (`<stem>.agent.md`) and the plugin
file (`gcw-<stem>.md`) have different IDs but the same `name:`, so both are
listed and a delegation by name becomes ambiguous. Remove the flat copies.

### Migrating a machine from the flat install to the plugin

> **Warning: do not use `make uninstall-all` for this.** It removes every
> entry of `~/.copilot/skills` and `~/.copilot/agents`, GCW or not — it does
> not check who owns them — so skills and agents that are not GCW would be
> lost. And it leaves `~/.copilot/prompts` in place, so the flat prompt files
> would stay beside the plugin's skills for the same workflows.

Remove by name instead. Run from the GCW repo root with a fresh `dist/` built:

```sh
make build-vscode-plugin                                   # dist/ = the name lists

mkdir -p ~/gcw-flat-backup && cp -a ~/.copilot/agents ~/.copilot/skills ~/.copilot/prompts ~/gcw-flat-backup/

# agents: exactly the canon stems (46)
for f in agents/*.agent.md; do
  stem="${f##*/}"; stem="${stem%.agent.md}"
  rm -f -- "$HOME/.copilot/agents/${stem}.agent.md"
done

# skills: exactly the names the plugin ships (133: the 124 workflow skills
# and the 9 slash skills, which have no flat skill copy — rm skips what is absent)
for d in integrations/vscode-plugin/dist/plugins/gcw/skills/*/; do
  name="${d%/}"; name="${name##*/}"
  rm -rf -- "$HOME/.copilot/skills/$name"
done

# prompt files: exactly the canon prompts (9) — Local sessions only; the
# plugin ships these workflows as slash skills
for f in plugins/*/prompts/gcw-*.prompt.md; do
  rm -f -- "$HOME/.copilot/prompts/${f##*/}"
done
```

Then add the marketplace and install the plugin:

1. **Chat: Open Customizations** → **Plugins** → **Configure Marketplaces** →
   **Add Marketplace** → `https://github.com/Korrnals/vscode-plugins`.
2. Find **gcw** → **Install**.
3. Start a fresh chat session: the agent picker lists each `GCW: …` agent
   once, and `/gcw:` in the chat input lists the nine slash skills.

The instruction canon stays flat — it is the engine's `instruction`
components, and a component seed pulls nothing else (every instruction
declares no dependencies). The installer takes one `kind:id` per run and no
wildcard (`instruction:*` is rejected as unknown):

```sh
# instructions only, 34 files; --home / --state-root isolate a test run
for id in $(ls .github/instructions/*.instructions.md plugins/*/instructions/*.instructions.md \
            | xargs -n1 basename | sed 's/\.instructions\.md$//' | sort -u); do
  python3 -m installer install --profile copilot "instruction:$id"
done
```

Rehearse it without writing first — the plan lists the one instruction and
nothing lands:

```sh
python3 -m installer install --profile copilot --dry-run --home /tmp/gcw-copilot --state-root /tmp/gcw-state instruction:response-style
```

Verified on the v0.45.0 canon: the loop installs 34 of 34 into
`<home>/instructions/`, creates no `skills/`, `agents/` or `prompts/`, and a
re-run is a no-churn no-op.

### Optional MCP dependencies

The plugin declares no MCP server. Some agents list tools of servers that
exist only where they are configured; an unavailable tool is ignored, and the
agent falls back to its plain tools. The validator reports the servers it
sees, it never fails on them:

| Server | Used by (agents in the v0.45.0 build) | Without it |
|---|---|---|
| `vesma/*` | 39 — most specialists and workers: the shared memory layer (recall, search, code graph) | no persistent memory across sessions; file-based checkpoints still work |
| `a2a-orchestrator/*` | 31 — orchestrators and specialists: agent-to-agent routing and chain status | hand the task over in the chat instead |
| `blender/*` | 2 — the 3D Animator and the 3D Artist | 3D tasks are unavailable; the rest of the team is unaffected |

### Icon

Plugin manifests have no icon field in either supported schema (legacy Copilot
format, Agent Plugins 1.0), and no `marketplace.json` of the reference
marketplace declares one. The artwork `assets/icons/gcw.svg` is shown only
where a README is rendered — the marketplace page and the plugin detail page.

## Plugin rules (custom instructions): status and probe

| Plugin format | Rules folder | Source |
|---|---|---|
| Agent Plugins 1.0 | `com.github.copilot/rules/` | documented — [VS Code agent plugin reference](https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference), [CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference) |
| legacy Copilot (this plugin) | none documented | the VS Code custom-instructions reference lists no plugin location; the copilot-sdk guide only says "Move legacy root agents, commands, rules, hooks, LSP configuration, and extensions into `com.github.copilot/`" |

For Agent Plugins 1.0 the two surfaces also disagree on the file form: VS Code
loads `*.instructions.md`, Copilot CLI discovers only `*.mdc` with `globs` /
`alwaysApply` / `description` and ignores `.instructions.md` + `applyTo`
([github/copilot-cli#5440](https://github.com/github/copilot-cli/issues/5440),
open).

Moving the plugin to 1.0 is a format change, not a fix; and the canon is not
portable as a whole: 32 of its 33 root files are global (`applyTo: '**'`),
about 425 KB, and 10 reference GCW repository tooling a plugin consumer lacks.
Embedding is therefore **not implemented**. `make vscode-plugin-rules-probe`
builds a local probe marketplace instead (`integrations/vscode-plugin/dist-probe/`,
gitignored, never published): one harmless rule in every candidate location,
each copy with its own token. The 30-second check — add the folder as a
marketplace, install the probe plugins, start a **fresh** chat, send
`GCW PROBE: list rule tokens` — answers with the locations the runtime really
reads. Procedure and the reading of every outcome: `dist-probe/README.md`.

## Validation contract (`validate.py`)

- plugin.json: exactly the known Claude Code spec fields (unknown keys
  rejected — strict runtimes discard them) **minus `commands`**, which is
  refused by name: a prompt file reaches no Copilot session; `name`
  lowercase-hyphen, semver version, author `Korrnals`, repository
  `Korrnals/vscode-plugins`, MIT; **no `icon` key**;
- both manifest copies byte-equal; every manifest path target exists;
- no `commands/` directory in the plugin;
- `LICENSE` and `docs/en/third-party-credits.md` present (the license texts
  the design skills depend on);
- agents: `gcw-*.md` with frontmatter, no residual `model_tier:` /
  `tool_profile:`, and portable — no GCW-internal key, no undocumented key,
  no `model:` pin at all (the VS Code output never pins a model), every
  `tools:` name accounted for by the GCW→VS Code tool map, and the VS Code
  adapter note present in a body that mandates delegation;
- skills: every dir has `SKILL.md`, the frontmatter `name` equals the dir
  name and the name is plain kebab-case (VS Code silently skips or fails to
  load anything else);
- slash skills: exactly one skill per canon prompt, byte-equal to what
  `prompt_skill` generates from it, and no skill under `skills/` that is
  neither a canon skill nor a canon prompt. The check needs the canon tree
  (`--src`, `$GCW_SRC` or the repository the script sits in); without one
  the validator fails, and `--no-canon` skips it and reports that;
- marketplace index: awesome-copilot shape, `pluginRoot: "./plugins"`, single
  gcw entry, versions consistent;
- README counters and the generated slash-skill table match the actual
  contents, and the table is one table — a blank line after its separator
  (what the markdown fixer inserts behind a bare template token; v0.45.0
  shipped it) renders the rows as loose pipe text;
- content hygiene over every text file: **FAIL** on a `drafts/` reference, on
  an absolute home path and on a mangled path placeholder — a path with an
  empty segment (`plugins//plugin.json`), the trace of a `<name>` an upstream
  sanitizer ate; dangling repo-relative references are counted (a reference
  resolves from the plugin root, the marketplace root or the citing file's
  own folder — skills cite their bundled `templates/` relative to
  `SKILL.md`, the documented form);
- MCP servers referenced by agent `tools:` are reported in the summary line.

`python3 integrations/vscode-plugin/validate.py <dist> --report-links` prints
every finding of the hygiene scan.

## Tests

`tests/test_vscode_plugin_build.py` builds a minimal fixture canon in a temp
dir and drives the real builder: manifest schema, translation, portability
policies (no `model:` pin ships in any YAML shape, the GCW→VS Code tool map,
GCW-internal and unclassified keys, the delegation adapter note), the canon
prompts as skills (generated text, parity with the canon, every refusal,
name collisions), dedup, marketplace index, validator pass/fail per rule
(`commands/`, mangled path placeholders, the canon requirement), `--check`
drift detection, the probe generator (harmless rules, output containment),
and the zcode `convert_prompt` shapes. Two tests build the real canon.
No network.

## Related defects fixed by this integration

`scripts/manage_customizations.py:_parse_tool_profiles_minimal` (the
PyYAML-absent fallback) matched list items at an absolute indent that the
canonical `tool-profiles.yaml` does not use, silently producing EMPTY tool
lists for every profile — with PyYAML absent, `tool_profile:` stayed
untranslated in deployments. Fixed 2026-12-01 (relative indent matching);
parity with the PyYAML path verified against the production deploy on the
target distrobox box.

Path placeholders an upstream sanitizer had eaten — `plugins//plugin.json`,
`plugins//skills//SKILL.md`, `~/.copilot/skills//SKILL.md`: a `<name>`
removed, the slashes left behind. 40 occurrences in 18 files (two authoring
skills, one agent, the skill-creator skill and five docs, each with its
parity copy) restored to their generic forms — `plugins/<plugin>/…`,
`.github/skills/<name>/SKILL.md`, `~/.copilot/skills/<name>/…` — and the
validator now **fails** on any such path in the dist. Three of the shapes had
been invisible to its repo-path pattern (`.github/skills//…`,
`~/.copilot/skills//…`, `extension-root/skills//…`): a path token with an
empty segment is judged on its own now, not as a special case of a
repo-relative reference.
