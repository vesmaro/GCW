#!/usr/bin/env python3
"""Validate the built VS Code marketplace plugin distribution (dist/).

S2a-v1 refactor (2026-12-04): every policy, generator and validator
function now lives in the ENGINE module ``installer/vscode_plugin_build.py``
— one definition shared with build.sh (which applies the policy while
building) and with the installer engine profile ``vscode-plugin`` (which
validates before publishing). This script is the CLI shim: it re-exports
the module and keeps only the command-line surface, whose defaults resolve
against THIS script's location (the dist beside it, the canon repo two
levels up). All docstrings/refusal texts are preserved verbatim from the
pre-refactor validate.py — the tests pin them.

Checks the generated tree against the format proven by the shipped
github/awesome-copilot default marketplace:

- plugin.json: valid JSON, exactly the known Claude Code spec fields
  (unknown keys are rejected — strict runtimes discard them), name /
  version / author / repository / license / path arrays sane, NO icon key
  (the icon lives in README + assets/icons/), root and .github/plugin/
  copies byte-equal;
- every path referenced by the manifest exists;
- agents: gcw-*.md with frontmatter, GCW tier/profile keys RESOLVED
  (no `model_tier:` / `tool_profile:` left — the engine translator must
  have run), name + description present, AND portable (the policies in
  the engine module: no GCW-internal keys, no undocumented keys, NO
  `model:` pin at all — the user picks the model in the UI, every pin
  shipped so far is unresolvable there —, a `tools:` list the GCW→VS Code
  tool map can account for, and the VS Code adapter note in a body that
  mandates delegation);
- skills: every dir has SKILL.md, the frontmatter `name` equals the dir
  name and the name is plain kebab-case (VS Code silently fails to load
  anything else);
- slash skills — exactly one skill per canon prompt: VS Code runs prompt
  files only in Local harness sessions and the Local harness is deprecated
  (removal February 2027), so every canon prompt is generated into
  skills/<name>/SKILL.md; the validator recomputes what each canon prompt
  must produce and compares byte for byte, and refuses a skill that is
  neither a canon skill nor a canon prompt;
- no commands/ dir and no `commands` manifest key (a prompt file shipped
  as a prompt file reaches no Copilot session);
- marketplace index (.github/plugin/marketplace.json): awesome-copilot
  shape, pluginRoot "./plugins", single gcw entry whose version matches
  the plugin manifest;
- README pages: the machine-checkable counters line matches the actual
  counts, and the generated slash-skill table has one row per slash skill;
- no instructions/ dir inside the plugin (instructions are never packaged);
- content hygiene over every text file of the dist: FAIL on references to
  `drafts/` (internal drafts never ship), on absolute home paths (a private
  desk never ships) and on mangled path placeholders — a path with an empty
  segment (`plugins//plugin.json`), the trace of a `<name>` an upstream
  sanitizer ate; dangling repo-relative references are counted and reported
  (see scan_links);
- MCP servers referenced by agent `tools:` are reported in the summary (on a
  passing dist the tool map has already dropped them all, so it reads
  "none"); unresolvable tool NAMES fail — see the tool map in the engine
  module;
- LICENSE + icon asset present.

Exit 0 on pass, 1 on any finding. Stdlib only, no network.

Three policies live in the engine module as the single source of truth for
BOTH enforcement points — build.sh applies them while building, validate()
judges the dist by the very same code:

- the agent-frontmatter portability policy (DOCUMENTED_AGENT_KEYS,
  GCW_INTERNAL_AGENT_KEYS and the helpers around them) with the never-pin
  rule: a `model:` key in any dist output is exactly one finding — the
  output never pins a model, the user picks one in the UI;
- the GCW→VS Code tool map (VSCODE_TOOL_MAP / VSCODE_TOOL_DROPS /
  VSCODE_TOOL_PASSTHROUGH / VSCODE_TOOL_APPEND and vscode_tools, plus the
  adapter note a delegation-mandating body must carry);
- the prompt-to-skill conversion (prompt_skill and the constants around it).

Usage:
  validate.py [DIST] [--src CANON | --no-canon] [--report-links]

  --src CANON         the canon tree the dist was built from; the slash-skill
                      parity is checked against it. Default: $GCW_SRC, else
                      the repository this script sits in
  --no-canon          no canon tree at hand: the parity check is SKIPPED and
                      reported as skipped — an explicit decision, never a
                      silent one
  --report-links       print every dangling reference and mangled path
                       placeholder, not only the counts
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# The engine module lives at <repo>/installer/, two levels above this
# script. Bootstrap the path BEFORE the import so the shim works both as a
# script (sys.path[0] = this dir) and under importlib in the tests.
_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from installer.vscode_plugin_build import (  # noqa: E402
    BuildRefused,
    CANON_PROMPT_GLOB,
    CANON_SKILL_GLOB,
    DOCUMENTED_AGENT_KEYS,
    EXPECTED_AUTHOR,
    EXPECTED_LICENSE,
    EXPECTED_NAME,
    EXPECTED_REPOSITORY,
    FORBIDDEN_MANIFEST_FIELDS,
    GCW_INTERNAL_AGENT_KEYS,
    KNOWN_MANIFEST_FIELDS,
    PLUGIN_NAME_RE,
    PROMPT_SKILL_CARRIED,
    PROMPT_SKILL_KEYS,
    PromptSkillError,
    Report,
    SEMVER_RE,
    SKILL_DESCRIPTION_MAX,
    SKILL_NAME_MAX,
    SKILL_NAME_RE,
    SPLIT_TABLE_RE,
    VSCODE_ADAPTER_NOTE,
    VSCODE_DELEGATION_RE,
    VSCODE_KNOWN_TOOLS,
    VSCODE_TOOL_APPEND,
    VSCODE_TOOL_DROPS,
    VSCODE_TOOL_MAP,
    VSCODE_TOOL_PASSTHROUGH,
    agent_frontmatter_findings,
    canon_prompts,
    canon_skill_names,
    count_model_pins,
    expected_prompt_skill,
    frontmatter,
    frontmatter_entries,
    join_frontmatter,
    mangled_paths,
    mcp_servers,
    model_entries,
    prompt_scalars,
    prompt_skill,
    scan_links,
    split_frontmatter,
    summarize,
    text_files,
    tools_entries,
    validate,
    vscode_tools,
)

USAGE = "usage: validate.py [DIST] [--src CANON | --no-canon] [--report-links]"
KNOWN_FLAGS = {"--report-links", "--no-canon"}


def main(argv: list[str] | None = None) -> int:
    rest = list(sys.argv[1:] if argv is None else argv)

    def usage(problem: str | None = None) -> int:
        if problem:
            print(problem, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    src_flag: str | None = None
    if "--src" in rest:
        at = rest.index("--src")
        if at + 1 >= len(rest) or rest[at + 1].startswith("--"):
            return usage("--src needs a path")
        src_flag = rest[at + 1]
        del rest[at: at + 2]
    unknown_flags = sorted({a for a in rest if a.startswith("--")} - KNOWN_FLAGS)
    if unknown_flags:
        return usage(f"unknown option(s): {unknown_flags}")
    positional = [a for a in rest if not a.startswith("--")]
    if len(positional) > 1:
        return usage()
    if src_flag is not None and "--no-canon" in rest:
        return usage("--src and --no-canon are mutually exclusive")

    dist = Path(positional[0]) if positional else Path(__file__).resolve().parent / "dist"
    if not dist.is_dir():
        print(f"[vscode-plugin] ERROR: dist not built: {dist}")
        return 1
    # The canon tree: --src, else $GCW_SRC (as build.sh reads it), else the
    # repository this script sits in. None only by an explicit --no-canon.
    canon = None
    if "--no-canon" not in rest:
        canon = Path(src_flag or os.environ.get("GCW_SRC") or Path(__file__).resolve().parents[2])

    rep = validate(dist, canon=canon)
    if "--report-links" in rest and dist.joinpath("plugins", "gcw").is_dir():
        drafts, homes, dangling, mangled = scan_links(dist)
        for title, rows in (("drafts/", drafts), ("home path", homes), ("dangling", dangling), ("mangled", mangled)):
            for rel, ref in rows:
                print(f"  [{title}] {rel} -> {ref}")
    if rep.failures:
        print(f"[vscode-plugin] FAIL: {len(rep.failures)} finding(s) in {dist}")
        for f in rep.failures:
            print(f"  - {f}")
        return 1
    for warning in rep.warnings:
        print(f"[vscode-plugin] note: {warning}")
    print(f"[vscode-plugin] OK: dist valid ({summarize(dist, canon=canon)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
