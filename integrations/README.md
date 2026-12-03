# Integrations

GCW ships its agent/skill canon into multiple runtimes. Each integration lives
in its own subdirectory with its own installer + docs, and a matching block of
Makefile targets.

## Integrations

| Integration | Status | Directory | Make targets | Docs |
|---|---|---|---|---|
| **copilot** (VS Code Copilot Chat) | Implemented (native/source) | `plugins/`, `skills-canonical/`, `scripts/manage_customizations.py` | `make install-all` / `uninstall-all` / `list-installed` / `verify` | [getting-started](../docs/en/getting-started.md) |
| **zcode** | Implemented | [`zcode/`](zcode/) — `install_zcode.py` | `make install-zcode` / `uninstall-zcode` / `list-zcode` / `verify-zcode` | [EN](../docs/en/zcode_integration.md) · [RU](../docs/ru/zcode_integration.md) |
| **pi** (`pi-coding-agent` + `pi-subagents`) | Implemented | [`pi/`](pi/) — `install.sh`, `build-bridge.py`, generated `agents/`+`skills/` | `make pi-build` / `pi-install` / `pi-link` / `pi-uninstall` / `pi-list` / `pi-verify` / `pi-clean` | [EN](../docs/en/pi_integration.md) · [RU](../docs/ru/pi_integration.md) |
| **hermes** (Hermes↔VSCode cross-session) | **Proposed** (not implemented) | [`hermes/`](hermes/) — committee record only | `make hermes-status` | [hermes/README.md](hermes/README.md) |
| **vscode-plugin** (VS Code agent-plugin marketplace dist) | Implemented (producer) | [`vscode-plugin/`](vscode-plugin/) — `build.sh`, `validate.py`, generated `dist/` (gitignored) | `make build-vscode-plugin` / `verify-vscode-plugin` | [EN](../docs/en/vscode_plugin_integration.md) · [RU](../docs/ru/vscode_plugin_integration.md) |

## Common command shape

Every implemented integration exposes the same four verbs so they are
memorable across runtimes:

- `install` — deploy GCW assets into the target runtime
- `uninstall` — remove only what the integration installed (tracked ownership)
- `list` — show what is installed + cross-check against the target
- `verify` — drift-check deployed vs repo sources

Integrations with a separate generate step or generated artifacts add:
`build` (regenerate from canon), `link` (symlink mode), `clean` (drop generated
artifacts). Producer-style integrations that emit a distributable instead of
deploying into a runtime home (vscode-plugin) keep just `build` + `verify`
(build `--check` drift gate + structural validator). zcode translates inline (no separate `build`/`link`/`clean`); pi
has all three because it commits a generated bridge for review.

## Layout convention

```text
integrations/
├── README.md            this index
├── zcode/
│   ├── install_zcode.py   Copilot→zcode translation + deploy
│   └── (docs live in docs/{en,ru}/zcode_integration.md)
├── pi/
│   ├── install.sh         copy/link/uninstall/list
│   ├── build-bridge.py    regenerate pi/agents + pi/skills from GCW plugins
│   ├── manifest.json      plugin→pi-agent/skill mapping (source of truth)
│   ├── exclusions.txt     GCW skills NOT installed (native Pi skill wins)
│   ├── installed.json     written by install.sh; tracks what was installed
│   ├── README.md          design + translation table + limitations
│   ├── agents/            generated Pi-format subagent agents (gcw-*.md)
│   └── skills/            generated Pi skills (<name>/SKILL.md)
├── hermes/
│   ├── README.md          status: PROPOSED + what would need to be built
│   ├── proposal.md        ArchCom proposal (gathered from sessions)
│   ├── contract.md        architectural contract
│   └── task-breakdown.md  task breakdown
└── vscode-plugin/
    ├── build.sh           marketplace-dist builder (+ --check freshness gate)
    ├── validate.py        dist structure validator (spec fields, counters)
    ├── templates/         plugin + marketplace README templates (tokens)
    ├── assets/icons/      designer icon shipped with the plugin
    └── dist/              GENERATED marketplace-repo layout (gitignored)
```

Integration docs (human-facing) stay under `docs/{en,ru}/<name>_integration.md`
to match the existing bilingual docs layout; the `integrations/<name>/`
directory holds the executable installer + machine-readable manifests.

## Adding a new integration

1. Create `integrations/<name>/` with an installer (`install_<name>.py` or
   `install.sh`) that owns its own deploy + ownership manifest.
2. Add Makefile targets following the common shape above (group under the
   `# ── Integrations ──` block).
3. Add `docs/en/<name>_integration.md` + `docs/ru/<name>_integration.md`
   (mirror the zcode/pi doc structure).
4. Add a one-line subsection to `README.md` + `README.ru.md` after the existing
   integration subsections.
5. Add a row to this index + the README project-structure tree.
6. `make verify` must stay green; if the integration has generated artifacts,
   add a `<name>-verify` drift gate.