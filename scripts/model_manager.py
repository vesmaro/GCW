#!/usr/bin/env python3
"""model_manager.py — GCW interactive CLI for the GCW model tier catalog.

Manages the ``models.yaml`` model tier catalog interactively or via
non-interactive subcommands.  Operates as a TUI (plain input/argparse)
with no external TUI dependencies.

Exit codes
----------
0   success
1   user cancelled
2   invalid input
3   file error
4   verify/install subprocess failed

Usage::

    python3 scripts/model_manager.py              # interactive menu
    python3 scripts/model_manager.py show         # show tier catalog
    python3 scripts/model_manager.py agents       # show agent declarations
    python3 scripts/model_manager.py audit        # audit agents (CI-safe)
    python3 scripts/model_manager.py swap --tier T --model M
    python3 scripts/model_manager.py apply        # make verify + install-all
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

# ─────────────────────────────────────────────────────────────────────────────
# Paths & constants
# ─────────────────────────────────────────────────────────────────────────────

REPO_ROOT = Path(__file__).resolve().parents[1]
MODELS_YAML = REPO_ROOT / "models.yaml"
PLUGINS_DIR = REPO_ROOT / "plugins"
KNOWN_MODELS_JSON = Path(__file__).resolve().parent / "model_manager_known_models.json"

# Accepted vendor suffixes: `copilot` (Copilot cloud), `ollama` (local Ollama),
# `ollama-cloud` (private cloud provider), `z` (z.ai via
# selfagency.z-models-vscode). Longer alternatives precede shorter ones.
_MODEL_STRING_RE = re.compile(r"^.+\s*\((copilot|ollama-cloud|ollama|z)\)\s*$")

EXIT_OK = 0
EXIT_CANCELLED = 1
EXIT_INVALID = 2
EXIT_FILE_ERROR = 3
EXIT_SUBPROCESS_FAILED = 4

_SEP = "─" * 60


# ─────────────────────────────────────────────────────────────────────────────
# Validation helpers
# ─────────────────────────────────────────────────────────────────────────────


def validate_model_string(s: str) -> bool:
    """Return True if *s* is a valid GCW model string ``<name> (<vendor>)``."""
    return bool(_MODEL_STRING_RE.match(s.strip()))


def require_valid_model(s: str) -> str:
    """Return stripped *s* if valid; raise ``ValueError`` otherwise."""
    s = s.strip()
    if not validate_model_string(s):
        raise ValueError(
            f"Invalid model string: {s!r}\n"
            "Expected format: '<name> (copilot|ollama|ollama-cloud|z)'"
        )
    return s


# ─────────────────────────────────────────────────────────────────────────────
# Data types
# ─────────────────────────────────────────────────────────────────────────────


class TierData(NamedTuple):
    """Parsed tier from ``models.yaml``."""

    name: str
    primary: str
    fallback: list[str]


class AgentData(NamedTuple):
    """Parsed agent from a ``plugins/*/agents/*.agent.md`` file."""

    path: Path
    plugin: str
    agent_name: str
    model_tier: str | None
    model_list: list[str] | None
    escape_hatch_comment: str


# ─────────────────────────────────────────────────────────────────────────────
# YAML / frontmatter parsing
# ─────────────────────────────────────────────────────────────────────────────


def _strip_model_value(raw: str) -> str:
    """Strip quotes and inline comments from a YAML scalar value."""
    val = raw.strip()
    if "#" in val:
        val = val[: val.index("#")].strip()
    return val.strip('"').strip("'").strip()


def _parse_models_yaml(path: Path) -> tuple[int, dict[str, TierData]]:
    """Parse ``models.yaml``.  Returns ``(version, {tier_name: TierData})``.

    Tries PyYAML first; falls back to a minimal hand-parser when PyYAML is
    unavailable (stdlib-only operation).
    """
    if not path.exists():
        return 0, {}
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore  # noqa: PLC0415

        raw = yaml.safe_load(text) or {}
        version = int(raw.get("version", 0))
        tiers: dict[str, TierData] = {}
        for tname, tdata in (raw.get("tiers") or {}).items():
            if not isinstance(tdata, dict):
                continue
            tiers[tname] = TierData(
                name=tname,
                primary=str(tdata.get("primary") or ""),
                fallback=[str(x) for x in (tdata.get("fallback") or [])],
            )
        return version, tiers
    except ImportError:
        pass
    return _hand_parse_models_yaml(text)


def _hand_parse_models_yaml(text: str) -> tuple[int, dict[str, TierData]]:
    """Minimal hand-rolled parser for the controlled ``models.yaml`` shape."""
    version = 0
    tiers: dict[str, TierData] = {}
    in_tiers = False
    cur_name: str | None = None
    cur_primary: str = ""
    cur_fallback: list[str] = []
    cur_field: str | None = None

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()

        vm = re.match(r"^version:\s*(\d+)", line)
        if vm:
            version = int(vm.group(1))

        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))

        if indent == 0:
            if cur_name is not None:
                tiers[cur_name] = TierData(cur_name, cur_primary, list(cur_fallback))
                cur_name = None
            in_tiers = stripped == "tiers:"
            continue

        if not in_tiers:
            continue

        if indent == 2 and stripped.endswith(":"):
            if cur_name is not None:
                tiers[cur_name] = TierData(cur_name, cur_primary, list(cur_fallback))
            cur_name = stripped[:-1]
            cur_primary = ""
            cur_fallback = []
            cur_field = None
            continue

        if indent == 4 and cur_name is not None:
            if stripped.startswith("primary:"):
                cur_primary = _strip_model_value(stripped[len("primary:") :])
                cur_field = "primary"
            elif stripped == "fallback:":
                cur_field = "fallback"
            continue

        if indent == 6 and cur_name is not None and cur_field == "fallback":
            if stripped.startswith("- "):
                cur_fallback.append(_strip_model_value(stripped[2:]))

    if cur_name is not None:
        tiers[cur_name] = TierData(cur_name, cur_primary, list(cur_fallback))
    return version, tiers


def _parse_fm_dict(fm_raw: str) -> dict[str, object]:
    """Parse raw frontmatter text into a Python dict.

    Tries PyYAML; falls back to a minimal hand-parser.
    """
    try:
        import yaml  # type: ignore  # noqa: PLC0415

        return yaml.safe_load(fm_raw) or {}
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        pass

    result: dict[str, object] = {}
    lines = fm_raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # Inline model array: model: ['a', 'b', ...]
        m2 = re.match(r"^model:\s*\[(.+)\]\s*(?:#.*)?$", line)
        if m2:
            items = [x.strip().strip("'\"") for x in m2.group(1).split(",") if x.strip()]
            result["model"] = items
            i += 1
            continue
        # Block model list
        if re.match(r"^model:\s*(?:#.*)?$", line):
            models: list[str] = []
            j = i + 1
            while j < len(lines) and lines[j].strip().startswith("- "):
                models.append(lines[j].strip()[2:].strip().strip("'\""))
                j += 1
            result["model"] = models
            i = j
            continue
        # Quoted scalar: key: "value" or key: 'value'
        m4 = re.match(r'^([\w][\w-]*):\s*"([^"]*)"', line)
        if m4:
            result[m4.group(1)] = m4.group(2)
            i += 1
            continue
        m5 = re.match(r"^([\w][\w-]*):\s*'([^']*)'", line)
        if m5:
            result[m5.group(1)] = m5.group(2)
            i += 1
            continue
        # Bare scalar (strip inline comment)
        m6 = re.match(r"^([\w][\w-]*):\s*(.+?)(?:\s*#.*)?$", line)
        if m6:
            result[m6.group(1)] = m6.group(2).strip()
        i += 1
    return result


def _detect_escape_comment(fm_raw: str) -> str:
    """Return the comment justifying a ``model:`` escape hatch (if any)."""
    lines = fm_raw.splitlines()
    for idx, line in enumerate(lines):
        if not re.match(r"^model\s*:", line):
            continue
        # Same-line inline comment
        m = re.search(r"#\s*(.+)$", line)
        if m:
            return m.group(1).strip()
        # Line above
        if idx > 0:
            above = lines[idx - 1].strip()
            if above.startswith("#"):
                return above.lstrip("#").strip()
        return ""
    return ""


def _parse_agent_frontmatter(file_path: Path) -> AgentData:
    """Parse an agent ``.agent.md`` file and return an ``AgentData``."""
    text = file_path.read_text(encoding="utf-8")
    # Derive plugin name from path: plugins/<plugin>/agents/<file>.agent.md
    parts = file_path.parts
    plugin = parts[-3] if len(parts) >= 3 else "unknown"

    m = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    fm_raw = m.group(1) if m else ""
    escape_comment = _detect_escape_comment(fm_raw)
    fm = _parse_fm_dict(fm_raw)

    agent_name = str(fm.get("name", file_path.stem))
    raw_tier = fm.get("model_tier")
    model_tier = str(raw_tier).strip() if isinstance(raw_tier, str) else None

    model_list: list[str] | None = None
    raw_model = fm.get("model")
    if isinstance(raw_model, list):
        model_list = [str(x).strip() for x in raw_model]
    elif isinstance(raw_model, str):
        model_list = [raw_model.strip()]

    return AgentData(
        path=file_path,
        plugin=plugin,
        agent_name=agent_name,
        model_tier=model_tier,
        model_list=model_list,
        escape_hatch_comment=escape_comment,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Surgical YAML editor — preserves comments in models.yaml
# ─────────────────────────────────────────────────────────────────────────────


class SurgicalEditor:
    """Line-based surgical editor for ``models.yaml`` that preserves comments.

    Operates on a list of raw lines (with newlines preserved).  Each mutation
    method modifies ``self._lines`` in-place.  Call ``get_content()`` for the
    final text.
    """

    def __init__(self, content: str) -> None:
        self._lines: list[str] = content.splitlines(keepends=True)

    # ── Internal finders ──────────────────────────────────────────────────────

    def _find_tier_start(self, tier: str) -> int:
        """Return line index of ``  <tier>:`` or -1 if not found."""
        target = f"  {tier}:"
        for i, raw in enumerate(self._lines):
            if raw.rstrip("\n").rstrip("\r").rstrip() == target:
                return i
        return -1

    def _find_tier_end(self, start: int) -> int:
        """Return the exclusive end index of a tier block.

        Scans forward from *start+1*, skipping blank lines and comments, until
        it finds a non-comment line at indent ≤ 2 (the next tier or top-level
        key).
        """
        for i in range(start + 1, len(self._lines)):
            s = self._lines[i].rstrip("\n").rstrip("\r")
            bare = s.strip()
            if not bare or bare.startswith("#"):
                continue
            indent = len(s) - len(s.lstrip(" "))
            if indent <= 2:
                return i
        return len(self._lines)

    def _find_primary_idx(self, t_start: int, t_end: int) -> int:
        """Return line index of ``    primary: ...`` within [t_start, t_end)."""
        for i in range(t_start, t_end):
            line = self._lines[i].rstrip("\n").rstrip("\r")
            if re.match(r"^    primary:", line):
                return i
        return -1

    def _find_fallback_header_idx(self, t_start: int, t_end: int) -> int:
        """Return line index of ``    fallback:`` within [t_start, t_end)."""
        for i in range(t_start, t_end):
            line = self._lines[i].rstrip("\n").rstrip("\r")
            if re.match(r"^    fallback:\s*$", line):
                return i
        return -1

    def _find_fallback_item_indices(self, fb_header: int, t_end: int) -> list[int]:
        """Return line indices of ``      - ...`` items in the fallback list."""
        indices = []
        for i in range(fb_header + 1, t_end):
            line = self._lines[i].rstrip("\n").rstrip("\r")
            bare = line.strip()
            if not bare:
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent == 6 and bare.startswith("- "):
                indices.append(i)
            elif indent <= 4 and bare:
                break
        return indices

    # ── Read operations ───────────────────────────────────────────────────────

    def get_primary(self, tier: str) -> str:
        """Return the primary model string for *tier*, or ``""``."""
        start = self._find_tier_start(tier)
        if start == -1:
            return ""
        end = self._find_tier_end(start)
        idx = self._find_primary_idx(start, end)
        if idx == -1:
            return ""
        val = self._lines[idx].split(":", 1)[1]
        return _strip_model_value(val)

    def get_fallback_lines(self, tier: str) -> list[tuple[int, str]]:
        """Return ``[(line_idx, model_string), ...]`` for fallback items."""
        start = self._find_tier_start(tier)
        if start == -1:
            return []
        end = self._find_tier_end(start)
        fb_header = self._find_fallback_header_idx(start, end)
        if fb_header == -1:
            return []
        result = []
        for idx in self._find_fallback_item_indices(fb_header, end):
            raw = self._lines[idx].lstrip()
            if raw.startswith("- "):
                raw = raw[2:]
            result.append((idx, _strip_model_value(raw)))
        return result

    # ── Write operations ──────────────────────────────────────────────────────

    def bump_version(self) -> None:
        """Increment the top-level ``version: N`` by 1."""
        for i, raw in enumerate(self._lines):
            vm = re.match(r"^(version:\s*)(\d+)(.*\n?)$", raw)
            if vm:
                self._lines[i] = f"{vm.group(1)}{int(vm.group(2)) + 1}{vm.group(3)}"
                return

    def set_primary(self, tier: str, model: str) -> None:
        """Replace the ``primary:`` value for *tier*."""
        start = self._find_tier_start(tier)
        if start == -1:
            raise KeyError(f"Tier {tier!r} not found in models.yaml")
        end = self._find_tier_end(start)
        idx = self._find_primary_idx(start, end)
        if idx == -1:
            raise KeyError(f"No primary: field found in tier {tier!r}")
        self._lines[idx] = f'    primary: "{model}"\n'

    def set_fallback_order(self, tier: str, new_order: list[str]) -> None:
        """Replace fallback items with *new_order*, preserving inline comments.

        Items that were already in the fallback list keep their original line
        (preserving any inline comment).  New items are written without a
        comment.
        """
        start = self._find_tier_start(tier)
        if start == -1:
            raise KeyError(f"Tier {tier!r} not found")
        end = self._find_tier_end(start)
        fb_header = self._find_fallback_header_idx(start, end)
        if fb_header == -1:
            raise KeyError(f"No fallback: field in tier {tier!r}")
        item_indices = self._find_fallback_item_indices(fb_header, end)

        # Build model_string → original line map (to preserve inline comments)
        old_map: dict[str, str] = {}
        for idx in item_indices:
            raw = self._lines[idx].lstrip()
            if raw.startswith("- "):
                raw = raw[2:]
            val = _strip_model_value(raw)
            old_map[val] = self._lines[idx]

        new_lines = []
        for model in new_order:
            if model in old_map:
                new_lines.append(old_map[model])
            else:
                new_lines.append(f'      - "{model}"\n')

        if item_indices:
            first, last = item_indices[0], item_indices[-1]
            self._lines[first : last + 1] = new_lines
        else:
            for line in reversed(new_lines):
                self._lines.insert(fb_header + 1, line)

    def get_content(self) -> str:
        """Return the current file content as a string."""
        return "".join(self._lines)


# ─────────────────────────────────────────────────────────────────────────────
# ruamel.yaml write layer (preferred when available)
# ─────────────────────────────────────────────────────────────────────────────


def _try_ruamel_edit(
    path: Path,
    tier: str,
    new_primary: str,
    new_fallback: list[str],
) -> bool:
    """Attempt to edit models.yaml using ruamel.yaml (comment-preserving).

    Returns True on success; False if ruamel.yaml is unavailable or fails.
    """
    try:
        from ruamel.yaml import YAML  # type: ignore  # noqa: PLC0415

        ryaml = YAML()
        ryaml.preserve_quotes = True
        ryaml.indent(mapping=2, sequence=4, offset=2)
        with open(path, encoding="utf-8") as fh:
            data = ryaml.load(fh)
        if data is None or "tiers" not in data or tier not in data["tiers"]:
            return False
        data["tiers"][tier]["primary"] = new_primary
        # ruamel uses CommentedSeq; rebuild to keep it simple
        from ruamel.yaml.comments import CommentedSeq  # type: ignore  # noqa: PLC0415

        cs = CommentedSeq(new_fallback)
        data["tiers"][tier]["fallback"] = cs
        data["version"] = int(data.get("version", 0)) + 1
        with open(path, "w", encoding="utf-8") as fh:
            ryaml.dump(data, fh)
        return True
    except ImportError:
        return False
    except Exception:  # noqa: BLE001
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Backup and write helpers
# ─────────────────────────────────────────────────────────────────────────────


def backup_models_yaml(path: Path) -> Path:
    """Write a ``.bak`` copy of *path* and return its path."""
    bak = path.with_suffix(".yaml.bak")
    shutil.copy2(path, bak)
    return bak


def write_tier_changes(
    path: Path,
    tier: str,
    new_primary: str,
    new_fallback: list[str],
    no_backup: bool = False,
) -> None:
    """Apply primary + fallback changes for *tier* in *path*.

    Creates a ``.bak`` backup first (unless *no_backup* is set).  Prefers
    ruamel.yaml for comment preservation; falls back to the surgical line
    editor if ruamel.yaml is unavailable.
    """
    if not path.exists():
        raise FileNotFoundError(f"models.yaml not found at {path}")
    if not no_backup:
        backup_models_yaml(path)
    if _try_ruamel_edit(path, tier, new_primary, new_fallback):
        return
    # Surgical fallback
    content = path.read_text(encoding="utf-8")
    editor = SurgicalEditor(content)
    editor.set_primary(tier, new_primary)
    editor.set_fallback_order(tier, new_fallback)
    editor.bump_version()
    path.write_text(editor.get_content(), encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# Agent scanning
# ─────────────────────────────────────────────────────────────────────────────


def scan_agents(plugins_dir: Path) -> list[AgentData]:
    """Scan ``plugins/*/agents/*.agent.md`` and return a sorted list of ``AgentData``."""
    agents: list[AgentData] = []
    for agent_file in sorted(plugins_dir.glob("*/agents/*.agent.md")):
        try:
            agents.append(_parse_agent_frontmatter(agent_file))
        except Exception as exc:  # noqa: BLE001
            print(f"  [WARN] Could not parse {agent_file}: {exc}", file=sys.stderr)
    return agents


# ─────────────────────────────────────────────────────────────────────────────
# Model discovery
# ─────────────────────────────────────────────────────────────────────────────


def _ollama_list() -> list[str]:
    """Best-effort: run ``ollama list`` and return model strings.

    Silently returns an empty list if ``ollama`` is not found or fails.
    """
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            return []
        models = []
        for line in result.stdout.splitlines()[1:]:  # skip header
            parts = line.split()
            if parts:
                name = parts[0]
                models.append(f"{name} (ollama)")
        return models
    except Exception:  # noqa: BLE001
        return []


def discover_models(
    tiers: dict[str, TierData],
    agents: list[AgentData],
) -> list[str]:
    """Collect deduplicated, sorted model strings from all known sources.

    Sources: tier catalog, agent explicit arrays, known-models sidecar, and
    the live ``ollama list`` output (best-effort).
    """
    seen: set[str] = set()
    result: list[str] = []

    def _add(s: str) -> None:
        s = s.strip()
        if s and s not in seen:
            seen.add(s)
            result.append(s)

    for td in tiers.values():
        _add(td.primary)
        for m in td.fallback:
            _add(m)
    for agent in agents:
        if agent.model_list:
            for m in agent.model_list:
                _add(m)
    for m in load_known_models():
        _add(m)
    for m in _ollama_list():
        _add(m)

    return sorted(result)


# ─────────────────────────────────────────────────────────────────────────────
# Known models sidecar
# ─────────────────────────────────────────────────────────────────────────────


def load_known_models() -> list[str]:
    """Load persisted model strings from ``model_manager_known_models.json``."""
    if not KNOWN_MODELS_JSON.exists():
        return []
    try:
        data = json.loads(KNOWN_MODELS_JSON.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception:  # noqa: BLE001
        pass
    return []


def save_known_models(models: list[str]) -> None:
    """Persist model strings to ``model_manager_known_models.json``."""
    KNOWN_MODELS_JSON.write_text(
        json.dumps(sorted(set(models)), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


# ─────────────────────────────────────────────────────────────────────────────
# Display helpers
# ─────────────────────────────────────────────────────────────────────────────


def _agents_using_tier(tier_name: str, agents: list[AgentData]) -> list[str]:
    """Return sorted agent names that declare ``model_tier: <tier_name>``."""
    return sorted(a.agent_name for a in agents if a.model_tier == tier_name)


def print_tier_catalog(
    tiers: dict[str, TierData],
    agents: list[AgentData],
    version: int,
) -> None:
    """Print the full tier catalog to stdout."""
    print(f"\nTIER CATALOG (models.yaml v{version})")
    print(_SEP)
    for name, td in tiers.items():
        names = _agents_using_tier(name, agents)
        count = len(names)
        print(f"\n{name}  [{count} agent{'s' if count != 1 else ''}]")
        print(f"  primary:  {td.primary}")
        chain = " → ".join(td.fallback) if td.fallback else "(none)"
        print(f"  fallback: {chain}")
        if names:
            print(f"  agents:   {', '.join(names)}")
        else:
            print("  agents:   (none)")
    print()


def print_agents_table(agents: list[AgentData]) -> None:
    """Print agents grouped by plugin with model declaration details."""
    print("\nAGENT MODEL DECLARATIONS")
    print(_SEP)
    by_plugin: dict[str, list[AgentData]] = {}
    for agent in agents:
        by_plugin.setdefault(agent.plugin, []).append(agent)

    for plugin in sorted(by_plugin):
        print(f"\n[{plugin}]")
        for agent in sorted(by_plugin[plugin], key=lambda a: a.agent_name):
            if agent.model_tier:
                print(f"  {agent.agent_name}")
                print(f"    model_tier: {agent.model_tier}")
            elif agent.model_list is not None:
                tag = "ESCAPE HATCH"
                if not agent.escape_hatch_comment:
                    tag = "ESCAPE HATCH — undocumented"
                print(f"  {agent.agent_name}  [{tag}]")
                for m in agent.model_list:
                    print(f"    model: {m}")
                if agent.escape_hatch_comment:
                    print(f"    justification: {agent.escape_hatch_comment}")
                else:
                    print("    justification: (none)")
            else:
                print(f"  {agent.agent_name}  [WARNING: no model declaration]")
    print()


def print_audit_report(agents: list[AgentData]) -> int:
    """Print the audit report and return warning count (0 = clean).

    Exits with a non-zero count for use in CI (caller converts to exit code).
    """
    print("\nAGENT MODEL AUDIT")
    print(_SEP)
    warnings = 0
    by_plugin: dict[str, list[AgentData]] = {}
    for agent in agents:
        by_plugin.setdefault(agent.plugin, []).append(agent)

    rows: list[tuple[str, str, str, str]] = []
    for plugin in sorted(by_plugin):
        for agent in sorted(by_plugin[plugin], key=lambda a: a.agent_name):
            if agent.model_tier:
                rows.append((plugin, agent.agent_name, "OK", f"tier: {agent.model_tier}"))
            elif agent.model_list is not None:
                preview = agent.model_list[0] if agent.model_list else ""
                if agent.escape_hatch_comment:
                    status = "ESCAPE_HATCH"
                    detail = f"model[0]: {preview!r}  justification: {agent.escape_hatch_comment}"
                else:
                    status = "WARN:undoc_escape"
                    detail = f"model[0]: {preview!r}  (no justification comment)"
                    warnings += 1
                rows.append((plugin, agent.agent_name, status, detail))
            else:
                rows.append(
                    (plugin, agent.agent_name, "WARN:no_model", "no model_tier or model: declared")
                )
                warnings += 1

    cur_plugin = ""
    for plugin, name, status, detail in rows:
        if plugin != cur_plugin:
            print(f"\n[{plugin}]")
            cur_plugin = plugin
        if status == "OK":
            icon = "✓"
        elif status == "ESCAPE_HATCH":
            icon = "↗"
        else:
            icon = "⚠"
        print(f"  {icon} {name}")
        print(f"      {status}: {detail}")

    print()
    total = len(rows)
    if warnings == 0:
        print(f"✓ Audit complete: {total} agents checked, no warnings.")
    else:
        print(f"⚠ Audit complete: {total} agents checked, {warnings} warning(s).")
    print()
    return warnings


# ─────────────────────────────────────────────────────────────────────────────
# Interactive helpers
# ─────────────────────────────────────────────────────────────────────────────


def _pick_from_list(items: list[str], prompt: str, allow_cancel: bool = True) -> int:
    """Display a numbered list and return the chosen 0-based index.

    Returns -1 if the user cancels (enters 0 or presses Ctrl-D).
    """
    print()
    for i, item in enumerate(items, 1):
        print(f"  {i:2}. {item}")
    if allow_cancel:
        print("   0. Cancel")
    print()
    while True:
        try:
            raw = input(f"{prompt} [1-{len(items)}]: ").strip()
        except EOFError:
            return -1
        if not raw and allow_cancel:
            return -1
        try:
            n = int(raw)
        except ValueError:
            print("  Please enter a number.")
            continue
        if allow_cancel and n == 0:
            return -1
        if 1 <= n <= len(items):
            return n - 1
        print(f"  Please enter a number between 0 and {len(items)}.")


def _confirm(prompt: str, default: bool = False) -> bool:
    """Prompt for yes/no.  Returns *default* on empty input."""
    hint = "[Y/n]" if default else "[y/N]"
    try:
        raw = input(f"{prompt} {hint}: ").strip().lower()
    except EOFError:
        return False
    if not raw:
        return default
    return raw in ("y", "yes")


def _prompt_model(
    known: list[str],
    prompt_text: str = "Select model",
) -> str | None:
    """Show a numbered picker of *known* models plus a custom-entry option.

    Returns a validated model string, or None if the user cancels.
    """
    items = list(known) + ["[custom model string...]"]
    idx = _pick_from_list(items, prompt_text)
    if idx == -1:
        return None
    if idx == len(known):
        try:
            custom = input(
                "Enter model string (format: '<name> (copilot|ollama|ollama-cloud|z)'): "
            ).strip()
        except EOFError:
            return None
        try:
            return require_valid_model(custom)
        except ValueError as exc:
            print(f"  Error: {exc}")
            return None
    return items[idx]


# ─────────────────────────────────────────────────────────────────────────────
# Command: show
# ─────────────────────────────────────────────────────────────────────────────


def cmd_show(_args: argparse.Namespace) -> int:
    """Menu item 1 — print the tier catalog."""
    version, tiers = _parse_models_yaml(MODELS_YAML)
    agents = scan_agents(PLUGINS_DIR)
    print_tier_catalog(tiers, agents, version)
    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: agents
# ─────────────────────────────────────────────────────────────────────────────


def cmd_agents(_args: argparse.Namespace) -> int:
    """Menu item 2 — list agents with their model declarations."""
    agents = scan_agents(PLUGINS_DIR)
    print_agents_table(agents)
    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: swap
# ─────────────────────────────────────────────────────────────────────────────


def cmd_swap(args: argparse.Namespace) -> int:
    """Menu item 3 — swap a tier's primary model.

    Non-interactive mode requires ``--tier`` and ``--model``.
    """
    version, tiers = _parse_models_yaml(MODELS_YAML)
    agents = scan_agents(PLUGINS_DIR)

    if args.non_interactive and (not args.tier or not args.model):
        print("Error: --non-interactive requires --tier and --model", file=sys.stderr)
        return EXIT_INVALID

    # ── Select tier ───────────────────────────────────────────────────────────
    if args.tier:
        tier_name = args.tier
        if tier_name not in tiers:
            print(f"Error: tier {tier_name!r} not found in models.yaml", file=sys.stderr)
            return EXIT_INVALID
    else:
        tier_names = list(tiers.keys())
        print("\nSelect tier to change primary:")
        idx = _pick_from_list(tier_names, "Tier")
        if idx == -1:
            print("Cancelled.")
            return EXIT_CANCELLED
        tier_name = tier_names[idx]

    current_td = tiers[tier_name]
    print(f"\nTier: {tier_name}")
    print(f"Current primary: {current_td.primary}")

    # ── Select new primary ────────────────────────────────────────────────────
    if args.model:
        try:
            new_primary = require_valid_model(args.model)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return EXIT_INVALID
    else:
        known = discover_models(tiers, agents)
        new_primary = _prompt_model(known, "Select new primary")
        if new_primary is None:
            print("Cancelled.")
            return EXIT_CANCELLED

    # Idempotency check
    if new_primary == current_td.primary:
        print(f"✓ No change needed: primary for {tier_name!r} is already {new_primary!r}")
        return EXIT_OK

    # ── Build new fallback: demote old primary, dedup new primary ─────────────
    old_primary = current_td.primary
    # Remove both new_primary and old_primary from fallback; re-insert old at front
    base = [m for m in current_td.fallback if m not in (new_primary, old_primary)]
    new_fallback = [old_primary] + base

    # ── Show diff preview ─────────────────────────────────────────────────────
    print("\nProposed change:")
    print(f"  {tier_name} primary: {old_primary!r}  →  {new_primary!r}")
    print("  New fallback chain:")
    for m in new_fallback:
        print(f"    - {m}")

    if not args.non_interactive:
        if not _confirm("Apply this change to models.yaml?"):
            print("Cancelled.")
            return EXIT_CANCELLED

    # ── Write ─────────────────────────────────────────────────────────────────
    try:
        write_tier_changes(
            MODELS_YAML,
            tier_name,
            new_primary,
            new_fallback,
            no_backup=args.no_backup,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Error writing models.yaml: {exc}", file=sys.stderr)
        return EXIT_FILE_ERROR

    print("\n✓ models.yaml updated.")
    print("  Run 'Apply + install' (menu item 7) or `make install-all` to propagate.")
    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: fallback
# ─────────────────────────────────────────────────────────────────────────────


def _apply_fallback_change(
    tier_name: str,
    primary: str,
    new_fallback: list[str],
    no_backup: bool,
) -> None:
    """Write a fallback-only change to models.yaml after showing a preview."""
    print(f"\n  New fallback chain: {' → '.join(new_fallback) or '(empty)'}")
    if _confirm("  Apply?"):
        try:
            write_tier_changes(MODELS_YAML, tier_name, primary, new_fallback, no_backup)
            print("  ✓ Updated.")
        except Exception as exc:  # noqa: BLE001
            print(f"  Error: {exc}")


def _apply_full_tier_change(
    tier_name: str,
    new_primary: str,
    new_fallback: list[str],
    no_backup: bool,
) -> None:
    """Write a primary + fallback change to models.yaml after showing a preview."""
    print(f"\n  New primary:  {new_primary}")
    print(f"  New fallback: {' → '.join(new_fallback) or '(empty)'}")
    if _confirm("  Apply?"):
        try:
            write_tier_changes(MODELS_YAML, tier_name, new_primary, new_fallback, no_backup)
            print("  ✓ Updated.")
        except Exception as exc:  # noqa: BLE001
            print(f"  Error: {exc}")


def cmd_fallback(args: argparse.Namespace) -> int:
    """Menu item 4 — interactively edit a tier's fallback chain."""
    if args.non_interactive and not args.tier:
        print("Error: --non-interactive requires --tier", file=sys.stderr)
        return EXIT_INVALID

    version, tiers = _parse_models_yaml(MODELS_YAML)
    agents = scan_agents(PLUGINS_DIR)

    # ── Select tier ───────────────────────────────────────────────────────────
    if args.tier:
        tier_name = args.tier
        if tier_name not in tiers:
            print(f"Error: tier {tier_name!r} not found", file=sys.stderr)
            return EXIT_INVALID
    else:
        tier_names = list(tiers.keys())
        print("\nSelect tier to edit fallback chain:")
        idx = _pick_from_list(tier_names, "Tier")
        if idx == -1:
            print("Cancelled.")
            return EXIT_CANCELLED
        tier_name = tier_names[idx]

    if args.non_interactive:
        print("Error: fallback sub-operations require interactive mode", file=sys.stderr)
        return EXIT_INVALID

    # ── Interactive edit loop ─────────────────────────────────────────────────
    while True:
        _, tiers = _parse_models_yaml(MODELS_YAML)
        td = tiers[tier_name]
        print(f"\nFallback chain for tier '{tier_name}':")
        if td.fallback:
            for i, m in enumerate(td.fallback, 1):
                print(f"  {i:2}. {m}")
        else:
            print("  (empty)")
        print()
        print("  a) Add model to fallback")
        print("  b) Remove model from fallback")
        print("  c) Move item up")
        print("  d) Move item down")
        print("  e) Promote fallback item to primary")
        print("  0) Done / back")
        print()
        try:
            choice = input("Choice: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            break

        if choice in ("0", "q", "done", "back"):
            break
        elif choice == "a":
            known = discover_models(tiers, agents)
            model = _prompt_model(known, "Select model to add to fallback")
            if model is None:
                continue
            if model in td.fallback:
                print(f"  {model!r} is already in the fallback list.")
                continue
            _apply_fallback_change(tier_name, td.primary, td.fallback + [model], args.no_backup)
        elif choice == "b":
            if not td.fallback:
                print("  Fallback list is empty.")
                continue
            idx = _pick_from_list(td.fallback, "Select item to remove")
            if idx == -1:
                continue
            new_fb = [m for i, m in enumerate(td.fallback) if i != idx]
            _apply_fallback_change(tier_name, td.primary, new_fb, args.no_backup)
        elif choice == "c":
            if len(td.fallback) < 2:
                print("  Need at least 2 items to reorder.")
                continue
            idx = _pick_from_list(td.fallback, "Select item to move UP")
            if idx == -1:
                continue
            if idx == 0:
                print("  Already at the top.")
                continue
            fb = list(td.fallback)
            fb[idx - 1], fb[idx] = fb[idx], fb[idx - 1]
            _apply_fallback_change(tier_name, td.primary, fb, args.no_backup)
        elif choice == "d":
            if len(td.fallback) < 2:
                print("  Need at least 2 items to reorder.")
                continue
            idx = _pick_from_list(td.fallback, "Select item to move DOWN")
            if idx == -1:
                continue
            if idx == len(td.fallback) - 1:
                print("  Already at the bottom.")
                continue
            fb = list(td.fallback)
            fb[idx + 1], fb[idx] = fb[idx], fb[idx + 1]
            _apply_fallback_change(tier_name, td.primary, fb, args.no_backup)
        elif choice == "e":
            if not td.fallback:
                print("  Fallback list is empty.")
                continue
            idx = _pick_from_list(td.fallback, "Select item to promote to primary")
            if idx == -1:
                continue
            new_primary = td.fallback[idx]
            # Remove promoted item; add old primary at front
            base = [m for i, m in enumerate(td.fallback) if i != idx and m != td.primary]
            new_fb = [td.primary] + base
            _apply_full_tier_change(tier_name, new_primary, new_fb, args.no_backup)
        else:
            print("  Unknown option.")

    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: add-model
# ─────────────────────────────────────────────────────────────────────────────


def cmd_add_model(args: argparse.Namespace) -> int:
    """Menu item 5 — register a model string in the known-models sidecar."""
    model = getattr(args, "model", None)
    if not model:
        try:
            model = input(
                "Enter model string (e.g. 'GLM 5.3 (ollama-cloud)'): "
            ).strip()
        except EOFError:
            return EXIT_CANCELLED
    try:
        model = require_valid_model(model)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_INVALID

    known = load_known_models()
    if model in known:
        print(f"✓ {model!r} is already in the known-models list.")
        return EXIT_OK
    known.append(model)
    save_known_models(known)
    print(f"✓ Added {model!r} to {KNOWN_MODELS_JSON.name}")
    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: audit
# ─────────────────────────────────────────────────────────────────────────────


def cmd_audit(_args: argparse.Namespace) -> int:
    """Menu item 6 — audit agents for model declarations.

    Returns exit code 0 if all agents are OK; EXIT_INVALID (2) if any
    warnings are found (suitable for CI).
    """
    agents = scan_agents(PLUGINS_DIR)
    warnings = print_audit_report(agents)
    return EXIT_OK if warnings == 0 else EXIT_INVALID


# ─────────────────────────────────────────────────────────────────────────────
# Command: apply
# ─────────────────────────────────────────────────────────────────────────────


def cmd_apply(args: argparse.Namespace) -> int:
    """Menu item 7 — run ``make verify`` then ``install-all --overwrite``."""
    if not args.non_interactive:
        print("\n⚠  This will overwrite agent files in ~/.copilot/agents/.")
        if not _confirm("Proceed with apply + install?"):
            print("Cancelled.")
            return EXIT_CANCELLED

    print("\n▶ Running: make verify")
    result = subprocess.run(["make", "verify"], cwd=str(REPO_ROOT))
    if result.returncode != 0:
        print("\n✗ make verify failed — aborting install.", file=sys.stderr)
        return EXIT_SUBPROCESS_FAILED

    installer = str(REPO_ROOT / "scripts" / "manage_customizations.py")
    print(f"\n▶ Running: {sys.executable} {installer} install-all --overwrite")
    result = subprocess.run(
        [sys.executable, installer, "install-all", "--overwrite"],
        cwd=str(REPO_ROOT),
    )
    if result.returncode != 0:
        print("\n✗ install-all failed.", file=sys.stderr)
        return EXIT_SUBPROCESS_FAILED

    print("\n✓ Apply complete.")
    return EXIT_OK


# ─────────────────────────────────────────────────────────────────────────────
# Command: interactive (TUI menu)
# ─────────────────────────────────────────────────────────────────────────────


def cmd_interactive(args: argparse.Namespace) -> int:
    """Launch the interactive TUI menu."""
    while True:
        print("\nGCW Model Manager")
        print(_SEP)
        print("  1. Show tier catalog")
        print("  2. Show agents")
        print("  3. Swap tier primary")
        print("  4. Edit fallback chain")
        print("  5. Add model to known list")
        print("  6. Audit agents")
        print("  7. Apply + install")
        print("  0. Exit")
        print()
        try:
            choice = input("Choice: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return EXIT_OK

        if choice == "0":
            print("Goodbye.")
            return EXIT_OK
        elif choice == "1":
            cmd_show(args)
        elif choice == "2":
            cmd_agents(args)
        elif choice == "3":
            sub = argparse.Namespace(**vars(args))
            sub.tier = None
            sub.model = None
            rc = cmd_swap(sub)
            if rc not in (EXIT_OK, EXIT_CANCELLED):
                print(f"  (exit code {rc})")
        elif choice == "4":
            sub = argparse.Namespace(**vars(args))
            sub.tier = None
            rc = cmd_fallback(sub)
            if rc not in (EXIT_OK, EXIT_CANCELLED):
                print(f"  (exit code {rc})")
        elif choice == "5":
            sub = argparse.Namespace(**vars(args))
            sub.model = None
            cmd_add_model(sub)
        elif choice == "6":
            cmd_audit(args)
        elif choice == "7":
            sub = argparse.Namespace(**vars(args))
            sub.non_interactive = False
            cmd_apply(sub)
        else:
            print("  Unknown option.")

    return EXIT_OK  # unreachable; satisfies type checker


# ─────────────────────────────────────────────────────────────────────────────
# CLI setup
# ─────────────────────────────────────────────────────────────────────────────


def _build_parser() -> argparse.ArgumentParser:
    """Build and return the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="model_manager.py",
        description="GCW model catalog interactive manager.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
exit codes:
  0  success
  1  user cancelled
  2  invalid input
  3  file error
  4  verify/install subprocess failed
""",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="skip .bak backup before writing models.yaml",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="fail instead of prompting (for CI use)",
    )

    sub = parser.add_subparsers(dest="command", metavar="{command}")

    sub.add_parser("show", help="show tier catalog (menu item 1)")
    sub.add_parser("agents", help="show agents and their model declarations (menu item 2)")

    p_swap = sub.add_parser("swap", help="swap tier primary (menu item 3)")
    p_swap.add_argument("--tier", metavar="TIER", help="tier name to update")
    p_swap.add_argument("--model", metavar="MODEL", help="new primary model string")

    p_fb = sub.add_parser("fallback", help="edit fallback chain interactively (menu item 4)")
    p_fb.add_argument("--tier", metavar="TIER", help="tier name to edit")

    p_add = sub.add_parser("add-model", help="add a model string to known list (menu item 5)")
    p_add.add_argument("--model", metavar="MODEL", help="model string to add")

    sub.add_parser("audit", help="audit agents for tier/explicit-model usage (menu item 6)")
    sub.add_parser(
        "apply",
        help="run make verify then install-all --overwrite (menu item 7)",
    )
    sub.add_parser("interactive", help="launch interactive menu (default when no command given)")

    return parser


def main() -> int:
    """Entry point."""
    parser = _build_parser()
    args = parser.parse_args()

    # Ensure optional attributes are always present regardless of subcommand
    for attr, default in (
        ("tier", None),
        ("model", None),
        ("no_backup", False),
        ("non_interactive", False),
    ):
        if not hasattr(args, attr):
            setattr(args, attr, default)

    dispatch = {
        "show": cmd_show,
        "agents": cmd_agents,
        "swap": cmd_swap,
        "fallback": cmd_fallback,
        "add-model": cmd_add_model,
        "audit": cmd_audit,
        "apply": cmd_apply,
        "interactive": cmd_interactive,
        None: cmd_interactive,
    }

    cmd_fn = dispatch.get(args.command, cmd_interactive)
    try:
        return cmd_fn(args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return EXIT_CANCELLED


if __name__ == "__main__":
    sys.exit(main())
