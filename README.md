![GCW — General Coding Workflow](docs/assets/gcw-banner.svg)

# GCW — General Coding Workflow

> **GCW** = **G**eneral **C**oding **W**orkflow — a harness-agnostic,
> team-of-agents coding workflow layer: curated Agent Skills, Custom Agents,
> Plugins and Global Instructions, installable into multiple harnesses
> (VS Code Copilot, zcode, pi), plus an installer that resolves model tiers
> and tool profiles symmetrically.

**English** | [Русский](README.ru.md)

**Version:** `v0.60.0` (2026-12-30) — the consolidated train release: group delegation gains an executable runtime shape — CR-092 gives leaders a legal carrier-session dispatch (the `carrier:l2-*`/`subagent-of:*`/`relay:tl` transport dictionary) and a live `make probe-grants` probe, so "tools declared" now matches "tools realized"; the release preflight runs the FULL pytest battery before the cut (ADR-0026 amendment, exit 5), so a red tree can no longer reach even a draft tag; and the mirror-delivery chain converged in battle — one release object per tag (draft-visible resolver with the id threaded through write/check/flip), epoch-pinned digest manifests for reproducible builds, job-condition runner waits, reruns converging over already-written refs, and delivery tools pinned to the carrier ref — the shape with which v0.59.0 and v0.59.1 first shipped fully automatically end to end (CR-090, ADR-0046/0048).

> **🎯 Reference baseline:** `v0.19.0` (2026-08-12) is the project's designated
> **reference / rollback baseline**. If a future release breaks, roll back to
> this tag: `git checkout v0.19.0`. This is the known-good version with the
> full GCW instruction set, anti-loop guard, A2A recovery chain, and verified
> tool-efficiency rules.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🧩 **Plugins & agents** | 61 agents in 26 plugins, each with its own specialization |
| 📝 **Instructions** | 38 `*.instructions.md` files with rules for all agents |
| 🛠️ **Skills** | 129 skills (canonical + plugin-local), mirrored into the plugins that declare them |
| 🔒 **Security** | §11/§11a/§11b/§11c honest reporting + anti-loop guard, terminal-safety T1–T6 gate, compromise disclosure |
| 🔄 **Git workflow** | Trunk-based, SemVer, Conventional Commits, release-completion gate |
| 🧠 **Memory (Vesma pack)** | Cross-session memory (recall / search / checkpoint) — ships from the [Vesma integration pack](https://github.com/vesmaro/vesma), not from GCW |
| 🤖 **A2A routing** | Agent-to-agent handoff with chain budget, saga state, signed messages |
| ♻️ **A2A recovery chain** | 4-level subagent failure recovery: retry → tighter scope → **A2A switch** (fresh provider session) → escape hatch (NEW in v0.19.0) |
| ⚡ **Tool efficiency** | 8 rules for reducing redundant tool calls (precise queries, pipelines, caching, 3-strike rule). NEW in v0.19.0 |

## 🔒 Security

### §11 / §11a / §11b / §11c — Honest reporting + anti-loop guard

- **§11 (truth content):** every `✅ Done` bullet cites the actual tool
  output. Rule 5 forbids inventing the meaning of unknown names, terms, or
  identifiers — unknown → `unknown — needs verification`.
- **§11a (orchestrator verification):** the orchestrator independently
  re-checks a subagent's `done` before relaying it to the owner.
- **§11b (subagent self-verification):** every state-changing
  action (`edit`, `create_file`, `execute` that mutates state) MUST be followed
  by a verification command (`git diff --stat`, `cat`, `make verify`) in the
  same turn, with its output cited, before `Next: done`.
  "Tool returned success" is NOT verification.
- **§11c (anti-loop guard, NEW in v0.19.0):** any verification, re-check,
  re-delegation, or re-read sequence has a HARD CAP of 3 attempts at the
  same action. After 3 failed attempts → STOP, diagnose (terminal buffer
  overflow / provider stream interruption / file provider cache), report
  `blocked: verification loop detected`. Closes the 2026-08-11 infinite-loop
  incident when an agent retried `run_in_terminal` / `read_file` 20+ times.
- **Verification gate:** 6 checks before any `✅ Done`.
- **Tech Lead escape-hatch doctrine:** Tech Lead delegates
  by default; the `edit` tool is an escape hatch for step-level unblocking
  ONLY on deterministic triggers D503 (delegatee blocked after retries),
  D408 (runSubagent crash after retries), or D451 (owner directive). Six
  mandatory rules: step-level not task-level, minimum intervention, domain
  deference, aggregate blocker threshold (3+), transient failure recovery,
  cite-trigger-code.
- **Tech Lead 4-level recovery chain (NEW in v0.19.0):** when `runSubagent`
  fails, walk retry → tighter scope → **A2A switch** (fresh provider session
  via `send_a2a`) → escape hatch. A2A gives the specialist a clean provider
  connection without polluting orchestrator context; escape hatch is the last
  resort, not the default recovery.

### Terminal safety (T1–T6 gate)

- **`env | grep <any pattern>` is FORBIDDEN** — grep selects lines, it never masks values.
- **NAME-suffix masking** (`TOKEN|KEY|SECRET|PASS|...`) — catches secrets in the variable NAME, not the value.
- **Subagent `⚠️ COMPROMISE` flag** — a subagent that detects a secret in
  any tool output MUST flag it as the first line of its `Output:`.

### Sensitive data — compromise disclosure

- **Two channels:** agent→owner AND subagent→orchestrator. Both must disclose a compromise in the first paragraph.
- **Orchestrator scans** subagent output for secret patterns before forwarding — the last line of defense.

## 📦 Installation

```bash
git clone https://github.com/Korrnals/GCW.git
cd GCW
make install-all
```

Install a single bundle:

```bash
python3 scripts/manage_customizations.py install-plugin gcw-it-team
```

After `make install-all`:

- **Reload the VS Code window** — `Ctrl+Shift+P` → `Developer: Reload Window`.
  The subagent registry loads once at startup; without a reload, new or renamed
  agents are not visible.
- `make sync-check` — verifies that the repository and installed files are
  in sync (plugins, agents, instructions, skills).
- `make verify` — full verify gate (schema, sync, cross-references).
- `make health-check` — checks installed agents for canonical VS Code tool names.

### zcode integration

The same repository deploys into a zcode profile (skills, `gcw-*` subagents,
slash commands, instruction canon + an always-on core in `AGENTS.md`).
Installs run the installer engine (`python3 -m installer`); a profile
installed by the old bridge adopts once with `ADOPT=1`:

```bash
make install-zcode ZCODE_HOME=/path/to/<home>/.zcode   # installer engine; then restart the zcode session
make verify-zcode  ZCODE_HOME=/path/to/<home>/.zcode   # deprecated legacy bridge (cleanup-only)
```

A profile root holding foreign top-level directories (harness-native
storage the native set does not know) refuses with `UNCLAIMED-ROOT`. An
**install-claims manifest** documents that territory: a valid claim
excludes the directory with zero operations, while an expired, corrupt or
schema-invalid claim refuses fail-closed. Claims are operator-authored with
an explicit confirm and live at `~/.config/gcw/install-claims.json`:

```bash
python3 -m installer claims add --path NAME --reason TEXT [--ttl-days N] [--yes]
python3 -m installer claims remove --path NAME [--yes]
```

> The `~/.agents/skills` mirror surface is retired (2026-12-16,
> per-channel isolation): no installer writes there; leftover
> skills recorded in past manifests are cleaned up by the next install
> run or `uninstall-zcode`.
>
> The legacy bridge (`integrations/zcode/install_zcode.py`) is deprecated
> since v0.55.0 — it keeps `uninstall-zcode` / `list-zcode` /
> `verify-zcode` (the engine does not have those flows yet) and warns on
> stderr on every run; no removal date is promised.

Details: [docs/en/zcode_integration.md](docs/en/zcode_integration.md).

### Pi integration

The same repository feeds **Pi** (`pi-coding-agent` + `pi-subagents`): the GCW
agents become Pi subagent agents and the skills become Pi skills, discoverable via
`subagent({ action: "list" })`.

```bash
python3 -m installer install all --profile pi   # engine-only pi deploy (Ф3)
make pi-install                        # thin bootstrap -> engine install (PI_AGENTS_DIR=/path to override)
make pi-render-check                   # render oracle: fresh bridge render == engine render
make pi-uninstall                       # remove only what the legacy bridge installed
```

Details: [docs/en/pi_integration.md](docs/en/pi_integration.md).

### VS Code plugin marketplace integration

The same repository is consumed by a marketplace-dist producer: `make
build-vscode-plugin` assembles a self-contained agent-plugin marketplace
(`plugins/gcw` + `.github/plugin/marketplace.json`, Claude Code spec manifests)
for publication as `Korrnals/vscode-plugins` and one-click install from the
VS Code Copilot plugin UI (**Chat: Plugins** → **Manage Marketplaces**).
Agent frontmatter is translated at build time (`model_tier` → `model`,
`tool_profile` → `tools`); the plugin version tracks the GCW release version.

```bash
make build-vscode-plugin      # assemble integrations/vscode-plugin/dist/ (gitignored)
make verify-vscode-plugin     # freshness (--check) + structural validation
```

Details: [docs/en/vscode_plugin_integration.md](docs/en/vscode_plugin_integration.md).

## 🗂️ Navigation

- **Getting started**
  - [Quick install + first agent](docs/en/getting-started.md)
  - [Install into `~/.copilot`](docs/en/global-install.md)
  - [Daily usage patterns](docs/en/usage.md)
  - [ZCode integration](docs/en/zcode_integration.md)
  - [Public mirror — what is published and how](docs/en/public-mirror.md)
- **Core concepts**
  - [What is a Skill (`SKILL.md`)](docs/en/agent_skills.md)
  - [What is an Agent (`.agent.md`)](docs/en/custom_agents.md)
  - [Prompts vs Skills](docs/en/prompts-vs-skills.md)
  - [MCP server setup](docs/en/mcp_servers.md)
  - [Tool vocabulary (`toolsets`)](docs/en/toolsets.md)
  - [Global Instructions — catalogue & reference](docs/en/instructions.md)
  - [Claude / cross-vendor notes](docs/en/claude_integration.md)
- **GCW IT Team**
  - [Routing protocol (Concierge + seniors)](docs/en/routing-protocol.md)
  - [Tool-profile catalog](docs/en/tool-profiles.md)
  - [Agent index](docs/en/agents/README.md)
  - [Agent organization — departments, divisions, groups](docs/en/org-structure.md)
  - Senior agents:
    - [Concierge](docs/en/agents/gcw-concierge/concierge.md)
    - [Product Architect](docs/en/agents/gcw-product/product-architect.md) · [Analytics Lead](docs/en/agents/gcw-product/analytics-lead.md) · [Data Analyst](docs/en/agents/gcw-product/data-analyst.md)
    - [Tech Lead](docs/en/agents/gcw-engineering/tech-lead.md) · [Senior System Engineer](docs/en/agents/gcw-engineering/senior-system-engineer.md) · [Senior DBA](docs/en/agents/gcw-engineering/senior-dba.md)
    - [Senior Frontend Developer](docs/en/agents/gcw-frontend/senior-frontend-developer.md)
    - [UI/UX Designer](docs/en/agents/gcw-design/ui-ux-designer.md)
    - [Senior QA Engineer](docs/en/agents/gcw-qa/senior-qa-engineer.md)
    - [SRE/DevOps](docs/en/agents/gcw-ops/sre-devops.md)
    - [Dataset Engineer](docs/en/agents/gcw-ml/dataset-engineer.md) · [ML Engineer](docs/en/agents/gcw-ml/ml-engineer.md) · [Neural Architect](docs/en/agents/gcw-ml/neural-architect.md)
    - [Senior Security Engineer](docs/en/agents/gcw-security/senior-security-engineer.md)
    - [Tech Writer](docs/en/agents/gcw-techwriter/tech-writer.md)
    - [Researcher](docs/en/agents/gcw-research/researcher.md)
    - [Troubleshooter](docs/en/agents/gcw-troubleshoot/troubleshooter.md)
    - [Code Reviewer](docs/en/agents/gcw-code-review/code-reviewer.md)
    - [Docs Writer](docs/en/agents/gcw-docs/docs-writer.md)
    - [Executor](docs/en/agents/gcw-executor/executor.md)
    - [Model Manager](docs/en/agents/gcw-model-ops/model-manager.md)
    - [Session Operator](docs/en/agents/gcw-session/session-operator.md)
- **Plugins** (installable bundles)
  - [`gcw-it-team`](plugins/gcw-it-team/) — umbrella bundle (all seniors + Concierge)
  - [`gcw-concierge`](plugins/gcw-concierge/) — first-line router
  - [`gcw-product`](plugins/gcw-product/) — Product Architect / Analyst / Data Analyst
  - [`gcw-engineering`](plugins/gcw-engineering/) — Tech Lead, Senior System Engineer, Senior DBA
  - [`gcw-frontend`](plugins/gcw-frontend/) — Senior Frontend Developer
  - [`gcw-design`](plugins/gcw-design/) — UI/UX Designer (design lead / design gate)
  - [`gcw-qa`](plugins/gcw-qa/) — Senior QA Engineer
  - [`gcw-ops`](plugins/gcw-ops/) — SRE/DevOps
  - [`gcw-gitops`](plugins/gcw-gitops/) — Git Workflow Specialist: branching, SemVer, releases
  - [`gcw-ml`](plugins/gcw-ml/) — ML department: Dataset Engineer / ML Engineer / Neural Architect
  - [`gcw-security`](plugins/gcw-security/) — Senior Security Engineer
  - [`gcw-techwriter`](plugins/gcw-techwriter/) — Tech Writer
  - [`gcw-research`](plugins/gcw-research/) — Researcher orchestrator + workers
  - [`gcw-troubleshoot`](plugins/gcw-troubleshoot/) — Troubleshooter orchestrator + workers
  - [`gcw-code-review`](plugins/gcw-code-review/) — Code Reviewer orchestrator + workers
  - [`gcw-cascade`](plugins/gcw-cascade/) — whole-project cascade review, on the owner's word only
  - [`gcw-docs`](plugins/gcw-docs/) — Docs Writer + authoring skills
  - [`gcw-agent-architect`](plugins/gcw-agent-architect/) — Agent Architect: agents, skills, instructions, prompts
  - [`gcw-executor`](plugins/gcw-executor/) — disciplined task executor + analyst
  - [`gcw-model-ops`](plugins/gcw-model-ops/) — Model Manager (models.yaml / tool-profiles.yaml)
  - [`gcw-vesma`](plugins/gcw-vesma/) — memory-working skills (curator/processor agents handed off to the Vesma integration pack)
  - [`gcw-session`](plugins/gcw-session/) — session bootstrap / checkpoint / handoff
- **Global instructions** ([`.github/instructions/`](.github/instructions/))
  - [`gcw-agent-behavior`](.github/instructions/gcw-agent-behavior.instructions.md) — autonomy, directness, scope discipline, §11/§11a/§11b output contract
  - [`architectural-committee`](.github/instructions/architectural-committee.instructions.md) — deliberative body for architectural decisions
  - [`ml-methodology-committee`](.github/instructions/ml-methodology-committee.instructions.md) — ML Methodology Committee (MLC): five fixed triggers, ML-STD canonization, mandatory post-mortems after REJECT/ABORT gates
  - [`communication-language`](.github/instructions/communication-language.instructions.md)
  - [`scope-discipline`](.github/instructions/scope-discipline.instructions.md)
  - [`ml-engineering`](.github/instructions/ml-engineering.instructions.md) — ML artifact paths (path-scoped: datasets/, training/, evals/); two gates: data-QA before training, eval before serving
  - [`destructive-actions`](.github/instructions/destructive-actions.instructions.md)
  - [`context-safety`](.github/instructions/context-safety.instructions.md)
  - [`context-hygiene`](.github/instructions/context-hygiene.instructions.md) — RLM-inspired context rot/drift/pollution prevention
  - [`docs-sync-runtime`](.github/instructions/docs-sync-runtime.instructions.md)
  - [`sensitive-data`](.github/instructions/sensitive-data.instructions.md)
  - [`terminal-safety`](.github/instructions/terminal-safety.instructions.md) — T1–T6 pre-execution gate, command blacklist
  - [`lint-and-validate`](.github/instructions/lint-and-validate.instructions.md) — **fix linter findings, never silence them**
  - [`git-workflow`](.github/instructions/git-workflow.instructions.md) — branching, commit format, PR workflow
  - [`response-style`](.github/instructions/response-style.instructions.md)
  - [`token-economics`](.github/instructions/token-economics.instructions.md)
- **Catalogs** (resolved at install time)
  - [`models.yaml`](models.yaml) — model tier → concrete model
  - [`tool-profiles.yaml`](tool-profiles.yaml) — tool profile → tools list
- **Installer**
  - [`scripts/manage_customizations.py`](scripts/manage_customizations.py) — install/uninstall, verify, interactive
- **Misc**
  - [`templates/`](templates/) — SKILL / AGENT / PROJECT_PROFILE templates
  - [`schemas/`](schemas/) — JSON schemas for `plugin.json`
  - [`mcp/`](mcp/) — example `mcp.json`
  - [`notes/`](notes/) — research notes
  - [`a2a/`](a2a/) — A2A agent cards + handshake definitions

> Russian docs mirror this tree under [`docs/ru/`](docs/ru/). See [README.ru.md](README.ru.md) for the Russian navigation.

## 🏗️ Project structure

```text
GCW
├── Getting started
│   ├── docs/en/getting-started.md          — quick install + first agent
│   ├── docs/en/global-install.md           — install into ~/.copilot
│   └── docs/en/usage.md                    — daily usage patterns
│
├── Core concepts
│   ├── docs/en/agent_skills.md             — what is a Skill (SKILL.md)
│   ├── docs/en/custom_agents.md            — what is an Agent (.agent.md)
│   ├── docs/en/prompts-vs-skills.md        — when to use each
│   ├── docs/en/mcp_servers.md              — MCP server setup
│   ├── docs/en/toolsets.md                 — tool vocabulary
│   └── docs/en/claude_integration.md       — Claude / cross-vendor notes
│
├── GCW IT Team (the big bundle)
│   ├── docs/en/routing-protocol.md         — how Concierge + seniors route
│   ├── docs/en/tool-profiles.md            — tool_profile catalog
│   └── docs/en/agents/                     — one page per senior agent
│
├── Plugins (installable bundles)
│   └── plugins/*/plugin.json
│
├── Global instructions
│   └── .github/instructions/
│
├── Catalogs (resolved at install time)
│   ├── models.yaml                         — model tier → concrete model
│   └── tool-profiles.yaml                  — tool profile → tools list
│
├── Installer
│   └── scripts/manage_customizations.py    — install/uninstall, verify, interactive
│
├── Integrations (deploy GCW into other runtimes)
│   ├── integrations/zcode/install_zcode.py — Copilot→zcode translation + deploy
│   ├── integrations/pi/                     — Copilot→Pi subagents/skills bridge
│   │   ├── install.sh + build-bridge.py       — install / regenerate
│   │   └── agents/ + skills/                  — generated Pi-format assets
│   ├── integrations/hermes/                  — Hermes↔VSCode (PROPOSED, not implemented)
│   └── integrations/vscode-plugin/          — VS Code marketplace dist producer (build.sh + validate.py)
│
└── Misc
    ├── templates/                          — SKILL/AGENT/PROJECT_PROFILE templates
    ├── schemas/                            — JSON schemas for plugin.json
    ├── mcp/                                — example mcp.json
    ├── notes/                              — research notes
    └── a2a/                                — A2A agent cards + handshake defs
```

## 📚 Documentation

| Section | Path |
|---|---|
| Instructions | `.github/instructions/*.instructions.md` |
| Skills (canonical source) | `skills/<name>/SKILL.md` |
| Agents (canonical source) | `agents/<name>.agent.md` |
| ADR (architecture decisions) | `docs/en/adr/` |
| Changelog | [`CHANGELOG.md`](CHANGELOG.md) |
| Contributing guide | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Security policy | [`SECURITY.md`](SECURITY.md) |

## 🔄 Changelog

Full changelog — [`CHANGELOG.md`](CHANGELOG.md) or [GitHub Releases](https://github.com/Korrnals/GCW/releases).

### v0.46.0 (2026-12-03)

- **BREAKING: public memory identifiers renamed `mnemos` → `vesma`** — MCP tool names, tags, plugin and agent names follow the live vesma v6.x server surface; history below `[Unreleased]` is not rewritten (ADR 0038).
- **Portable VS Code plugin** — the canon prompts ship as skills: 46 agents, 132 skills — 123 workflow + 9 slash — zero non-portable `model:` pins; `verify-vscode-plugin` recomputes every generated artifact.
- **The engine installs from its own release payload (#113)** — profile translators ported verbatim into `installer/`, the fail-closed payload gate (step 6c) runs green on a freshly built zip.
- **Public mirror mechanism (ADR 0037)** — `public-surface.txt` default-deny classifier + `scripts/public_mirror.py` (plan/sync/enable/disable) render gated orphan snapshots of the public surface.
- **Release producer hardened** — chain arguments reach the manifest generator, `--chain-previous-tag` works against a private repo, temp dirs/staging/logs stay clean, and "green" now means "installable".
- **Strict-zero de-personalization** — the public-readiness blocklist gate runs with an empty findings set; the plan verdict is `publishable`.

### v0.45.0 (2026-12-01)

- **VS Code plugin marketplace** — `integrations/vscode-plugin/build.sh` produces the self-contained `Korrnals/vscode-plugins` marketplace distribution (46 translated agents, 124 skills, 9 slash commands; version tracks the GCW release); `verify-vscode-plugin` = `--check` drift gate + `validate.py`. See [`docs/en/vscode_plugin_integration.md`](docs/en/vscode_plugin_integration.md).

- **Publish-ready de-personalization** — 98 content files anonymized and a permanent public-readiness blocklist gate now guards `make verify` (fail-closed; reviewed allowlist).

### v0.20.1 (2026-08-25)

- **Pi bridge** — GCW→Pi integration: 37 agents + 104 skills become Pi subagents/skills via `pi/` directory (`install.sh`, `manifest.json`, `exclusions.txt`). New `pi-*` Makefile targets (`pi-build`, `pi-install`, `pi-link`, `pi-uninstall`, `pi-verify`, `pi-clean`). Docs: `docs/en/pi_integration.md` + `docs/ru/pi_integration.md`.

### v0.20.0 (2026-08-22)

- **zcode integration** — `integrations/zcode/install_zcode.py` + Makefile targets deploy the full GCW asset set into a zcode user profile: 109 skills verbatim, 37 agents as `gcw-*` subagents (frontmatter/tool-map rebuild), 9 prompts as slash commands, 21-instruction canon + managed always-on `AGENTS.md` block; manifest ownership + `verify-zcode` drift check. See [`docs/en/zcode_integration.md`](docs/en/zcode_integration.md).
- **role contracts** — `role-contracts.instructions.md`: obligations + hard denials + boundary cases per senior role; `## Role obligations` sections in Tech Lead and Senior System Engineer.
- **tool-name resolution** — the Vesma pack memory canon maps prose tool names to runtime names; scan for the prefix before declaring a tool missing.
- **provider credit-walls as routing facts** — one retry lands on the next provider in the fallback chain (CAP=1 invariant intact); a single provider failure never licenses "subagents can't work" conclusions.
- **instruction slimming (zero normative loss)** — always-loaded set reduced by 814 lines (−13.7%, ~5.6K tokens); worked examples extracted into skills `response-style-examples` and `terminal-safety-examples`.
- **slice-1 anti-loop sync** — CAP=1 semantics and the shared delegation budget synced from installed copies.

### v0.19.0 (2026-08-12) — REFERENCE BASELINE

> **🎯 Reference baseline** — designated by the owner as the known-good rollback target. If a future release breaks, roll back to `v0.19.0`: `git checkout v0.19.0`.

- **`tool-efficiency.instructions.md`** — 8 rules for reducing redundant tool calls (precise queries, pipeline composition, result caching, large reads, 3-strike rule, workspace tools, parallel calls, no repeat failures) + cost model + anti-patterns catalogue.
- **Anti-loop guard (`gcw-agent-behavior.instructions.md` §11c)** — HARD CAP of 3 attempts for any verification/re-check/re-delegation/re-read sequence. After 3 failures: STOP, diagnose (terminal buffer overflow / provider stream interruption / file provider cache), report `blocked: verification loop detected`. Closes the 2026-08-11 infinite-loop incident.
- **A2A recovery chain** — `tech-lead.agent.md` 4-level subagent failure recovery (retry → tighter scope → **A2A switch** → escape hatch); `senior-system-engineer.agent.md` A2A recovery handoff protocol. A2A gives the specialist a fresh provider session without polluting orchestrator context.
- **Phase 6 — cr-specialist-reviewer merge** — 5 cr-reviewers merged into 1 `cr-specialist-reviewer` with aspect-routing (security/architecture/quality/performance/test). All per-aspect Scope/Output/Discipline preserved; `cr-refactorer` kept separate (edit-access).
- **PM A2A card** — `gcw-product-manager` now in A2A mesh; `gcw-chief-of-staff` → `gcw-concierge` rename (2 dangling refs fixed).

### v0.18.9 (2026-08-08)

- **Tech Lead compactness v2** — anti-narrate rule refined to distinguish **signal** (decisions, findings, risks, justifications) from **noise** (mechanical steps the owner can infer). v0.18.8 over-suppressed (−60%) past-tense narration that carried FINDINGS; v0.18.9 corrects the criterion from verb-tense to information-content. Restored content erroneously removed in v0.18.8 (escalation trigger examples, reviewer routing heuristics, "lead not investigator" two-failure distinction). Agent body 405 → 432 lines (+27).

### v0.18.8 (2026-08-08)

- **A2A whitelist audit** — all 114 routing gaps closed; whitelist now fully symmetric (216 entries, 0 asymmetric pairs, 0 dangling references). GWS → Tech Lead `return-report` routing fixed.
- **Tech Lead compactness** — agent body 1017 → 405 lines (−60%); anti-narrate enforcement strengthened (first hard rule + 4 forbidden openers); output compactness guidance added (max response length).

### v0.18.7 (2026-08-08)

- **B.6 — curated agent guide** — added `docs/en/registry/agents-guide.md` (381 lines): 41 agents documented with **Role** / **When to invoke** / **Coordinates with** / **Profile**. Curated companion to the auto-generated registry so a reader can decide who to call without opening every `.agent.md`. All descriptions derived from agent frontmatter (source of truth), not invented.
- **`gen_registry.py` updated** — emits a link to `agents-guide.md` inside the auto-generated `agents.md`, pointing readers from the raw registry table to the human-readable guide.

### v0.18.6 (2026-08-08, re-cut)

- **ArchCom Phase 4 — product-analyst merged into analytics-lead** — `product-analyst` removed; `analytics-lead` retains tier 1 / user-invocable / `data-analyst` profile. Single analytics interface for PM/Tech Lead/Architect. Eliminates a two-agent routing layer that added a handoff hop without specialisation gain. The absorbing role keeps the higher-tier name.
- **Analytics-lead expanded scope** — now owns the full analytics surface: user research + JTBD + market validation + metrics + A/B experiments + dashboards, and coordinates the tier-2 `data-analyst` via A2A.
- **94 cross-references updated** — canonical skills (`gcw-team-directory`, `competency-matrix`) updated then synced across 31 plugin copies; registry regenerated; product-manager handoff updated (13 refs); A2A card renamed `gcw-product-analyst.json` → `gcw-analytics-lead.json`.
- **Re-cut** — previous v0.18.6 had wrong MERGE direction; tag and GitHub release re-cut under same version per owner request.

### v0.18.5 (2026-08-08)

- **ArchCom Phase 0 — vesma fallback strengthened** — explicit vesma-unavailable fallback sections added to `vesma-curator` and `vesma-processor` agents: graceful degradation steps, local-checkpoint fallback, installation recommendations.
- **ArchCom Phase 1 — executor-analyst → skill** — converted `executor-analyst` agent to skill `executor-pre-analysis`. Condition: executor holds pre-analysis state in session context (stateful between turns). Token economics: skill loads ~200 tokens vs ~5-15k tokens per `runSubagent` call — 25-75x reduction.
- **ArchCom Phase 2 — ts-handoff-reporter → skill** — converted `ts-handoff-reporter` agent to skill `ts-handoff-format`. Condition: troubleshooter holds handoff state in session context (stateful between turns). Same token economics.
- **ArchCom Phase 3 — cr-critic → skill** — converted `cr-critic` agent to skill `cr-iteration-control` (stateful safe). Condition: code-reviewer holds iteration state in session context (convergence capped by total_severity_score over 2 cycles). Same token economics.

### v0.18.4 (2026-08-08)

- **Authoritative markdown audit** — new `scripts/audit-markdown.py` + `make audit-markdown` target. Detected and fixed 22 CRITICAL/HIGH defects (18 invalid YAML frontmatter + 4 unclosed code fences). Safe fixers applied (MD007/009/031/034/040/058); MD003 disabled (setext misinterpretation of YAML delimiter).
- **D1-D3 pre-send duplication gate** — new enforcement gate in `response-style.instructions.md` prevents agents from duplicating Output Contract fields outside `### 📌 Итог`, duplicating TODO content, or repeating decisions across `⏳` and `📌 Итог`.
- **A2A whitelist fix** — `gcw-tech-lead` can now call `gcw-product-analyst` (R1_NOT_WHITELISTED resolved).

### v0.18.3 (2026-08-08)

- 6 destructive markdown fixers disabled (MD013/026/029/032/036/039). Fixer now safe repo-wide.

### v0.18.2 (2026-08-08)

- **GWS release process hardened** — `git-workflow-specialist.agent.md` Operating Contract now requires `make registry` before tagging any release. The registry (`docs/en/registry/{agents,skills,instructions}.md`) must be regenerated from frontmatter so it reflects the current state. Old step 9 (model-routing) renumbered → step 10.

### v0.18.1 (2026-08-07)

- **Markdown body-fixer deep fix** — `fix-markdown.py` body-level fixers rebuilt. Destructive rules (MD033/MD050/MD049/MD055) DISABLED (were stripping HTML, corrupting identifiers, collapsing tables). Non-destructive rules (MD058/MD037) fixed. Added fenced-code-block state guard — inline fixers skip lines inside ``` fences. Unblocks Bug #2 (lint-docs cleanup).
- **Security mask fixes** — `terminal-safety` gh auth mask now covers `github_pat_` (fine-grained PAT); old mask `gh[op]s_` leaked the prefix (incident 2026-08-07). `sensitive-data` scan patterns added `ghu_` (user-to-server token).

### v0.18.0 (2026-08-07)

- **Product Manager + Product Analyst (analytics lead, tier 1)** — Product Manager owns WHAT/WHY, roadmap, prioritisation; PM → Tech Lead mandatory handoff for engineering execution. Product Analyst owns all project analytics (user research, metrics, dashboards, A/B), coordinates the tier-2 Data Analyst. Both ArchCom participants.
- **`tier:` field across all agents** — `tier: 1/2` in every agent frontmatter (19 tier 1 + 24 tier 2). Product Analyst + Data Analyst moved to tier 2 (hidden, invoked by tier-1 orchestrators). `gen_registry.py` groups by echelon explicitly.

### v0.17.0 (2026-08-07)

- **Project registry generator** — `scripts/gen_registry.py` auto-generates three registries (`docs/en/registry/{agents,skills,instructions}.md`) from frontmatter. `make registry` target regenerates them; `--check` mode for gate integration. Closes bug #1 from ArchCom 2026-08-07 (markdown auto-fixer was unsafe to apply).
- **Markdown frontmatter fix** — `fix-markdown.py` now excludes YAML frontmatter before applying rules (root cause of VS Code Copilot Chat parser breakage). +32/−7 in `fix_file()` orchestration.

### v0.16.1 (2026-08-07)

- **README/doc-sync fix** — version badge bumped v0.15.1 → v0.16.0 → v0.16.1 (was missed in v0.16.0 due to GWS shadow-sync failure). Added `shadow-sync` step to GWS Operating Contract (step 8) — release is NOT complete until README version badge updated + CHANGELOG has version section. Committed missing `gcw-git-workflow-specialist` a2a card + synced tech-lead card. Fixes `make test` on fresh clones.

### v0.16.0 (2026-08-07)

- **Tech Lead redefined as department lead** — escape hatch doctrine (D503/D408/D451 triggers), routing table (trivial → Task Executor, substantive → senior), 6 mandatory rules (step-level, minimum intervention, domain deference, aggregate threshold, transient recovery, cite-trigger-code). ADR 0024.
- **3 canonical skills** — `competency-matrix` (4 levels × 7 types navigation map), `team-workflow-protocol` (dynamic routing, PM↔TL pairing, 3 iterative loops), `project-management` (WBS, CPM, milestones — skill, not agent). Registered in 19 senior plugins.

### v0.15.1 (2026-08-06)

- **Self-verify protocol** — new canonical `self-verify-before-report` skill;
  §11b in `gcw-agent-behavior`; section in `feedback-report`. ADR 0023.
  Registered in 13 plugins. Closes the systemic fabrication gap (2026-08-06
  Architect incident — root cause was a missing self-verify step, NOT missing
  tools).
- **Auto-documentation repair** — `shadow-sync` promoted to canonical (was
  plugin-local), hardened, and added to 11 senior plugins. Step added to
  Architect + Tech Lead operating contracts. Closes "auto-docs stopped working"
  — the docs-sync gate existed but no senior had the skill to fulfil it.
- **Skill-registration audit** — 8 gaps closed (4 in `gcw-docs`, 1
  `gcw-engineering`/vision-analyst→a11y-audit, 3 `gcw-techwriter`).
- **History cleanup** — the original v0.15.1 and v0.15.2 shipped zero
  changes (Architect fabricated `done`). Force-reset to v0.15.0,
  cherry-picked clean. Tags + GitHub releases deleted.

### v0.14.0–v0.14.2 (2026-08-04/05)

- **v0.14.0** — Honest reporting v2 + speculation-as-fact prohibition + anonymization
- **v0.14.1** — Installer sync-check drift fix (plugin registration + orphan purge)
- **v0.14.2** — Subagent silent-leak hole fix (`env | grep` hardening + COMPROMISE flag)

## 📄 License

MIT — see [`LICENSE`](LICENSE). Third-party material distilled into GCW
canon and its sources: [`docs/en/third-party-credits.md`](docs/en/third-party-credits.md).

---

See also: [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [LICENSE](LICENSE)
