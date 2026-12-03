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
| `agents/*.agent.md` | `plugins/gcw/agents/gcw-<role>.md` | engine translator `mc._resolve_agent_text`: `model_tier` → `model` (tier primary, scalar), `tool_profile` → `tools` (array); then the portability policy of `validate.py` (below) |
| `plugins/gcw-*/skills/<name>/` | `plugins/gcw/skills/<name>/` | whole dir, first-wins dedup (shared copies are byte-identical, the build dies on divergence) |
| `plugins/gcw-*/prompts/gcw-*.prompt.md` | `plugins/gcw/skills/<name>/SKILL.md` | generated, one skill per canon prompt: `name` = the file stem, then the prompt's frontmatter and body verbatim (`validate.py:prompt_skill`); no `commands/` ships — prompt files run only in Local harness sessions |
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
(`scripts/manage_customizations.py:_resolve_agent_text`), so the shipped
agents carry concrete `tools:` lists.

Translation alone is not enough for a public plugin: the translator resolves
`model_tier` to the **primary model of the desk's catalog** — a model on the
owner's private provider that no other user has. The portability policy
(`integrations/vscode-plugin/validate.py`, imported by `build.sh`) decides
what may reach a published agent:

| Frontmatter key | Verdict | Handling |
|---|---|---|
| `name`, `description`, `tools`, `model`, `user-invocable` | documented by the [custom agent file reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference), no harness restriction | kept |
| `argument-hint`, `agents`, `handoffs` | documented, but Local-harness-only: "These coordinator controls are Local-only", and "Copilot doesn't accept handoffs, agents, argument-hint, or advancedOptions" | kept — they are what GCW orchestrators delegate with today; see the harness note below |
| `model` (pin) | documented | kept only when portable: every pinned model is vendor-qualified as a Copilot model (`<model name> (copilot)`); otherwise dropped — the agent then uses the model selected in the picker |
| `tier` | GCW-internal (read by `scripts/gen_registry.py`, `scripts/generate_a2a_cards.py`), not a VS Code key | dropped in every build |
| anything else | neither documented nor classified | the build fails — nothing unclassified reaches a plugin |

Measured on the v0.45.0 canon: `model:` pins 46 → 0, `tier:` keys 46 → 0;
`argument-hint` on 25 agents, `agents` on 15, `handoffs` on none.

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
> What replaces the delegation keys in the Copilot harness is a design
> decision outside this integration.

`GCW_PLUGIN_KEEP_MODELS=1 make build-vscode-plugin` is the **private build**:
model pins are kept for the owner's own desk. The validator honours the same
variable (or `--allow-model-pins`) and prints a warning; a dist built in one
mode and checked in the other reports drift. Never publish a private dist.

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
make build-vscode-plugin        # assemble dist/ (public build)
make verify-vscode-plugin       # freshness (--check) + structure + portability validation
make vscode-plugin-rules-probe  # LOCAL experiment for plugin rules — see below
```

The build is deterministic (no timestamps); `--check` rebuilds into a temp dir
and diffs against `dist/` without writing — the drift gate for CI and pre-release.

| Variable | Meaning |
|---|---|
| `GCW_SRC=/path/to/repo` | build from a non-standard source tree (used by the pytest suite) |
| `GCW_PLUGIN_OUT=/path` | alternative output directory (guard refuses canon paths) |
| `GCW_PLUGIN_KEEP_MODELS=1` | private build: keep agent `model:` pins |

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
| Model pins | kept (the desk's catalog) | dropped unless portable |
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
  no non-portable `model:` pin (the public-build rule; `--allow-model-pins`
  or `GCW_PLUGIN_KEEP_MODELS=1` lifts the last one and prints a warning);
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
policy (model pins in every YAML shape, GCW-internal and unclassified keys,
private mode, the public build as the default), the canon prompts as skills
(generated text, parity with the canon, every refusal, name collisions),
dedup, marketplace index, validator pass/fail per rule (`commands/`, mangled
path placeholders, the canon requirement), `--check` drift detection, the
probe generator (harmless rules, output containment), and the zcode
`convert_prompt` shapes. Two tests build the real canon. No network.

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
