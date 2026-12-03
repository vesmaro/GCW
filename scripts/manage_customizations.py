#!/usr/bin/env python3
"""manage_customizations.py — GCW installer/uninstaller/verifier.

VS Code discovers skills and agents from standard locations automatically:
  Personal skills:  ~/.copilot/skills/<skill-name>/SKILL.md
  Personal agents:  ~/.copilot/agents/<agent-name>.agent.md
  Workspace skills: .github/skills/  (also .claude/skills/, .agents/skills/)
  Workspace agents: .github/agents/

No settings.json modification is required for global (personal) install.
chat.agentFilesLocations is only for *additional* workspace custom paths.

Usage (via Makefile):
  make install-all                    — install everything globally
  make install-skills                 — only skills
  make install-agents                 — only agents
  make install-instructions           — only global instructions
  make install-skill SKILL=name       — one skill
  make install-agent AGENT=name       — one agent
  make update [BACKUP=1]              — sync installed with repo (checksum-based)
  make verify                         — check repo integrity
  make list-installed                 — show what is installed
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Repository paths
# ---------------------------------------------------------------------------

REPO_ROOT          = Path(__file__).resolve().parents[1]
INSTRUCTIONS_SRC   = REPO_ROOT / ".github" / "instructions"
PLUGINS_DIR        = REPO_ROOT / "plugins"
MODELS_YAML        = REPO_ROOT / "models.yaml"
TOOL_PROFILES_YAML = REPO_ROOT / "tool-profiles.yaml"

# VS Code personal (user-profile) locations — flat, no sub-namespace.
# Reference: https://code.visualstudio.com/docs/copilot/customization/agent-skills
DEFAULT_USER_SKILLS       = Path.home() / ".copilot" / "skills"
DEFAULT_USER_AGENTS       = Path.home() / ".copilot" / "agents"
DEFAULT_USER_INSTRUCTIONS = Path.home() / ".copilot" / "instructions"
DEFAULT_USER_PROMPTS      = Path.home() / ".copilot" / "prompts"


# ---------------------------------------------------------------------------
# Model tier catalog (models.yaml)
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
# Tool profile catalog (tool-profiles.yaml)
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


def _is_worker_agent(text: str) -> bool:
    """Return True iff the agent's YAML frontmatter declares user-invocable: false.

    Scoped strictly to the frontmatter block so that body prose mentioning the
    literal phrase cannot accidentally flip resolution behavior.
    """
    fm_match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not fm_match:
        return False
    return bool(re.search(r"^user-invocable:\s*false\b", fm_match.group(1), re.MULTILINE))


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


def _ws_skills(wp: Path) -> Path:
    return wp / ".github" / "skills"


def _ws_agents(wp: Path) -> Path:
    return wp / ".github" / "agents"


def _ws_instructions(wp: Path) -> Path:
    return wp / ".github" / "instructions"


def _resolve_targets(args) -> tuple[Path, Path]:
    if args.target == "workspace":
        if not getattr(args, "workspace_path", None):
            raise ValueError("--workspace-path required when --target=workspace")
        wp = Path(args.workspace_path)
        return _ws_skills(wp), _ws_agents(wp)
    return DEFAULT_USER_SKILLS, DEFAULT_USER_AGENTS


def _resolve_instructions(args) -> Path:
    if args.target == "workspace":
        if not getattr(args, "workspace_path", None):
            raise ValueError("--workspace-path required when --target=workspace")
        return _ws_instructions(Path(args.workspace_path))
    return DEFAULT_USER_INSTRUCTIONS


def _plugin_base(args) -> Path:
    if args.target == "workspace":
        return Path(args.workspace_path) / ".github"
    return Path.home() / ".copilot"


# ---------------------------------------------------------------------------
# Repository introspection
# ---------------------------------------------------------------------------

# Canonical picker order for GCW-shipped plugins. Plugins outside this list
# (e.g. third-party or user-authored) sort alphabetically after the GCW set.
GCW_PLUGIN_ORDER = (
    "gcw-executor",
    "gcw-research",
    "gcw-code-review",
    "gcw-troubleshoot",
    "gcw-docs",
    "gcw-vesma",
    "gcw-session",
)


def _plugin_sort_key(plugin_name: str) -> tuple[int, int, str]:
    """Sort key: GCW plugins first in canonical order, then everyone else A→Z."""
    try:
        return (0, GCW_PLUGIN_ORDER.index(plugin_name), plugin_name)
    except ValueError:
        return (1, 0, plugin_name)


def iter_plugins_ordered():
    """Yield (plugin_dir, plugin_json_dict) in canonical GCW picker order."""
    if not PLUGINS_DIR.exists():
        return
    entries = []
    for plugin_dir in PLUGINS_DIR.iterdir():
        manifest = plugin_dir / "plugin.json"
        if not manifest.exists():
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        entries.append((plugin_dir, data))
    entries.sort(key=lambda e: _plugin_sort_key(e[1].get("name", e[0].name)))
    yield from entries


def _iter_plugin_skill_dirs():
    """Yield every nested skill directory under plugins/<p>/skills/."""
    if not PLUGINS_DIR.exists():
        return
    for plugin_dir in PLUGINS_DIR.iterdir():
        nested = plugin_dir / "skills"
        if not nested.is_dir():
            continue
        for d in nested.iterdir():
            if d.is_dir() and (d / "SKILL.md").exists():
                yield d


def _iter_plugin_agent_files():
    """Yield every nested agent file under plugins/<p>/agents/."""
    if not PLUGINS_DIR.exists():
        return
    for plugin_dir in PLUGINS_DIR.iterdir():
        nested = plugin_dir / "agents"
        if not nested.is_dir():
            continue
        yield from nested.glob("*.agent.md")


def list_repo_skills() -> list[str]:
    """Return all skill names discovered under plugins/<p>/skills/."""
    return sorted({d.name for d in _iter_plugin_skill_dirs()})


def list_repo_agents() -> list[str]:
    """Return all agent names discovered under plugins/<p>/agents/."""
    return sorted({f.stem.replace(".agent", "") for f in _iter_plugin_agent_files()})


def _find_skill_source(name: str) -> Path | None:
    """Locate a skill source dir by name across all plugins."""
    for d in _iter_plugin_skill_dirs():
        if d.name == name:
            return d
    return None


def _find_agent_source(name: str) -> Path | None:
    """Locate an agent source file by name across all plugins."""
    for f in _iter_plugin_agent_files():
        if f.stem.replace(".agent", "") == name:
            return f
    return None


# ---------------------------------------------------------------------------
# Low-level file operations
# ---------------------------------------------------------------------------

def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _file_hash(path: Path) -> str:
    h = hashlib.md5()
    targets = sorted(path.rglob("*")) if path.is_dir() else [path]
    for f in targets:
        if f.is_file():
            h.update(f.read_bytes())
    return h.hexdigest()


def _file_hash_text(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def copy_skill(
    name: str,
    target_dir: Path,
    *,
    overwrite: bool = True,
    dry_run: bool = False,
    source: Path | None = None,
) -> Path:
    src = source if source is not None else _find_skill_source(name)
    if src is None or not src.exists():
        raise FileNotFoundError(f"Skill not found in repo: '{name}'")
    dst = target_dir / name
    if dst.exists():
        if not overwrite:
            raise FileExistsError(f"Already installed: {dst}  (pass --overwrite to replace)")
        # No-churn guard: rewriting identical content bumps mtime, VS Code
        # rescans the skill and drops manual tool toggles. Skip when the
        # installed tree already matches the source tree.
        if not dry_run and _file_hash(src) == _file_hash(dst):
            return dst
        if not dry_run:
            shutil.rmtree(dst)
    if not dry_run:
        ensure_dir(target_dir)
        shutil.copytree(src, dst)
    return dst


def remove_skill(name: str, target_dir: Path) -> bool:
    dst = target_dir / name
    if dst.exists():
        shutil.rmtree(dst)
        return True
    return False


def copy_agent(
    name: str,
    target_dir: Path,
    *,
    overwrite: bool = True,
    dry_run: bool = False,
    source: Path | None = None,
) -> Path:
    src = source if source is not None else _find_agent_source(name)
    if src is None or not src.exists():
        raise FileNotFoundError(f"Agent not found in repo: '{name}'")
    if not dry_run:
        ensure_dir(target_dir)
    dst = target_dir / f"{name}.agent.md"
    if dst.exists():
        if not overwrite:
            raise FileExistsError(f"Already installed: {dst}  (pass --overwrite to replace)")
        # No-churn guard: rewriting identical content bumps mtime, VS Code
        # re-reads the agent registry and resets the user's agent selection
        # (upstream Copilot Chat: agent/tool selection resets on file churn,
        # microsoft/vscode#306285). Compare the WOULD-BE-WRITTEN text
        # (tier/profile resolved) against the installed copy and skip the
        # write when they match.
        if not dry_run:
            try:
                resolved = _resolve_agent_text(src.read_text(encoding="utf-8"))
                if dst.read_text(encoding="utf-8") == resolved:
                    return dst
            except (OSError, UnicodeDecodeError):
                pass  # fall through to the rewrite path
            dst.unlink()
    if not dry_run:
        # Apply tier resolution: model_tier → concrete model array per models.yaml.
        # Apply tool-profile resolution: tool_profile → concrete tools array per tool-profiles.yaml.
        try:
            text = src.read_text(encoding="utf-8")
            resolved = _resolve_agent_text(text)
            if resolved != text:
                dst.write_text(resolved, encoding="utf-8")
                shutil.copystat(src, dst)
            else:
                shutil.copy2(src, dst)
        except (OSError, UnicodeDecodeError):
            shutil.copy2(src, dst)
    return dst


def remove_agent(name: str, target_dir: Path) -> bool:
    dst = target_dir / f"{name}.agent.md"
    if dst.exists():
        dst.unlink()
        return True
    return False


def copy_instruction(src_file: Path, target_dir: Path, *, overwrite: bool = True, dry_run: bool = False) -> Path:
    dst = target_dir / src_file.name
    if dst.exists() and not overwrite:
        return dst
    # Workspace installs can point source and destination to the same file.
    # In that case, copying would raise SameFileError; treat as a no-op.
    try:
        if src_file.exists() and dst.exists() and src_file.resolve() == dst.resolve():
            return dst
    except OSError:
        pass
    if not dry_run:
        ensure_dir(target_dir)
        # No-churn guard: identical bytes → keep mtime (VS Code re-reads
        # instruction files on mtime churn; same churn class as agents).
        try:
            if dst.exists() and src_file.read_bytes() == dst.read_bytes():
                return dst
        except OSError:
            pass
        shutil.copy2(src_file, dst)
    return dst


def copy_prompt(src_file: Path, target_dir: Path, *, overwrite: bool = True, dry_run: bool = False) -> Path:
    dst = target_dir / src_file.name
    if dst.exists() and not overwrite:
        return dst
    try:
        if src_file.exists() and dst.exists() and src_file.resolve() == dst.resolve():
            return dst
    except OSError:
        pass
    if not dry_run:
        ensure_dir(target_dir)
        # No-churn guard: identical bytes → keep mtime (same churn class
        # as copy_instruction).
        try:
            if dst.exists() and src_file.read_bytes() == dst.read_bytes():
                return dst
        except OSError:
            pass
        shutil.copy2(src_file, dst)
    return dst


# ---------------------------------------------------------------------------
# Bulk operations
# ---------------------------------------------------------------------------

def _action(dry_run: bool, verb: str) -> str:
    return f"[dry-run] would {verb}" if dry_run else verb.capitalize()


# Skills owned by the Vesma harness pack (ArchCom 2026-10-01, variant b):
# the canon and the skills themselves ship from vesmaro/vesma via
# `vesma integration setup`. The skip-set enumerates the pack's LIVE
# ``vesma-<atom>`` skill names (integration pack; server 6.x) so the
# installer never overwrites or prunes pack-owned deployments.
# Mirrors HANDOFF_SKILLS in integrations/zcode/install_zcode.py —
# extend both together.
HANDOFF_SKILLS: frozenset[str] = frozenset({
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
})

HANDOFF_NOTICE = "handed off to Vesma — run `vesma integration setup`"


def handoff_notice(name: str) -> str:
    """Unified Vesma-handoff notice line for a pack-owned skill ('' otherwise).

    Unlike the zcode installer (which SKIPS these skills), the Copilot
    installer deploys them — so the notice annotates the install
    instead of replacing it, and points at the pack as the owner.
    """
    if name in HANDOFF_SKILLS:
        return f"  Note ({HANDOFF_NOTICE}): skill {name} (pack-owned)"
    return ""


def install_all_skills(target: Path, *, overwrite: bool = True, dry_run: bool = False) -> int:
    n = 0
    repo_skills = set(list_repo_skills())
    for name in sorted(repo_skills):
        try:
            copy_skill(name, target, overwrite=overwrite, dry_run=dry_run)
            print(f"  {_action(dry_run, 'install')} skill {name}")
            notice = handoff_notice(name)
            if notice:
                print(notice)
            n += 1
        except FileExistsError:
            print(f"  Skip (exists): {name}")
        except Exception as e:
            print(f"  Error '{name}': {e}")
    # Purge orphans — MANIFEST-DRIVEN (mirrors install_all_agents): only skill
    # dirs recorded in the target manifest (installed on an earlier pass) and
    # no longer present in the repo are removed, so a skill that leaves the GCW
    # set converges with a single install run. Foreign dirs without our
    # manifest record are reported and NEVER deleted.
    if target.exists():
        managed = _load_purge_manifest(target, "skills")
        for installed in sorted(target.iterdir()):
            if not installed.is_dir() or installed.name == _PURGE_MANIFEST_NAME:
                continue
            name = installed.name
            if name in repo_skills:
                continue
            if name not in managed:
                print(f"  foreign skill {name}, left untouched")
                continue
            if dry_run:
                print(f"  would-purge orphan skill {name}")
            else:
                shutil.rmtree(installed)
                print(f"  purged orphan skill {name}")
        if not dry_run:
            managed_now = {name for name in repo_skills if (target / name).exists()}
            _write_purge_manifest(target, "skills", managed_now, dry_run=dry_run)
    return n


# ---------------------------------------------------------------------------
# Managed-files manifest (safe orphan purge)
# ---------------------------------------------------------------------------
# The orphan purge may only delete files THIS installer previously wrote.
# Ownership is recorded in a hidden per-target manifest (.gcw-manifest.json):
# after every install pass it lists the stems we manage. Files WITHOUT a
# manifest record (agents installed by other tools or by hand, e.g. a foreign
# '<foreign-agent>: ...' agent) are never deleted — they are reported as foreign and left
# untouched. This also makes the first run after adopting the manifest a
# no-op for foreign files: the manifest starts empty, so nothing pre-existing
# qualifies as "ours" until we install it ourselves.

_PURGE_MANIFEST_NAME = ".gcw-manifest.json"


def _purge_manifest_path(target: Path) -> Path:
    return target / _PURGE_MANIFEST_NAME


def _load_purge_manifest(target: Path, key: str) -> set[str]:
    path = _purge_manifest_path(target)
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return set()
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        return set()
    return {str(item) for item in items}


def _write_purge_manifest(target: Path, key: str, names: set[str], *, dry_run: bool) -> None:
    if dry_run:
        return
    path = _purge_manifest_path(target)
    ensure_dir(target)
    # Preserve any sibling keys so agents/instructions shares stay intact.
    data: dict = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            data = {}
    data["version"] = 1
    data[key] = sorted(names)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def install_all_agents(target: Path, *, overwrite: bool = True, dry_run: bool = False) -> int:
    n = 0
    repo_agents = set(list_repo_agents())
    for name in sorted(repo_agents):
        try:
            copy_agent(name, target, overwrite=overwrite, dry_run=dry_run)
            print(f"  {_action(dry_run, 'install')} agent {name}")
            n += 1
        except FileExistsError:
            print(f"  Skip (exists): {name}")
        except Exception as e:
            print(f"  Error '{name}': {e}")
    # Purge orphans — MANIFEST-DRIVEN: only stems recorded in the target
    # manifest (files we installed on an earlier pass) and no longer present
    # in the repo are removed. Foreign files without our manifest record are
    # reported and NEVER deleted.
    if target.exists():
        managed = _load_purge_manifest(target, "agents")
        for installed in sorted(target.glob("*.agent.md")):
            stem = installed.name[: -len(".agent.md")]
            if stem in repo_agents:
                continue
            if stem not in managed:
                print(f"  foreign agent {stem}, left untouched")
                continue
            if dry_run:
                print(f"  would-purge orphan agent {stem}")
            else:
                installed.unlink()
                print(f"  purged orphan agent {stem}")
        if not dry_run:
            managed_now = {
                stem for stem in repo_agents if (target / f"{stem}.agent.md").exists()
            }
            _write_purge_manifest(target, "agents", managed_now, dry_run=dry_run)
    return n


def install_all_instructions(target: Path, *, overwrite: bool = True, dry_run: bool = False) -> int:
    if not INSTRUCTIONS_SRC.exists():
        print("  (no global instructions directory found)")
        return 0
    n = 0
    src_files = sorted(INSTRUCTIONS_SRC.glob("*.instructions.md"))
    repo_instruction_names = {src_file.name for src_file in src_files}
    for src_file in src_files:
        copy_instruction(src_file, target, overwrite=overwrite, dry_run=dry_run)
        print(f"  {_action(dry_run, 'install')} instruction {src_file.name}")
        n += 1
    # Purge orphans — MANIFEST-DRIVEN (mirrors install_all_agents): only
    # basenames recorded in the target manifest (files we installed on an
    # earlier pass) and no longer present in the repo are removed. Foreign
    # files without our manifest record are reported and NEVER deleted.
    # Only operates inside the install target (~/.copilot/instructions/);
    # never touches the repo's own .github/instructions/ or any
    # non-*.instructions.md files.
    if target.exists():
        managed = _load_purge_manifest(target, "instructions")
        for installed in sorted(target.glob("*.instructions.md")):
            if installed.name in repo_instruction_names:
                continue
            if installed.name not in managed:
                print(f"  foreign instruction {installed.name}, left untouched")
                continue
            if dry_run:
                print(f"  Would remove orphan instruction {installed.name}")
            else:
                installed.unlink()
                print(f"  Removed orphan instruction {installed.name}")
        if not dry_run:
            managed_now = {
                src_file.name
                for src_file in src_files
                if (target / src_file.name).exists()
            }
            _write_purge_manifest(target, "instructions", managed_now, dry_run=dry_run)
    return n


# ---------------------------------------------------------------------------
# Plugin installer
# ---------------------------------------------------------------------------

def _get_plugin_path(name_or_path: str) -> Path:
    p = Path(name_or_path)
    if p.exists():
        return p
    candidate = PLUGINS_DIR / name_or_path
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Plugin not found: '{name_or_path}'")


def _load_plugin_manifest(plugin_path: Path) -> tuple[dict, str, Path]:
    """Load the plugin's plugin.json manifest.

    Returns (data, kind, manifest_file) where kind is always 'plugin.json'.
    The kind tuple element is preserved for callers but is now constant.
    """
    plugin_json = plugin_path / "plugin.json"
    if not plugin_json.exists():
        raise FileNotFoundError(
            f"plugin.json not found in {plugin_path}"
        )
    return json.loads(plugin_json.read_text(encoding="utf-8")), "plugin.json", plugin_json


def _resolve_skill_source(plugin_path: Path, skill_name: str) -> Path | None:
    """Resolve a skill source dir within the given plugin.

    Rejects names containing path separators or parent segments so a malicious
    plugin.json cannot point outside the plugin's own ``skills/`` subtree.
    """
    if not skill_name or skill_name in {".", ".."} or "/" in skill_name or "\\" in skill_name:
        return None
    base = (plugin_path / "skills").resolve()
    nested = (plugin_path / "skills" / skill_name).resolve()
    try:
        nested.relative_to(base)
    except ValueError:
        return None
    return nested if nested.exists() else None


def _resolve_agent_source(plugin_path: Path, agent_name: str) -> Path | None:
    """Resolve an agent file within the given plugin.

    Rejects names containing path separators or parent segments so a malicious
    plugin.json cannot point outside the plugin's own ``agents/`` subtree.
    """
    if not agent_name or agent_name in {".", ".."} or "/" in agent_name or "\\" in agent_name:
        return None
    base = (plugin_path / "agents").resolve()
    nested = (plugin_path / "agents" / f"{agent_name}.agent.md").resolve()
    try:
        nested.relative_to(base)
    except ValueError:
        return None
    return nested if nested.exists() else None


# ---------------------------------------------------------------------------
# Installed-plugins registry (ownership tracking for bundle support)
# ---------------------------------------------------------------------------

def _install_meta_dir(plugin_base: Path, plugin_name: str) -> Path:
    return plugin_base / "installed-plugins" / "_local" / plugin_name


def _install_meta_path(plugin_base: Path, plugin_name: str) -> Path:
    return _install_meta_dir(plugin_base, plugin_name) / "_meta.json"


def _load_install_meta(plugin_base: Path, plugin_name: str) -> dict:
    path = _install_meta_path(plugin_base, plugin_name)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, AttributeError):
        return {}


def _write_install_meta(
    plugin_base: Path,
    plugin_name: str,
    meta: dict,
    *,
    dry_run: bool,
) -> None:
    if dry_run:
        return
    path = _install_meta_path(plugin_base, plugin_name)
    ensure_dir(path.parent)
    path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _register_plugin(
    plugin_dir: Path,
    plugin_data: dict,
    plugin_base: Path,
    *,
    installed_via: str = "install-all",
    dry_run: bool = False,
) -> None:
    """Register ONE plugin in installed-plugins/_local/ (registry write only).

    Copies plugin.json mirror + writes _meta.json. Does NOT copy skills or
    agents — install-all already handles those via install_all_skills /
    install_all_agents. This is the registry-write subset of install_plugin(),
    extracted so that ``install-all`` produces a complete registry matching
    sync-check.sh's directory-count check.

    Bundle ownership is preserved: if the plugin is already owned by a bundle
    (installed_via starts with "bundle:"), its _meta.json is left untouched so
    that ``uninstall-plugin <bundle>`` can still cascade to it.
    """
    plugin_name = plugin_data.get("name", plugin_dir.name)
    registry_dir = plugin_base / "installed-plugins" / "_local" / plugin_dir.name

    if not dry_run:
        ensure_dir(registry_dir)
        shutil.copy2(plugin_dir / "plugin.json", registry_dir / "plugin.json")
    print(f"  {_action(dry_run, 'register plugin')} → {registry_dir}")

    # Preserve bundle ownership: never clobber a bundle:owned _meta.json,
    # otherwise uninstall-plugin <bundle> cascade would break.
    existing = _load_install_meta(plugin_base, plugin_name)
    if existing.get("installed_via", "").startswith("bundle:"):
        return

    meta: dict = {
        "installed_via": installed_via,
        "installed_at": int(time.time()),
        "version": plugin_data.get("version", "0.0.0"),
    }
    # Bundle plugins carry type + includes so uninstall can cascade even
    # when registered via install-all rather than install-bundle.
    if plugin_data.get("type") == "bundle":
        meta["type"] = "bundle"
        meta["includes"] = plugin_data.get("includes", [])
    _write_install_meta(plugin_base, plugin_name, meta, dry_run=dry_run)


def install_plugin(
    name_or_path: str,
    target_skills: Path,
    target_agents: Path,
    plugin_base: Path,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
    installed_via: str = "manual",
) -> None:
    plugin_path = _get_plugin_path(name_or_path)
    data, manifest_kind, _ = _load_plugin_manifest(plugin_path)
    plugin_name = data.get("name", plugin_path.name)

    # Bundle plugin: cascade into its `includes` and return.
    if data.get("type") == "bundle":
        install_bundle(
            plugin_path, data,
            target_skills, target_agents, plugin_base,
            overwrite=overwrite, dry_run=dry_run,
        )
        return

    # If already installed via a bundle, a manual single-install is a no-op
    # unless --overwrite is given (which converts ownership to manual).
    existing_meta = _load_install_meta(plugin_base, plugin_name)
    existing_via = existing_meta.get("installed_via", "")
    if (
        existing_via.startswith("bundle:")
        and installed_via == "manual"
        and not overwrite
    ):
        owner = existing_via[len("bundle:"):]
        print(
            f"  Skip: '{plugin_name}' already provided by bundle '{owner}'. "
            f"Use --overwrite to convert it to a manual install."
        )
        return

    failed: list[tuple[str, str]] = []
    for skill in data.get("skills", []):
        src = _resolve_skill_source(plugin_path, skill)
        if src is None:
            print(f"  Warning: skill '{skill}' not found — skipping")
            failed.append(("skill", skill))
            continue
        try:
            copy_skill(skill, target_skills, overwrite=overwrite, dry_run=dry_run, source=src)
            print(f"  {_action(dry_run, 'install')} skill {skill}")
            notice = handoff_notice(skill)
            if notice:
                print(notice)
        except FileNotFoundError:
            print(f"  Warning: skill '{skill}' not found — skipping")
            failed.append(("skill", skill))

    for agent in data.get("agents", []):
        src = _resolve_agent_source(plugin_path, agent)
        if src is None:
            print(f"  Warning: agent '{agent}' not found — skipping")
            failed.append(("agent", agent))
            continue
        try:
            copy_agent(agent, target_agents, overwrite=overwrite, dry_run=dry_run, source=src)
            print(f"  {_action(dry_run, 'install')} agent {agent}")
        except FileNotFoundError:
            print(f"  Warning: agent '{agent}' not found — skipping")
            failed.append(("agent", agent))

    dest_plugin_dir = plugin_base / "plugins" / plugin_path.name
    for subdir in ("templates", "instructions", "prompts"):
        src = plugin_path / subdir
        if not src.exists():
            continue
        dst = dest_plugin_dir / subdir
        if dst.exists() and overwrite and not dry_run:
            shutil.rmtree(dst)
        if not dst.exists() and not dry_run:
            ensure_dir(dest_plugin_dir)
            shutil.copytree(src, dst)
            print(f"  Copied plugin {subdir} → {dst}")

    # Registry: record that this plugin was installed locally
    registry_dir = plugin_base / "installed-plugins" / "_local" / plugin_path.name
    if not dry_run:
        ensure_dir(registry_dir)
        shutil.copy2(plugin_path / "plugin.json", registry_dir / "plugin.json")
        print(f"  Registered plugin → {registry_dir}")

    # Installed-plugins meta — ownership tracking for bundle support
    _write_install_meta(
        plugin_base, plugin_name,
        {
            "installed_via": installed_via,
            "installed_at": int(time.time()),
            "version": data.get("version", "0.0.0"),
        },
        dry_run=dry_run,
    )

    if INSTRUCTIONS_SRC.exists():
        for src_file in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
            copy_instruction(src_file, plugin_base / "instructions", overwrite=overwrite, dry_run=dry_run)
            print(f"  {_action(dry_run, 'copy')} global instruction {src_file.name}")

    prompts_src = plugin_path / "prompts"
    if prompts_src.exists():
        prompts_target = plugin_base / "prompts"
        for src_file in sorted(prompts_src.glob("*.prompt.md")):
            dst = prompts_target / src_file.name
            if dst.exists() and not overwrite:
                print(f"  Skip (exists): prompt {src_file.name}")
                continue
            copy_prompt(src_file, prompts_target, overwrite=True, dry_run=dry_run)
            print(f"  {_action(dry_run, 'copy')} prompt {src_file.name}")

    if failed:
        print(f"\n  Partially installed — {len(failed)} item(s) skipped:")
        for kind, name in failed:
            print(f"    - {kind}: {name}")

    mcp_file = plugin_path / "mcp-recommendations.json"
    if mcp_file.exists():
        try:
            mcp = json.loads(mcp_file.read_text(encoding="utf-8"))
            servers = mcp.get("servers", {})
            if servers:
                print(f"\n  {'─' * 52}")
                print("  MCP Server Recommendations (add manually to mcp.json):")
                for srv, cfg in servers.items():
                    print(f"    • {srv}: {cfg.get('description', '')}")
                print(f"  Reference: {mcp_file}")
                print(f"  {'─' * 52}")
        except json.JSONDecodeError:
            pass


def install_bundle(
    bundle_path: Path,
    bundle_data: dict,
    target_skills: Path,
    target_agents: Path,
    plugin_base: Path,
    *,
    overwrite: bool,
    dry_run: bool,
) -> None:
    """Install all plugins listed under a bundle's `includes`.

    - Each include is installed with `installed_via = "bundle:<bundle-name>"`.
    - If an include is already installed manually, it is skipped (preserving
      manual ownership) unless `overwrite=True`.
    - The bundle itself is recorded with `installed_via = "manual"` and stores
      its `includes` list so uninstall can cascade cleanly.
    """
    bundle_name = bundle_data.get("name", bundle_path.name)
    includes = bundle_data.get("includes", []) or []
    if not includes:
        print(f"  Bundle '{bundle_name}' has no `includes` — nothing to install")
        return

    print(f"\nBundle '{bundle_name}' → installing {len(includes)} plugin(s):")
    for inc in includes:
        print(f"  • {inc}")

    for inc in includes:
        try:
            inc_path = _get_plugin_path(inc)
        except FileNotFoundError:
            print(f"  Warning: plugin '{inc}' from bundle not found — skipping")
            continue
        inc_meta = _load_install_meta(plugin_base, inc)
        if inc_meta.get("installed_via") == "manual" and not overwrite:
            print(
                f"  Skip: '{inc}' already installed manually — preserving ownership "
                f"(pass --overwrite to convert to bundle ownership)."
            )
            continue
        print(f"\n[bundle:{bundle_name}] Installing '{inc}'...")
        install_plugin(
            str(inc_path),
            target_skills, target_agents, plugin_base,
            overwrite=True,
            dry_run=dry_run,
            installed_via=f"bundle:{bundle_name}",
        )

    # Record the bundle itself so uninstall can find its includes.
    _write_install_meta(
        plugin_base, bundle_name,
        {
            "installed_via": "manual",
            "installed_at": int(time.time()),
            "version": bundle_data.get("version", "0.0.0"),
            "type": "bundle",
            "includes": includes,
        },
        dry_run=dry_run,
    )
    if not dry_run:
        # Keep plugin.json mirror for parity with regular plugins (used by `list-installed`).
        registry_dir = _install_meta_dir(plugin_base, bundle_name)
        ensure_dir(registry_dir)
        shutil.copy2(bundle_path / "plugin.json", registry_dir / "plugin.json")
        print(f"  Registered bundle → {registry_dir}")


def uninstall_plugin(
    name_or_path: str,
    target_skills: Path,
    target_agents: Path,
    plugin_base: Path,
    *,
    force: bool = False,
) -> None:
    plugin_path = _get_plugin_path(name_or_path)
    data, _, _ = _load_plugin_manifest(plugin_path)
    plugin_name = data.get("name", plugin_path.name)

    # Bundle: cascade-uninstall its bundle-owned includes, then drop bundle meta.
    if data.get("type") == "bundle":
        bundle_name = plugin_name
        bundle_meta = _load_install_meta(plugin_base, bundle_name)
        includes = bundle_meta.get("includes") or data.get("includes", []) or []
        for inc in includes:
            inc_meta = _load_install_meta(plugin_base, inc)
            if inc_meta.get("installed_via") == f"bundle:{bundle_name}":
                try:
                    uninstall_plugin(
                        inc, target_skills, target_agents, plugin_base, force=True,
                    )
                except Exception as e:
                    print(f"  Warning: failed to remove '{inc}': {e}")
            elif inc_meta:
                print(f"  Keep: '{inc}' (installed_via={inc_meta.get('installed_via')!r})")
        registry_dir = _install_meta_dir(plugin_base, bundle_name)
        if registry_dir.exists():
            shutil.rmtree(registry_dir)
            print(f"  Removed bundle registry: {registry_dir}")
        return

    # Single plugin owned by a bundle: refuse unless --force.
    meta = _load_install_meta(plugin_base, plugin_name)
    via = meta.get("installed_via", "")
    if via.startswith("bundle:") and not force:
        owner = via[len("bundle:"):]
        print(
            f"  Refused: '{plugin_name}' was installed via bundle '{owner}'. "
            f"Uninstall the bundle (`uninstall-plugin {owner}`) or pass --force."
        )
        return

    for skill in data.get("skills", []):
        if remove_skill(skill, target_skills):
            print(f"  Removed skill {skill}")
    for agent in data.get("agents", []):
        if remove_agent(agent, target_agents):
            print(f"  Removed agent {agent}")

    dest = plugin_base / "plugins" / plugin_path.name
    if dest.exists():
        shutil.rmtree(dest)
        print(f"  Removed plugin files: {dest}")

    registry_dir = plugin_base / "installed-plugins" / "_local" / plugin_path.name
    if registry_dir.exists():
        shutil.rmtree(registry_dir)
        print(f"  Removed plugin registry: {registry_dir}")

    prompts_src = plugin_path / "prompts"
    prompts_target = plugin_base / "prompts"
    if prompts_src.exists() and prompts_target.exists():
        for src_file in sorted(prompts_src.glob("*.prompt.md")):
            dst = prompts_target / src_file.name
            if dst.exists():
                dst.unlink()
                print(f"  Removed prompt {dst.name}")
        if not any(prompts_target.iterdir()):
            prompts_target.rmdir()
            print(f"  Removed prompts directory: {prompts_target}")

    plugins_dir = plugin_base / "plugins"
    plugins_left = [p for p in plugins_dir.glob("*") if p.is_dir() and p.name != plugin_path.name] \
        if plugins_dir.exists() else []
    if not plugins_left:
        instructions_dir = plugin_base / "instructions"
        if instructions_dir.exists():
            shutil.rmtree(instructions_dir)
            print(f"  Removed global instructions: {instructions_dir}")


# ---------------------------------------------------------------------------
# Update (checksum-based sync)
# ---------------------------------------------------------------------------

def update_installed(
    target_skills: Path,
    target_agents: Path,
    target_instructions: Path,
    *,
    backup: bool = False,
    dry_run: bool = False,
) -> tuple[int, int]:
    updated = unchanged = 0

    def _backup(dst: Path) -> None:
        if backup and dst.exists() and not dry_run:
            bak = dst.parent / f"{dst.name}.bak.{int(time.time())}"
            (shutil.copytree if dst.is_dir() else shutil.copy2)(dst, bak)
            print(f"  Backup → {bak}")

    for name in list_repo_skills():
        src = _find_skill_source(name)
        if src is None:
            continue
        dst = target_skills / name
        if dst.exists() and _file_hash(src) == _file_hash(dst):
            unchanged += 1
            continue
        _backup(dst)
        if not dry_run:
            copy_skill(name, target_skills, overwrite=True, source=src)
        print(f"  {_action(dry_run, 'update')} skill {name}")
        updated += 1

    for name in list_repo_agents():
        src = _find_agent_source(name)
        if src is None:
            continue
        dst = target_agents / f"{name}.agent.md"
        resolved_src = _resolve_agent_text(src.read_text(encoding="utf-8"))
        if dst.exists() and _file_hash_text(resolved_src) == _file_hash(dst):
            unchanged += 1
            continue
        _backup(dst)
        if not dry_run:
            copy_agent(name, target_agents, overwrite=True, source=src)
        print(f"  {_action(dry_run, 'update')} agent {name}")
        updated += 1

    if INSTRUCTIONS_SRC.exists():
        for src_file in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
            dst = target_instructions / src_file.name
            if dst.exists() and _file_hash(src_file) == _file_hash(dst):
                unchanged += 1
                continue
            _backup(dst)
            if not dry_run:
                copy_instruction(src_file, target_instructions, overwrite=True)
            print(f"  {_action(dry_run, 'update')} instruction {src_file.name}")
            updated += 1

    label = "[dry-run] " if dry_run else ""
    print(f"\n  {label}Update complete: {updated} updated, {unchanged} up-to-date")
    return updated, unchanged


# ---------------------------------------------------------------------------
# Health check — verify installed agents use canonical VS Code tool names
# ---------------------------------------------------------------------------

# Canonical short names for built-in VS Code Chat toolsets.
# Using any other name (e.g. 'file' instead of 'read') silently breaks the tool.
CANONICAL_BUILTIN_TOOLS = frozenset({
    "read", "search", "execute", "edit", "browser", "agent", "web", "vscode", "todos",
})

# Legacy/invalid names that VS Code silently ignores. If any of these appear
# in an installed agent's `tools:` array, the corresponding tool is unavailable.
DEPRECATED_TOOL_NAMES = {
    "file": "read",
    "todo": "todos",
    "fetch": "web",
    "terminal": "execute",
}


def health_check() -> int:
    """Check installed agents in ~/.copilot/agents/ for canonical tool names.

    Detects:
      - Deprecated tool names ('file', 'todo', 'fetch', 'terminal') that VS Code
        silently ignores.
      - Subtool-qualified form for built-in toolsets ('read/getNotebookSummary')
        which may not be recognised by all VS Code versions.

    Returns 0 if all agents are clean, 1 if any issues found.
    """
    agents_dir = DEFAULT_USER_AGENTS
    if not agents_dir.exists():
        print("✗ ~/.copilot/agents/ not found — nothing to check.")
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    checked = 0

    for agent_file in sorted(agents_dir.glob("*.agent.md")):
        checked += 1
        name = agent_file.stem
        content = agent_file.read_text(encoding="utf-8")
        fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            warnings.append(f"Agent '{name}': no frontmatter found")
            continue
        fm = fm_match.group(1)
        tools_m = re.search(r"^tools:\s*\[([^\]]*)\]", fm, re.MULTILINE)
        if not tools_m:
            # Workers may not have tools: — that's fine.
            continue
        tools_raw = [
            t.strip().strip("'\"")
            for t in tools_m.group(1).split(",")
            if t.strip()
        ]
        for tool in tools_raw:
            # Check for deprecated names.
            if tool in DEPRECATED_TOOL_NAMES:
                replacement = DEPRECATED_TOOL_NAMES[tool]
                errors.append(
                    f"Agent '{name}': deprecated tool '{tool}' "
                    f"(use '{replacement}') — VS Code silently ignores it"
                )
            # Check for subtool-qualified form on built-in toolsets.
            # e.g. 'read/getNotebookSummary' — valid in some VS Code versions,
            # but canonical short name 'read' is safer.
            elif "/" in tool:
                prefix = tool.split("/")[0]
                if prefix in CANONICAL_BUILTIN_TOOLS:
                    warnings.append(
                        f"Agent '{name}': subtool-qualified '{tool}' "
                        f"— prefer canonical short name '{prefix}'"
                    )

    print(f"Health check: {checked} agent(s) in ~/.copilot/agents/")
    if warnings:
        print(f"\n⚠  Warnings: {len(warnings)}")
        for w in warnings:
            print(f"  ⚠  {w}")
    if errors:
        print(f"\n✗ Errors: {len(errors)}")
        for e in errors:
            print(f"  ✗ {e}")
        print("\n  Fix: run 'make install-all' to reinstall from source.")
        print("  If errors persist, check source agent frontmatter for explicit")
        print("  'tools:' arrays with deprecated names — remove them so")
        print("  'tool_profile:' resolves to canonical names.")
        return 1
    if not warnings:
        print("\n✓ All agents use canonical VS Code tool names.")
    return 0


# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------

def verify_repo() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    ok: list[str] = []
    unsupported_agent_fields = {"source", "rules", "skills"}

    # 1 — Skills (nested under plugins/<p>/skills/)
    skill_dirs = sorted(_iter_plugin_skill_dirs(), key=lambda p: p.name)
    for skill_dir in skill_dirs:
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            errors.append(f"Skill '{skill_dir.name}': missing SKILL.md")
            continue
        content = skill_md.read_text(encoding="utf-8")
        if not content.startswith("---"):
            errors.append(f"Skill '{skill_dir.name}': missing YAML frontmatter")
            continue
        name_m = re.search(r"^name:\s*(\S+)", content, re.MULTILINE)
        desc_m = re.search(r"^description:\s*(.+)", content, re.MULTILINE)
        if not name_m:
            errors.append(f"Skill '{skill_dir.name}': 'name' field missing in frontmatter")
        elif name_m.group(1) != skill_dir.name:
            errors.append(
                f"Skill '{skill_dir.name}': frontmatter name='{name_m.group(1)}' "
                f"does not match directory '{skill_dir.name}' "
                f"(VS Code requires exact match — skill will silently fail to load)"
            )
        elif len(name_m.group(1)) > 64:
            errors.append(f"Skill '{skill_dir.name}': name exceeds 64 chars (VS Code limit)")
        else:
            ok.append(f"Skill '{skill_dir.name}' valid")
        if not desc_m:
            warnings.append(f"Skill '{skill_dir.name}': no 'description' field")
        elif len(desc_m.group(1)) > 1024:
            errors.append(f"Skill '{skill_dir.name}': description exceeds 1024 chars (VS Code limit)")

    # 2 — Agents (frontmatter presence + unsupported fields)
    agent_files = sorted(_iter_plugin_agent_files(), key=lambda p: p.name)
    for agent_file in agent_files:
        content = agent_file.read_text(encoding="utf-8")
        if not content.startswith("---"):
            errors.append(f"Agent '{agent_file.name}': missing YAML frontmatter")
        else:
            ok.append(f"Agent '{agent_file.name}' valid")
        frontmatter_m = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if frontmatter_m:
            fm_text = frontmatter_m.group(1)
            field_names = re.findall(r"^([A-Za-z0-9_-]+):", fm_text, re.MULTILINE)
            for field_name in field_names:
                if field_name in unsupported_agent_fields:
                    errors.append(
                        f"Agent '{agent_file.name}': unsupported frontmatter field '{field_name}' "
                        f"(not supported by VS Code custom agents)"
                    )
            # Multi-line description without YAML continuation marker silently
            # breaks the VS Code frontmatter parser: it stops reading further
            # fields, which then makes worker agents appear in the picker
            # because their `user-invocable: false` / `tool_profile:` lines are
            # never seen. Require single-line description.
            fm_lines = fm_text.split("\n")
            for idx, fm_line in enumerate(fm_lines):
                if not fm_line.startswith("description:"):
                    continue
                value = fm_line[len("description:"):].lstrip()
                if value.startswith((">", "|")):
                    break  # explicit block scalar — valid
                # Look at the next non-empty line; if it is not a new YAML key,
                # description was wrapped onto multiple physical lines.
                if idx + 1 < len(fm_lines):
                    nxt = fm_lines[idx + 1]
                    if nxt.strip() and not re.match(
                        r"^[A-Za-z_][A-Za-z0-9_-]*\s*:", nxt
                    ):
                        errors.append(
                            f"Agent '{agent_file.name}': multi-line 'description' "
                            f"without YAML continuation marker ('>' or '|') — VS Code parser breaks here and "
                            f"silently ignores subsequent frontmatter fields. Join into one line."
                        )

    # 3 — Agent cross-references
    # VS Code Copilot matches the agentName passed to the `agent` tool against
    # the TARGET agent's `name:` field, not its filename. An `agents:` entry
    # must therefore be the target's exact `name:` value (issue #50). A bare
    # filename slug parses fine but silently disables delegation at runtime:
    # "Requested agent 'X' is not allowed by the current agent".
    #
    # Scope note (issue #57): this check scans only plugins/<p>/agents/*.agent.md
    # (via _iter_plugin_agent_files). The only other *.agent.md files in the repo
    # are templates with `agents: []` placeholders and a placeholder `name:` —
    # scanning them would pollute the name registry with 'your-agent-name' and
    # buy no real coverage; integrations/pi agents are generated artefacts whose
    # drift is gated by `make pi-verify` instead. Revisit if a real (non-template)
    # agent location ever appears outside plugins/.
    stem_to_name: dict[str, str] = {}
    name_to_stem: dict[str, str] = {}
    for af in agent_files:
        af_name_m = re.search(r"^name:\s*(.+)$", af.read_text(encoding="utf-8"), re.MULTILINE)
        if not af_name_m:
            continue
        af_name = af_name_m.group(1).strip().strip("'\"")
        if not af_name:
            continue
        af_stem = af.stem.replace(".agent", "")
        stem_to_name[af_stem] = af_name
        name_to_stem.setdefault(af_name, af_stem)
    agent_names = set(name_to_stem)
    for agent_file in agent_files:
        content = agent_file.read_text(encoding="utf-8")
        # Detect both inline `agents: [...]` and block `agents:\n  - name` formats.
        inline_m = re.search(r"^agents:\s*\[([^\]]*)\]", content, re.MULTILINE)
        block_m = re.search(r"^agents:\s*\n((?:\s+-\s+\S.*\n?)+)", content, re.MULTILINE)
        # Dashless-block guard (issue #57): an indented continuation line after
        # `agents:` that does not start with `-` is a malformed entry. It never
        # matches block_m (whose `(?:\s+-\s+…)+` run stops there), so its
        # reference escaped the slug/dead-ref checks above and silently passed
        # verification. Catch both a fully dashless block and a dashless tail
        # after valid `- entry` lines.
        if not inline_m:
            block_any_m = re.search(
                r"^agents:[ \t]*\n((?:[ \t]+\S.*\n?)+)", content, re.MULTILINE
            )
            if block_any_m:
                dashless = [
                    line.strip()
                    for line in block_any_m.group(1).splitlines()
                    if line.strip() and not re.match(r"^[ \t]*-", line)
                ]
                if dashless:
                    errors.append(
                        f"Agent '{agent_file.name}': agents: block entries must start "
                        f"with '-' — dashless line(s) {dashless!r} are not list items "
                        f"and silently escape the allowlist checks"
                    )
        agent_refs: list[str] = []
        if inline_m:
            agent_refs = [
                r.strip().strip("'\"")
                for r in inline_m.group(1).split(",")
                if r.strip()
            ]
        elif block_m:
            agent_refs = [
                re.sub(r"^\s*-\s+", "", line).strip().strip("'\"")
                for line in block_m.group(1).strip().splitlines()
                if line.strip()
            ]
        if agent_refs:
            for ref in agent_refs:
                if ref in agent_names:
                    continue  # exact name: match — the form the runtime resolves
                if ref in stem_to_name:
                    errors.append(
                        f"Agent '{agent_file.name}': agents: entry '{ref}' is a filename slug — "
                        f"must be the target's exact name: value '{stem_to_name[ref]}' "
                        f"(runtime matches agentName against name:, not the file stem; "
                        f"slug entries fail with \"Requested agent 'X' is not allowed "
                        f"by the current agent\")"
                    )
                else:
                    errors.append(
                        f"Agent '{agent_file.name}': references non-existent agent '{ref}' "
                        f"— no plugin agent declares name: '{ref}'"
                    )
            tools_m = re.search(r"^tools:\s*\[([^\]]*)\]", content, re.MULTILINE)
            # tool_profile: resolves to tools: at install time — accept it as equivalent.
            profile_m = re.search(r"^tool_profile:\s*([A-Za-z0-9_-]+)", content, re.MULTILINE)
            if not tools_m and not profile_m:
                errors.append(
                    f"Agent '{agent_file.name}': missing 'tools' field while declaring subagents"
                )
            elif tools_m:
                tools = {
                    tool.strip().strip("'\"")
                    for tool in tools_m.group(1).split(",")
                    if tool.strip()
                }
                if "agent" not in tools:
                    errors.append(
                        f"Agent '{agent_file.name}': declares 'agents' but is missing the 'agent' tool"
                    )
            elif profile_m:
                # tool_profile: resolves to tools: at install time — check the profile includes 'agent'.
                profile_name = profile_m.group(1).strip()
                catalog = _load_tool_profiles().get("profiles", {})
                profile_tools = set(catalog.get(profile_name, {}).get("tools", []))
                if "agent" not in profile_tools:
                    errors.append(
                        f"Agent '{agent_file.name}': declares 'agents' but tool_profile "
                        f"'{profile_name}' does not include the 'agent' tool"
                    )

    # 4 — Plugin manifests
    if PLUGINS_DIR.exists():
        plugin_json_schema = None
        plugin_json_schema_file = REPO_ROOT / "schemas" / "plugin-json.schema.json"
        try:
            import jsonschema  # type: ignore
            if plugin_json_schema_file.exists():
                plugin_json_schema = json.loads(plugin_json_schema_file.read_text(encoding="utf-8"))
        except ImportError:
            warnings.append(
                "jsonschema not installed — skipping schema validation  "
                "(pip install jsonschema)"
            )

        for plugin_dir in sorted(PLUGINS_DIR.iterdir()):
            if not plugin_dir.is_dir():
                continue
            plugin_json = plugin_dir / "plugin.json"
            if not plugin_json.exists():
                errors.append(
                    f"Plugin '{plugin_dir.name}': missing plugin.json"
                )
                continue
            try:
                data = json.loads(plugin_json.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                errors.append(f"Plugin '{plugin_dir.name}': invalid JSON in plugin.json — {e}")
                continue
            plugin_ok = True
            for field in ("name", "description", "version"):
                if field not in data:
                    errors.append(
                        f"Plugin '{plugin_dir.name}' (plugin.json): missing required field '{field}'"
                    )
                    plugin_ok = False
            for skill in data.get("skills", []):
                if _resolve_skill_source(plugin_dir, skill) is None:
                    errors.append(f"Plugin '{plugin_dir.name}': missing skill '{skill}'")
                    plugin_ok = False
            for agent in data.get("agents", []):
                if _resolve_agent_source(plugin_dir, agent) is None:
                    errors.append(f"Plugin '{plugin_dir.name}': missing agent '{agent}'")
                    plugin_ok = False
            mcp_rec = plugin_dir / "mcp-recommendations.json"
            mcp_servers = data.get("mcpServers")
            if isinstance(mcp_servers, list) and mcp_servers:
                if not mcp_rec.exists():
                    errors.append(
                        f"Plugin '{plugin_dir.name}': has mcpServers "
                        f"but no mcp-recommendations.json"
                    )
                    plugin_ok = False
                else:
                    try:
                        mcp_data = json.loads(mcp_rec.read_text(encoding="utf-8"))
                        for srv in mcp_servers:
                            if srv not in mcp_data.get("servers", {}):
                                errors.append(
                                    f"Plugin '{plugin_dir.name}': "
                                    f"mcpServer '{srv}' missing in mcp-recommendations.json"
                                )
                                plugin_ok = False
                    except json.JSONDecodeError as e:
                        errors.append(
                            f"Plugin '{plugin_dir.name}': bad mcp-recommendations.json — {e}"
                        )
                        plugin_ok = False
            if plugin_json_schema:
                try:
                    import jsonschema
                    jsonschema.validate(data, plugin_json_schema)
                except jsonschema.ValidationError as e:
                    errors.append(
                        f"Plugin '{plugin_dir.name}' (plugin.json): schema validation failed — {e.message}"
                    )
                    plugin_ok = False
            if plugin_ok:
                ok.append(f"Plugin '{plugin_dir.name}' plugin.json valid")

    # 6 — Global instructions
    if INSTRUCTIONS_SRC.exists():
        for inst_file in sorted(INSTRUCTIONS_SRC.glob("*.instructions.md")):
            content = inst_file.read_text(encoding="utf-8")
            if not content.startswith("---"):
                errors.append(
                    f"Instruction '{inst_file.name}': missing YAML frontmatter (applyTo required)"
                )
                continue
            if not re.search(r"^applyTo:\s*", content, re.MULTILINE):
                errors.append(
                    f"Instruction '{inst_file.name}': missing 'applyTo' frontmatter field"
                )
                continue
            ok.append(f"Global instruction '{inst_file.name}' valid")
    else:
        warnings.append("Global instructions directory (.github/instructions/) not found")

    # 7 — YAML config integrity: no duplicate top-level keys
    for yaml_path in (REPO_ROOT / "models.yaml", REPO_ROOT / "tool-profiles.yaml"):
        if not yaml_path.exists():
            continue
        seen: dict[str, int] = {}
        for lineno, raw in enumerate(yaml_path.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:", raw)
            if not m:
                continue
            key = m.group(1)
            if key in seen:
                errors.append(
                    f"YAML '{yaml_path.name}': duplicate top-level key '{key}' "
                    f"at line {lineno} (first seen at line {seen[key]})"
                )
            else:
                seen[key] = lineno
        if not any(yaml_path.name in e for e in errors):
            ok.append(f"YAML '{yaml_path.name}' has unique top-level keys")

    # 8 — Shared-skill drift (canonical source vs plugin copies)
    canonical_dir = REPO_ROOT / "skills-canonical"
    sync_script = REPO_ROOT / "scripts" / "sync_shared_skills.py"
    if canonical_dir.exists() and sync_script.exists():
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("sync_shared_skills", sync_script)
            if spec and spec.loader:
                sss = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(sss)
                drift, drift_msgs = sss.check_drift()
                for line in drift_msgs:
                    if line.startswith("  ✗"):
                        errors.append(f"Shared-skill drift: {line.strip()}")
                    elif line.startswith("  ⚠"):
                        warnings.append(f"Shared-skill: {line.strip()}")
                    else:
                        ok.append(f"Shared-skill: {line.strip().lstrip('✓ ').strip()}")
                if drift:
                    errors.append(
                        f"Shared-skill drift: {drift} skill(s) out of sync. "
                        f"Run `make sync-shared-skills` to fix."
                    )
        except Exception as e:
            warnings.append(f"Shared-skill drift check skipped: {e}")

    # Report
    sep = "=" * 60
    print(f"\n{sep}\nVERIFY REPORT\n{sep}")
    print(f"\n✓ Passed: {len(ok)}")
    for item in ok:
        print(f"  ✓ {item}")
    if warnings:
        print(f"\n⚠ Warnings: {len(warnings)}")
        for item in warnings:
            print(f"  ⚠ {item}")
    if errors:
        print(f"\n✗ Errors: {len(errors)}")
        for item in errors:
            print(f"  ✗ {item}")
        return 1
    print(f"\n{sep}\nAll checks passed!\n{sep}")
    return 0


# ---------------------------------------------------------------------------
# CLI — argument parser helpers
# ---------------------------------------------------------------------------

def _target_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--target", choices=["global", "workspace"], default="global",
        help="Install target (default: global = ~/.copilot/)",
    )
    parser.add_argument(
        "--workspace-path", type=Path, metavar="DIR",
        help="Workspace root (required when --target=workspace)",
    )


def _dry_run_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show what would be done without making any changes",
    )


# ---------------------------------------------------------------------------
# A2A orchestrator soft-prompt
# ---------------------------------------------------------------------------

def _maybe_prompt_a2a_orchestrator() -> None:
    import os
    """Soft-check whether the a2a-orchestrator MCP server is registered.

    Called after ``install-all`` completes. If any installed agent has an
    ``## A2A Routing`` section but the MCP server is not in the user's
    ``mcp.json``, print a recommendation. This is **non-blocking** — the
    user can skip it and agents will fall back to ``handoffs:`` buttons.
    """
    # Locate the VS Code user-scope mcp.json.
    # Check XDG_CONFIG_HOME first, then $HOME/.config — works in distrobox,
    # containers, and standard Linux. No hardcoded absolute paths.
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        mcp_path = Path(xdg) / "Code" / "User" / "mcp.json"
    else:
        mcp_path = Path.home() / ".config" / "Code" / "User" / "mcp.json"

    a2a_registered = False
    if mcp_path.exists():
        try:
            data = json.loads(mcp_path.read_text(encoding="utf-8"))
            a2a_registered = "a2a-orchestrator" in data.get("servers", {})
        except (json.JSONDecodeError, OSError, AttributeError):
            pass

    if a2a_registered:
        return  # Already registered — nothing to do.

    # Check if any installed agent has A2A Routing.
    agents_dir = Path.home() / ".copilot" / "agents"
    if not agents_dir.exists():
        return
    has_a2a = False
    for agent_file in agents_dir.glob("*.agent.md"):
        if "## A2A Routing" in agent_file.read_text(encoding="utf-8"):
            has_a2a = True
            break
    if not has_a2a:
        return  # No A2A agents — no need to prompt.

    print(f"\n{'─' * 60}")
    print("  💡 A2A Orchestrator MCP Server")
    print(f"{'─' * 60}")
    print("  Some installed agents have A2A Routing sections that use")
    print("  the a2a-orchestrator MCP server for agent-to-agent routing.")
    print()
    print("  Without it, agents fall back to handoffs: buttons (functional")
    print("  but ~30-45x more tokens per handoff).")
    print()
    print("  To enable A2A routing:")
    print("    1. Clone the a2a-orchestrator repository (see its distribution channel)")
    print("    2. Install: pip install -e .")
    print("    3. Add to mcp.json (see examples/mcp.json in the repo)")
    print("    4. Reload VS Code window")
    print()
    print("  Skip for now? Agents will use handoffs: buttons instead.")
    print(f"{'─' * 60}")


def _maybe_prompt_memory_server() -> None:
    """Soft-check whether the memory MCP server is registered.

    Called after ``install-all`` completes. If the Vesma memory MCP
    server is not in the user's ``mcp.json``, print a recommendation.
    Non-blocking — agents work without it but lose cross-session memory.
    The pre-rename server key is NOT accepted: server 6.x dropped it (a
    stale key means a broken memory config, and the user should see the
    recommendation, not a suppressed prompt).
    """
    import os
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        mcp_path = Path(xdg) / "Code" / "User" / "mcp.json"
    else:
        mcp_path = Path.home() / ".config" / "Code" / "User" / "mcp.json"

    memory_registered = False
    if mcp_path.exists():
        try:
            data = json.loads(mcp_path.read_text(encoding="utf-8"))
            servers = data.get("servers", {})
            # `vesma` is the only server key since the 6.0 clean sheet.
            memory_registered = "vesma" in servers
        except (json.JSONDecodeError, OSError, AttributeError):
            pass

    if memory_registered:
        return

    print(f"\n{'─' * 60}")
    print("  💡 Vesma Memory Server")
    print(f"{'─' * 60}")
    print("  Agents use vesma for cross-session memory: recalling prior")
    print("  context, persisting learnings, and searching past decisions.")
    print()
    print("  Without it, agents work but cannot remember across sessions.")
    print()
    print("  To install:")
    print("    See https://github.com/vesmaro/vesma — run: vesma integration setup")
    print("    Then reload VS Code window.")
    print()
    print("  Skip for now? Agents will work without cross-session memory.")
    print(f"{'─' * 60}")


def _maybe_prompt_reload_window() -> None:
    """Remind the user to reload the VS Code window after install-all.

    ``make install-all`` copies agents to ``~/.copilot/agents/`` on disk,
    but VS Code's Copilot Chat subagent registry is loaded once at
    window-start. Without a reload, ``runSubagent(agentName="GCW: ...")``
    in the same session sees a stale registry — new/renamed agents
    appear "not found" until the window reloads.

    Called after ``install-all`` completes.
    """
    print()
    print("  💡 Reload VS Code window")
    print("  Agent files were just copied to ~/.copilot/agents/, but the")
    print("  subagent registry is loaded once at window-start. Without a")
    print('  reload, runSubagent(agentName="GCW: ...") in this session sees')
    print("  a stale registry — new/renamed agents appear \"not found\".")
    print("  To refresh the registry:")
    print("    1. Ctrl+Shift+P → \"Developer: Reload Window\"")
    print("    2. Re-run any runSubagent call that returned \"agent not found\"")
    print()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv=None) -> int:  # noqa: C901
    p = argparse.ArgumentParser(
        prog="manage_customizations.py",
        description="GCW — manage General Coding Workflow skills, agents and plugins",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")

    # --- list ---------------------------------------------------------------
    sub.add_parser("list", help="List skills/agents available in this repo")
    sub.add_parser("list-installed", help="List installed skills/agents in ~/.copilot/")

    # --- install/uninstall single -------------------------------------------
    for name, hlp in [("install-skill",   "Install a single skill"),
                      ("install-agent",   "Install a single agent")]:
        s = sub.add_parser(name, help=hlp)
        s.add_argument("name")
        _target_args(s)
        s.add_argument("--overwrite", action="store_true")
        _dry_run_arg(s)

    for name, hlp in [("uninstall-skill", "Remove a single skill"),
                      ("uninstall-agent", "Remove a single agent")]:
        s = sub.add_parser(name, help=hlp)
        s.add_argument("name")
        _target_args(s)

    # --- bulk install -------------------------------------------------------
    for name, hlp in [
        ("install-all",          "Install all skills + agents + instructions"),
        ("install-skills",       "Install only skills"),
        ("install-agents",       "Install only agents"),
        ("install-instructions", "Install only global instructions"),
    ]:
        s = sub.add_parser(name, help=hlp)
        _target_args(s)
        _dry_run_arg(s)

    sub.add_parser("uninstall-all", help="Remove all installed skills + agents")

    # --- plugin -------------------------------------------------------------
    s = sub.add_parser("install-plugin", help="Install a plugin bundle")
    s.add_argument("path", help="Plugin name (under plugins/) or absolute path")
    _target_args(s)
    s.add_argument("--overwrite", action="store_true")
    _dry_run_arg(s)

    s = sub.add_parser("uninstall-plugin", help="Remove a plugin bundle")
    s.add_argument("path")
    _target_args(s)
    s.add_argument(
        "--force", action="store_true",
        help="Force-remove even if owned by a bundle (skips ownership check)",
    )

    # --- update -------------------------------------------------------------
    s = sub.add_parser("update", help="Sync installed files with repo (checksum-based)")
    _target_args(s)
    s.add_argument("--backup", action="store_true",
                   help="Save .bak copies before overwriting")
    _dry_run_arg(s)

    # --- misc ---------------------------------------------------------------
    sub.add_parser("interactive", help="Interactive menu installer")
    sub.add_parser("verify", help="Check repo integrity")
    sub.add_parser("health-check", help="Check installed agents for canonical tool names")

    # ── dispatch ─────────────────────────────────────────────────────────────
    args = p.parse_args(argv)

    # list
    if args.cmd is None or args.cmd == "list":
        any_printed = False
        for plugin_dir, data in iter_plugins_ordered():
            any_printed = True
            display = data.get("displayName", data.get("name", plugin_dir.name))
            name = data.get("name", plugin_dir.name)
            print(f"\n{display}  ({name})")
            desc = data.get("description")
            if desc:
                print(f"  {desc}")
            skills = sorted(data.get("skills", []) or [])
            agents = sorted(data.get("agents", []) or [])
            if skills:
                print("  Skills:")
                for s in skills:
                    print(f"    • {s}")
            if agents:
                print("  Agents:")
                for a in agents:
                    print(f"    • {a}")
        if not any_printed:
            print("No plugins found under plugins/")
        return 0

    # list-installed
    if args.cmd == "list-installed":
        # Build name → plugin lookup from repo so installed items group back
        # to their canonical GCW plugin in the picker order.
        skill_owner: dict[str, str] = {}
        agent_owner: dict[str, str] = {}
        for _pdir, data in iter_plugins_ordered():
            pname = data.get("name", _pdir.name)
            for s in data.get("skills", []) or []:
                skill_owner.setdefault(s, pname)
            for a in data.get("agents", []) or []:
                agent_owner.setdefault(a, pname)

        def _print_grouped(label: str, path: Path, owners: dict[str, str], strip_suffix: str = ""):
            print(f"\n{label} ({path}):")
            if not path.exists():
                print("  (not installed)")
                return
            items = sorted(path.iterdir())
            if not items:
                print("  (empty)")
                return
            by_plugin: dict[str, list[str]] = {}
            for item in items:
                name = item.name[: -len(strip_suffix)] if strip_suffix and item.name.endswith(strip_suffix) else item.name
                owner = owners.get(name, "(external)")
                by_plugin.setdefault(owner, []).append(item.name)
            ordered = sorted(by_plugin.keys(), key=_plugin_sort_key)
            for owner in ordered:
                print(f"  [{owner}]")
                for n in sorted(by_plugin[owner]):
                    print(f"    • {n}")

        _print_grouped("Skills", DEFAULT_USER_SKILLS, skill_owner)
        _print_grouped("Agents", DEFAULT_USER_AGENTS, agent_owner, strip_suffix=".agent.md")

        print(f"\nPrompts ({DEFAULT_USER_PROMPTS}):")
        if not DEFAULT_USER_PROMPTS.exists():
            print("  (not installed)")
        else:
            prompt_files = sorted(DEFAULT_USER_PROMPTS.glob("*.prompt.md"))
            if not prompt_files:
                print("  (empty)")
            else:
                for p in prompt_files:
                    print(f"  • {p.name}")

        # Installed plugins registry
        registry = Path.home() / ".copilot" / "installed-plugins" / "_local"
        print(f"\nPlugins ({registry}):")
        if not registry.exists():
            print("  (not installed)")
        else:
            entries = sorted(registry.iterdir())
            if not entries:
                print("  (empty)")
            else:
                for e in entries:
                    print(f"  • {e.name}")
        return 0

    # install-all
    if args.cmd == "install-all":
        ts, ta = _resolve_targets(args)
        ti = _resolve_instructions(args)
        pb = _plugin_base(args)
        dry = args.dry_run
        print("Skills:")
        ns = install_all_skills(ts, dry_run=dry)
        print("Agents:")
        na = install_all_agents(ta, dry_run=dry)
        print("Instructions:")
        ni = install_all_instructions(ti, dry_run=dry)
        # Plugins: register every plugin into installed-plugins/_local/.
        # install_all_skills/agents copy files but do NOT register plugins
        # (only install-plugin/install-bundle did), so install-all left the
        # registry short and sync-check reported a count mismatch.
        print("Plugins:")
        np = 0
        for plugin_dir, plugin_data in iter_plugins_ordered():
            _register_plugin(plugin_dir, plugin_data, pb, dry_run=dry)
            np += 1
        if not dry:
            print(f"\n✓ Installed {ns} skill(s), {na} agent(s), {ni} instruction(s)")
            print(f"  Registered {np} plugin(s) in installed-plugins/_local/")
            print(f"  Skills       → {ts}")
            print(f"  Agents       → {ta}")
            print(f"  Instructions → {ti}")
            # Soft prompt: check if a2a-orchestrator MCP is registered.
            # Agents with A2A Routing sections need it; without it they
            # fall back to handoffs: buttons (still functional, just less
            # efficient — ~30-45x more tokens per handoff).
            _maybe_prompt_a2a_orchestrator()
            # Soft prompt: check if the vesma memory MCP is registered.
            # Agents use it for cross-session memory; without it they
            # work but cannot recall or persist across sessions.
            _maybe_prompt_memory_server()
            # Soft prompt: remind to reload window (subagent registry stale
            # after install-all updates agents on disk).
            _maybe_prompt_reload_window()
        else:
            print(f"\n[dry-run] would register {np} plugin(s) in installed-plugins/_local/")
        return 0

    # install-skills / install-agents / install-instructions
    if args.cmd == "install-skills":
        ts, _ = _resolve_targets(args)
        n = install_all_skills(ts, dry_run=args.dry_run)
        print(f"\n✓ {n} skill(s) → {ts}")
        return 0

    if args.cmd == "install-agents":
        _, ta = _resolve_targets(args)
        n = install_all_agents(ta, dry_run=args.dry_run)
        print(f"\n✓ {n} agent(s) → {ta}")
        return 0

    if args.cmd == "install-instructions":
        ti = _resolve_instructions(args)
        n = install_all_instructions(ti, dry_run=args.dry_run)
        print(f"\n✓ {n} instruction(s) → {ti}")
        return 0

    # uninstall-all
    if args.cmd == "uninstall-all":
        removed = 0
        for target in (DEFAULT_USER_SKILLS, DEFAULT_USER_AGENTS):
            if not target.exists():
                continue
            for item in list(target.iterdir()):
                shutil.rmtree(item) if item.is_dir() else item.unlink()
                removed += 1
            print(f"Cleared {target}")
        print(f"Removed {removed} item(s)")
        return 0

    # install-skill
    if args.cmd == "install-skill":
        ts, _ = _resolve_targets(args)
        try:
            dst = copy_skill(args.name, ts, overwrite=args.overwrite, dry_run=args.dry_run)
            print(f"{'[dry-run] ' if args.dry_run else ''}Installed skill '{args.name}' → {dst}")
            notice = handoff_notice(args.name)
            if notice:
                print(notice)
        except Exception as e:
            print(f"Error: {e}")
            return 2
        return 0

    # uninstall-skill
    if args.cmd == "uninstall-skill":
        ts, _ = _resolve_targets(args)
        print("Removed" if remove_skill(args.name, ts) else "Not found:", args.name)
        return 0

    # install-agent
    if args.cmd == "install-agent":
        _, ta = _resolve_targets(args)
        try:
            dst = copy_agent(args.name, ta, overwrite=args.overwrite, dry_run=args.dry_run)
            print(f"{'[dry-run] ' if args.dry_run else ''}Installed agent '{args.name}' → {dst}")
        except Exception as e:
            print(f"Error: {e}")
            return 2
        return 0

    # uninstall-agent
    if args.cmd == "uninstall-agent":
        _, ta = _resolve_targets(args)
        print("Removed" if remove_agent(args.name, ta) else "Not found:", args.name)
        return 0

    # install-plugin
    if args.cmd == "install-plugin":
        ts, ta = _resolve_targets(args)
        pb = _plugin_base(args)
        try:
            install_plugin(args.path, ts, ta, pb,
                           overwrite=args.overwrite, dry_run=args.dry_run)
            print(f"\n✓ Plugin '{args.path}' installed")
        except Exception as e:
            print(f"Error: {e}")
            return 2
        return 0

    # uninstall-plugin
    if args.cmd == "uninstall-plugin":
        ts, ta = _resolve_targets(args)
        pb = _plugin_base(args)
        try:
            uninstall_plugin(args.path, ts, ta, pb, force=args.force)
            print(f"\n✓ Plugin '{args.path}' removed")
        except Exception as e:
            print(f"Error: {e}")
            return 2
        return 0

    # update
    if args.cmd == "update":
        ts, ta = _resolve_targets(args)
        ti = _resolve_instructions(args)
        update_installed(ts, ta, ti, backup=args.backup, dry_run=args.dry_run)
        return 0

    # interactive
    if args.cmd == "interactive":
        plugins = list(iter_plugins_ordered())
        if not plugins:
            print("No plugins found under plugins/")
            return 0
        print("\nGCW plugins:")
        for i, (pdir, data) in enumerate(plugins, 1):
            display = data.get("displayName", data.get("name", pdir.name))
            name = data.get("name", pdir.name)
            print(f"  {i:2}. {display}  ({name})")
        raw = input("\nInstall plugin numbers (csv), 'all', or 'q' to quit: ").strip().lower()
        if raw in ("q", ""):
            return 0
        if raw == "all":
            chosen = plugins
        else:
            try:
                chosen = [plugins[int(x) - 1] for x in raw.split(",")]
            except (ValueError, IndexError):
                print("Invalid selection")
                return 2
        is_global = input("(g)lobal or (w)orkspace? ").strip().lower() != "w"
        wp = None if is_global else Path(input("Workspace path: ").strip())
        ts = DEFAULT_USER_SKILLS if is_global else _ws_skills(wp)
        ta = DEFAULT_USER_AGENTS if is_global else _ws_agents(wp)
        pb = Path.home() / ".copilot" if is_global else (wp / ".github")
        for pdir, data in chosen:
            display = data.get("displayName", data.get("name", pdir.name))
            print(f"\nInstalling {display}...")
            try:
                install_plugin(str(pdir), ts, ta, pb, overwrite=True, dry_run=False)
            except Exception as e:
                print(f"  Error: {e}")
        return 0

    # verify
    if args.cmd == "verify":
        return verify_repo()

    # health-check
    if args.cmd == "health-check":
        return health_check()

    p.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
