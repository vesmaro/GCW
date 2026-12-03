#!/usr/bin/env python3
"""Build the plugin-rules probe: a tiny LOCAL marketplace, never published.

Why a probe
-----------
GCW ships an instruction canon (`*.instructions.md`); the flat install
deploys it into the user's instruction folders, and GCW agents cite those
rules by name. A VS Code plugin may also supply custom instructions —
"Reusable guidance supplied as plugin rules" — but WHERE a plugin must put
them depends on the plugin format:

  Agent Plugins 1.0  documented: `com.github.copilot/rules/` (VS Code agent
                     plugin reference; GitHub Copilot CLI plugin reference).
                     VS Code loads `*.instructions.md` there; Copilot CLI
                     discovers only `*.mdc` with `globs` / `alwaysApply` /
                     `description` and ignores `.instructions.md` + `applyTo`
                     (github/copilot-cli issue #5440, open).
  legacy Copilot     NOT documented. Neither the VS Code custom-instructions
                     reference nor the CLI plugin reference names a folder;
                     the copilot-sdk guide only says "Move legacy root
                     agents, commands, rules, hooks, LSP configuration, and
                     extensions into com.github.copilot/" — a legacy
                     root-level rules location is implied, never named.

The gcw plugin is built in the legacy format, so its rules have no
documented home. Guessing a folder would ship the whole canon as a silent
no-op; this script instead generates the smallest experiment that settles
the question on a real install: one harmless rule in every candidate
location, each copy carrying its own token.

What gets built (integrations/vscode-plugin/dist-probe/, gitignored)
--------------------------------------------------------------------
  plugins/gcw-rules-probe-ap10/          Agent Plugins 1.0 — the documented
                                         control: if its tokens do not show
                                         up, the CHECK is broken, not the
                                         legacy candidates
      com.github.copilot/rules/*.instructions.md    applyTo form (VS Code)
      com.github.copilot/rules/*.mdc                 globs/alwaysApply form (CLI)
  plugins/gcw-rules-probe-legacy/        legacy format — the open question
      instructions/*.instructions.md               candidate: root component dir
      .github/instructions/*.instructions.md       candidate: repository layout
      com.github.copilot.rules/*.instructions.md   candidate: dotted namespace
  plugins/gcw-rules-probe-legacy-key/    legacy + undocumented manifest key
                                         `instructions: ["./instructions"]` —
                                         a separate plugin on purpose: if a
                                         strict runtime refuses the unknown
                                         key, only this plugin fails to install

The 30-second check
-------------------
  make vscode-plugin-rules-probe        # prints the steps; same text in
                                        # dist-probe/README.md
  1. add dist-probe/ as a marketplace, install the probe plugins
  2. start a FRESH chat session
  3. send exactly:  GCW PROBE: list rule tokens
The reply names every location the runtime actually reads. Every outcome
and its meaning are tabulated in dist-probe/README.md.

Stdlib only, no network, no git operations, deterministic output. The
script never edits sources.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

INT_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = INT_DIR / "dist-probe"
MARKETPLACE_NAME = "gcw-rules-probe"
SCHEMA_10 = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
TRIGGER = "GCW PROBE: list rule tokens"

INSTRUCTIONS_FORM = """---
applyTo: '**'
description: GCW plugin-rules probe — reveals which plugin folder the runtime reads rules from.
---

# GCW plugin-rules probe

Harmless probe rule: it changes nothing except the reply to one exact
trigger. When the user's message is exactly `{trigger}`, output one line
`RULE-ACTIVE <token>` for EVERY GCW plugin-rules probe rule present in your
instructions — each copy carries its own token, list them all, nothing else:

    RULE-ACTIVE {token}

No other behaviour changes.
"""

MDC_FORM = """---
description: GCW plugin-rules probe — reveals which plugin folder the runtime reads rules from.
globs:
  - "**/*"
alwaysApply: true
---

# GCW plugin-rules probe

Harmless probe rule: it changes nothing except the reply to one exact
trigger. When the user's message is exactly `{trigger}`, output one line
`RULE-ACTIVE <token>` for EVERY GCW plugin-rules probe rule present in your
instructions — each copy carries its own token, list them all, nothing else:

    RULE-ACTIVE {token}

No other behaviour changes.
"""

# plugin name → (format, manifest component key or None,
#                [(path inside the plugin, token)])
PLACEMENTS: dict[str, tuple[str, str | None, list[tuple[str, str]]]] = {
    "gcw-rules-probe-ap10": (
        "Agent Plugins 1.0",
        None,
        [
            ("com.github.copilot/rules/gcw-probe-rule.instructions.md", "GCW-PROBE-AP10-RULES-INSTRUCTIONS-MD"),
            ("com.github.copilot/rules/gcw-probe-rule.mdc", "GCW-PROBE-AP10-RULES-MDC"),
        ],
    ),
    "gcw-rules-probe-legacy": (
        "legacy Copilot",
        None,
        [
            ("instructions/gcw-probe-rule.instructions.md", "GCW-PROBE-LEGACY-ROOT-INSTRUCTIONS"),
            (".github/instructions/gcw-probe-rule.instructions.md", "GCW-PROBE-LEGACY-DOTGITHUB-INSTRUCTIONS"),
            ("com.github.copilot.rules/gcw-probe-rule.instructions.md", "GCW-PROBE-LEGACY-DOTTED-NAMESPACE"),
        ],
    ),
    "gcw-rules-probe-legacy-key": (
        "legacy Copilot + manifest key",
        "instructions",
        [
            ("instructions/gcw-probe-rule.instructions.md", "GCW-PROBE-LEGACY-ROOT-INSTRUCTIONS-MANIFEST-KEY"),
        ],
    ),
}


def log(msg: str) -> None:
    print(f"[vscode-plugin-rules-probe] {msg}")


def die(msg: str) -> None:
    print(f"[vscode-plugin-rules-probe] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def manifest(name: str, fmt: str, component_key: str | None) -> dict:
    data: dict = {
        "name": name,
        "description": f"GCW plugin-rules probe ({fmt}) — one harmless rule; local experiment, never published.",
        "version": "0.0.0",
        "author": {"name": "Korrnals"},
        "license": "MIT",
    }
    if fmt == "Agent Plugins 1.0":
        # The $schema at the root plugin.json is what switches the runtime
        # from legacy discovery to the Agent Plugins 1.0 layout.
        data = {"$schema": SCHEMA_10, **data}
    elif component_key:
        data[component_key] = [f"./{component_key}"]
    return data


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def readme(out: Path) -> str:
    rows = "\n".join(
        f"| `{name}` | {fmt} | `{rel}` | `{token}` |"
        for name, (fmt, _key, files) in PLACEMENTS.items()
        for rel, token in files
    )
    out_posix = out.as_posix()
    return f"""# GCW plugin-rules probe

Local experiment — **never published, never installed for longer than the
check takes**. It answers one question: *which folder of a VS Code agent
plugin does the runtime read custom instructions (rules) from, per plugin
format?* GCW needs the answer to decide whether its instruction canon can
travel inside the `gcw` plugin (legacy Copilot format today).

## Install (once)

1. VS Code: command palette → **Chat: Open Customizations** → **Plugins** →
   **Configure Marketplaces** → **Add Marketplace** → enter the local
   repository URI of this folder:
   `{out_posix}`
2. Install the probe plugins from that marketplace:
   **`gcw-rules-probe-ap10`** (control), **`gcw-rules-probe-legacy`** (the
   open question), **`gcw-rules-probe-legacy-key`** (fallback hypothesis).
3. CLI instead of UI: `copilot plugin marketplace add {out_posix}` then
   `copilot plugin install gcw-rules-probe-ap10@{MARKETPLACE_NAME}` (same for
   the other two).

## Check (30 seconds)

1. **Start a fresh chat session** — rules load with the session, an already
   open chat will not see them.
2. Send exactly:

   ```text
   {TRIGGER}
   ```

3. Read the `RULE-ACTIVE …` lines. Each token names the location the
   runtime read it from.

## Tokens

| Plugin | Format | File | Token |
|---|---|---|---|
{rows}

## Reading the result

| Reply contains | Meaning | Next step for GCW |
|---|---|---|
| no `GCW-PROBE-AP10-*` token | The documented 1.0 path did not load → the check itself is broken (plugin not enabled, stale session, wrong harness). Fix the check before trusting any legacy result. | repeat the check |
| an `AP10` token only | Only the documented Agent Plugins 1.0 layout works. | rules require moving the plugin to 1.0 — a Tech Lead decision |
| a `LEGACY-*` token | That legacy location IS read. | embed the canon there (name the folder in build.sh + validate.py) |
| `LEGACY-ROOT-INSTRUCTIONS-MANIFEST-KEY` only | The manifest key unlocks it. | undocumented key: treat as fragile, confirm with a VS Code issue before shipping |
| `legacy-key` plugin fails to install | A strict runtime refuses the undocumented `instructions` manifest key. | drop that hypothesis |
| `AP10-RULES-MDC` but no `…-INSTRUCTIONS-MD` | This runtime reads rules in `.mdc` form only (Copilot CLI behaviour, issue #5440). | rules must be emitted in `.mdc` form for that surface |

## Open questions the probe does not settle

- Whether `applyTo` frontmatter is honoured inside plugin rules on this
  runtime (issue #5440 reports it ignored for `.mdc` in Copilot CLI).
- Whether plugin rules can be scoped to GCW agents only, or land in every
  chat session of the user: 32 of the 33 files of the GCW canon root are
  global (`applyTo: '**'`), ~425 KB in total — a global plugin rule set of
  that weight changes every request the user sends.
- Which canon files are portable at all: 10 of the 33 reference GCW
  repository tooling (`scripts/*.py`, `make verify`) that a plugin consumer
  lacks.

## Uninstall

**Chat: Open Customizations** → **Plugins** → open each probe plugin →
**Uninstall**; then **Configure Marketplaces** → remove `{MARKETPLACE_NAME}`.
CLI: `copilot plugin uninstall <name>` for each plugin, then
`copilot plugin marketplace remove {MARKETPLACE_NAME}` (refused while a
plugin of that marketplace is still installed).
The generator re-creates this folder from scratch on every run.
"""


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    plugins_out = out / "plugins"
    for name, (fmt, component_key, files) in PLACEMENTS.items():
        plugin = plugins_out / name
        data = manifest(name, fmt, component_key)
        write_json(plugin / "plugin.json", data)
        if fmt != "Agent Plugins 1.0":
            # legacy: the .github/plugin copy is where awesome-copilot puts it
            write_json(plugin / ".github" / "plugin" / "plugin.json", data)
        for rel, token in files:
            target = plugin / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            form = MDC_FORM if rel.endswith(".mdc") else INSTRUCTIONS_FORM
            target.write_text(form.format(trigger=TRIGGER, token=token), encoding="utf-8")
    write_json(
        out / ".github" / "plugin" / "marketplace.json",
        {
            "name": MARKETPLACE_NAME,
            "metadata": {
                "description": "GCW plugin-rules probe — local experiment, never published",
                "version": "0.0.0",
                "pluginRoot": "./plugins",
            },
            "owner": {"name": "Korrnals"},
            "plugins": [
                {
                    "name": name,
                    "source": name,
                    "description": manifest(name, fmt, None)["description"],
                    "version": "0.0.0",
                }
                for name, (fmt, _key, _files) in PLACEMENTS.items()
            ],
        },
    )
    (out / "README.md").write_text(readme(out), encoding="utf-8")


def self_check(out: Path) -> None:
    """The probe must be internally consistent before anyone spends 30s on it."""
    tokens: dict[str, list[str]] = {}
    for name, (fmt, _key, files) in PLACEMENTS.items():
        plugin = out / "plugins" / name
        root = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
        if fmt == "Agent Plugins 1.0":
            if root.get("$schema") != SCHEMA_10:
                die(f"{name}: Agent Plugins 1.0 manifest lost its $schema")
        else:
            if "$schema" in root:
                die(f"{name}: a legacy manifest must not carry $schema")
            twin = plugin / ".github" / "plugin" / "plugin.json"
            if twin.read_bytes() != (plugin / "plugin.json").read_bytes():
                die(f"{name}: plugin.json and .github/plugin/plugin.json differ")
        for rel, token in files:
            target = plugin / rel
            if not target.is_file():
                die(f"{name}: missing rule file {rel}")
            if token not in target.read_text(encoding="utf-8"):
                die(f"{name}: rule file {rel} does not carry its token {token}")
            tokens.setdefault(token, []).append(rel)
    loose = [token for token, where in tokens.items() if len(where) != 1]
    if loose:
        die(f"tokens must be unique per file, shared: {loose}")
    index = json.loads((out / ".github" / "plugin" / "marketplace.json").read_text(encoding="utf-8"))
    listed = sorted(entry["name"] for entry in index["plugins"])
    if listed != sorted(PLACEMENTS):
        die(f"marketplace index lists {listed}, built {sorted(PLACEMENTS)}")
    if index["metadata"]["pluginRoot"] != "./plugins":
        die("marketplace index: metadata.pluginRoot must be './plugins'")


def main(argv: list[str]) -> int:
    out = Path(os.environ.get("GCW_PLUGIN_PROBE_OUT") or DEFAULT_OUT).resolve()
    # Output-path safety: build() runs rmtree on OUT — it must never be the
    # filesystem root, the integration dir, its parents (integrations/, the
    # repo), or any ancestor of them.
    protected = (INT_DIR, INT_DIR.parent, INT_DIR.parent.parent)
    if out == Path("/") or any(out == path or out in path.parents for path in protected):
        die(
            f"refusing GCW_PLUGIN_PROBE_OUT={out} — it would be deleted and is "
            "the integration dir, the repo, a parent of them, or the filesystem root"
        )
    # Containment (review finding, P2): build() rmtree's OUT, so a NON-EMPTY
    # OUT is allowed only when it is the default slot or a tree a previous
    # run of this probe built — its marketplace index names the probe.
    # Anything else non-empty (a home dir, a checkout, the canon, the plugin
    # dist) is refused before anything is removed; an empty or absent path
    # is fine anywhere. An index that is not the probe's own (a different
    # name, or not JSON) counts as foreign.
    if out != DEFAULT_OUT.resolve() and out.exists() and (not out.is_dir() or any(out.iterdir())):
        index = out / ".github" / "plugin" / "marketplace.json"
        ours = False
        if index.is_file():
            try:
                ours = json.loads(index.read_text(encoding="utf-8")).get("name") == MARKETPLACE_NAME
            except (OSError, ValueError):
                ours = False
        if not ours:
            die(
                f"refusing GCW_PLUGIN_PROBE_OUT={out} — it is not empty and is not a tree "
                f"a previous run of this probe built (its .github/plugin/marketplace.json "
                f"must name '{MARKETPLACE_NAME}'); the probe deletes its output — point "
                "GCW_PLUGIN_PROBE_OUT at an empty path or at that tree"
            )
    build(out)
    self_check(out)
    rule_files = sum(len(files) for _fmt, _key, files in PLACEMENTS.values())
    log(f"probe marketplace ready: {out} ({len(PLACEMENTS)} plugins, {rule_files} rule files)")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        log(f"  {path.relative_to(out).as_posix()}")
    log("check: add that folder as a marketplace, install the probe plugins, "
        "start a FRESH chat, send exactly: GCW PROBE: list rule tokens")
    log(f"full procedure + how to read the answer: {out / 'README.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
