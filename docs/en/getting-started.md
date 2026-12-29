# Getting Started (GCW)

> **GCW**=**G**eneral **C**oding **W**orkflow

**English** | [Русский](../ru/getting-started.md)

<!-- NAVIGATION: START -->

## Navigation / Навигация

- Docs
  - [Getting Started - one-page quick start](getting-started.md)
  - [Agent Skills - quick reference](agent_skills.md)
  - [Custom Agents - reference](custom_agents.md)
  - [Agent Organization - departments, divisions, groups](org-structure.md)
  - [MCP Servers - quick guide](mcp_servers.md)
  - [Claude Integration Notes](claude_integration.md)

<!-- NAVIGATION: END -->

One-page guide to using **GCW** customizations.

---

## What this is

A plugin-first customization repository for coding harnesses
(VS Code Copilot, zcode, pi).
GCW plugins bundle skills, agents, and optional prompts/templates/instructions.

---

## Quick start (recommended)

Install all GCW plugins and global instructions to your user profile:

```bash

make install-all
make install-instructions

```

Or install a single plugin:

```bash

make install-plugin PLUGIN=gcw-docs

```

Direct Python equivalent:

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target global

```

---

## Main plugin bundles

- `gcw-executor` - disciplined execution workflow
- `gcw-research` - evidence-oriented research workflow
- `gcw-code-review` - multi-pass review workflow
- `gcw-troubleshoot` - hypothesis-driven troubleshooting
- `gcw-docs` - documentation workflows and sync helpers
- `gcw-vesma` - memory-working skills (compaction/compression); the curator/processor worker agents ship from the Vesma integration pack (`vesma integration setup`)
- `gcw-session` - session lifecycle (bootstrap/checkpoint/handoff)

---

## What gets installed globally

| Component | Destination | | --- | --- | | Skills | `~/.copilot/skills/<name>/`| | Agents |`~/.copilot/agents/`| | Global instructions |`~/.copilot/instructions/`| | Plugin support files |`~/.copilot/plugins/<plugin>/...`| | Plugin prompts |`~/.copilot/prompts/*.prompt.md`| | Plugin registry |`~/.copilot/installed-plugins/_local/<plugin>/plugin.json` |

## Daily commands

```bash

make list
make list-installed
make verify

```

Install targets:

```bash

make install-plugin PLUGIN=gcw-session
make install-skill SKILL=webapp-testing
make install-agent AGENT=docs-writer
make install-instructions

```

---

## Workspace install

To install into a repository workspace instead of your user profile:

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs \
  --target workspace --workspace-path /path/to/repo

```

---

## Optional project profile

For stronger stack-aware routing, create a root profile file:

```bash

cp templates/PROJECT*PROFILE.template.md PROJECT*PROFILE.md

```

Keep it concise and update it when architecture or delivery constraints change.

---

## Makefile quick reference

| Target | Purpose | | --- | --- | | `make install-all`| Install all skills + agents | |`make install-instructions`| Install global instructions | |`make install-plugin PLUGIN=name`| Install one plugin | |`make uninstall-plugin PLUGIN=name`| Uninstall one plugin | |`make verify`| Verify repository integrity | |`make health-check`| Check installed agents for canonical VS Code tool names | |`make agent-test`| Full mechanical test: instructions + agents + skills + verify | |`make test`| Run tests | |`make verify-log`| Save verify output to`artifacts/verify.txt`| |`make test-log`| Save test output to`artifacts/test.txt`|

## Troubleshooting

## VS Code does not see installed skills/agents

Reload VS Code window and verify paths under `~/.copilot/`.

## How to verify customizations work

Run `make agent-test` for mechanical verification (instructions installed,
agents have canonical tool names, skills valid). For behavioural tests
(do agents apply context hygiene, delegation, scope discipline?), see
[Agent Test Protocol](agent-test-protocol.md) — a manual test protocol with
specific prompts and expected signals.

## Agent ignores instructions or complains about missing tools

Run `make health-check` — it detects deprecated tool names (`file`, `todo`,
`fetch`, `terminal`) that VS Code silently ignores. If errors are found,
run `make install-all` to reinstall from source. If errors persist, check
source agent frontmatter for explicit `tools:` arrays with deprecated names —
remove them so `tool_profile:` resolves to canonical names.

See [ADR 0007](adr/0007-context-loading-architecture.md) for why critical
behavioural rules live in instructions (always loaded), not skills (loaded
on-demand). See [ADR 0008](adr/0008-rlm-patterns-in-gcw.md) for RLM-inspired
context hygiene patterns (prevent context rot, goal drift, pollution).

## Plugin install reports missing skill/agent

Run `make verify` to validate plugin manifests and nested files.

## Where are test/verify logs

Use `make verify-log`and`make test-log`. Logs are written to`artifacts/`.

## Authoritative resources

- [VS Code customization overview](https://code.visualstudio.com/docs/copilot/customization/overview)
- [Agent skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills)
- [Custom agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
- [Custom instructions](https://code.visualstudio.com/docs/copilot/customization/custom-instructions)
- [MCP servers](https://code.visualstudio.com/docs/copilot/customization/mcp-servers)
- [GitHub Copilot docs](https://docs.github.com/en/copilot)
- [Repository instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions) · [Personal](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-personal-instructions) · [Organization](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-organization-instructions)
