# Pi Integration

**English** | [Русский](../ru/pi_integration.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started — one-page quick start](getting-started.md)
  - [Agent Skills — quick reference](agent_skills.md)
  - [Custom Agents — reference](custom_agents.md)
  - [MCP Servers — quick guide](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)
  - [ZCode Integration](zcode_integration.md)
  - [Pi Integration](pi_integration.md)

<!-- NAVIGATION: END -->

GCW can deploy its full agent and skill set into **Pi** (`pi-coding-agent` +
`pi-subagents`) — the same canonical repo feeds VS Code Copilot
(`make install-all`), zcode (`make install-zcode`), and Pi (the GCW
installer engine, `python3 -m installer install all --profile pi`).

Pi discovers user agents from `~/.agents/*.md` (recursive; skills dir
excluded) and user skills from `~/.agents/skills/<name>/SKILL.md`. The GCW →
Pi bridge translates the Copilot plugin assets into that layout.

## What gets deployed

| GCW source | Pi target | Translation |
|---|---|---|
| `plugins/*/agents/*.agent.md` (40) | `~/.agents/gcw-*.md` | frontmatter rebuilt for Pi (`name`, `aliases`, `tools`, `thinking`, `skills`); body translated (`@GCW: Senior X`→`gcw-senior-x`, `send_a2a`/`load_context`→`contact_supervisor`); `systemPromptMode: replace` |
| `plugins/<p>/skills/<name>/` (123 mirrored) | `~/.agents/skills/<name>/` | rendered at install time by the engine's pi profile; `exclusions.txt` entries skipped (native Pi skill wins) |

The bridge does **not** modify the existing GCW Copilot plugins — it is a
translation/install layer alongside them. Since the Ф3 decommit
(hub-architecture) the generated Pi-format copies are **not committed**:
`integrations/pi/agents/`, `integrations/pi/skills/` and
`manifest.json` were removed from git, and the engine renders the Pi form
at the install step straight from the source. `integrations/pi/build-bridge.py`
remains in the repo as the transformation library (the engine's pi profile
imports its translations) and as the fresh render oracle.

### Frontmatter translation

| GCW (Copilot) | Pi (pi-subagents) | Notes |
|---|---|---|
| `name: "GCW: X"` | `name: gcw-x` (slug) | display name kept as `aliases` |
| `model_tier` | `thinking` | flagship/strong-coding → `high`; fast/cheap → `low`; `model` left unset (inherits Pi project default) |
| `tool_profile` | `tools` (strict allowlist) | orchestrator profile → +`subagent`, `contact_supervisor` |
| `user-invocable: true` | (default) | Pi agents are invocable by default |
| `tier` | — | no direct equivalent |
| body: `@GCW: Senior X` | `gcw-senior-x` | routing targets mapped to Pi slugs |
| body: `send_a2a`/`load_context` | `contact_supervisor` | Copilot A2A MCP → Pi supervisor channel |
| `skills` (plugin.json) | `skills:` frontmatter | plugin's skills attached to each agent |

### Tool-profile translation

Copilot `tool_profile` values expand into a strict Pi `tools` allowlist.
Orchestrator-type agents receive `subagent` + `contact_supervisor` in
addition to their base tool set; worker-type agents receive the read/edit
tools dictated by their profile. Copilot-only tools with no Pi equivalent are
dropped from the concrete list.

## Install

The supported path is the GCW installer engine (pi deploys are engine-only
since the Ф3 decommit):

```bash
python3 -m installer install all --profile pi [--agents-dir D] [--agent-dir D] [--dry-run]
# or, equivalently (install.sh bootstraps to the engine when its legacy
# generated sources are absent):
make pi-install [PI_AGENTS_DIR=dir] [PI_AGENT_DIR=dir]
```

The engine renders agents and skills from the source, deploys them, keeps
the ownership registry + `gcw.lock` coherent, and writes the canon core.
Override the target directory with `PI_AGENTS_DIR=/path` (env or flag):

```bash
PI_AGENTS_DIR=/path/to/.agents python3 -m installer install all --profile pi
```

Legacy convenience targets (`integrations/pi/install.sh` and the make
wrappers) survive until the Ф4 removal:

```bash
make pi-install                       # thin bootstrap -> engine install (see above)
make pi-uninstall                     # legacy uninstall (works off installed.json)
make pi-list                          # legacy listing (works off installed.json)
make pi-connect-project PROJECT=path  # project AGENTS.md bridge (unchanged)
make pi-render-check                  # [Ф3] render oracle: fresh bridge render == engine render
make pi-build / pi-verify / pi-clean / pi-link   # legacy-era targets, pending Ф4 removal
```

`--link` (symlink mode) refused after the decommit: it is a legacy-path
mode with no engine equivalent yet (dev=link lands with Ф4). The legacy
uninstall/list modes keep working — they operate on the committed
`installed.json` record and never touch the render pipeline.

## Verify in Pi

```text
subagent({ action: "list" })          # GCW agents appear under "User agents" as gcw-*
subagent({ agent: "gcw-git-workflow-specialist", task: "..." })
```

All 46 `gcw-*` agents should appear in the `subagent` list.

## Always-on canon core (native)

`make pi-install` also writes the **same generated "Always-on canon core"**
the zcode installer deploys into Pi's global instructions file — the Pi agent
directory's `AGENTS.md` (default `~/.pi/agent/AGENTS.md`, override with
`PI_AGENT_DIR=/path`). That is the file Pi loads as the operator's global
context at startup. The block carries:

- the generated digest of `canon/registry.md`'s `Always-on: true` records
  (CR-001…) — same source, same block markers as the zcode core;
- the instruction-canon index, pointing at the canonical repo files;
- a short Pi adapter note (delegation slugs, skill locations).

Idempotent: content between the GCW markers is replaced on every install;
the operator's own rules outside the markers are preserved. Installer
guards propagate from the zcode installer — a dirty `canon/registry.md`
REFUSES the install (CR-045; `--force-canon` is the explicit escape
hatch), a registry/manifest sha256 mismatch warns loudly, and a broken
registry record fails the install. Opt out with `--skip-canon`.
`make pi-uninstall` strips only the marker-bounded block.

Generated Pi subagents set `inheritGlobalContext: true`, so the canon core
reaches every GCW child session, not only the foreground one.

## Native skill attachment

Pi scopes skills per agent (`skills:` frontmatter; generated agents keep
`inheritSkills: false`). Beyond each plugin's own skills, the bridge
attaches the always-on session-lifecycle set (`session-bootstrap`,
`session-resume`, `session-refresh`, `checkpoint-format`) and
`specialist-feedback` to the orchestrator agents whose contracts apply
them (`gcw-tech-lead`, `gcw-chief-of-staff`, `gcw-task-manager`,
`gcw-agent-architect`) — see `SKILL_EXTRA_CONSUMERS` in
`integrations/pi/build-bridge.py`. The skill files themselves install into
`~/.agents/skills/`, Pi's native discovery path (`~/.agents/skills/` and
`.agents/skills/` are scanned recursively at startup).

## Connecting an arbitrary project (one step)

```bash
make pi-connect-project PROJECT=/absolute/path/to/project
# or: ./integrations/pi/install.sh --connect-project /path/to/project
```

Writes a minimal, marker-bounded GCW bridge into `<project>/AGENTS.md`:
a pointer to the canon (`canon/registry.md` + the instruction index) and
the profile map (which harness reads which global file, where subagents
and skills live). The generated digest is NOT vendored into the project —
it stays in the installed global cores, so the project pointer cannot go
stale. Any AGENTS.md-reading harness picks the bridge up natively (Pi
loads AGENTS.md from the working directory and its parents). Idempotent;
the project's own content outside the markers is preserved;
`--disconnect` removes only the GCW block.

Safety rails (re-review P2-1): system locations (`/etc`, `/usr`, `/var`,
…), the home directory and any of its ancestors are always refused.
Without `--yes` the directory must carry a project marker (`.git`,
`pyproject.toml`, `package.json`, or `Cargo.toml`); `--yes` skips only
that check, never the location refusal.

## Known limitations

- GCW skills/agents reference `.github/instructions/*.instructions.md`
  (Copilot instruction files). These are not bundled into Pi; the references
  remain in agent bodies as documentation. Since the pi-native-canon wave the
  installed canon core's instruction index points Pi sessions at the
  canonical repo copies, so the full instruction text is reachable on
  demand — but individual instructions still do not auto-load per-path.
- A2A recovery chain (`send_a2a`/`load_context`/`get_chain_status`) is mapped
  to Pi's `contact_supervisor` single-channel model. Multi-hop A2A chains are
  not preserved; routing tables are rewritten to Pi subagent slugs so
  delegation still works via the `subagent` tool.
- `model_tier` maps to `thinking` level only; the concrete model is inherited
  from the Pi project default (`~/.pi/agent/settings.json`).
- `integrations/pi/exclusions.txt` is empty: since the 2026-10-01
  memory-harness handoff GCW ships no memory-pack skills — the memory canon
  ships from the Vesma integration pack (`vesma integration setup`). A GCW
  skill whose name collides with an installed native Pi skill is added to
  that file and skipped; the native skill wins.

## Source of truth

Agent and skill **sources stay in this repo** (`plugins/`,
`skills-canonical/`). Since the Ф3 decommit nothing generated is committed:
the engine renders the Pi form at install time, and the render oracle
proves the pipeline honest — `make pi-render-check` (and the release
preflight's pi gate) byte-compares a FRESH legacy bridge render against
the engine's render; any drift is the cutover finding-A class (render
regression) and fails the gate. The pre-Ф3 practice of committing
`integrations/pi/agents/` + `integrations/pi/skills/` + `manifest.json`
for review is retired — never re-commit generated copies; edit the GCW
plugins and run the engine install.
