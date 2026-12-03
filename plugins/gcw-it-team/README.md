# 👥 gcw-it-team (bundle)

Meta-plugin that installs the **full GCW IT team** in one command. Tracks `installed_via: "bundle:gcw-it-team"` per
included plugin so the individual plugins can still be installed standalone without duplication.

## What it installs

| Plugin | Role in team | | --- | --- | | `gcw-product`| Product Architect, Product Analyst, Data Analyst | |`gcw-engineering`| Tech Lead, Senior System Engineer, Senior DBA, Task Manager | |`gcw-frontend`| Senior Frontend Developer | |`gcw-qa`| Senior QA Engineer | |`gcw-ops`| SRE / DevOps | |`gcw-security`| Senior Security Engineer | |`gcw-techwriter`| Tech Writer | |`gcw-research`| Researcher (deep Q&A) | |`gcw-troubleshoot`| Troubleshooter | |`gcw-code-review`| Code Reviewer | |`gcw-docs`| Docs Writer (strengthened with LaTeX/Markdown/PDF skills) | |`gcw-model-ops` | Model Manager |

## Bundle semantics

- `install-plugin gcw-it-team`installs only those`includes`that are not already installed; existing **manual** installs stay marked`installed_via: "manual"` and are not overwritten.
- `install-plugin gcw-engineering` (or any other included plugin) is a **no-op** with a message if the bundle is already installed.
- `uninstall-plugin gcw-engineering`is **rejected** if it was installed via the bundle — uninstall the bundle instead, or use`--force`.
- `uninstall-plugin gcw-it-team` removes only the plugins owned by this bundle; manual installs survive.

## Status

Scaffold only. Bundle wiring in the installer is added in slice 10 of the IT-team rollout.
