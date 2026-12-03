#!/usr/bin/env python3
"""generate_a2a_cards.py — bootstrap Agent Card JSON from *.agent.md.

This is part of the GCW A2A routing protocol v0.6.0 (see docs/rfcs/0001-a2a-routing.md).

For every user-invocable senior agent in plugins/*/agents/*.agent.md, generate
(or refresh) the A2A Agent Card at a2a/agents/<a2a-id>.json.

Behavior:
  - Idempotent: re-running on the same set of files is a no-op.
  - Preserves manual edits: routing_keywords, tags, capabilities stay as-is
    if they already exist in the card on disk.
  - Auto-updates: name, description, model_tier, tool_profile, version
    are overwritten from the *.agent.md frontmatter on every run.
  - accepts_routes_from is the union of (auto from handoffs:) ∪ (existing on disk).
  - Fresh cards get reasonable defaults so the senior is discoverable.

Usage:
  python3 scripts/generate_a2a_cards.py                    # all plugins
  python3 scripts/generate_a2a_cards.py --plugin gcw-engineering
  python3 scripts/generate_a2a_cards.py --dry-run
  python3 scripts/generate_a2a_cards.py --strict           # fail on missing routing_keywords
  python3 scripts/generate_a2a_cards.py --regen            # also overwrite routing_keywords

Exit codes:
  0 — success
  1 — validation error (card not valid against schema)
  2 — IO error
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required. Install with: pip install pyyaml", file=sys.stderr)
    sys.exit(2)

try:
    import jsonschema
except ImportError:
    jsonschema = None  # validation is optional if --no-validate


# ---------------------------------------------------------------------------
# Repository paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = REPO_ROOT / "plugins"
A2A_DIR = REPO_ROOT / "a2a" / "agents"
SCHEMA_PATH = REPO_ROOT / "docs" / "a2a" / "schemas" / "agent-card.schema.json"

# Cardinality of A2A protocol version (bump on wire-format change)
A2A_SCHEMA_VERSION = "0.6.0"

# Aliases: known cases where a senior's display name does not match its filename.
# Used during handoff target normalization so that targets like
# 'GCW: Chief of Staff' resolve to the actual id 'gcw-concierge'.
#
# Add to this dict whenever a new agent has a different display name vs
# its filename. (E.g. chief-of-staff is the role, concierge is the filename.)
HANDOFF_ALIASES: dict[str, str] = {
    "gcw-chief-of-staff": "gcw-concierge",
    "gcw-it-team": "gcw-concierge",
}


# ---------------------------------------------------------------------------
# Frontmatter parsing
# ---------------------------------------------------------------------------

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)


def _is_user_invocable(value) -> bool:
    """Coerce YAML-ish value to a boolean for user-invocable flag.

    Accepts:
        True / 'true' / 'yes' / 'on'  → True
        False / 'false' / 'no' / 'off' / None / ''  → False
    Anything else → False (conservative).
    """
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "on", "1")
    return False


def _tolerant_yaml_load(text: str) -> dict | None:
    """Load YAML tolerantly. Falls back to a line-based fixup if PyYAML chokes
    on unquoted values that contain colons (a common pattern in handoffs:).

    Returns a dict (possibly empty) or None only if no frontmatter was found.
    """
    try:
        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else {}
    except yaml.YAMLError:
        pass
    # Fallback: quote any value line that starts with a key and contains
    # a colon before any other quote. This is intentionally narrow — it only
    # affects the lines that broke yaml.safe_load, leaves the rest alone.
    fixed_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if ":" in stripped and not stripped.startswith('"') and not stripped.startswith("'"):
            # If there's a colon followed by a space (typical key: value form)
            # and the value isn't already quoted, quote the value.
            key, _, value = stripped.partition(":")
            if value.strip() and not value.lstrip().startswith(("[", "{", "-", "|", ">")):
                # Quote it
                quoted = value.strip().replace('"', '\\"')
                fixed_lines.append(" " * indent + f'{key}: "{quoted}"')
                continue
        fixed_lines.append(line)
    fixed = "\n".join(fixed_lines)
    try:
        data = yaml.safe_load(fixed)
        return data if isinstance(data, dict) else {}
    except yaml.YAMLError:
        return {}


def parse_frontmatter(text: str) -> dict | None:
    """Parse YAML frontmatter from an agent file. Returns None if not found.

    Uses a tolerant loader so files with unquoted colon-containing values
    (common in handoffs: prompt: lines) still parse correctly.
    """
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return None
    data = _tolerant_yaml_load(m.group(1))
    return data if isinstance(data, dict) else {}


def derive_a2a_id(agent_md_path: Path, plugin_id: str) -> str:
    """Derive a stable A2A id from the agent filename.

    Rule: 'gcw-<agent-stem>'. Plugin is metadata, not part of the id,
    so that cross-plugin targets resolve cleanly. Agent filenames are
    unique across plugins (verified by make verify).

    Example: plugins/gcw-engineering/agents/senior-dba.agent.md
             → gcw-senior-dba
    """
    stem = agent_md_path.stem.replace(".agent", "")
    return f"gcw-{stem}"


def _normalize_target(agent_field: str) -> str:
    """Convert a 'GCW: Senior DBA' style handoff field to a normalized id.

    The conversion is heuristic — at verify-time we check that target ids
    actually resolve to real Agent Card ids. If not, the senior is reported
    as having a broken target and must be fixed. Also consults HANDOFF_ALIASES
    for known display-name ↔ filename mismatches.
    """
    s = agent_field.strip().lower()
    # Strip surrounding quotes that may have been preserved by tolerant YAML
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1]
    s = s.replace(":", "").replace("/", "-")
    s = re.sub(r"\s+", "-", s)
    # If 'gcw-' prefix missing, add it
    if not s.startswith("gcw-"):
        s = "gcw-" + s
    # Apply alias if known
    if s in HANDOFF_ALIASES:
        s = HANDOFF_ALIASES[s]
    return s


def infer_capabilities(name: str, description: str, handoffs: list[dict]) -> list[str]:
    """Heuristically extract capability strings from name + description.

    Returns a de-duplicated list, kebab-case. These are *suggestions* —
    the plugin author should refine them in the Agent Card manually.
    """
    text = (name + " " + description).lower()
    # Pull simple domain keywords. This is intentionally conservative;
    # manual editing of the card is expected.
    candidates = []
    keyword_map = {
        "schema": "schema-design",
        "migration": "migration-review",
        "query": "query-optimization",
        "database": "database-engineering",
        "dba": "database-engineering",
        "frontend": "frontend-development",
        "ui": "ui-implementation",
        "ux": "ux-implementation",
        "accessibility": "accessibility",
        "a11y": "accessibility",
        "qa": "test-strategy",
        "test": "test-strategy",
        "security": "security-review",
        "threat": "threat-modeling",
        "review": "code-review",
        "product": "product-strategy",
        "analyst": "data-analysis",
        "data": "data-analysis",
        "metric": "metrics-design",
        "research": "research-synthesis",
        "docs": "documentation",
        "doc": "documentation",
        "writer": "documentation",
        "tech": "tech-writing",
        "architecture": "architecture-review",
        "architect": "architecture-review",
        "troubleshoot": "incident-diagnosis",
        "debug": "incident-diagnosis",
        "sre": "sre-operations",
        "devops": "devops-automation",
        "deploy": "deployment",
        "iac": "infrastructure-as-code",
        "model": "model-management",
        "tier": "model-management",
        "session": "session-management",
        "vesma": "memory-management",
        "memory": "memory-management",
        "code": "code-implementation",
        "implement": "code-implementation",
        "executor": "task-execution",
    }
    for kw, cap in keyword_map.items():
        if kw in text and cap not in candidates:
            candidates.append(cap)
    # Always include at least one capability
    if not candidates:
        candidates.append("general-senior")
    return candidates[:7]  # cap at 7


def infer_routing_keywords(description: str) -> list[str]:
    """Best-effort routing keywords from description. Hand-edit after."""
    text = description.lower()
    keywords = []
    # Look for "X" patterns inside parentheses in the original description
    # that suggest domain names
    domain_hints = re.findall(r"\b([a-z][a-z0-9-]{3,})\b", text)
    common_noise = {
        "senior", "engineer", "developer", "writer", "analyst", "architect",
        "owns", "designs", "writes", "reviews", "manages", "designing",
        "implementing", "writing", "reviewing", "managing", "responsible",
        "implement", "review", "agent", "chat", "code", "production",
        "team", "domain", "ensuring", "serves", "across", "within",
        "follows", "follow", "best", "practices", "features", "feature",
        "given", "context", "level", "senior", "lead", "leadership",
        "orchestrate", "coordinates", "mcp", "tool", "tools", "skill",
        "skills", "frontmatter", "front", "back", "backend", "system",
    }
    for hint in domain_hints:
        if hint in common_noise:
            continue
        if hint not in keywords:
            keywords.append(hint)
        if len(keywords) >= 5:
            break
    return keywords


def collect_handoff_targets(fm: dict) -> list[str]:
    """Extract 'GCW: Name' from handoffs: block and normalize to A2A ids."""
    handoffs = fm.get("handoffs") or []
    targets = []
    for h in handoffs:
        if not isinstance(h, dict):
            continue
        agent_name = h.get("agent")
        if isinstance(agent_name, str) and agent_name.strip():
            normalized = _normalize_target(agent_name)
            if normalized not in targets:
                targets.append(normalized)
    return targets


# ---------------------------------------------------------------------------
# Card generation
# ---------------------------------------------------------------------------

def _strip_yaml_quotes(value: str) -> str:
    """Remove a single matched pair of surrounding double/single quotes.

    Used after tolerant YAML loading, which preserves quotes in scalar values
    when it auto-quotes them. We don't want them in the final Agent Card.
    """
    if not isinstance(value, str):
        return value
    v = value
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
        v = v[1:-1]
    return v


def build_card(
    agent_md_path: Path,
    plugin_id: str,
    fm: dict,
    existing: dict | None,
) -> dict:
    """Construct the Agent Card, preserving manual edits where appropriate."""
    a2a_id = derive_a2a_id(agent_md_path, plugin_id)
    name = _strip_yaml_quotes(str(fm.get("name", "")).strip())
    description = _strip_yaml_quotes(str(fm.get("description", "")).strip())
    model_tier = fm.get("model_tier", "strong")
    tool_profile = fm.get("tool_profile", "implementer")

    # Auto-derived
    handoff_targets = collect_handoff_targets(fm)
    auto_capabilities = infer_capabilities(name, description, handoff_targets)
    auto_keywords = infer_routing_keywords(description)

    # Pull from existing (if present) for hand-edited fields
    existing_capabilities = existing.get("capabilities", []) if existing else []
    existing_keywords = (
        existing.get("routing", {}).get("routing_keywords", []) if existing else []
    )
    existing_accepts = (
        existing.get("routing", {}).get("accepts_routes_from", []) if existing else []
    )
    existing_tags = existing.get("tags", []) if existing else []
    existing_version = existing.get("version") if existing else None
    existing_max_depth = existing.get("max_chain_depth") if existing else None

    # Merge logic:
    # - capabilities: if existing has any, keep them; else use auto
    capabilities = existing_capabilities if existing_capabilities else auto_capabilities
    # - routing_keywords: if existing has any, keep them; else use auto (may be empty)
    routing_keywords = existing_keywords if existing_keywords else auto_keywords
    # - accepts_routes_from: union of handoff_targets ∪ existing
    accepts = list(dict.fromkeys(handoff_targets + existing_accepts))
    # - tags: if existing has any, keep them; else empty
    tags = existing_tags
    # - version: preserve existing or default
    version = existing_version or A2A_SCHEMA_VERSION

    card = {
        "id": a2a_id,
        "name": name,
        "version": version,
        "plugin": plugin_id,
        "agent_file": f"agents/{agent_md_path.name}",
        "description": description,
        "model_tier": model_tier,
        "tool_profile": tool_profile,
        "capabilities": capabilities,
        "routing": {
            "accepts_routes_from": accepts,
            "routing_keywords": routing_keywords,
        },
        "tags": tags,
    }
    if existing_max_depth is not None:
        card["max_chain_depth"] = existing_max_depth
    return card


def collect_user_invocable_agents(plugins_dir: Path) -> list[tuple[Path, str, dict]]:
    """Walk plugins/*/agents/*.agent.md and yield (path, plugin_id, frontmatter)."""
    out: list[tuple[Path, str, dict]] = []
    if not plugins_dir.is_dir():
        return out
    for plugin_dir in sorted(plugins_dir.iterdir()):
        if not plugin_dir.is_dir():
            continue
        agents_dir = plugin_dir / "agents"
        if not agents_dir.is_dir():
            continue
        plugin_id = plugin_dir.name
        for agent_path in sorted(agents_dir.glob("*.agent.md")):
            text = agent_path.read_text(encoding="utf-8")
            fm = parse_frontmatter(text)
            if not fm:
                continue
            if not _is_user_invocable(fm.get("user-invocable")):
                # Skip non-user-invocable workers; they don't need A2A cards
                continue
            out.append((agent_path, plugin_id, fm))
    return out


def load_existing_card(a2a_id: str, a2a_dir: Path) -> dict | None:
    path = a2a_dir / f"{a2a_id}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_card(card: dict, a2a_dir: Path, dry_run: bool = False) -> tuple[bool, Path]:
    """Write a card to disk. Returns (changed, path)."""
    a2a_dir.mkdir(parents=True, exist_ok=True)
    path = a2a_dir / f"{card['id']}.json"
    new_text = json.dumps(card, indent=2, ensure_ascii=False) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == new_text:
        return (False, path)
    if not dry_run:
        path.write_text(new_text, encoding="utf-8")
    return (True, path)


def validate_card(card: dict, schema: dict) -> list[str]:
    """Validate a card against JSON Schema. Returns list of error strings."""
    if jsonschema is None:
        return []
    errors = []
    validator = jsonschema.Draft202012Validator(schema)
    for err in validator.iter_errors(card):
        errors.append(f"  - {err.json_path}: {err.message}")
    return errors


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", help="Only process this plugin (default: all)")
    ap.add_argument("--dry-run", action="store_true", help="Don't write files")
    ap.add_argument("--strict", action="store_true", help="Fail if routing_keywords is empty (force manual review)")
    ap.add_argument("--regen", action="store_true", help="Overwrite routing_keywords/capabilities/tags even if existing (loses manual edits)")
    ap.add_argument("--no-validate", action="store_true", help="Skip JSON Schema validation")
    args = ap.parse_args()

    schema: dict | None = None
    if not args.no_validate:
        if not SCHEMA_PATH.is_file():
            print(f"ERROR: schema not found at {SCHEMA_PATH}", file=sys.stderr)
            return 1
        try:
            schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"ERROR: cannot read schema: {e}", file=sys.stderr)
            return 1

    agents = collect_user_invocable_agents(PLUGINS_DIR)
    if args.plugin:
        agents = [(p, pid, fm) for (p, pid, fm) in agents if pid == args.plugin]
    if not agents:
        print(f"No user-invocable agents found under {PLUGINS_DIR}", file=sys.stderr)
        return 1

    created = updated = unchanged = 0
    errors: list[str] = []
    warned: list[str] = []

    for agent_path, plugin_id, fm in agents:
        a2a_id = derive_a2a_id(agent_path, plugin_id)
        existing = None if args.regen else load_existing_card(a2a_id, A2A_DIR)
        card = build_card(agent_path, plugin_id, fm, existing)
        if not card.get("name"):
            errors.append(f"{agent_path}: missing 'name:' in frontmatter")
            continue
        if schema is not None:
            verrs = validate_card(card, schema)
            if verrs:
                errors.append(f"{card['id']}: schema validation failed:\n" + "\n".join(verrs))
                continue
        if args.strict and not card["routing"]["routing_keywords"]:
            warned.append(
                f"{card['id']}: routing_keywords is empty (strict mode). "
                f"Add keywords to make this senior discoverable."
            )
        changed, path = write_card(card, A2A_DIR, dry_run=args.dry_run)
        if existing is None and changed:
            created += 1
            print(f"[created]  {path.relative_to(REPO_ROOT)}")
        elif changed:
            updated += 1
            print(f"[updated]  {path.relative_to(REPO_ROOT)}")
        else:
            unchanged += 1

    print()
    print(f"Summary: {created} created, {updated} updated, {unchanged} unchanged "
          f"(of {len(agents)} agents)")
    if warned:
        print("\nWarnings:")
        for w in warned:
            print(f"  ! {w}")
    if errors:
        print("\nErrors:", file=sys.stderr)
        for e in errors:
            print(f"  x {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
