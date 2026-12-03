#!/usr/bin/env python3
"""install_zcode.py — GCW → zcode integration installer.

Deploys the GCW asset set (skills, agents, instructions, prompts) into a
zcode user profile, translating Copilot-specific constructs into their
zcode equivalents:

    skills        plugins/<p>/skills/<name>/   →  <zhome>/skills/<name>/          (verbatim + path rewrite)
    agents        plugins/<p>/agents/*.agent.md →  <zhome>/agents/gcw-<slug>.md   (frontmatter + body translation)
    instructions  .github/instructions/*.md     →  <zhome>/gcw/instructions/*.md  (verbatim reference canon)
    prompts       plugins/<p>/prompts/*.md      →  <zcode>/commands/<name>.md     (slash commands)
    AGENTS.md     generated managed block with the always-on core + canon index
    mirror        <home>/.agents/skills/<name>/ refreshed with the same bytes
                  as .zcode on install-all (issue #98: a harness session can
                  load GCW skills from either discovery root; only same-named
                  GCW skills are written — foreign mirror entries, e.g.
                  vesma-* or native Pi skills, are never touched)

zcode facts this translation relies on (verified against the zcode client):
    user skills      <storage>/skills/<name>/SKILL.md          (storage default: ~/.zcode)
    user subagents   <storage>/agents/<name>.md                (frontmatter: name, description,
                                                               tools, model, permissionMode, ...)
    user commands    <storage>/commands/<name>.md              (frontmatter: description, argument-hint)
    instructions     ~/.zcode/AGENTS.md (user) — the only always-on instruction surface
    zcode tool names Read Write Edit ApplyPatch Bash Glob Grep WebFetch WebSearch
                     TodoRead TodoWrite Agent Task Skill mcp__<server>__<tool>

Ownership is tracked in <zhome>/gcw/manifest.json: files not owned by GCW
(e.g. zcode-native vesma-<atom> skills from the memory pack) are never
overwritten unless --force and never deleted. Entities that leave the repo
set are removed by the next install run (manifest-driven removal cycle —
the mirror of prune_manifest, same semantics as the Copilot installer's
manifest-driven orphan purge).

Usage (via Makefile):
  make install-zcode [ZCODE_HOME=dir] [DRY_RUN=1] [FORCE=1]
  make uninstall-zcode [ZCODE_HOME=dir]
  make list-zcode [ZCODE_HOME=dir]
  make verify-zcode [ZCODE_HOME=dir]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Reuse repo discovery from the Copilot installer — single source of truth
# for plugin/skill/agent enumeration and the tool-profile catalog.
# The installer imports shared helpers from the repo's scripts/ dir (manage_customizations).
# Resolve scripts/ relative to this file so the script works from its integrations/zcode/ home.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
import manage_customizations as mc  # noqa: E402

REPO_ROOT = mc.REPO_ROOT
INSTRUCTIONS_SRC = mc.INSTRUCTIONS_SRC
# Display form of the repo path used in deployed artifacts. The installer may
# run under a host python (distrobox wrapper) that resolves the distrobox home
# through symlinks to a /run/host/... view; deployed files should point at a
# path valid from every box. /run/host/<path> maps to the same tree as <path>
# on the shared /var home, so stripping the prefix yields the canonical form.
# Read lazily; env var and --repo-canonical override.
_DEFAULT_REPO_DISPLAY = str(REPO_ROOT)

# Kernel-view prefix of the host mount (issue #96): inside a container the
# same tree is reachable as /run/host/<canonical-path>; python's getcwd /
# Path.resolve report the kernel view while the shell's $PWD shows the
# canonical form. Every provenance comparison normalizes across this map.
_RUN_HOST_PREFIX = "/run/host"


def strip_run_host_prefix(path: str) -> str:
    """Map the container host-mount view /run/host/<X> to canonical <X>."""
    if path.startswith(_RUN_HOST_PREFIX + "/"):
        return path[len(_RUN_HOST_PREFIX):]
    return path


def repo_display() -> str:
    # Every source is normalized through the /run/host map (issue #96):
    # GNU make's $(abspath ...) resolves against the KERNEL getcwd, so the
    # Makefile exports GCW_REPO_CANONICAL=/run/host/var/home/... — the
    # override must not bypass the canonicalization it exists to provide.
    if _REPO_CANONICAL_OVERRIDE:
        return strip_run_host_prefix(_REPO_CANONICAL_OVERRIDE)
    env = os.environ.get("GCW_REPO_CANONICAL")
    if env:
        return strip_run_host_prefix(env)
    return strip_run_host_prefix(_DEFAULT_REPO_DISPLAY)


def provenance_matches(expected: str, deployed: str) -> bool:
    """Compare a generated artifact tolerating the /run/host provenance form.

    Issue #96: deployments made from a context whose python resolves the
    repo through the /run/host mount view carry provenance paths as
    /run/host/<canonical>; the content is otherwise byte-identical. Both
    sides are normalized onto the canonical map before the diff, so the
    historical form verifies green while a genuine content drift still
    fails (the normalization only rewrites that one prefix mapping).
    """
    if deployed == expected:
        return True
    canonical = repo_display()
    host_form = _RUN_HOST_PREFIX + canonical
    if host_form == canonical:
        return False
    return deployed.replace(host_form, canonical) == expected


_REPO_CANONICAL_OVERRIDE: str | None = None

MARKER_BEGIN = "<!-- gcw:begin — managed by GCW install_zcode.py; content between markers is regenerated -->"
MARKER_END = "<!-- gcw:end -->"
MANIFEST_VERSION = 1

# Canon registry (canon-unification wave, 2026-10-30): the canonical store of
# process rules. The always-on AGENTS.md digest below is GENERATED from the
# registry's `Always-on: true` records — one source of truth, everything else
# is a derived view. Design: drafts/canon-unification/canon-registry-design.md.
CANON_REGISTRY_REL = "canon/registry.md"
# Tamper-evidence companion (archcom 2026-10-30, condition 2): the committed
# sha256 of canon/registry.md, refreshed whenever the registry changes.
CANON_MANIFEST_REL = "canon/manifest.json"
# Injection-budget cap for the always-on core (archcom 2026-10-30, condition 4):
# an always-on record with a longer Distillation is an install error.
CANON_DISTILLATION_MAX = 300

# Memory-harness layer handoff (2026-10-01, ArchCom variant b): the memory
# canon and its skills moved to the Vesma project (vesmaro/vesma,
# `integrations/` — the pack ships the ``vesma-<atom>`` skills, the
# memory-ops instruction and the always-on G1-G4 block, delivered
# exclusively by `vesma integration setup`). Layer contract: the memory
# layer is owned by Vesma, not by any agent framework. The skip-set
# enumerates the pack's LIVE atom names so this installer never
# overwrites or prunes pack-owned deployments; scripts/check_memory_handoff.py
# gates the contract.
HANDOFF_SKILLS: set[str] = {
    "vesma-agent-recall",
    "vesma-bootstrap",
    "vesma-cache-align",
    "vesma-canon-write",
    "vesma-checkpoint",
    "vesma-compress",
    "vesma-context-lifecycle",
    "vesma-core",
    "vesma-exchange",
    "vesma-filter",
    "vesma-housekeeping",
    "vesma-ingest",
    "vesma-recall",
    "vesma-session-init",
    "vesma-tag-contract",
    "vesma-watch",
    "vesma-workflow",
    "vesma-write",
}

# Copilot tool name → zcode tool names. Unmapped Copilot/VS Code tools
# (browser, vscode, dbclient-*, notebook/python-env tools, a2a-orchestrator/*)
# are dropped from the concrete list and covered by the adapter note.
# MCP single-tool grants (ADR-0006 §3 grammar; vesma — owner directive
# 2026-10-03, blender — design-department wave ADR 0028):
#   `<server>/<tool>` single entries (vesma/, blender/) map to concrete
#   `mcp__<server>__<tool>` tools so subagents with working surfaces get
#   real MCP access in their `tools:` frontmatter; the `<server>/*`
#   wildcard stays adapter-note-covered — never concretize it, that would
#   silently rewrite the Copilot-side contract.
COPILOT_TO_ZCODE_TOOLS: dict[str, tuple[str, ...]] = {
    "read": ("Read",),
    "search": ("Grep", "Glob"),
    "todos": ("TodoWrite",),
    "web": ("WebFetch", "WebSearch"),
    "execute": ("Bash",),
    "edit": ("Edit", "Write", "ApplyPatch"),
    "agent": ("Agent",),
}

# MCP single-tool grants (ADR-0006 §3 grammar, generalized 2026-10-06 for
# the design-department wave — ADR 0028):
#   `vesma/<tool>` singles   → concrete `mcp__vesma__<tool>` tools (memory/
#                              project-graph servers).
#   `blender/<tool>` singles → concrete `mcp__blender__<tool>` tools (the
#                              Blender MCP bridge for the 3D squad).
# Wildcards (`vesma/*`, `blender/*`) are NOT matched — never concretize a
# wildcard; it stays adapter-note-covered (see the adapter preamble text
# below). Concrete singles are listed in tool-profiles.yaml even where a
# wildcard would cover them, so removing a grant is a loud edit rather
# than a silent revocation.
_MCP_SINGLE_PREFIXES: dict[str, str] = {
    "vesma/": "mcp__vesma__",
    "blender/": "mcp__blender__",
}


def _translate_profile_tool(tool: str) -> tuple[str, ...]:
    if "*" not in tool:
        for prefix, server in _MCP_SINGLE_PREFIXES.items():
            if tool.startswith(prefix):
                return (server + tool[len(prefix):],)
    return COPILOT_TO_ZCODE_TOOLS.get(tool, ())

# zcode subagent name rules (client-side validation): 3–50 chars, [a-zA-Z0-9-].
_SLUG_RE = re.compile(r"^[a-zA-Z0-9-]{3,50}$")
_RESERVED = {"general-purpose", "Explore"}

# "When to read" index for the AGENTS.md canon table. Keys are instruction
# stems; missing entries fall back to the file's frontmatter description.
CANON_INDEX: dict[str, str] = {
    "architectural-committee": "convening or consulting the GCW architectural committee",
    "communication-language": "choosing response/commit/comment language, RU/EN loanword rules",
    "context-hygiene": "long sessions — context rot and pollution patterns",
    "context-safety": "full compaction/memory-protection protocol",
    "data-freshness": "citing file or memory age, staleness gates",
    "destructive-actions": "before any irreversible operation (full protocol)",
    "docs-sync-runtime": "after touching code/docs/ADRs in the GCW repo (shadow-sync duty)",
    "engineering-verification": "evidence-backed verification gates — timing asserts, toolchain pins, env contracts, auditor briefs, owner reminders, transients, CLI flags, nested-module releases, registry probes, access-denial verdicts, vesma test-ring gate suites",
    "gcw-agent-behavior": "full behavioral core (directness, autonomy, escalation)",
    "git-workflow": "branch, commit and PR policy; releases — GWS-only monopoly, registry-truth landscape check, version-authority gate (owner directive 2026-10-27)",
    "instruction-authoring": "editing GCW instruction files",
    "lint-and-validate": "running GCW make verify / make test",
    "specialist-feedback": "requesting and processing structured post-operation feedback from GCW specialist agents — the 5-stage pipeline, file naming, finding classification, canonization link",
    "product-grade-distribution": "shipping, installing, updating, or auditing a distributable CLI/package/container — the 7-pillar product-grade distribution checklist (not hand-rolled scripts)",
    "progress-reporting": "checkpoint-board reports, living roadmap + delta cadence, team-work visibility (owner directive)",
    "project-init-pipeline": "running a new owner-voiced idea through the five-stage init pipeline (intake card → concept → clarification/ratification → spec → decomposition): per-stage owner-question filters, five-condition fast path 0→3, kill-path with a visible graveyard, delta-mode re-entry; produces the ratified core that the spec wave consumes",
    "report-forms": "producing consolidated documents (reports / specs / techdocs / postmortems): template choice, HTML+PDF from one source (techdocs: MD is the source of truth), honest marking rule, document neutrality, PDF text-layer check",
    "response-style": "full prose-quality canon incl. the L1–L7 pre-flight language gate",
    "review-process": "reviewing PRs or work slices (SEMANTIC-LOSS, veto rules)",
    "role-contracts": "GCW role boundaries and hard rules per role",
    "scope-discipline": "routing protocol for out-of-scope requests",
    "sensitive-data": "full secrets-handling policy",
    "session-lifecycle": "session closure protocol — next-session brief, ready-to-paste start message, memory fixation, final closure report (owner directive)",
    "spec-wave-methodology": "orchestrating a specification/design wave over a ratified core — position-first working group, owner question form (full checklist + blocking minimum), committee analysis + owner gate, synthesis with an open-points register, independent domain audit gate (verdicts; overlap = seam), fix slice, report-forms print",
    "terminal-safety": "full command blacklist and masking canon",
    "token-economics": "why recall/search beats re-reading (cost table)",
    "tool-efficiency": "tool-call economy patterns",
    "tool-profile-consistency": "editing agent tool profiles (Copilot-side catalog)",
    "user-panel-methodology": "running the target-user panel as a procedure over existing agents (target-user-group + user-advocate + the TL-hands relay): step-0 runtime-grant gate with the «relay ≠ slice» fallback, profiles per the user-profile skill with the mandatory Layperson leg and no profile cache, preregistration before runs, the stdout/stderr/rc stand contract, the honesty contract («симуляция, не исследование»; finding = quote+why+fix), the hypothesis registry, and two-track acceptance",
}


# ---------------------------------------------------------------------------
# zcode home resolution
# ---------------------------------------------------------------------------

def resolve_zcode_home(arg: str | None) -> Path:
    """Resolve the zcode storage root (the dir containing skills/, agents/, ...).

    Accepts either the home directory that contains `.zcode` or the `.zcode`
    directory itself. Order: explicit arg > $ZCODE_HOME > ~/.zcode.
    """
    raw = arg or os.environ.get("ZCODE_HOME") or str(Path.home() / ".zcode")
    p = Path(raw).expanduser()
    if p.name == ".zcode":
        zdir = p
    else:
        zdir = p / ".zcode"
    if not zdir.exists():
        raise SystemExit(
            f"zcode storage root does not exist: {zdir}\n"
            "Pass --zcode-home <dir> or set $ZCODE_HOME (point it at the\n"
            ".zcode storage root of the box where zcode runs)."
        )
    return zdir


# ---------------------------------------------------------------------------
# Ambiguous-HOME guard (installer-home-hardening wave, 2026-11-10)
#
# Deviation 2 of the v0.40.1 release report: tool shells flip between the
# host and distrobox homes between calls, and one untargeted
# `make install-zcode` deployed GCW into a foreign box's profile (rolled
# back afterwards). An installer that GUESSES the profile under such
# instability is a "product landed in an unexpected place" defect — so
# when no explicit target is given and the machine carries MORE THAN ONE
# existing zcode profile, write-mode commands refuse with a named target
# list. The guard sits right after home resolution — ahead of the canon
# checks and every deploy step — so a refusal writes nothing.
#
# Explicit targets (--zcode-home / $ZCODE_HOME) always win and keep the
# pre-guard idempotent behavior. Read-only diagnostics (list-installed,
# verify) and --dry-run previews stay ungated: they write nothing and
# their output names the profile they looked at, so a wrong guess is
# visible instead of silently harmful.
# ---------------------------------------------------------------------------

_WRITE_COMMANDS = frozenset({
    "install-all",
    "install-skills",
    "install-agents",
    "install-instructions",
    "install-commands",
    "uninstall-all",
})


def distrobox_homes(home: Path) -> list[Path]:
    """Candidate user-home directories on a distrobox machine.

    Topology: a host home that also keeps one ``.distrobox/<box>/home``
    per container (e.g. /var/home/<user> plus its boxes). When ``home``
    sits inside that layout, the host home and every box home are all
    plausible install targets — exactly the ambiguity that makes the
    $HOME default unsafe. On a plain single-home machine the function
    returns just ``home`` and the guard below never fires.
    """
    parts = home.parts
    out = [home]
    if ".distrobox" in parts:
        i = parts.index(".distrobox")
        host = Path(*parts[:i]) if i else Path(home.anchor)
        out.append(host)
        base = host / ".distrobox"
        if base.is_dir():
            out.extend(sorted(p for p in base.glob("*/home") if p.is_dir()))
    seen: set[Path] = set()
    uniq: list[Path] = []
    for h in out:
        if h not in seen:
            seen.add(h)
            uniq.append(h)
    return uniq


def zcode_profile_candidates(home: Path) -> list[Path]:
    """Existing .zcode storage roots across the machine's home topology."""
    out = []
    for h in distrobox_homes(home):
        zdir = h / ".zcode"
        if zdir.exists():
            out.append(zdir)
    return out


def refuse_ambiguous_home(
    zhome: Path, *, explicit: bool, writing: bool, dry_run: bool
) -> None:
    """Refuse default-resolution installs while several profiles exist.

    Fires only when ALL of: no explicit ``--zcode-home``/``$ZCODE_HOME``,
    the command writes to the profile, it is not a ``--dry-run`` preview,
    and at least one OTHER existing zcode profile exists besides the
    resolved default. Otherwise returns silently — single-profile
    machines and explicit-path deployments behave exactly as before.
    """
    if explicit or dry_run or not writing:
        return
    others = [c for c in zcode_profile_candidates(Path.home()) if c != zhome]
    if not others:
        return
    listing = "\n".join(f"  - {c}" for c in others)
    raise SystemExit(
        "REFUSED: ambiguous HOME — nothing was written.\n"
        f"The default resolution picked {zhome}, but this machine has "
        "other existing zcode profiles:\n"
        f"{listing}\n"
        "Tool shells flip between the host and distrobox homes between "
        "calls (v0.40.1 deviation 2: one untargeted install landed in a "
        "foreign profile and had to be rolled back), so the installer "
        "refuses to guess.\n"
        "Re-run with an explicit target — command form only:\n"
        "  make install-zcode ZCODE_HOME=/path/to/.zcode\n"
        "A `ZCODE_HOME=... make ...` PREFIX does not reach the installer "
        "here: the `make` first on PATH is a distrobox shim that re-execs "
        "make inside a container, and prefix environment does not survive "
        "the hop. (Or call install_zcode.py directly with --zcode-home.)"
    )


# ---------------------------------------------------------------------------
# Frontmatter helpers
# ---------------------------------------------------------------------------

_FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)


def split_frontmatter(text: str) -> tuple[dict[str, str], list[str], str]:
    """Split agent markdown into (simple key→value map, raw fm lines, body).

    Only scalar `key: value` lines are captured; nested lists (e.g. `agents:`)
    are collected separately by parse_fm_list().
    """
    m = _FM_RE.match(text)
    if not m:
        return {}, [], text
    fm_raw, body = m.group(1), text[m.end():]
    scalars: dict[str, str] = {}
    for line in fm_raw.splitlines():
        km = re.match(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$", line)
        if km and km.group(2).strip() and not km.group(2).strip().startswith(("[", "-")):
            scalars[km.group(1)] = km.group(2).strip().strip('"').strip("'")
    return scalars, fm_raw.splitlines(), body


def parse_fm_list(fm_lines: list[str], key: str) -> list[str]:
    """Collect `- item` entries under `key:` in raw frontmatter lines."""
    out: list[str] = []
    in_key = False
    for line in fm_lines:
        if re.match(r"^[A-Za-z][A-Za-z0-9_-]*:", line):
            in_key = line.split(":", 1)[0] == key
            continue
        if in_key:
            m = re.match(r"^\s+-\s+(.+?)\s*$", line)
            if m:
                out.append(m.group(1).strip().strip('"').strip("'"))
    return out


def yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = re.sub(r"\s*\n\s*", " ", escaped)
    return f'"{escaped}"'


def unquote(value: str) -> str:
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


# ---------------------------------------------------------------------------
# Agent translation
# ---------------------------------------------------------------------------

def agent_slug(file_stem: str) -> str:
    slug = "gcw-" + re.sub(r"[^a-zA-Z0-9-]+", "-", file_stem.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not _SLUG_RE.match(slug):
        raise ValueError(f"slug does not satisfy zcode agent name rules: {slug}")
    if slug in _RESERVED:
        raise ValueError(f"slug collides with a built-in zcode agent: {slug}")
    return slug


def build_name_registry() -> dict[str, str]:
    """Map every spelling of an agent's display name → its zcode slug.

    Keys: the full frontmatter name ("GCW: Tech Lead"), the bare name
    ("Tech Lead"), and the kebab-cased bare name ("tech-lead").
    """
    registry: dict[str, str] = {}
    for src in mc._iter_plugin_agent_files():
        stem = src.stem[: -len(".agent")]
        slug = agent_slug(stem)
        scalars, _, _ = split_frontmatter(src.read_text(encoding="utf-8"))
        display = unquote(scalars.get("name", stem))
        registry[display] = slug
        if display.lower().startswith("gcw:"):
            bare = display.split(":", 1)[1].strip()
            registry[bare] = slug
            registry[re.sub(r"[^a-zA-Z0-9-]+", "-", bare.lower()).strip("-")] = slug
        registry[stem] = slug
    return registry


def resolve_profile_tools(profile_name: str | None, explicit_tools: list[str] | None) -> list[str]:
    """Translate a Copilot tool profile (+ any explicit tools) to zcode names."""
    ztools: list[str] = []
    sources: list[str] = []
    if profile_name:
        profile = mc._load_tool_profiles().get("profiles", {}).get(profile_name, {})
        sources = list(profile.get("tools", []))
    if explicit_tools:
        sources.extend(explicit_tools)
    for t in sources:
        ztools.extend(_translate_profile_tool(t))
    # Deduplicate preserving canonical registry order.
    canonical = ["Read", "Write", "Edit", "ApplyPatch", "Bash", "Glob", "Grep",
                 "WebFetch", "WebSearch", "TodoRead", "TodoWrite", "Agent", "Task", "Skill"]
    seen = [t for t in canonical if t in ztools]
    for t in ztools:
        if t not in seen:
            seen.append(t)
    return seen


def _rewrite_display_names(text: str, registry: dict[str, str]) -> str:
    """Replace agent display names with zcode slugs, longest names first."""
    for name in sorted(registry, key=len, reverse=True):
        if ":" in name or " " in name:
            text = text.replace(name, registry[name])
    return text


def translate_agent_body(body: str, *, slug: str, profile: str | None,
                         ztools: list[str], delegation: list[str],
                         registry: dict[str, str], instr_dir: Path) -> str:
    """Translate a Copilot agent body into zcode terms."""
    # Protect the original H1 ("# GCW: Tech Lead") from name rewrites below.
    title = ""
    m = re.match(r"^(#[^\n]*)\n", body.lstrip())
    if m:
        stripped = body.lstrip()
        title = m.group(1) + "\n\n"
        body = stripped[m.end():]
    # 1. Delegation calls: runSubagent(agentName="GCW: X") → Agent(subagent_type="gcw-x")
    for name, target in sorted(registry.items(), key=lambda kv: len(kv[0]), reverse=True):
        if ":" not in name and " " not in name:
            continue
        esc = re.escape(name)
        text_pat = f'(?:GCW:\\s*{esc}|{esc})'
        body = re.sub(
            rf'agentName\s*=\s*["\']{text_pat}["\']',
            f'subagent_type="{target}"',
            body,
        )
    body = body.replace("runSubagent", "Agent")
    # 2. Remaining display-name mentions (incl. "@GCW: X") → slugs.
    body = _rewrite_display_names(body, registry)
    # 3. Instruction paths → deployed reference canon.
    body = rewrite_instruction_paths(body, instr_dir)
    # 4. Adapter preamble so the rest of the contract stays readable as-authored.
    tools_line = ", ".join(ztools) if ztools else "(full zcode toolset)"
    adapter = [
        "> **zcode runtime adapter** — this contract was authored for VS Code Copilot;",
        "> deployed for zcode by GCW `install_zcode.py`. Read Copilot tool names as:",
        "> `read`→Read/Grep/Glob · `execute`→Bash · `edit`→Edit/Write · `web`→WebFetch/WebSearch ·",
        "> `agent`/`runSubagent`→the Agent tool (arg `subagent_type`) · `todos`→TodoWrite ·",
        "> `vesma/<tool>` singles→`mcp__vesma__<tool>` MCP tools (concrete grants appear in",
        "> the tools list below; MCP `<server>/*` wildcards — vesma/... , blender/... — stay",
        "> adapter-note-covered) ·",
        "> `browser`/`vscode`/db tools→not available,",
        "> state the limitation instead of improvising. `@GCW: X` means: delegate to the",
        f"subagent `gcw-x`. Your Copilot tool profile `{profile or 'none'}` maps to zcode",
        f"tools: {tools_line}.",
    ]
    if delegation:
        targets = ", ".join(registry.get(n, n) for n in delegation)
        adapter.append(f"Declared delegation targets: {targets}.")
    adapter.append(
        "The full GCW instruction canon is indexed in `~/.zcode/AGENTS.md` "
        f"(reference copies under `{instr_dir}`)."
    )
    preamble = "\n".join(adapter) + "\n\n"
    return preamble + title + body


def rewrite_instruction_paths(text: str, instr_dir: Path) -> str:
    """`.github/instructions/<f>.instructions.md` → `<instr_dir>/<f>.md`."""
    def _sub(m: re.Match) -> str:
        backticks = m.group(1) or ""
        fname = m.group(2)
        stem = fname[: -len(".instructions.md")]
        return f"{backticks}{instr_dir / (stem + '.md')}{backticks}"
    return re.sub(
        r"(`*)\.github/instructions/([A-Za-z0-9._-]+\.instructions\.md)(`*)",
        _sub,
        text,
    )


def convert_agent(src: Path, instr_dir: Path, registry: dict[str, str]) -> tuple[str, str]:
    """Return (slug, converted_markdown) for one .agent.md source file."""
    src = src.resolve()
    text = src.read_text(encoding="utf-8")
    scalars, fm_lines, body = split_frontmatter(text)
    stem = src.stem[: -len(".agent")]
    slug = agent_slug(stem)

    profile = scalars.get("tool_profile")
    explicit = parse_fm_list(fm_lines, "tools")
    ztools = resolve_profile_tools(profile, explicit or None)
    delegation = parse_fm_list(fm_lines, "agents")

    description = scalars.get("description", "")
    if not description:
        raise ValueError(f"agent has no description: {src}")

    new_body = translate_agent_body(
        body, slug=slug, profile=profile, ztools=ztools,
        delegation=delegation, registry=registry, instr_dir=instr_dir,
    )

    fm_out = ["---", f"name: {slug}", f"description: {yaml_quote(description)}"]
    if ztools:
        fm_out.append("tools: [" + ", ".join(ztools) + "]")
    fm_out.append("---")
    # NOTE: frontmatter MUST be the very first thing in the file — zcode's
    # agent parser rejects anything before it. Provenance goes into the body.
    header = (
        f"<!-- Generated by GCW integrations/zcode/install_zcode.py from"
        f" {src.relative_to(REPO_ROOT).as_posix()} — edit the source, then re-run install."
        f" Canonical repo: {repo_display()} -->\n\n"
    )
    return slug, "\n".join(fm_out) + "\n\n" + header + new_body.lstrip("\n")


# ---------------------------------------------------------------------------
# Prompt → command translation
# ---------------------------------------------------------------------------

def convert_prompt(src: Path) -> tuple[str, str]:
    """*.prompt.md → (command_name, command_markdown).

    The canon prompt carries an optional YAML frontmatter — the VS Code
    reusable-prompt-file fields (`description`, `argument-hint`). When
    present they become the command's own frontmatter; a prompt without
    frontmatter (legacy canon shape) keeps its first body line as the
    description.
    """
    src = src.resolve()
    name = src.stem[: -len(".prompt")]
    text = src.read_text(encoding="utf-8").strip()
    scalars, _, body = split_frontmatter(text)
    body = body.strip()
    # Strip the leading "# /name" heading if present.
    body = re.sub(rf"^#\s*/?{re.escape(name)}\s*\n+", "", body, count=1, flags=re.IGNORECASE)
    description = scalars.get("description", "").strip()
    if not description:
        lines = body.splitlines()
        description = next((ln.strip() for ln in lines if ln.strip()), name)
        description = re.sub(r"^[>#\-*\s]+", "", description).strip() or name
    head = f"description: {yaml_quote(description)}\n"
    argument_hint = scalars.get("argument-hint", "").strip()
    if argument_hint:
        head += f"argument-hint: {yaml_quote(argument_hint)}\n"
    out = (
        "---\n"
        f"{head}"
        "---\n\n"
        f"<!-- Generated by GCW integrations/zcode/install_zcode.py from"
        f" {src.relative_to(REPO_ROOT).as_posix()} — edit the source, then re-run install."
        f" Canonical repo: {repo_display()} -->\n\n"
        f"{body}\n"
    )
    return name, out


# ---------------------------------------------------------------------------
# AGENTS.md managed block
# ---------------------------------------------------------------------------

AGENTS_CORE_TEMPLATE = """{marker_begin}

# GCW — General Coding Workflow layer for zcode

The GCW workflow layer is installed in this profile. Canonical repo:
`{repo}`. GCW assets were authored for VS Code Copilot and translated for
zcode; full instruction canon lives in `{instr_dir}` (index at the end of
this block). The rules below are the always-on core; each points at the
full document it distills.

## Always-on canon core — generated from the canon registry

The canonical store of process rules is `{repo}/{canon_registry_rel}`.
This list is GENERATED from the registry records marked `Always-on: true`
(text = each record's Distillation). Edit the registry, then re-run
install — never edit this list by hand. On conflict, the registry record
wins over any view below or in the instruction files.

{canon_digest}

## Language — from communication-language

- Respond in the language of the user's most recent message; **default to Russian** when ambiguous or code-only.
- Never mix languages inside one sentence; loanwords are fine when they read cleanly aloud.
- Commit messages: always English (`type(scope): description`). Code comments: English by default.

## Behavior core — from gcw-agent-behavior, response-style

- **Directness over politeness**: the recommendation goes in the first sentence, justification after.
- **Autonomous execution**: reversible in-scope actions proceed without asking; stop only for destructive/irreversible operations or genuine scope changes.
- **Honest reporting**: verifiable output only; never fabricate results; state skipped steps and failures plainly.
- **Response shape**: short blocks, one idea per paragraph, tables only where they beat prose, no filler, no truncation of promised content. Work responses end with a short `### 🔨 TODO` checklist (1–3 next steps).
- **Progress reporting** — from progress-reporting
  * Every work report to the owner opens with a **checkpoint board** (per plan line: status/%/next) and ends with a **«ждут владельца»** block (each decision: one plain-language line + recommendation); ✅ only on verified work; the living roadmap (dev-plan) updates **every wave**; wave reports attribute work to specialists and show review cycles. Full canon: `progress-reporting.md`.
- **Clarifying questions**: at most 2, each with a recommended default.
- **Token economics**: recall/search before re-reading or re-deciding; extract (`grep`/ranges) instead of dumping; summarise subagent output instead of forwarding raw traces.

## Hard safety gates — from destructive-actions, terminal-safety, sensitive-data, context-safety

- **Destructive/irreversible actions** (deletes, `reset --hard`, force-push, bulk rewrites): explicit confirmation in the current turn first; propose a safe alternative; skipping the stop is an operational failure.
- **Releases belong to `@GCW: Git Workflow Specialist` alone** (owner directive 2026-10-27): version bumps, tags, release objects, registry publishing, container tags, yanks, rollbacks, cross-project bindings — every release movement routes to GWS; other roles never touch version numbers or release artifacts themselves. The current released version is verified against the registries (GitHub releases / PyPI / npm), never assumed from local git tags — a local tag can be a rollback leftover. A brief conflicting with a ratified release policy, or any MAJOR bump, is a BLOCKING question to the owner — never a disclosure inside a done report.
- **Terminal**: never echo env dumps, secret-bearing dotfiles via `cat`, or full `/proc/*/cmdline` (distrobox cmdline caveat); mask tokens/keys/credential-URLs before echoing; `grep` config files instead of reading them whole.
- **Sensitive data**: never emit secrets in responses, logs or docs; mask in examples; delegation prompts must carry a "mask all secrets" clause.
- **Memory/context**: never delete or overwrite persistent memory without explicit permission; recall before re-reading; checkpoint before compaction or session end.

## Memory gates (G1–G4) — canon ships from Vesma

**G1** recall at session start; **G2** search before architectural decisions;
**G3** checkpoint at cadence + closure; **G4** search before writing
"I don't know" or asking the user for a findable fact. Skipping a gate is an
operational failure, not a style issue. The full canon + the `vesma-*`
skill set ship from the Vesma integration pack
(<https://github.com/vesmaro/vesma> — run `vesma integration setup`);
GCW no longer carries the memory-layer canon.

## Delegation and the zcode adapter

- GCW agents are installed as zcode subagents: delegate via the **Agent tool**
  with `subagent_type: gcw-<role>` — e.g. `gcw-tech-lead`, `gcw-senior-dba`,
  `gcw-code-reviewer`, `gcw-researcher`. Full set: `ls {agents_dir}/gcw-*.md`.
- GCW skills are installed as zcode skills, descriptions prefixed `(GCW)`;
  invoke the relevant one via the Skill tool instead of re-deriving its content.
  (The 18 memory skills ship from the Vesma harness pack — see Memory gates above.)
- In GCW-authored contracts, read Copilot tool names as: `read`→Read/Grep/Glob,
  `execute`→Bash, `edit`→Edit/Write, `web`→WebFetch/WebSearch,
  `agent`/`runSubagent`→Agent tool, `todos`→TodoWrite, `vesma/*`→`mcp__vesma__*`,
  `blender/<tool>` singles→`mcp__blender__<tool>`.
- `@GCW: X` / `agentName="GCW: X"` mean: delegate to subagent `gcw-x`.
- GCW slash commands (`/gcw-tasks`, `/gcw-review`, ...) are installed as zcode commands.

## Instruction canon index — read on demand

| Read | When |
|---|---|
{index_rows}

{marker_end}"""


def canon_index_rows(instr_dir: Path) -> str:
    rows = []
    for src in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
        stem = src.name[: -len(".instructions.md")]
        when = CANON_INDEX.get(stem)
        if not when:
            scalars, _, _ = split_frontmatter(src.read_text(encoding="utf-8"))
            when = unquote(scalars.get("description", "")).strip() or "as needed"
            when = re.sub(r"\s+", " ", when)
        path = instr_dir / f"{stem}.md"
        rows.append(f"| `{path}` | {when} |")
    return "\n".join(rows)


def canon_digest() -> str:
    """Render the always-on digest lines from canon/registry.md — fail-closed.

    Strict parsing (archcom 2026-10-30 blocking conditions 1 and 4):

    - ``**Status:**`` must equal ``active`` on its own line (no prefix or
      suffix slop); ``**Always-on:** true`` is detected wherever the field
      sits inside the record body.
    - A record that is active+always-on MUST carry non-empty ``Rule``,
      ``Status`` and ``Distillation`` fields, and its Distillation must be
      at most ``CANON_DISTILLATION_MAX`` characters. A broken record is an
      INSTALL ERROR naming the record — never a silent skip (a silent skip
      is an undetectable removal of a rule from every deployed core).
    - A fully MISSING registry file keeps the old degradation to a stub
      line, so installing from a bare checkout stays possible; a registry
      that is present but has zero always-on records renders its own stub
      line instead of an empty section body.
    """
    path = REPO_ROOT / CANON_REGISTRY_REL
    if not path.exists():
        return "(registry not present in this checkout — canon/registry.md missing)"
    text = path.read_text(encoding="utf-8")
    lines: list[str] = []
    for m in re.finditer(r"^### (CR-\d+)\s*$\n(.*?)(?=^### |\Z)", text, re.M | re.S):
        cr_id, body = m.group(1), m.group(2)
        body_lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        fields: dict[str, str] = {}
        for ln in body_lines:
            fm = re.match(r"^- \*\*([A-Za-z][A-Za-z -]*):\*\*\s*(.*)$", ln)
            if fm and fm.group(1) not in fields:
                fields[fm.group(1)] = fm.group(2).strip()
        is_active = any(
            re.fullmatch(r"- \*\*Status:\*\*\s*active", ln) for ln in body_lines
        )
        is_always = any(
            re.fullmatch(r"- \*\*Always-on:\*\*\s*true", ln) for ln in body_lines
        )
        if not (is_active and is_always):
            continue
        problems = [
            f"missing or empty field **{name}**"
            for name in ("Rule", "Status", "Distillation")
            if not fields.get(name)
        ]
        dist = fields.get("Distillation", "")
        if dist and len(dist) > CANON_DISTILLATION_MAX:
            problems.append(
                f"**Distillation:** is {len(dist)} chars — limit is {CANON_DISTILLATION_MAX}; "
                "shorten it (no silent truncation)"
            )
        if problems:
            raise SystemExit(
                f"install error: canon/registry.md record {cr_id} is invalid — "
                + "; ".join(problems)
                + ". Fix the record via the CR-045 pipeline "
                "(branch + TL review + GWS publish), then re-run install."
            )
        lines.append(f"- **{cr_id}** — " + re.sub(r"\s+", " ", dist).strip())
    if not lines:
        return "(canon/registry.md present but contains no always-on records)"
    return "\n".join(lines)


def check_canon_integrity() -> None:
    """Compare canon/registry.md's sha256 against canon/manifest.json.

    Tamper-evidence, not a gate (archcom 2026-10-30 blocking condition 2):
    a mismatch is a LOUD warning in the output, installation continues.
    A missing or unreadable manifest is reported too — the registry then
    ships unverified, which the operator should see, not miss.
    """
    reg = REPO_ROOT / CANON_REGISTRY_REL
    man = REPO_ROOT / CANON_MANIFEST_REL
    if not reg.exists():
        return
    if not man.exists():
        print(
            "WARNING: canon/manifest.json is missing — the integrity of "
            "canon/registry.md cannot be verified; the always-on core will be "
            "generated from an UNVERIFIED registry."
        )
        return
    try:
        expected = str(json.loads(man.read_text(encoding="utf-8")).get("sha256") or "")
    except (ValueError, OSError):
        print(
            "WARNING: canon/manifest.json is unreadable — the integrity of "
            "canon/registry.md cannot be verified."
        )
        return
    actual = hashlib.sha256(reg.read_bytes()).hexdigest()
    if actual != expected:
        print("#" * 72)
        print("WARNING: canon/registry.md does NOT match canon/manifest.json (sha256).")
        print(f"  manifest: {expected}")
        print(f"  actual:   {actual}")
        print("  The always-on core will be generated from a registry state that")
        print("  was never recorded as committed. If this is unintended, treat it")
        print("  as a tampering signal (CR-045): restore the registry or refresh")
        print("  the manifest via the review pipeline.")
        print("#" * 72)


def ensure_canon_clean(force: bool) -> None:
    """Refuse installation while canon/registry.md has uncommitted changes.

    The installer bakes the registry into every deployed AGENTS.md core;
    installing a dirty registry would ship a state that never passed TL
    review (CR-045). ``--force`` is the explicit confirmation escape hatch
    (archcom 2026-10-30 blocking condition 3).
    """
    if force:
        return
    reg = REPO_ROOT / CANON_REGISTRY_REL
    if not reg.exists():
        return
    try:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", CANON_REGISTRY_REL],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        print("NOTE: git not found — the canon registry dirty-check was skipped.")
        return
    if proc.returncode != 0:
        print("NOTE: git state unavailable — the canon registry dirty-check was skipped.")
        return
    if proc.stdout.strip():
        raise SystemExit(
            "REFUSED: canon/registry.md has uncommitted changes — installation stopped.\n"
            "Installing now would bake an unreviewed registry state into every deployed\n"
            "always-on core (CR-045: architect writes on a branch, TL gates, GWS publishes).\n"
            "Commit the registry first, or pass --force to confirm explicitly."
        )


def render_agents_block(instr_dir: Path, agents_dir: Path) -> str:
    return AGENTS_CORE_TEMPLATE.format(
        marker_begin=MARKER_BEGIN,
        marker_end=MARKER_END,
        repo=repo_display(),
        instr_dir=instr_dir,
        agents_dir=agents_dir,
        index_rows=canon_index_rows(instr_dir),
        canon_registry_rel=CANON_REGISTRY_REL,
        canon_digest=canon_digest(),
    )


def write_marked_block(
    target: Path,
    block: str,
    *,
    marker_begin: str = MARKER_BEGIN,
    marker_end: str = MARKER_END,
    dry_run: bool = False,
) -> bool:
    """Marker-bounded idempotent write of a GCW-managed block into `target`.

    Shared by every GCW managed-block writer (pi-native-canon re-review
    P3-3): the zcode AGENTS.md core, the Pi canon core and the project
    bridge all follow the SAME mechanics — content between the markers is
    replaced wholesale; anything outside is preserved; a second run with an
    identical block is a no-op; an existing file that carries no markers
    gets the block appended; an empty existing file is treated as absent
    (no leading blank lines). Returns True when the file changed.

    Creating the parent directory is part of the contract (a fresh Pi
    agent dir may not exist yet).
    """
    old = target.read_text(encoding="utf-8") if target.exists() else None
    if old is not None and old.strip():
        if marker_begin in old and marker_end in old:
            new = re.sub(
                re.escape(marker_begin) + r".*?" + re.escape(marker_end),
                lambda _: block,
                old,
                flags=re.DOTALL,
            )
        else:
            new = old.rstrip() + "\n\n" + block + "\n"
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        new = block.rstrip("\n") + "\n"
    if new == old:
        return False
    if not dry_run:
        target.write_text(new, encoding="utf-8")
    return True


def strip_marked_block(
    target: Path,
    *,
    marker_begin: str = MARKER_BEGIN,
    marker_end: str = MARKER_END,
    dry_run: bool = False,
) -> bool:
    """Remove only the marker-bounded block from `target`; keep the rest.

    A file left without any content is unlinked (a profile AGENTS.md that
    carried only the GCW block should not survive as an empty stub).
    Returns True when the block was found (and removed unless dry_run).
    """
    if not target.exists():
        return False
    text = target.read_text(encoding="utf-8")
    if marker_begin not in text:
        return False
    new = re.sub(
        re.escape(marker_begin) + r".*?" + re.escape(marker_end) + r"\n*",
        "",
        text,
        flags=re.DOTALL,
    ).lstrip("\n")
    if not dry_run:
        if new.strip():
            target.write_text(new, encoding="utf-8")
        else:
            target.unlink()
    return True


def update_agents_md(zhome: Path, block: str, *, dry_run: bool) -> Path:
    target = zhome / "AGENTS.md"
    write_marked_block(target, block, dry_run=dry_run)
    return target


def strip_agents_md(zhome: Path, *, dry_run: bool) -> bool:
    target = zhome / "AGENTS.md"
    return strip_marked_block(target, dry_run=dry_run)


# ---------------------------------------------------------------------------
# Manifest (ownership tracking)
# ---------------------------------------------------------------------------

def manifest_path(zhome: Path) -> Path:
    return zhome / "gcw" / "manifest.json"


def load_manifest(zhome: Path) -> dict:
    p = manifest_path(zhome)
    if not p.exists():
        return {"version": MANIFEST_VERSION, "skills": [], "agents": [], "commands": [], "instructions": [], "mirror": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        data.setdefault("version", MANIFEST_VERSION)
        for k in ("skills", "agents", "commands", "instructions", "mirror"):
            data.setdefault(k, [])
        return data
    except (json.JSONDecodeError, OSError):
        return {"version": MANIFEST_VERSION, "skills": [], "agents": [], "commands": [], "instructions": [], "mirror": []}


def prune_manifest(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    """Drop manifest entries whose deployed files no longer exist on disk.

    The per-kind installers only append entries, so when the deployed set
    shrinks (skills handed off to the Vesma pack, assets removed from the
    repo) the manifest keeps listing files that are gone and the counts
    lie. The single criterion is file existence — no name lists — so any
    future shrinkage prunes itself. Entries are never re-added here, which
    keeps HANDOFF_SKILLS skip decisions (and their notice) authoritative.

    Dry-run semantics match the installers: prunes are counted and reported,
    but the in-memory manifest is left untouched (`if not dry_run` guards
    every mutation in this module). With dry_run=False the passed-in
    manifest is pruned in place. Returns the number of pruned entries.
    """
    pruned = 0
    for kind in ("skills", "agents", "commands", "instructions"):
        kept = []
        for rel in manifest.get(kind, []):
            if (zhome / rel).exists():
                kept.append(rel)
            else:
                pruned += 1
                print(f"  {_action(dry_run, 'prune')} stale manifest entry (file absent): {rel}")
        if not dry_run:
            manifest[kind] = kept
    return pruned


def repo_command_names() -> set[str]:
    """Current set of slash-command names across all plugin prompts."""
    names: set[str] = set()
    for plugin_dir in sorted(mc.PLUGINS_DIR.iterdir()):
        prompts = plugin_dir / "prompts"
        if not prompts.is_dir():
            continue
        for src in sorted(prompts.glob("*.prompt.md")):
            names.add(src.stem[: -len(".prompt")])
    return names


def remove_orphans(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    """Delete GCW-owned deployments whose source entity left the repo set.

    The mirror case of prune_manifest. Prune handles phantom records (the
    manifest lists a file that is already gone from disk); this handles the
    reverse: the file IS on disk per our manifest, but the repo no longer
    ships the entity. The file is deleted and the record dropped, so removing
    e.g. an agent from the plugin set converges with a single install run —
    no manual uninstall in between.

    Ownership doctrine is absolute: only manifest-recorded paths are ever
    considered. A file without a GCW record (installed by another tool or by
    hand) is never touched — same contract as the Copilot installer's
    manifest-driven purge.

    HANDOFF_SKILLS are exempt: a handed-off skill has not "left the set"
    (its canon moved to the Vesma pack, which now owns deployment), so a
    present file with a record stays untouched; its record is cleaned the
    usual way — by prune_manifest once the file disappears.

    Records whose file is already absent are left to prune_manifest, so every
    stale record is reported by exactly one pass.

    Dry-run semantics match prune_manifest: removals are counted and
    reported, nothing is mutated. Returns the number of removed entities.
    """
    current: dict[str, set[str]] = {
        "skills": set(mc.list_repo_skills()),
        "agents": {
            agent_slug(src.stem[: -len(".agent")])
            for src in mc._iter_plugin_agent_files()
        },
        "commands": repo_command_names(),
        "instructions": (
            {src.name[: -len(".instructions.md")]
             for src in INSTRUCTIONS_SRC.glob("*.instructions.md")}
            if INSTRUCTIONS_SRC.exists() else set()
        ),
    }
    removed = 0
    for kind, names in current.items():
        for rel in list(manifest.get(kind, [])):
            if kind == "skills":
                name = rel.split("/", 1)[1] if "/" in rel else rel
                if name in HANDOFF_SKILLS:
                    continue
            else:
                name = Path(rel).stem
            if name in names:
                continue
            deployed = zhome / rel
            if not deployed.exists():
                continue  # phantom record — prune_manifest's case
            if not dry_run:
                if deployed.is_dir():
                    shutil.rmtree(deployed)
                else:
                    deployed.unlink()
                manifest[kind].remove(rel)
            removed += 1
            print(f"  {_action(dry_run, 'remove')} orphan {kind[:-1]} {name} "
                  f"(no longer in the GCW set)")
    return removed


def save_manifest(zhome: Path, manifest: dict, *, dry_run: bool) -> None:
    # Single finalization point for every command that persists the manifest:
    # first remove deployed files whose source entity left the repo set (the
    # removal half of the install cycle), then prune stale entries so a
    # merged old manifest cannot outlive its files. The mirror section runs
    # the same removal/prune cycle scoped to manifest["mirror"] records.
    remove_orphans(zhome, manifest, dry_run=dry_run)
    prune_manifest(zhome, manifest, dry_run=dry_run)
    remove_mirror_orphans(zhome, manifest, dry_run=dry_run)
    prune_mirror(zhome, manifest, dry_run=dry_run)
    if dry_run:
        return
    p = manifest_path(zhome)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Deploy operations
# ---------------------------------------------------------------------------

def _owned(manifest: dict, kind: str, rel: str) -> bool:
    return rel in manifest.get(kind, [])


def _action(dry_run: bool, verb: str) -> str:
    return f"[dry-run] would {verb}" if dry_run else verb.capitalize()


def install_skills(zhome: Path, manifest: dict, *, dry_run: bool = False, force: bool = False) -> int:
    target = zhome / "skills"
    n = 0
    for name in mc.list_repo_skills():
        if name in HANDOFF_SKILLS:
            print(f"  Skip (handed off to Vesma — run `vesma integration setup`): "
                  f"skill {name}")
            continue
        src = mc._find_skill_source(name)
        dst = target / name
        rel = str(dst.relative_to(zhome))
        if dst.exists() and not _owned(manifest, "skills", rel):
            if not force:
                print(f"  Skip (exists, not GCW-owned): skill {name} — use --force to replace")
                continue
        if dst.exists() and not dry_run:
            shutil.rmtree(dst)
        if not dry_run:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dst)
            # Rewrite instruction paths inside SKILL.md so references stay live.
            skill_md = dst / "SKILL.md"
            if skill_md.exists():
                text = skill_md.read_text(encoding="utf-8")
                fixed = rewrite_instruction_paths(text, zhome / "gcw" / "instructions")
                if fixed != text:
                    skill_md.write_text(fixed, encoding="utf-8")
        if rel not in manifest["skills"]:
            manifest["skills"].append(rel)
        print(f"  {_action(dry_run, 'install')} skill {name}")
        n += 1
    return n


def install_agents(zhome: Path, manifest: dict, *, dry_run: bool = False, force: bool = False) -> int:
    target = zhome / "agents"
    instr_dir = zhome / "gcw" / "instructions"
    registry = build_name_registry()
    n = 0
    seen: set[str] = set()
    for src in sorted(mc._iter_plugin_agent_files()):
        stem = src.stem[: -len(".agent")]
        slug = agent_slug(stem)
        if slug in seen:
            continue
        seen.add(slug)
        try:
            slug, converted = convert_agent(src, instr_dir, registry)
        except ValueError as e:
            print(f"  Error converting {src.name}: {e}")
            continue
        dst = target / f"{slug}.md"
        rel = str(dst.relative_to(zhome))
        if dst.exists() and not _owned(manifest, "agents", rel) and not force:
            print(f"  Skip (exists, not GCW-owned): agent {slug} — use --force to replace")
            continue
        if not dry_run:
            target.mkdir(parents=True, exist_ok=True)
            dst.write_text(converted, encoding="utf-8")
        if rel not in manifest["agents"]:
            manifest["agents"].append(rel)
        print(f"  {_action(dry_run, 'install')} agent {stem} → {slug}")
        n += 1
    return n


def install_instructions(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    target = zhome / "gcw" / "instructions"
    if not INSTRUCTIONS_SRC.exists():
        print("  (no instructions directory found)")
        return 0
    n = 0
    for src in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
        dst = target / (src.name[: -len(".instructions.md")] + ".md")
        rel = str(dst.relative_to(zhome))
        if not dry_run:
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        if rel not in manifest["instructions"]:
            manifest["instructions"].append(rel)
        print(f"  {_action(dry_run, 'install')} instruction {src.name}")
        n += 1
    # Orphans (instructions that left the repo set) are removed uniformly by
    # remove_orphans() at save_manifest time — no per-kind purge here.
    return n


def install_commands(zhome: Path, manifest: dict, *, dry_run: bool = False, force: bool = False) -> int:
    target = zhome / "commands"
    n = 0
    seen: set[str] = set()
    for plugin_dir in sorted(mc.PLUGINS_DIR.iterdir()):
        prompts = plugin_dir / "prompts"
        if not prompts.is_dir():
            continue
        for src in sorted(prompts.glob("*.prompt.md")):
            name, converted = convert_prompt(src)
            if name in seen:
                continue
            seen.add(name)
            dst = target / f"{name}.md"
            rel = str(dst.relative_to(zhome))
            if dst.exists() and not _owned(manifest, "commands", rel) and not force:
                print(f"  Skip (exists, not GCW-owned): command /{name} — use --force to replace")
                continue
            if not dry_run:
                target.mkdir(parents=True, exist_ok=True)
                dst.write_text(converted, encoding="utf-8")
            if rel not in manifest["commands"]:
                manifest["commands"].append(rel)
            print(f"  {_action(dry_run, 'install')} command /{name}")
            n += 1
    return n


# ---------------------------------------------------------------------------
# Mirror surface — ~/.agents/skills (issue #98)
#
# ~/.agents is ALSO a harness skill-discovery root on this box: the Pi
# bridge (integrations/pi/install.sh, `make pi-install`) and the Vesma
# pack both deploy there, and a harness session can load a GCW skill from
# either ~/.zcode/skills or ~/.agents/skills. A stale GCW-named copy in
# the mirror serves pre-13-rule content to those sessions (the #98
# symptom). The installer therefore owns a MANAGED mirror: on install-all
# it refreshes every same-named GCW skill with the freshly converted
# bytes it just deployed to .zcode, atomically (gate 11: stage + fsync +
# rename), idempotently, and never touches names outside the GCW set
# (vesma-*, native Pi skills, anything else) — ownership records live in
# manifest["mirror"] (skill NAMES relative to the mirror root).
# ---------------------------------------------------------------------------

MIRROR_DIR_NAME = ".agents"


def mirror_skills_dir(zhome: Path) -> Path:
    """The managed mirror root: <home>/.agents/skills next to the zhome."""
    return zhome.parent / MIRROR_DIR_NAME / "skills"


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write_file(path: Path, data: bytes) -> None:
    tmp = path.parent / (path.name + ".gcw-tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _remove_path(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _atomic_replace_dir(stage: Path, dst: Path, root: Path) -> None:
    """Gate-11 dir swap: the target is either the old or the new complete
    tree, never a half-written one (a crash between the two renames leaves
    the old tree in place, since the stage rename is the commit point)."""
    old: Path | None = None
    if dst.exists() or dst.is_symlink():
        old = root / f"{dst.name}.gcw-old-{os.getpid()}"
        _remove_path(old)
        os.rename(dst, old)
    os.rename(stage, dst)
    _fsync_dir(root)
    if old is not None:
        _remove_path(old)


def _mirror_expected_files(src: Path, instr_dir: Path) -> dict[str, bytes]:
    """Expected mirror bytes = the form deployed to .zcode (SKILL.md gets
    the instruction-path rewrite; every other file is verbatim)."""
    out: dict[str, bytes] = {}
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(src).as_posix()
        if f.name == "SKILL.md":
            text = rewrite_instruction_paths(f.read_text(encoding="utf-8"), instr_dir)
            out[rel] = text.encode("utf-8")
        else:
            out[rel] = f.read_bytes()
    return out


def _dir_matches_files(dst: Path, expected: dict[str, bytes]) -> bool:
    if not dst.is_dir():
        return False
    actual: dict[str, bytes] = {}
    for f in sorted(dst.rglob("*")):
        if f.is_file():
            actual[f.relative_to(dst).as_posix()] = f.read_bytes()
    return actual == expected


def sync_mirror_skills(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    """Refresh every same-named GCW skill in the ~/.agents/skills mirror.

    Only names in the current GCW set (minus HANDOFF_SKILLS) are written;
    every other entry in the mirror belongs to another owner and is never
    touched. A stale GCW-named copy written by an older deployment (the
    #98 finding) is refreshed and ADOPTED — recorded in manifest["mirror"]
    — because a stale copy of our own skill in a live discovery root is
    exactly the defect this surface exists to prevent. Idempotent: a
    byte-identical mirror dir is skipped without touching mtimes.
    Returns the number of mirror skills refreshed.
    """
    mirror = mirror_skills_dir(zhome)
    instr_dir = zhome / "gcw" / "instructions"
    refreshed = 0
    for name in mc.list_repo_skills():
        if name in HANDOFF_SKILLS:
            continue
        src = mc._find_skill_source(name)
        if src is None:
            continue
        expected = _mirror_expected_files(src, instr_dir)
        dst = mirror / name
        if _dir_matches_files(dst, expected):
            if name not in manifest.get("mirror", []):
                manifest.setdefault("mirror", []).append(name)
            continue
        if dry_run:
            print(f"  {_action(dry_run, 'refresh')} mirror skill {name}")
            refreshed += 1
            continue
        mirror.mkdir(parents=True, exist_ok=True)
        stage = mirror / f"{name}.gcw-stage-{os.getpid()}"
        _remove_path(stage)
        stage.mkdir(parents=True)
        for rel, data in expected.items():
            target = stage / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_file(target, data)
        _fsync_dir(stage)
        _atomic_replace_dir(stage, dst, mirror)
        if name not in manifest.get("mirror", []):
            manifest.setdefault("mirror", []).append(name)
        refreshed += 1
        print(f"  {_action(dry_run, 'refresh')} mirror skill {name}")
    return refreshed


def mirror_repo_set() -> set[str]:
    """Current GCW mirror-eligible names (deployable set minus handoffs)."""
    return {n for n in mc.list_repo_skills() if n not in HANDOFF_SKILLS}


def remove_mirror_orphans(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    """Delete mirror skills we own whose name left the GCW set.

    Ownership doctrine as in remove_orphans: only manifest["mirror"]
    recorded names are ever considered; foreign dirs are never touched.
    """
    current = mirror_repo_set()
    removed = 0
    mirror = mirror_skills_dir(zhome)
    for name in list(manifest.get("mirror", [])):
        if name in current:
            continue
        deployed = mirror / name
        if not deployed.exists():
            continue  # phantom record — prune_mirror's case
        if not dry_run:
            _remove_path(deployed)
            manifest.setdefault("mirror", []).remove(name)
        removed += 1
        print(f"  {_action(dry_run, 'remove')} orphan mirror skill {name} "
              f"(no longer in the GCW set)")
    return removed


def prune_mirror(zhome: Path, manifest: dict, *, dry_run: bool = False) -> int:
    """Drop mirror records whose deployed mirror dir no longer exists."""
    pruned = 0
    mirror = mirror_skills_dir(zhome)
    for name in list(manifest.get("mirror", [])):
        if (mirror / name).exists():
            continue
        pruned += 1
        if not dry_run:
            manifest.setdefault("mirror", []).remove(name)
        print(f"  {_action(dry_run, 'prune')} stale mirror record: {name}")
    return pruned


def install_all(zhome: Path, *, dry_run: bool = False, force: bool = False) -> None:
    manifest = load_manifest(zhome)
    manifest["generated_at"] = _dt.datetime.now().isoformat(timespec="seconds")
    manifest["zcode_home"] = str(zhome)
    print(f"zcode home: {zhome}")
    install_instructions(zhome, manifest, dry_run=dry_run)
    install_skills(zhome, manifest, dry_run=dry_run, force=force)
    install_agents(zhome, manifest, dry_run=dry_run, force=force)
    install_commands(zhome, manifest, dry_run=dry_run, force=force)
    sync_mirror_skills(zhome, manifest, dry_run=dry_run)
    block = render_agents_md(zhome)
    if not dry_run:
        update_agents_md(zhome, block, dry_run=False)
    print(f"  {_action(dry_run, 'update')} AGENTS.md managed block")
    save_manifest(zhome, manifest, dry_run=dry_run)
    print(f"  {_action(dry_run, 'write')} manifest {manifest_path(zhome)}")


def render_agents_md(zhome: Path) -> str:
    return render_agents_block(
        zhome / "gcw" / "instructions",
        zhome / "agents",
    )


def uninstall_all(zhome: Path, *, dry_run: bool = False) -> None:
    # Non-dry-run output wording is kept byte-identical to the pre-dry-run
    # era; preview mode only prefixes the same lines with "[dry-run] would".
    manifest = load_manifest(zhome)
    removed = 0
    for kind in ("skills", "agents", "commands", "instructions"):
        for rel in manifest.get(kind, []):
            p = zhome / rel
            if p.exists():
                if not dry_run:
                    if p.is_dir():
                        shutil.rmtree(p)
                    else:
                        p.unlink()
                removed += 1
                print(f"  {'[dry-run] would remove' if dry_run else 'Removed'} {rel}")
    if strip_agents_md(zhome, dry_run=dry_run):
        print(f"  {'[dry-run] would strip' if dry_run else 'Stripped'} AGENTS.md managed block")
    mirror = mirror_skills_dir(zhome)
    mirror_removed = 0
    for name in list(manifest.get("mirror", [])):
        p = mirror / name
        if p.exists():
            if not dry_run:
                _remove_path(p)
            mirror_removed += 1
            print(f"  {'[dry-run] would remove' if dry_run else 'Removed'} mirror skill {name}")
    if mirror_removed:
        print(
            f"{'[dry-run] would uninstall' if dry_run else 'Uninstalled'} "
            f"{mirror_removed} GCW mirror skills from {mirror.parent}"
        )
    mp = manifest_path(zhome)
    if mp.parent.exists():
        if not dry_run:
            shutil.rmtree(mp.parent)
        print(f"  {'[dry-run] would remove' if dry_run else 'Removed'} {mp.parent}")
    print(
        f"{'[dry-run] would uninstall' if dry_run else 'Uninstalled'} "
        f"{removed} GCW files from {zhome}"
    )


def list_installed(zhome: Path) -> None:
    manifest = load_manifest(zhome)
    print(f"zcode home: {zhome}")
    print(f"  skills:       {len(manifest.get('skills', []))}")
    print(f"  agents:       {len(manifest.get('agents', []))}")
    print(f"  commands:     {len(manifest.get('commands', []))}")
    print(f"  instructions: {len(manifest.get('instructions', []))}")
    print(f"  mirror:       {len(manifest.get('mirror', []))}")
    agents_dir = zhome / "agents"
    if agents_dir.is_dir():
        gcw_agents = sorted(p.stem for p in agents_dir.glob("gcw-*.md"))
        print(f"  gcw agents:   {', '.join(gcw_agents)}")


def verify(zhome: Path) -> int:
    """Compare deployed GCW files against freshly converted expected content.

    Provenance-bearing generated artifacts (agents, the AGENTS.md managed
    block) compare through the /run/host↔canonical path map — a deployment
    made from a context whose python resolved the repo through the
    container host mount verifies green (issue #96), while genuine content
    drift still fails. The ~/.agents/skills mirror (issue #98) is
    drift-checked once the surface exists (root dir or manifest records).
    """
    manifest = load_manifest(zhome)
    problems = 0
    instr_dir = zhome / "gcw" / "instructions"
    registry = build_name_registry()

    for src in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
        rel = f"gcw/instructions/{src.name[: -len('.instructions.md')]}.md"
        deployed = zhome / rel
        expected = src.read_bytes()
        if not deployed.exists():
            print(f"  MISSING {rel}")
            problems += 1
        elif deployed.read_bytes() != expected:
            print(f"  DRIFT   {rel}")
            problems += 1

    for src in sorted(mc._iter_plugin_agent_files()):
        stem = src.stem[: -len(".agent")]
        slug = agent_slug(stem)
        deployed = zhome / "agents" / f"{slug}.md"
        _, expected = convert_agent(src, instr_dir, registry)
        if not deployed.exists():
            print(f"  MISSING agents/{slug}.md")
            problems += 1
        elif not provenance_matches(expected, deployed.read_text(encoding="utf-8")):
            print(f"  DRIFT   agents/{slug}.md")
            problems += 1

    for name in mc.list_repo_skills():
        if name in HANDOFF_SKILLS:
            # Canon moved to the Vesma harness pack; GCW neither deploys nor
            # drift-checks these (in-repo stubs are pointer-only by design).
            continue
        src = mc._find_skill_source(name)
        deployed = zhome / "skills" / name
        rel = str(deployed.relative_to(zhome))
        if deployed.exists() and rel not in manifest.get("skills", []):
            # Present but foreign-owned (installed by another pack and skipped
            # on purpose) — not GCW's file, not GCW's drift.
            print(f"  FOREIGN skills/{name} (not GCW-owned, skipped)")
            continue
        if not (deployed / "SKILL.md").exists():
            print(f"  MISSING skills/{name}")
            problems += 1
            continue
        for f in sorted(src.rglob("*")):
            if not f.is_file():
                continue
            d = deployed / f.relative_to(src)
            if not d.exists():
                print(f"  MISSING skills/{name}/{f.relative_to(src)}")
                problems += 1
            elif f.name == "SKILL.md":
                expected = rewrite_instruction_paths(
                    f.read_text(encoding="utf-8"), instr_dir
                ).encode("utf-8")
                if d.read_bytes() != expected:
                    print(f"  DRIFT   skills/{name}/SKILL.md")
                    problems += 1
            elif d.read_bytes() != f.read_bytes():
                print(f"  DRIFT   skills/{name}/{f.relative_to(src)}")
                problems += 1

    # Mirror surface — ~/.agents/skills (issue #98). Checked when the
    # mirror root exists or the manifest carries mirror records; a
    # pre-mirror profile (no ~/.agents, no records) stays green until
    # install-all establishes the surface. Foreign mirror entries are
    # never examined — same doctrine as the deployment itself.
    mirror_records = manifest.get("mirror", [])
    mirror = mirror_skills_dir(zhome)
    mirror_established = mirror.is_dir()
    if mirror_records or mirror_established:
        repo_set = mirror_repo_set()
        for name in sorted(repo_set):
            src = mc._find_skill_source(name)
            if src is None:
                continue
            expected = _mirror_expected_files(src, instr_dir)
            deployed = mirror / name
            label = f"mirror skills/{name}"
            if not deployed.is_dir():
                print(f"  MISSING {label}")
                problems += 1
                continue
            if not _dir_matches_files(deployed, expected):
                print(f"  DRIFT   {label}")
                problems += 1

    expected_block = render_agents_md(zhome)
    agents_md = zhome / "AGENTS.md"
    agents_md_text = (
        agents_md.read_text(encoding="utf-8") if agents_md.exists() else ""
    )
    if MARKER_BEGIN not in agents_md_text:
        print("  MISSING AGENTS.md managed block")
        problems += 1
    else:
        # The managed block is CONTAINED in the file (owner-zone content
        # around it is preserved), so the provenance comparison runs on a
        # normalized haystack — see provenance_matches (issue #96).
        normalized = agents_md_text.replace(
            _RUN_HOST_PREFIX + repo_display(), repo_display()
        )
        if expected_block not in normalized:
            print("  DRIFT   AGENTS.md managed block")
            problems += 1

    if problems == 0:
        print(f"OK — GCW deployment in {zhome} matches the repo (converted form).")
    else:
        print(f"{problems} problem(s) — re-run `make install-zcode` to sync.")
    return problems


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _add_common_args(p: argparse.ArgumentParser, *, subparser_copy: bool) -> None:
    """Add the shared flags to the main parser or to a subparser copy.

    P1 fix (archcom 2026-10-30, blocking condition 7; code review P1):
    the shared flags used to be registered on the main parser AND on every
    subparser via `parents=[common]` with normal defaults. A flag given
    BEFORE the subcommand was then silently clobbered by the subparser's
    default (argparse overwrites namespace attributes with subparser
    defaults when the flag is absent from the subcommand tail) — e.g.
    `install_zcode.py --zcode-home /tmp/x install-all` installed into the
    DEFAULT home. Subparser copies therefore use `default=argparse.SUPPRESS`:
    when the flag is absent from the subcommand tail, the value parsed by
    the main parser survives; when present, the subcommand value wins.
    """
    suppress = argparse.SUPPRESS if subparser_copy else None
    p.add_argument(
        "--zcode-home",
        default=suppress,
        help="zcode storage root (the .zcode dir or its parent); default $ZCODE_HOME or ~/.zcode",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        default=argparse.SUPPRESS if subparser_copy else False,
        help="Show what would happen without writing",
    )
    p.add_argument(
        "--force",
        action="store_true",
        default=argparse.SUPPRESS if subparser_copy else False,
        help=(
            "Overwrite files that exist but are not GCW-owned; also confirms "
            "installing while canon/registry.md has uncommitted changes "
            "(CR-045 dirty-check refuses that by default)"
        ),
    )
    p.add_argument(
        "--repo-canonical",
        default=suppress,
        help="Canonical repo path to record in deployed artifacts (cross-box path)",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="install_zcode.py",
        description="Install GCW skills/agents/instructions/commands into a zcode user profile.",
    )
    _add_common_args(parser, subparser_copy=False)
    sub = parser.add_subparsers(dest="command", required=True)

    for name, hlp in (
        ("install-all", "Install instructions, skills, agents, commands and the AGENTS.md block; refresh the ~/.agents/skills mirror"),
        ("install-skills", "Install skills only"),
        ("install-agents", "Install agents only"),
        ("install-instructions", "Install instruction canon only"),
        ("install-commands", "Install slash commands only"),
        ("uninstall-all", "Remove everything GCW owns from the zcode profile"),
        ("list-installed", "List GCW-owned files in the zcode profile"),
        ("verify", "Compare deployed files against the repo (converted form)"),
    ):
        sp = sub.add_parser(name, help=hlp)
        _add_common_args(sp, subparser_copy=True)

    args = parser.parse_args()
    global _REPO_CANONICAL_OVERRIDE
    _REPO_CANONICAL_OVERRIDE = getattr(args, "repo_canonical", None)
    zhome = resolve_zcode_home(args.zcode_home)
    refuse_ambiguous_home(
        zhome,
        explicit=bool(args.zcode_home or os.environ.get("ZCODE_HOME")),
        writing=args.command in _WRITE_COMMANDS,
        dry_run=bool(getattr(args, "dry_run", False)),
    )

    # Every run verifies the registry against the committed digest (loud
    # warning on divergence); installation additionally refuses a dirty
    # registry unless --force confirms it (archcom 2026-10-30, conditions 2-3).
    check_canon_integrity()
    if args.command.startswith("install-"):
        ensure_canon_clean(args.force)

    if args.command == "install-all":
        install_all(zhome, dry_run=args.dry_run, force=args.force)
    elif args.command == "install-skills":
        manifest = load_manifest(zhome)
        install_skills(zhome, manifest, dry_run=args.dry_run, force=args.force)
        save_manifest(zhome, manifest, dry_run=args.dry_run)
    elif args.command == "install-agents":
        manifest = load_manifest(zhome)
        install_agents(zhome, manifest, dry_run=args.dry_run, force=args.force)
        save_manifest(zhome, manifest, dry_run=args.dry_run)
    elif args.command == "install-instructions":
        manifest = load_manifest(zhome)
        install_instructions(zhome, manifest, dry_run=args.dry_run)
        save_manifest(zhome, manifest, dry_run=args.dry_run)
    elif args.command == "install-commands":
        manifest = load_manifest(zhome)
        install_commands(zhome, manifest, dry_run=args.dry_run, force=args.force)
        save_manifest(zhome, manifest, dry_run=args.dry_run)
    elif args.command == "uninstall-all":
        uninstall_all(zhome, dry_run=args.dry_run)
    elif args.command == "list-installed":
        list_installed(zhome)
    elif args.command == "verify":
        raise SystemExit(1 if verify(zhome) else 0)


if __name__ == "__main__":
    main()
