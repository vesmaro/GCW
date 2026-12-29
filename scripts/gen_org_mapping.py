#!/usr/bin/env python3
"""gen_org_mapping.py — the org mapping-table generator (CR-088 mechanism leg).

Machine source: ``org-structure.yaml`` (duties -> grants, groups, roles).
This script (a) validates the executability contract against
``tool-profiles.yaml`` and the agent frontmatter, (b) renders the
org-role <-> session-level <-> runtime <-> profile <-> duties mapping
table, and (c) writes it as a marker-bounded managed block into the
instruction ``agent-org-structure`` — both the canonical source under
``.github/instructions/`` and the root hub mirror under ``instructions/``
(the root copy stays a byte copy per build_hub_sections doctrine).

The managed block is generated, never hand-maintained (ADR-0040
doctrine; marker convention precedents ``cascade-fullproject:rules-begin``).
The human prose of the instruction explains WHY; this table states WHAT —
prose contradicting the block is a bug fixed in ``org-structure.yaml``.

Usage:
  python3 scripts/gen_org_mapping.py            # build: fill the blocks
  python3 scripts/gen_org_mapping.py --check    # verify only, no writes

Exit codes: 0 = green; 1 = drift (block stale) or a validation FAIL; 2 =
usage/configuration error (missing source file, unloadable YAML).
Determinism: sorted everywhere, no timestamps — two runs over the same
tree render byte-identical blocks.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # dev dependency, same doctrine as gen_profile_matrix
    print("yaml module missing — install the dev requirements", file=sys.stderr)
    sys.exit(2)

ROOT = Path(__file__).resolve().parents[1]
ORG_FILE = ROOT / "org-structure.yaml"
PROFILES_FILE = ROOT / "tool-profiles.yaml"
INSTRUCTION_TARGETS = (
    ROOT / ".github" / "instructions" / "agent-org-structure.instructions.md",
    ROOT / "instructions" / "agent-org-structure.instructions.md",
)

MARKER_BEGIN = "<!-- agent-org-structure:mapping-begin -->"
MARKER_END = "<!-- agent-org-structure:mapping-end -->"


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that REJECTS duplicate mapping keys (QA-P2-2).

    Plain safe_load collapses duplicates (last key silently wins) — a
    duplicated `duties:` entry would make the machine source of CR-088
    lie without a sound. Duplicate keys raise instead.
    """


def _construct_mapping_no_dupes(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.YAMLError(
                f"duplicate key '{key}' at line {key_node.start_mark.line + 1}"
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping_no_dupes
)


def strict_load_text(text: str) -> dict:
    """Parse YAML text with the strict loader (raises yaml.YAMLError)."""
    return yaml.load(text, Loader=_StrictLoader)


def load_yaml(path: Path) -> dict:
    if not path.exists():
        print(f"missing source file: {path}", file=sys.stderr)
        sys.exit(2)
    try:
        data = strict_load_text(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        print(f"cannot parse {path}: {exc}", file=sys.stderr)
        sys.exit(2)
    if not isinstance(data, dict):
        print(f"{path}: expected a mapping at top level", file=sys.stderr)
        sys.exit(2)
    return data


def parse_frontmatter(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    end = text.find("---", 3)
    if end == -1:
        return None
    try:
        return yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return None


def load_profiles() -> dict[str, list[str]]:
    data = load_yaml(PROFILES_FILE)
    profiles = {}
    for name, cfg in (data.get("profiles") or {}).items():
        tools = cfg.get("tools", []) if isinstance(cfg, dict) else cfg
        profiles[name] = list(tools or [])
    return profiles


def agent_body(role: dict) -> Path | None:
    return ROOT / "plugins" / role["plugin"] / "agents" / f"{role['agent']}.agent.md"


def render_duty_cell(role: dict, duties: dict[str, list[str]]) -> str:
    parts = []
    for duty in role.get("duties", []):
        grants = duties.get(duty)
        if grants is None:
            parts.append(f"{duty}?")
        elif duty == "memory":
            parts.append("memory(5 vesma singles)")
        else:
            parts.append(f"{duty}({','.join(grants)})")
    return "; ".join(parts)


def group_of(role: dict, groups: list[dict]) -> str:
    """Group column: all lead groups (interim-marked), membership groups,
    else a role-level group_label override (shared posts), else '-'."""
    rid = role["id"]
    leads = [
        g["name"] + " (lead, interim)" if g.get("interim") else g["name"] + " (lead)"
        for g in groups
        if g.get("leader") == rid
    ]
    if leads:
        return ", ".join(sorted(leads))
    member = sorted(g["name"] for g in groups if rid in (g.get("members") or []))
    if member:
        return ", ".join(member)
    if role.get("group_label"):
        return role["group_label"]
    return "-"


def render_table(org: dict) -> list[str]:
    duties = org.get("duties") or {}
    groups = org.get("groups") or []
    header = (
        "| Org role | Agent (runtime handle) | Group | Division "
        "| Session levels | Runtime kind | Tool profile | Duties -> grants |"
    )
    sep = "|---|---|---|---|---|---|---|---|"
    rows = [header, sep]
    for role in sorted(org.get("roles") or [], key=lambda r: r["id"]):
        rows.append(
            "| {id} | `{agent}` | {group} | {division} | {levels} | {kinds} "
            "| {profile} | {duties} |".format(
                id=role["id"],
                agent=role["agent"],
                group=group_of(role, groups),
                division=role.get("division", "-"),
                levels=",".join(role.get("session_levels") or []),
                kinds=", ".join(role.get("runtime_kind") or []),
                profile=role.get("tool_profile", "-"),
                duties=render_duty_cell(role, duties),
            )
        )
    note = (
        "<!-- generated by scripts/gen_org_mapping.py from org-structure.yaml "
        "— DO NOT EDIT between markers -->"
    )
    return rows + ["", note]


def render_block(org: dict) -> str:
    return "\n".join(render_table(org))


def validate(org: dict, profiles: dict[str, list[str]]) -> list[str]:
    """Executability contract: duties are legal only with the grants behind them."""
    errors: list[str] = []
    duties = org.get("duties") or {}
    known_duties = set(duties)
    for duty, grants in duties.items():
        if not grants:
            # an empty grant list would make duties⊆grants vacuously true —
            # a duty without required grants is a dead clause, never a pass
            errors.append(f"duties: '{duty}' has empty required grants")
    group_roles: set[str] = set()
    member_no_dispatch = {}
    role_ids = {r["id"] for r in org.get("roles") or []}
    for g in org.get("groups") or []:
        if g.get("leader"):
            group_roles.add(g["leader"])
            if g["leader"] not in role_ids:
                errors.append(f"groups: leader '{g['leader']}' of '{g['name']}' is not a role")
        for m in g.get("members") or []:
            member_no_dispatch[m] = g.get("name", "?")
            if m not in role_ids:
                errors.append(f"groups: member '{m}' of '{g['name']}' is not a role")
        for b in g.get("borrowed") or []:
            if b.get("role") not in role_ids:
                errors.append(f"groups: borrowed '{b.get('role')}' of '{g['name']}' is not a role")
    for role in org.get("roles") or []:
        rid = role["id"]
        tp_name = role.get("tool_profile")
        tp = profiles.get(tp_name or "")
        if tp is None:
            errors.append(f"{rid}: tool_profile '{tp_name}' not in tool-profiles.yaml")
            continue
        for duty in role.get("duties") or []:
            if duty not in known_duties:
                errors.append(f"{rid}: unknown duty '{duty}' (not in duties:)")
                continue
            missing = [t for t in duties[duty] if t not in tp]
            if missing:
                errors.append(
                    f"{rid}: duty '{duty}' lacks grants {missing} in profile '{tp_name}'"
                )
        if rid in group_roles and "dispatch" not in (role.get("duties") or []):
            errors.append(f"{rid}: group leader without the dispatch duty")
        if rid in member_no_dispatch and "dispatch" in (role.get("duties") or []):
            errors.append(
                f"{rid}: leaf of group '{member_no_dispatch[rid]}' must NOT carry dispatch"
            )
        body = agent_body(role)
        if body is None or not body.exists():
            errors.append(f"{rid}: agent body not found: plugins/{role.get('plugin')}/agents/")
            continue
        fm = parse_frontmatter(body) or {}
        if fm.get("tool_profile") != tp_name:
            errors.append(
                f"{rid}: org-structure tool_profile '{tp_name}' != body frontmatter "
                f"'{fm.get('tool_profile')}' ({body.name})"
            )
        if role.get("user_invocable") is not None:
            if bool(fm.get("user-invocable", True)) != bool(role["user_invocable"]):
                errors.append(f"{rid}: user-invocable mismatch against the body frontmatter")
    return errors


def replace_block(text: str, block: str) -> str:
    pattern = re.compile(
        re.escape(MARKER_BEGIN) + r".*?" + re.escape(MARKER_END), re.DOTALL
    )
    if not pattern.search(text):
        raise LookupError("markers not found")
    return pattern.sub(
        lambda m: f"{MARKER_BEGIN}\n\n{block}\n\n{MARKER_END}", text
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only, no writes")
    ap.add_argument("--root", type=Path, default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    org = load_yaml(ORG_FILE)
    profiles = load_profiles()

    failures = validate(org, profiles)
    block = render_block(org)

    changed = 0
    for target in INSTRUCTION_TARGETS:
        if not target.exists():
            failures.append(f"target instruction missing: {target}")
            continue
        text = target.read_text(encoding="utf-8")
        if MARKER_BEGIN not in text or MARKER_END not in text:
            failures.append(f"managed-block markers missing in {target.name}")
            continue
        current = re.search(
            re.escape(MARKER_BEGIN) + r"\n\n(.*?)\n\n" + re.escape(MARKER_END),
            text,
            re.DOTALL,
        )
        if current is None or current.group(1) != block:
            if args.check:
                failures.append(f"managed block stale in {target.name}")
            else:
                target.write_text(replace_block(text, block), encoding="utf-8")
                changed += 1

    if failures:
        for f in failures:
            print(f"FAIL  {f}", file=sys.stderr)
        return 1
    if args.check:
        print(f"OK  org mapping block fresh in {len(INSTRUCTION_TARGETS)} targets; "
              f"{len(org.get('roles') or [])} roles executable")
        return 0
    print(f"OK  org mapping block written ({changed} file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
