# vscode-plugins — GCW plugin marketplace

Agent-plugin marketplace for VS Code Copilot hosting **GCW — General Coding
Workflow**: a full IT-team of Copilot agents packaged as installable plugins.

This repository is a marketplace-repo distribution rebuilt from the canonical
GCW repository by its VS Code plugin integration. Generated content — do not
edit by hand.

## Plugins

| Plugin | Version | Description |
|---|---|---|
| [gcw](plugins/gcw/) | @@VERSION@@ | @@DESCRIPTION@@ |

## Install

1. Open **VS Code**.
2. Command Palette (`Ctrl+Shift+P`) → **Chat: Open Customizations** → **Plugins**.
3. **Configure Marketplaces** → **Add Marketplace** → add this repository:
   `https://github.com/Korrnals/vscode-plugins`
4. Find **gcw** → **Install**, then start a fresh chat session.

## Icon

The GCW artwork lives in this README and in the plugin's README pages only.
Neither supported plugin manifest schema (the legacy Copilot format this
marketplace uses, nor Agent Plugins 1.0) has an icon field, and no
`marketplace.json` declares one — the card renders the README, and the
manifests are kept free of unknown keys.

<div align="center">

<img src="plugins/gcw/assets/icons/gcw.svg" width="96" alt="GCW — General Coding Workflow"/>

</div>

## Coexistence with a flat install

A user who also has GCW installed flat (files under `~/.copilot/agents`,
`~/.copilot/skills`, `~/.copilot/prompts`) keeps the flat copy: VS Code loads
personal files before plugin files, first match wins. Remove the same-name flat
copies to switch to the plugin; instruction files (`.instructions.md`) are not
part of the plugin and stay flat.

## Layout

```text
.github/plugin/marketplace.json   marketplace index (generated)
plugins/gcw/                      self-contained plugin
├── .github/plugin/plugin.json    plugin manifest (Claude Code spec fields)
├── plugin.json                   root copy of the same manifest (byte-equal)
├── agents/                       gcw-*.md Copilot custom agents (no model pins)
├── skills/                       <name>/SKILL.md: workflow skills + slash skills
│                                 (the canon prompt files, converted — prompt
│                                 files run in Local sessions only)
├── assets/icons/gcw.svg          GCW artwork (shown in the README pages only)
├── docs/en/third-party-credits.md  credits + license texts of the design skills' sources
├── README.md / README.ru.md      plugin pages (EN/RU)
└── LICENSE                       MIT
```

Marketplace index and plugin manifests follow the format proven by the
`github/awesome-copilot` default marketplace (Claude Code spec fields;
`metadata.pluginRoot: "./plugins"`).
