# vscode-plugin integration (producer)

Assembles a self-contained **VS Code agent-plugin marketplace distribution**
from the canonical GCW sources. Unlike the other integrations this does NOT
deploy into a runtime home — it produces a distributable: the content of
`dist/` maps 1:1 to the `Korrnals/vscode-plugins` marketplace repository root
(publishing that repo is a GWS movement, owner-gated).

## Usage

```sh
make build-vscode-plugin        # build dist/ (gitignored) — the PUBLIC build
make verify-vscode-plugin       # build.sh --check (freshness) + validate.py
make vscode-plugin-rules-probe  # LOCAL experiment for plugin rules (see below)
```

`GCW_SRC=/path bash integrations/vscode-plugin/build.sh` — build from a
non-standard source tree (tests use this).

`GCW_PLUGIN_KEEP_MODELS=1` — the **private build**: agent `model:` pins are
kept as the engine translator resolved them (the owner's own desk). The
default build is public: a pin survives only when every pinned model is
vendor-qualified as a Copilot model (`<model name> (copilot)`). The validator
honours the same variable (or `--allow-model-pins`) and warns; never publish
a private dist.

## Layout

```text
build.sh         the builder (bash; never edits sources, never does git ops;
                 deterministic output)
validate.py      dist validator (spec fields, path targets, counters, content
                 hygiene) AND two policies build.sh applies while building:
                 the agent-frontmatter portability policy and the canon
                 prompt-to-skill conversion — single definitions that validate()
                 judges the dist by
probe_rules.py   generator of the local plugin-rules probe marketplace
templates/       README templates (plugin EN/RU, marketplace root) — tokens
                 @@VERSION@@ / @@AGENTS_COUNT@@ / @@SKILLS_COUNT@@ /
                 @@WORKFLOW_SKILLS_COUNT@@ / @@SLASH_SKILLS_COUNT@@ /
                 @@DESCRIPTION@@ / @@DESCRIPTION_RU@@ / @@SLASH_SKILLS_TABLE@@
                 / @@SLASH_SKILLS_TABLE_RU@@ (complete slash-skill tables,
                 EN / RU — header included, see build.sh)
assets/icons/    GCW artwork (gcw.svg) shipped into the plugin
dist/            GENERATED marketplace-repo layout (gitignored)
dist-probe/      GENERATED probe marketplace (gitignored, never published)
```

## Format decisions (evidence-backed)

- **Manifest location**: awesome-copilot ships `plugins/<name>/.github/plugin/plugin.json`;
  the builder also writes a byte-equal root copy `plugins/gcw/plugin.json`
  (VS Code accepts a root-level plugin.json) — validator enforces equality.
- **marketplace.json**: real artifact — awesome-copilot generates
  `.github/plugin/marketplace.json` (`eng/generate-marketplace.mjs`) with
  `metadata.pluginRoot: "./plugins"`; replicated for `vscode-plugins`.
- **No `icon` field**: neither supported manifest schema (legacy Copilot
  format, Agent Plugins 1.0) has one, and no `marketplace.json` of the
  reference marketplace declares one; the artwork lives in the README pages
  and `assets/icons/`.
- **No `commands`**: VS Code runs prompt files only in Local harness sessions
  and deprecates that harness for removal in February 2027
  ([prompt files](https://code.visualstudio.com/docs/copilot/customization/prompt-files),
  read 2026-12-02); its advice is to convert them to skills. Every canon
  prompt `gcw-*.prompt.md` is generated into `skills/<name>/SKILL.md`
  (`validate.py:prompt_skill`): `name` = the file stem — plain kebab-case, as
  the [agent skills reference](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference)
  demands under "silently fail to load" — then the prompt's own frontmatter
  and body, verbatim. No `commands/` dir and no `commands` manifest key ship;
  the validator recomputes every skill from the canon and refuses anything
  else under `skills/`. The flat install and the zcode integration keep the
  prompt files themselves — there they are native.
- **Portable agent frontmatter**: VS Code does not know GCW's
  `model_tier:` / `tool_profile:`; the builder runs the engine translator
  (`mc._resolve_agent_text`, the same code path the copilot profile uses) and
  then applies the portability policy from `validate.py`: GCW-internal keys
  (`tier:`) are dropped in every build, a non-portable `model:` pin in the
  public one, and a key that is neither documented by the custom-agent file
  reference nor classified as GCW-internal fails the build.
- **Instructions excluded — open**: the plugin is built in the legacy Copilot
  format, which has no documented folder for plugin rules (Agent Plugins 1.0
  has one: `com.github.copilot/rules/`). Embedding is not implemented;
  `make vscode-plugin-rules-probe` builds a local probe that settles the
  legacy question (procedure and reading of the answer:
  `dist-probe/README.md`).

The validator needs the canon tree the dist was built from (to recompute the
slash skills): `--src <repo>`, else `$GCW_SRC`, else the repository it sits
in. Without one it fails; `--no-canon` skips the parity check explicitly and
reports it as skipped.

Full details: `docs/en/vscode_plugin_integration.md` (RU mirror alongside).
