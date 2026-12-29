# ZCode Integration

**English** | [Русский](../ru/zcode_integration.md)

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

GCW can deploy its full asset set into a **zcode** user profile — the same
canonical repo now feeds both VS Code Copilot (`make install-all`) and zcode
(`make install-zcode`, which runs the installer engine).

## What gets deployed

| GCW source | zcode target | Translation |
|---|---|---|
| `plugins/<p>/skills/<name>/` (112) | `<zhome>/skills/<name>/` | verbatim copy; `.github/instructions/…` paths inside `SKILL.md` are rewritten to the deployed canon |
| `plugins/<p>/agents/*.agent.md` (40) | `<zhome>/agents/gcw-<slug>.md` | frontmatter rebuilt for zcode (`name`, `description`, `tools`); body translated (`runSubagent`→`Agent`, `agentName="GCW: X"`→`subagent_type="gcw-x"`, `@GCW: X`→`gcw-x`) + a runtime-adapter preamble maps Copilot tool names to zcode tools |
| `.github/instructions/*.instructions.md` (25) | `<zhome>/gcw/instructions/*.md` | verbatim reference copies (the full canon, read on demand) |
| generated | `<zhome>/AGENTS.md` | managed block (markers `gcw:begin`/`gcw:end`): always-on core — language, behavior, hard safety gates, memory-gates pointer (the canon ships from the Vesma integration pack), delegation adapter, canon index |
| `plugins/<p>/prompts/*.prompt.md` (9) | `<zhome>/commands/<name>.md` | slash commands (`/gcw-tasks`, `/gcw-review`, …) |

The repo holds 124 skills; none of them is a memory-harness skill — that
layer was handed off to the Vesma integration pack (2026-10-01) and ships
exclusively via `vesma integration setup`. The installer keeps a handoff
list of pack atom names (`HANDOFF_SKILLS`): it prints a pointer notice for
each and `verify` treats them as handed-off, not missing.

`<zhome>` is the zcode storage root (`~/.zcode` of the box where zcode runs).
GCW never loads 5 000+ lines of instructions into every session — the
always-on core is a distillation; the full canon stays one `Read` away
(token economics).

### Tool-profile translation

Copilot tool names map to zcode's registry: `read`→Read, `search`→Grep+Glob,
`execute`→Bash, `edit`→Edit+Write+ApplyPatch, `web`→WebFetch+WebSearch,
`todos`→TodoWrite, `agent`→Agent. Copilot-only tools (`browser`, `vscode`,
`dbclient-*`, notebook/python-env, `a2a-orchestrator/*`, `vesma/*` wildcards)
are dropped from the concrete list; the adapter preamble tells the agent to
state the limitation instead of improvising. The memory layer ships from the
Vesma integration pack (`vesma integration setup`); its tools surface as the
`mcp__plugin_vesma_vesma__*` MCP tools (plugin-namespaced — zcode binds MCP
session tools only as `mcp__plugin_<pluginId>_<serverName>__<tool>`).

## Usage

The canonical install path is the **installer engine** (resolve → lock →
install). `make install-zcode` runs it in command form:

```bash
# from the repo root (any box that can see both the repo and the target home)
make install-zcode ZCODE_HOME=/path/to/<home>/.zcode   # installer engine
make install-zcode ZCODE_HOME=... DRY_RUN=1            # plan preview — the same gates, no writes
make install-zcode ZCODE_HOME=... ADOPT=1              # one-time adoption of a bridge-installed profile
```

`ZCODE_HOME` maps to the engine's `--home`; omit it to target `~/.zcode` of
the invoking user. Pass it in command form only (`ZCODE_HOME=dir make ...`
does not survive the distrobox `make` shim on this machine). `ADOPT=1`
(`--adopt-root`) is the named unlock for the fail-closed `UNCLAIMED-ROOT`
verdict: a profile installed by the deprecated bridge (below) carries no
engine ownership records, so the first engine install into it refuses —
`ADOPT=1` re-claims the existing GCW artifacts as ownership records (records
only, files untouched). `FORCE` is bridge-only and **refused** on this
target: the engine never overwrites non-GCW-owned files, so there is no
`--force` to pass.

### Install-claims manifest (claims workflow)

A profile root can legitimately hold foreign top-level directories —
harness-native storage the GCW native set does not know (workspaces,
worktrees, per-machine caches). The G1 preflight refuses such content with
`UNCLAIMED-ROOT`. An **install-claims manifest** documents that territory
instead of hiding it: the operator records one claim per directory, and the
gate then EXCLUDES exactly the claimed names — zero operations on them.
The default never widens: without the manifest, or without a valid claim
matching the directory, the refusal is byte-for-byte the `UNCLAIMED-ROOT`
of today. A claim never whitelists GCW content — ownership records and GCW
markers outrank claims.

The manifest lives outside the profile root, at
`~/.config/gcw/install-claims.json` (`$XDG_CONFIG_HOME` respected when set
to an absolute path). Claims apply to root-role directories only, one bare
top-level name per claim — no globs, no `..`, no absolute paths.

**Workflow: add → install → report**

```bash
# 1. claim a foreign directory (explicit confirm on every record)
python3 -m installer claims add --path NAME --reason TEXT [--ttl-days N] [--yes]

# 2. install / preview — the gate excludes the claimed directories
python3 -m installer install --profile zcode all --dry-run   # same gates, no writes
python3 -m installer install --profile zcode all

# 3. the report lists every applied claim (real and dry runs alike):
#      summary line: ... adopted-root=0 claims=1
#        claimed-exclude: workspace @ /home/<user>/.zcode

# re-arm: remove a stale claim (the directory refuses again as before)
python3 -m installer claims remove --path NAME [--yes]
```

`add` validates the target (it must exist as a directory under a profile
root and must not be GCW content) and prints the expiry date. Without
`--yes` it asks for confirmation on a TTY and refuses non-interactively
(exit 2) — explicit confirm is mandatory. Agents never write the manifest
directly: `add`/`remove` with an explicit confirm are the only writers.

**Fail-closed verdicts**

| Situation | Verdict |
|---|---|
| Claimed directory present, claim valid | EXCLUDE — zero operations on it |
| Claim TTL expired | REFUSE (`INSTALL-CLAIMS`) — the message names the expiry date |
| Corrupt / unreadable manifest, `schema_version` mismatch, schema-invalid record (glob, `..`, absolute path) | REFUSE (`INSTALL-CLAIMS`) — the whole install refuses |
| Claimed directory vanished | WARN + prune hint (`installer claims remove --path NAME`) |
| Listing fingerprint drift (claimed vs observed) | WARN — still excluded; refresh via remove + add |
| No manifest, or no valid claim for the directory | `UNCLAIMED-ROOT` refusal — the default, unchanged |

TTL defaults to 90 days at add time (`--ttl-days` overrides within
`1..3650`). An expired claim refuses fail-closed by design — re-add with a
fresh fingerprint, or prune the claim with `installer claims remove`.

### Deprecated legacy bridge (cleanup-only)

`integrations/zcode/install_zcode.py` is **deprecated since v0.55.0** and
warns on stderr on every run; no removal date is promised (owner decision).
Three Makefile targets stay on the bridge because the engine does not have
those flows yet (the engine removal flow arrives with the F2 uninstall
scope):

```bash
make uninstall-zcode ZCODE_HOME=...   # remove what the bridge's manifest records
make list-zcode     ZCODE_HOME=...    # list GCW-owned files in the zcode profile
make verify-zcode   ZCODE_HOME=...    # deployed vs repo (converted form)
```

The bridge's own install commands remain only as the deliberate
force-overwrite escape hatch (`install-all --zcode-home <dir> --force`) —
the engine target refuses `FORCE`. The ambiguous-HOME fail-fast
(`refuse_ambiguous_home`, installer-home-hardening 2026-11-10) still lives
in the bridge module: `make install-zcode` without an explicit
`ZCODE_HOME` runs it as a pre-guard before the engine, so a multi-profile
machine refuses to guess.

### Cross-box layout (this workstation)

The repo and the IDE runtime may live in different distrobox box homes.
Both are plain host directories, so the installer writes across boxes via
absolute paths. The canonical repo path recorded in deployed artifacts is
`<project-root>` (valid from
every box). If your layout differs, override with `GCW_REPO_CANONICAL` or
`--repo-canonical`.

### Provenance normalization (#96)

Inside a container the same tree is reachable as `/run/host/<path>`, and
GNU make's `$(abspath ...)` (used for the exported `GCW_REPO_CANONICAL`)
resolves against the kernel `getcwd` — i.e. the `/run/host` view. Both the
write and the verify paths normalize through the `/run/host ↔ canonical`
map: deploys record canonical provenance regardless of how the installer
was invoked, and deployed files carrying the historical `/run/host` form
verify green (genuine content drift still fails).

## Retired mirror surface — `~/.agents/skills` (#98)

`~/.agents/skills` is a second skill-discovery root on this box (the Pi
bridge and the Vesma pack deploy there too). Until the 2026-12-16
retirement (per-channel isolation, owner word + ArchCom D-MH1) the
installer kept a managed mirror there, refreshing every **same-named GCW
skill** with the bytes it deployed to `.zcode`. The write path is now
gone: `install-all` no longer creates or refreshes anything under
`~/.agents/skills` — each harness channel keeps its own isolated catalog
— and `verify-zcode` no longer drift-checks the mirror.

The cleanup half of the old cycle stays, so the surface converges down,
never up: mirror skills recorded in `manifest["mirror"]` whose name left
the GCW set are removed by the next install run, records whose deployed
dir vanished are pruned, and `uninstall-zcode` removes every recorded
leftover. Foreign mirror entries (`vesma-*`, native Pi skills, stray
files) are never touched.

## Ownership and safety

- Everything GCW deploys is tracked in `<zhome>/gcw/manifest.json`.
- Manifest entries whose deployed file no longer exists are pruned whenever
  the manifest is saved (single criterion: file existence) — after the
  deployed set shrinks (e.g. the Vesma handoff) the manifest cannot keep
  listing absent files.
- The reverse case is handled at the same point: a manifest-recorded file
  that is still on disk while the repo no longer ships the entity (an agent
  or plugin removed from the GCW set) is deleted and its record dropped by
  the next install run — entity removal converges without a manual
  uninstall. `HANDOFF_SKILLS` are exempt (not a set removal), and files
  without a manifest record are never touched.
- Files that exist but are **not** GCW-owned (e.g. zcode-native `vesma-*`
  pack skills) are never overwritten — the installer skips them with a warning;
  `FORCE=1` / `--force` overrides.
- `uninstall-zcode` removes only manifest-listed files, strips the AGENTS.md
  managed block, and leaves any user-authored content in `AGENTS.md` intact.
- `verify-zcode` reports `MISSING` / `DRIFT` per file (recomputed expected
  content) and `FOREIGN` for present-but-not-ours skills.

## Subagent session-record hygiene

Delegated (Agent-tool) sessions persist per-subagent session records
(`sess_subagent_*`) in the runtime's session store. They accumulate
without bound across waves of parallel lanes and are not cleaned by GCW
installs. Operational discipline (issue #53, practice 5 — field-proven
on an internal project):

- **Archive after each lane collects results.** Once a lane's outputs are
  collected into the orchestrating session (or committed to the repo),
  its `sess_subagent_*` records are routine archival candidates — archive
  or prune them; do not let a long multi-lane session pile up hundreds.
- **Back up the store before bulk edits.** Any bulk archival/deletion of
  session records is a destructive action
  (`destructive-actions.instructions.md`): copy/backup the session DB
  first, confirm, then edit. Never prune unbacked records.
- Archived records still recall via memory checkpoints — the checkpoint
  (the checkpoint gate of the memory canon, now shipped with the Vesma
  integration pack) is the durable artefact, the
  raw subagent record is the scratch layer.

## Activation caveat

zcode resolves the subagent registry at **session start**. After
`make install-zcode`, restart the zcode session/window — until then the
Agent tool only offers the built-ins (`general-purpose`, `Explore`). This is
the same pattern as the Copilot "Reload Window" requirement after
`make install-all`.

## Source of truth

Agent/skill/instruction **sources stay in this repo**; deployed zcode files
are generated (each carries a provenance comment). Never edit deployed
copies — edit the source and re-run `make install-zcode` (checksum-based
`verify-zcode` catches drift).
