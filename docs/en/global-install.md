# Global Install Guide (GCW)

> **GCW**=**G**ithub **C**opilot **W**orkflow

Install GCW customizations into your global VS Code Copilot profile (`~/.copilot/`).

## Recommended install

```bash

cd /path/to/GCW
make install-all
make install-instructions

```

This installs skills, agents, and global instructions.

## Granular install

| Command | Installs | | --- | --- | | `make install-skills`| All skills | |`make install-agents`| All agents | |`make install-instructions`| Global instructions | |`make install-plugin PLUGIN=gcw-docs`| One plugin bundle | |`make install-skill SKILL=name`| One skill | |`make install-agent AGENT=name` | One agent |

## Installed paths

- Skills: `~/.copilot/skills/`
- Agents: `~/.copilot/agents/`
- Instructions: `~/.copilot/instructions/`
- Prompts: `~/.copilot/prompts/` (from plugin prompts)
- Plugin support files: `~/.copilot/plugins/<plugin>/`
- Plugin registry: `~/.copilot/installed-plugins/_local/`

## Verify and inspect

```bash

make verify
python3 scripts/manage_customizations.py list-installed

```

## Update and cleanup

```bash

make update
make uninstall-all

```

To reset profile manually:

```bash

rm -rf ~/.copilot/skills ~/.copilot/agents ~/.copilot/instructions ~/.copilot/prompts ~/.copilot/plugins
~/.copilot/installed-plugins

```
