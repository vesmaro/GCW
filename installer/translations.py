"""Profile translations (Ф4-S1, issue #113): the engine's own copy of the
legacy installer translators — copilot model_tier/tool_profile resolution,
zcode agent/prompt conversion, the canon machinery and the provenance
display path.

Why a port (not an import): the release payload ships ``installer/`` and
the canonical sections ONLY (scripts/release/release-content.txt, TL
verdict 2026-11-24) — ``scripts/manage_customizations.py`` and
``integrations/zcode/install_zcode.py`` are not in the composition, so a
module-level import of them made ``installer install`` die with
ModuleNotFoundError from an unpacked release zip while resolve/verify
stayed green (#113). The translation code below is a VERBATIM port of the
legacy implementations (the logic is copied, never re-derived), so the
dual-run byte parity gate (tests/test_hub_f1_dual_run.py) keeps holding:
legacy leg vs engine leg must produce identical deployed bytes.

Legacy sources, line-referenced per function:
  - scripts/manage_customizations.py:56-338 (model tier + tool profile
    catalogs with the PyYAML-fallback parsers, agent text resolution),
    :432-440 (plugin agent enumeration);
  - integrations/zcode/install_zcode.py:61-134 (repo roots, run-host
    provenance map, markers), :119-163 (canon registry constants +
    HANDOFF_SKILLS), :175-245 (tool tables, slug rules, canon index),
    :380-634 (frontmatter helpers, slugs, conversion), :641-731 + :734-794
    (AGENTS.md template, canon index/digest), :871-881 + :1439-1443
    (block renderers).

The module keeps the legacy module-global shape (REPO_ROOT, caches,
canonical-override) so ``patch_sources`` can re-point the whole
translation surface at the engine's source root per run — the same
technique the legacy bridge used (installer/profiles/_legacy.py pre-S1).

NOT ported on purpose (still legacy-only, deleted with the legacy files
in S4): verify_repo, health_check, the CLI surface, ownership manifests,
copy/prune loops — the engine has its own implementations of all of those.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

# ---------------------------------------------------------------------------
# Repo roots (install_zcode.py:61-75 + manage_customizations.py:38-42).
# Dev default = the tree that carries this package; every engine run
# re-points these through patch_sources().
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTRUCTIONS_SRC = REPO_ROOT / ".github" / "instructions"
PLUGINS_DIR = REPO_ROOT / "plugins"
MODELS_YAML = REPO_ROOT / "models.yaml"
TOOL_PROFILES_YAML = REPO_ROOT / "tool-profiles.yaml"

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
# memory-ops instruction and the always-on canon block, delivered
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

# ---------------------------------------------------------------------------
# Source patching (per engine run) — the legacy bridge technique
# ---------------------------------------------------------------------------


@contextmanager
def patch_sources(source_root: Path, repo_canonical: str | None = None):
    """Re-point the translation module at the engine's source root, restore.

    The translators read repo paths from THIS module's globals (REPO_ROOT,
    INSTRUCTIONS_SRC, PLUGINS_DIR, MODELS_YAML, TOOL_PROFILES_YAML, the
    YAML caches and the provenance display pair). Inside the patch they
    resolve to ``source_root``; the provenance display path is pinned to
    ``repo_canonical`` when given (legacy env override parity). The YAML
    caches are dropped so a re-pointed run cannot reuse catalog entries
    parsed from another root.
    """
    root = Path(source_root)
    saved = {
        "REPO_ROOT": REPO_ROOT,
        "INSTRUCTIONS_SRC": INSTRUCTIONS_SRC,
        "PLUGINS_DIR": PLUGINS_DIR,
        "MODELS_YAML": MODELS_YAML,
        "TOOL_PROFILES_YAML": TOOL_PROFILES_YAML,
        "_MODELS_CACHE": _MODELS_CACHE,
        "_TOOL_PROFILES_CACHE": _TOOL_PROFILES_CACHE,
        "_DEFAULT_REPO_DISPLAY": _DEFAULT_REPO_DISPLAY,
        "_REPO_CANONICAL_OVERRIDE": _REPO_CANONICAL_OVERRIDE,
    }
    globals()["_MODELS_CACHE"] = None
    globals()["_TOOL_PROFILES_CACHE"] = None
    globals()["REPO_ROOT"] = root
    globals()["INSTRUCTIONS_SRC"] = root / ".github" / "instructions"
    globals()["PLUGINS_DIR"] = root / "plugins"
    globals()["MODELS_YAML"] = root / "models.yaml"
    globals()["TOOL_PROFILES_YAML"] = root / "tool-profiles.yaml"
    globals()["_DEFAULT_REPO_DISPLAY"] = str(root)
    globals()["_REPO_CANONICAL_OVERRIDE"] = repo_canonical
    try:
        yield
    finally:
        # restore even on failure: module globals are process-wide state
        for name, value in saved.items():
            globals()[name] = value


# ---------------------------------------------------------------------------
# Model tier catalog (models.yaml) — manage_customizations.py:56-186
# ---------------------------------------------------------------------------

_MODELS_CACHE: dict | None = None


def _parse_models_yaml_minimal(text: str) -> dict:
    """Hand-rolled parser for the controlled models.yaml shape.

    Only supports the exact structure documented in models.yaml:
        tiers:
          <name>:
            primary: "..."
            fallback:
              - "..."
              - "..."
    """
    tiers: dict[str, dict] = {}
    in_tiers = False
    current_tier: str | None = None
    current_field: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            in_tiers = stripped == "tiers:"
            current_tier = None
            current_field = None
            continue
        if not in_tiers:
            continue
        if indent == 2 and stripped.endswith(":"):
            current_tier = stripped[:-1]
            tiers[current_tier] = {"primary": "", "fallback": []}
            current_field = None
            continue
        if indent == 4 and current_tier is not None:
            if stripped.startswith("primary:"):
                value = stripped[len("primary:"):].strip().strip('"').strip("'")
                tiers[current_tier]["primary"] = value
                current_field = "primary"
            elif stripped == "fallback:":
                current_field = "fallback"
            continue
        if indent == 6 and current_tier is not None and current_field == "fallback":
            if stripped.startswith("- "):
                value = stripped[2:].strip().strip('"').strip("'")
                tiers[current_tier]["fallback"].append(value)
    return {"tiers": tiers}


def _load_models_yaml(path: Path | None = None) -> dict:
    """Parse models.yaml. Returns {"tiers": {name: {"primary": str, "fallback": [str]}}}.

    Uses PyYAML when available; falls back to a minimal hand-parser otherwise,
    since the file shape is controlled by this project.
    """
    global _MODELS_CACHE
    if path is None and _MODELS_CACHE is not None:
        return _MODELS_CACHE
    src = path if path is not None else MODELS_YAML
    if not src.exists():
        result = {"tiers": {}}
        if path is None:
            _MODELS_CACHE = result
        return result
    text = src.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        parsed = yaml.safe_load(text) or {}
        result = {"tiers": parsed.get("tiers", {}) or {}}
    except ImportError:
        result = _parse_models_yaml_minimal(text)
    if path is None:
        _MODELS_CACHE = result
    return result


def _resolve_model_tier_in_text(text: str) -> str:
    """Resolve `model_tier: X` → `model: <primary>` (scalar string).

    VS Code rejects `model:` arrays ("Expected string, received array") but
    ACCEPTS a scalar string. So we inject the tier's **primary** model as a
    single string. The fallback chain (cloud peers + Ollama stops) stays in
    `models.yaml` for GCW tooling (model_manager.py, doctor, audits) — VS Code
    only needs the primary to auto-select the right model in the chat picker.

    Explicit `model:` in source always wins (escape hatch for pinning).
    """
    m = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return text
    fm = m.group(1)
    # If explicit `model:` is present (scalar OR array), leave it alone.
    if re.search(r"^model:\s*\[", fm, re.MULTILINE) or re.search(
        r"^model:\s*\S", fm, re.MULTILINE
    ):
        return text
    tier_match = re.search(r"^model_tier:\s*([A-Za-z0-9_-]+)\s*$", fm, re.MULTILINE)
    if not tier_match:
        return text
    tier_name = tier_match.group(1).strip()
    catalog = _load_models_yaml().get("tiers", {})
    tier = catalog.get(tier_name)
    if not tier or not tier.get("primary"):
        # Unknown tier or missing primary — strip the field to avoid
        # leaking an unknown `model_tier:` into installed frontmatter.
        new_fm = re.sub(
            r"^model_tier:\s*[A-Za-z0-9_-]+\s*\n?",
            "",
            fm,
            count=1,
            flags=re.MULTILINE,
        )
        if new_fm == fm:
            return text
        new_fm = new_fm.lstrip("\n")
        return f"---\n{new_fm.rstrip()}\n---" + text[m.end():]
    primary = tier["primary"]
    # Inject primary as a scalar string. Quote if it contains characters that
    # would confuse a YAML scalar (colon, hash, leading/trailing spaces).
    needs_quote = any(c in primary for c in ":#{}[]&*!|>'\"%@`") or primary != primary.strip()
    rendered = f'"{primary}"' if needs_quote else primary
    new_fm = re.sub(
        r"^model_tier:\s*[A-Za-z0-9_-]+\s*$",
        f"model: {rendered}",
        fm,
        count=1,
        flags=re.MULTILINE,
    )
    return f"---\n{new_fm}\n---" + text[m.end():]


# ---------------------------------------------------------------------------
# Tool profile catalog (tool-profiles.yaml) — manage_customizations.py:193-312
# ---------------------------------------------------------------------------

_TOOL_PROFILES_CACHE: dict | None = None


def _parse_tool_profiles_minimal(text: str) -> dict:
    """Hand-rolled parser for the controlled tool-profiles.yaml shape.

    Supports exactly:
        profiles:
          <name>:
            tools:
              - <tool>
              - <tool>

    The tools block list is accepted in exactly two styles: compact (items
    share the `tools:` indent — 4, what the canonical file writes) and
    expanded (items at indent 6, the documented shape). Both are legal YAML
    block lists and must parse identically; before 2026-12-01 the fallback
    matched only indent 6 and silently produced EMPTY tool lists for every
    profile whenever PyYAML was unavailable (found by the vscode-plugin
    marketplace builder).
    """
    profiles: dict[str, dict] = {}
    in_profiles = False
    current_profile: str | None = None
    current_field: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            in_profiles = stripped == "profiles:"
            current_profile = None
            current_field = None
            continue
        if not in_profiles:
            continue
        if indent == 2 and stripped.endswith(":"):
            current_profile = stripped[:-1]
            profiles[current_profile] = {"tools": []}
            current_field = None
            continue
        if indent == 4 and current_profile is not None:
            if stripped == "tools:":
                current_field = "tools"
            # Compact block style: list items share the `tools:` indent (4).
            # Deeper indents (6) are the documented expanded style. Both are
            # legal YAML block lists and must parse identically.
            elif current_field == "tools" and stripped.startswith("- "):
                value = stripped[2:].strip().strip('"').strip("'")
                profiles[current_profile]["tools"].append(value)
            elif stripped.endswith(":"):
                # A second field after `tools:` closes the tools list — its
                # items must not bleed into the tools array (review finding
                # 3, P3).
                current_field = None
            continue
        if indent == 6 and current_profile is not None and current_field == "tools":
            if stripped.startswith("- "):
                value = stripped[2:].strip().strip('"').strip("'")
                profiles[current_profile]["tools"].append(value)
    return {"profiles": profiles}


def _load_tool_profiles(path: Path | None = None) -> dict:
    """Parse tool-profiles.yaml. Returns {"profiles": {name: {"tools": [str]}}}."""
    global _TOOL_PROFILES_CACHE
    if path is None and _TOOL_PROFILES_CACHE is not None:
        return _TOOL_PROFILES_CACHE
    src = path if path is not None else TOOL_PROFILES_YAML
    if not src.exists():
        result = {"profiles": {}}
        if path is None:
            _TOOL_PROFILES_CACHE = result
        return result
    text = src.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        parsed = yaml.safe_load(text) or {}
        result = {"profiles": parsed.get("profiles", {}) or {}}
    except ImportError:
        result = _parse_tool_profiles_minimal(text)
    if path is None:
        _TOOL_PROFILES_CACHE = result
    return result


def _resolve_tool_profile_in_text(text: str) -> str:
    """If frontmatter declares `tool_profile: X` and no `tools:` array, inject `tools:` from the catalog.

    Explicit `tools:` always wins (escape hatch). Idempotent.
    """
    m = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return text
    fm = m.group(1)
    # Explicit `tools:` array wins — inline or block list.
    if re.search(r"^tools:\s*\[", fm, re.MULTILINE):
        return text
    if re.search(r"^tools:\s*\n\s+- ", fm, re.MULTILINE):
        return text
    prof_match = re.search(r"^tool_profile:\s*([A-Za-z0-9_-]+)\s*$", fm, re.MULTILINE)
    if not prof_match:
        return text
    profile_name = prof_match.group(1).strip()
    catalog = _load_tool_profiles().get("profiles", {})
    profile = catalog.get(profile_name)
    if not profile or not profile.get("tools"):
        return text
    tools_list: list[str] = list(profile["tools"])
    rendered = "[" + ", ".join(f"'{name}'" for name in tools_list) + "]"
    new_fm = re.sub(
        r"^tool_profile:\s*[A-Za-z0-9_-]+\s*$",
        f"tools: {rendered}",
        fm,
        count=1,
        flags=re.MULTILINE,
    )
    return f"---\n{new_fm}\n---" + text[m.end():]


def _resolve_agent_text(text: str) -> str:
    """Resolve both model_tier and tool_profile in one pass for install/update flows.

    Workers (user-invocable: false) are ALSO resolved — VS Code does not
    recognise `tool_profile:` / `model_tier:` and shows warnings like
    "unknown fields ignored: tool_profile, model_tier". We want clean
    frontmatter for all agents. Workers remain hidden from the chat picker
    via `user-invocable: false`, not via invalid frontmatter.
    """
    resolved = _resolve_model_tier_in_text(text)
    resolved = _resolve_tool_profile_in_text(resolved)
    return resolved


# Legacy alias — the copilot profile (and legacy-behavior tests) call this
# symbol by its manage_customizations.py spelling.
resolve_agent_text = _resolve_agent_text


# ---------------------------------------------------------------------------
# Plugin enumeration (manage_customizations.py:432-440) + the zcode name
# registry (install_zcode.py:443-461)
# ---------------------------------------------------------------------------


def iter_plugin_agent_files():
    """Yield every nested agent file under plugins/<p>/agents/."""
    if not PLUGINS_DIR.exists():
        return
    for plugin_dir in PLUGINS_DIR.iterdir():
        nested = plugin_dir / "agents"
        if not nested.is_dir():
            continue
        yield from nested.glob("*.agent.md")


def build_name_registry() -> dict[str, str]:
    """Map every spelling of an agent's display name → its zcode slug.

    Keys: the full frontmatter name ("GCW: Tech Lead"), the bare name
    ("Tech Lead"), and the kebab-cased bare name ("tech-lead").
    """
    registry: dict[str, str] = {}
    for src in iter_plugin_agent_files():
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


# ---------------------------------------------------------------------------
# zcode translation (install_zcode.py:175-245, 380-634)
# ---------------------------------------------------------------------------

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
# the design-department wave — ADR 0028; namespace fix 2026-12-16, card
# gcw-converter-namespace-fix):
#   `vesma/<tool>` singles   → `mcp__plugin_vesma_vesma__<tool>` (vesma
#                              harness pack: memory + project-graph servers).
#   `blender/<tool>` singles → `mcp__plugin_blender_blender__<tool>` (the
#                              Blender MCP bridge for the 3D squad).
# zcode binds MCP session tools ONLY under the plugin namespace
# `mcp__plugin_<pluginId>_<serverName>__<tool>` — bare `mcp__<server>__`
# names exist solely for servers hand-registered in config.json (none
# today), and a plugin-context zcode resolves only plugin-namespaced
# names (hub defect class 2). The `<pluginId>_<serverName>` pairs here
# MUST mirror MCP_CARRIER_REGISTRY in installer/zcode_plugin_build.py
# (the pinned fact-base; import kept one-way: build → translations).
# tests/test_install_zcode.py pins this table to the registry, so a
# carrier change fails CI here before it can mis-namespace a deploy.
# Wildcards (`vesma/*`, `blender/*`) are NOT matched — never concretize a
# wildcard; it stays adapter-note-covered (see the adapter preamble text
# below). Concrete singles are listed in tool-profiles.yaml even where a
# wildcard would cover them, so removing a grant is a loud edit rather
# than a silent revocation.
_MCP_SINGLE_PREFIXES: dict[str, str] = {
    "vesma/": "mcp__plugin_vesma_vesma__",
    "blender/": "mcp__plugin_blender_blender__",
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
# Frontmatter helpers (install_zcode.py:380-426)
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
# Agent translation (install_zcode.py:433-593)
# ---------------------------------------------------------------------------


def agent_slug(file_stem: str) -> str:
    slug = "gcw-" + re.sub(r"[^a-zA-Z0-9-]+", "-", file_stem.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not _SLUG_RE.match(slug):
        raise ValueError(f"slug does not satisfy zcode agent name rules: {slug}")
    if slug in _RESERVED:
        raise ValueError(f"slug collides with a built-in zcode agent: {slug}")
    return slug


def resolve_profile_tools(profile_name: str | None, explicit_tools: list[str] | None) -> list[str]:
    """Translate a Copilot tool profile (+ any explicit tools) to zcode names."""
    ztools: list[str] = []
    sources: list[str] = []
    if profile_name:
        profile = _load_tool_profiles().get("profiles", {}).get(profile_name, {})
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
        "> `vesma/<tool>` singles→`mcp__plugin_vesma_vesma__<tool>`, `blender/<tool>`",
        "> singles→`mcp__plugin_blender_blender__<tool>` (concrete grants appear in the",
        "> tools list below; MCP `<server>/*` wildcards — vesma/... , blender/... — stay",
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
# Prompt → command translation (install_zcode.py:600-634)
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
# AGENTS.md managed block (install_zcode.py:641-731, 734-794, 871-881, 1439-1443)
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
  `agent`/`runSubagent`→Agent tool, `todos`→TodoWrite, `vesma/*`→`mcp__plugin_vesma_vesma__*`,
  `blender/<tool>` singles→`mcp__plugin_blender_blender__<tool>`.
- `@GCW: X` / `agentName="GCW: X"` mean: delegate to subagent `gcw-x`.
- GCW slash commands (`/gcw-tasks`, `/gcw-review`, ...) are installed as zcode commands.
- Session-control calls use verbatim targets from fresh `ListProjects`/`ListSessions`
  listings — a memory-carried ref = refusal «Target is outside the trusted scope» (CR-083; `inter-session-communication`, section P).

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

    - ``**Status:**`` must start with the standalone word ``active`` — bare
      ``active`` or ``active — <provenance suffix>`` both count; slop like
      ``active-ish`` or ``activation`` does not. ``**Always-on:** true`` is
      detected wherever the field sits inside the record body.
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
            re.match(r"- \*\*Status:\*\*\s*active(?:\s|$)", ln) for ln in body_lines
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


def render_agents_md(zhome: Path) -> str:
    """The zcode AGENTS.md managed block for one deploy home (§1.2)."""
    return render_agents_block(
        zhome / "gcw" / "instructions",
        zhome / "agents",
    )
