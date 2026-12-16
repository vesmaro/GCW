"""Report renderers: JSON, Markdown, human text.

Every human renderer carries the unit label ``words×1.3`` verbatim and
NEVER a token conversion (contract: the heuristic is a relative scale
only). Reports carry names, paths, counters and weights — no file
contents — so they are secret-free by construction (the surface files
contain no secrets to begin with: agent frontmatter, grant names,
server names).
"""
from __future__ import annotations

import json
from typing import Optional

from .budget import BudgetSpec, Verdict
from .delta import Delta
from .model import UNITS, Inventory
from .usage import UsageBlock


# ── inventory ────────────────────────────────────────────────────────────
def inventory_json(inventory: Inventory,
                   usage: Optional[UsageBlock]) -> str:
    payload = inventory.as_dict()
    if usage is not None:
        payload["usage_mapping"] = usage.as_dict()
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _top(entries, key, n):
    ranked = sorted(entries, key=lambda e: (-getattr(e, key), _name_of(e)))
    return ranked[:n]


def _name_of(entry):
    return getattr(entry, "name", None) or getattr(entry, "path", "")


def inventory_markdown(inventory: Inventory,
                       usage: Optional[UsageBlock]) -> str:
    t = inventory.totals
    out = ["# tool_budget_audit inventory", ""]
    out.append(f"- root: `{inventory.root}`")
    out.append(f"- commit: `{inventory.commit or 'n/a'}`")
    out.append(f"- created: {inventory.created_at}")
    out.append(f"- units: **{UNITS}** (relative scale — not tokens)")
    out.append(f"- state_digest: `{inventory.state_digest()}`")
    out.append("")
    out.append("## Totals")
    out.append("")
    out.append("| metric | value |")
    out.append("|---|---|")
    for key in sorted(t):
        if key != "units":
            out.append(f"| {key} | {t[key]} |")
    out.append("")
    out.append("## Profiles (all)")
    out.append("")
    out.append("| profile | grants | weight (words×1.3) | flag |")
    out.append("|---|---|---|---|")
    for p in sorted(inventory.profiles, key=lambda x: x.name):
        out.append(f"| {p.name} | {len(p.grants)} | {p.weight} "
                   f"| {p.flag or ''} |")
    out.append("")
    out.append("## Heaviest agents (top 10)")
    out.append("")
    out.append("| agent | tool_profile | weight (words×1.3) | flag |")
    out.append("|---|---|---|---|")
    for a in _top(inventory.agents, "weight", 10):
        profile = a.profile or ""
        out.append(f"| `{a.path}` | {profile} | {a.weight} "
                   f"| {a.flag or ''} |")
    out.append("")
    out.append("## MCP servers")
    out.append("")
    if inventory.servers:
        out.append("| server | kind |")
        out.append("|---|---|")
        for s in inventory.servers:
            out.append(f"| {s.name} | {s.kind} |")
    else:
        out.append("None declared.")
    out.append("")
    out.append("MCP note: mcp.json declares servers, not tool inventories — "
               "per-server tool counts are runtime-known and out of scope "
               "for this snapshot.")
    if usage is not None:
        out.append("")
        out.append("## Coarse usage mapping (vesma usage_report)")
        out.append("")
        out.append(f"- source: `{usage.source}`")
        out.append(f"- sessions: {usage.sessions}")
        out.append(f"- tokens_in total: {usage.tokens_in_total}")
        out.append(f"- tokens_out total: {usage.tokens_out_total}")
        if usage.skipped_entries:
            out.append(f"- skipped entries: {usage.skipped_entries}")
        out.append(f"- methodology: {usage.as_dict()['methodology']}")
    out.append("")
    return "\n".join(out)


def inventory_text(inventory: Inventory,
                   usage: Optional[UsageBlock]) -> str:
    t = inventory.totals
    commit = (inventory.commit or "nogit")[:12]
    lines = [
        f"tool_budget_audit: inventory root={inventory.root} commit={commit} "
        f"units={UNITS}",
        f"tool_budget_audit: agents={t['agents_count']} "
        f"weight={t['agents_weight']} heavy={t['heavy_agents']} | "
        f"profiles={t['profiles_count']} weight={t['profiles_weight']} "
        f"heavy={t['heavy_profiles']} | grants={t['grants_total']} "
        f"(unique {t['grants_unique']}) | mcp_servers={t['mcp_servers']}",
        f"tool_budget_audit: surface_weight={t['surface_weight']} "
        f"units={UNITS} (relative scale, not tokens)",
    ]
    heavy = [p for p in inventory.profiles if p.flag == "heavy"]
    if heavy:
        joined = ", ".join(f"{p.name} {p.weight}" for p in
                           sorted(heavy, key=lambda x: -x.weight))
        lines.append(f"tool_budget_audit: heavy profiles (≥2× median): {joined}")
    if usage is not None:
        lines.append(
            f"tool_budget_audit: usage mapping (coarse): sessions={usage.sessions} "
            f"tokens_in={usage.tokens_in_total} tokens_out={usage.tokens_out_total} "
            f"skipped={usage.skipped_entries} — different measurement bases, "
            "juxtaposition only")
    return "\n".join(lines)


# ── delta ────────────────────────────────────────────────────────────────
def delta_json(delta: Delta) -> str:
    return json.dumps(delta.as_dict(), ensure_ascii=False, indent=2,
                      sort_keys=True)


def delta_markdown(delta: Delta) -> str:
    out = ["# tool_budget_audit delta", ""]
    out.append(f"- old: {ref_line_str(delta.old_ref)}")
    out.append(f"- new: {ref_line_str(delta.new_ref)}")
    out.append(f"- units: **{UNITS}** (relative scale — not tokens)")
    out.append(f"- unchanged: agents {delta.unchanged.get('agents', 0)}, "
               f"profiles {delta.unchanged.get('profiles', 0)}, "
               f"servers {delta.unchanged.get('servers', 0)}")
    out.append("")
    if not delta.has_changes:
        out.append("No changes.")
        out.append("")
        return "\n".join(out)

    if delta.agents_added or delta.agents_removed or delta.agents_changed:
        out.append("## Agents (changed only)")
        out.append("")
        for a in delta.agents_added:
            out.append(f"- ADDED `{a.path}` ({a.name}, weight {a.weight})")
        for a in delta.agents_removed:
            out.append(f"- REMOVED `{a.path}` ({a.name}, weight {a.weight})")
        for c in delta.agents_changed:
            fields = "; ".join(f"{k} {v['old']}→{v['new']}"
                               for k, v in c["fields"].items())
            out.append(f"- CHANGED `{c['path']}`: {fields}")
        out.append("")
    if delta.profiles_added or delta.profiles_removed or delta.profiles_changed:
        out.append("## Profiles (changed only)")
        out.append("")
        for p in delta.profiles_added:
            out.append(f"- ADDED {p.name} ({len(p.grants)} grants, "
                       f"weight {p.weight})")
        for p in delta.profiles_removed:
            out.append(f"- REMOVED {p.name} ({len(p.grants)} grants, "
                       f"weight {p.weight})")
        for c in delta.profiles_changed:
            parts = []
            if c["grants_added"]:
                parts.append("grants + " + ", ".join(c["grants_added"]))
            if c["grants_removed"]:
                parts.append("grants − " + ", ".join(c["grants_removed"]))
            parts.append(f"weight {c['weight']['old']}→{c['weight']['new']}")
            if c["flag"]["old"] != c["flag"]["new"]:
                parts.append(f"flag {c['flag']['old']}→{c['flag']['new']}")
            out.append(f"- CHANGED {c['name']}: " + "; ".join(parts))
        out.append("")
    if delta.servers_added or delta.servers_removed:
        out.append("## MCP servers (changed only)")
        out.append("")
        for s in delta.servers_added:
            out.append(f"- ADDED {s.name} ({s.kind})")
        for s in delta.servers_removed:
            out.append(f"- REMOVED {s.name} ({s.kind})")
        out.append("")
    moved = delta.totals_delta()
    if moved:
        out.append("## Totals (moved keys only)")
        out.append("")
        out.append("| metric | old | new |")
        out.append("|---|---|---|")
        for key in sorted(moved):
            out.append(f"| {key} | {moved[key]['old']} "
                       f"| {moved[key]['new']} |")
        out.append("")
    return "\n".join(out)


def ref_line_str(ref: dict) -> str:
    commit = (ref.get("commit") or "nogit")
    return f"{ref.get('created_at', 'n/a')} ({str(commit)[:12]}, {ref.get('root', '?')})"


def delta_text(delta: Delta) -> str:
    lines = [
        f"tool_budget_audit: delta old={ref_line_str(delta.old_ref)} "
        f"new={ref_line_str(delta.new_ref)} units={UNITS}",
        f"tool_budget_audit: unchanged agents={delta.unchanged.get('agents', 0)} "
        f"profiles={delta.unchanged.get('profiles', 0)} "
        f"servers={delta.unchanged.get('servers', 0)}",
    ]
    if not delta.has_changes:
        lines.append("tool_budget_audit: result: no changes")
        return "\n".join(lines)
    for a in delta.agents_added:
        lines.append(f"tool_budget_audit: AGENT added {a.path} "
                     f"weight={a.weight}")
    for a in delta.agents_removed:
        lines.append(f"tool_budget_audit: AGENT removed {a.path} "
                     f"weight={a.weight}")
    for c in delta.agents_changed:
        fields = "; ".join(f"{k} {v['old']}→{v['new']}"
                           for k, v in c["fields"].items())
        lines.append(f"tool_budget_audit: AGENT changed {c['path']}: {fields}")
    for p in delta.profiles_added:
        lines.append(f"tool_budget_audit: PROFILE added {p.name} "
                     f"grants={len(p.grants)} weight={p.weight}")
    for p in delta.profiles_removed:
        lines.append(f"tool_budget_audit: PROFILE removed {p.name} "
                     f"grants={len(p.grants)} weight={p.weight}")
    for c in delta.profiles_changed:
        parts = []
        if c["grants_added"]:
            parts.append("+ " + ",".join(c["grants_added"]))
        if c["grants_removed"]:
            parts.append("− " + ",".join(c["grants_removed"]))
        parts.append(f"weight {c['weight']['old']}→{c['weight']['new']}")
        lines.append(f"tool_budget_audit: PROFILE changed {c['name']}: "
                     + "; ".join(parts))
    for s in delta.servers_added:
        lines.append(f"tool_budget_audit: MCP added {s.name} ({s.kind})")
    for s in delta.servers_removed:
        lines.append(f"tool_budget_audit: MCP removed {s.name} ({s.kind})")
    moved = delta.totals_delta()
    if moved:
        joined = ", ".join(f"{k} {v['old']}→{v['new']}"
                           for k, v in sorted(moved.items()))
        lines.append(f"tool_budget_audit: totals moved: {joined}")
    lines.append(f"tool_budget_audit: result: {delta.change_count()} change(s)")
    return "\n".join(lines)


# ── check ────────────────────────────────────────────────────────────────
def check_json(verdicts: list[Verdict], budget: BudgetSpec,
               inventory: Inventory) -> str:
    payload = {
        "tool": "tool_budget_audit",
        "mode": "check",
        "units": UNITS,
        "root": inventory.root,
        "commit": inventory.commit,
        "budget": budget.as_dict(),
        "verdicts": [v.as_dict() for v in verdicts],
        "exit_code": _check_exit(verdicts),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _check_exit(verdicts: list[Verdict]) -> int:
    from .budget import exit_code_for
    return exit_code_for(verdicts)


def check_markdown(verdicts: list[Verdict], budget: BudgetSpec,
                   inventory: Inventory) -> str:
    out = ["# tool_budget_audit check", ""]
    out.append(f"- root: `{inventory.root}`")
    out.append(f"- commit: `{inventory.commit or 'n/a'}`")
    out.append(f"- units: **{UNITS}** (relative scale — not tokens)")
    out.append(f"- caps derived from: {budget.derived_from or 'n/a'} "
               f"(warning {budget.warning_at_pct}% of cap, "
               f"critical {budget.critical_at_pct}% of cap)")
    out.append("")
    out.append("| profile | weight (words×1.3) | cap | % of cap | state |")
    out.append("|---|---|---|---|---|")
    for v in verdicts:
        pct = f"{v.pct_of_cap}" if v.pct_of_cap is not None else "n/a"
        flag = " [bloated]" if v.bloated else ""
        out.append(f"| {v.profile} | {v.weight} | {v.cap} | {pct} "
                   f"| {v.state}{flag} |")
    out.append("")
    out.append(_verdict_line(verdicts))
    out.append("")
    return "\n".join(out)


def check_text(verdicts: list[Verdict], budget: BudgetSpec,
               inventory: Inventory) -> str:
    commit = (inventory.commit or "nogit")[:12]
    lines = [
        f"tool_budget_audit: check root={inventory.root} commit={commit} "
        f"units={UNITS} warning_at={budget.warning_at_pct}% "
        f"critical_at={budget.critical_at_pct}% of cap",
    ]
    for v in verdicts:
        suffix = " bloated" if v.bloated else ""
        pct = f"{v.pct_of_cap}%" if v.pct_of_cap is not None else "n/a"
        lines.append(f"tool_budget_audit: {v.state.upper():9s} {v.profile} "
                     f"weight={v.weight} cap={v.cap} ({pct} of cap){suffix}")
    lines.append(_verdict_line(verdicts))
    return "\n".join(lines)


def _verdict_line(verdicts: list[Verdict]) -> str:
    counts = {s: sum(1 for v in verdicts if v.state == s)
              for s in ("ok", "warning", "critical", "stale_cap")}
    if counts["critical"]:
        return (f"tool_budget_audit: result: OVER BUDGET — "
                f"{counts['critical']} critical (bloated), "
                f"{counts['warning']} warning, {counts['stale_cap']} stale cap")
    if counts["warning"] or counts["stale_cap"]:
        return (f"tool_budget_audit: result: over budget (warning) — "
                f"{counts['warning']} warning, {counts['stale_cap']} stale cap")
    return (f"tool_budget_audit: result: within caps — "
            f"{counts['ok']} profile(s) ok")
