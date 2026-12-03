# GCW Docs plugin

One plugin bundle in the GCW `gcw-*` suite, focused on documentation workflows.
It packages docs-specific skills and agents so they can be installed and updated independently from other GCW plugins.

Installation (global):

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target global

```

Installation (workspace):

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target workspace --workspace-path /path/to/repo

```

Uninstall:

```bash

python3 scripts/manage_customizations.py uninstall-plugin gcw-docs --target global

```

Notes:

- The plugin manifest references skills under `skills/`and agents under`agents/` in this repo.
- Plugin support files are copied to `~/.copilot/plugins/gcw-docs/`(global) or`.github/plugins/gcw-docs/` (workspace).
- Plugin prompts are copied to `~/.copilot/prompts/`(global) or`.github/prompts/` (workspace) and removed on uninstall when owned by this plugin.
- VS Code auto-discovers personal skills in `~/.copilot/skills/<name>/`and personal agents in`~/.copilot/agents/.agent.md`. No`settings.json` changes are required for a global install.
