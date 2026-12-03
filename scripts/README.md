# Manage customizations script (GCW)

> **GCW**=**G**ithub **C**opilot **W**orkflow

**English** | [Русский](README.ru.md)

<!-- NAVIGATION: START -->
**Navigation / Навигация**

- Project
  - [Overview — Quickstart & structure](../README.md)
- Docs
  - [Getting Started — one-page quick start](../docs/en/getting-started.md)
- Scripts
  - [manage_customizations — installer/uninstaller](README.md)

<!-- NAVIGATION: END -->

This folder contains `manage_customizations.py` — a small tool to list,
install, and uninstall the example skills and agents in this project into your
user profile (`~/.copilot/skills`,`~/.copilot/agents`) or into a workspace
(`.github/skills`,`.github/agents`).

Quick examples

List available skills and agents in the repo:

```bash

python3 scripts/manage_customizations.py list

```

Install a single skill globally:

```bash

python3 scripts/manage_customizations.py install-skill gcw-skill-creator --target global

```

Install all skills and agents for your current user:

```bash

python3 scripts/manage_customizations.py install-all

```

Interactive mode (choose from a menu):

```bash

python3 scripts/manage_customizations.py interactive

```

Personal skills in `~/.copilot/skills/<name>/SKILL.md` and personal agents in
`~/.copilot/agents/.agent.md` are auto-discovered by VS Code Copilot.
No `settings.json` changes are required for a global install.
