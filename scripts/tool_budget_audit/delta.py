"""Delta mode: compare two snapshots, show ONLY the changes.

The main signal of the card (roadmap T2): absolute numbers describe a
state, deltas describe a decision. Matching keys: agents by repo path,
profiles by name, MCP servers by name. Unchanged entities collapse
into counters — the reports list changed/added/removed entities only.

Changed agents report per-field old→new (name, tool_profile,
description_words, inline_tool_segments, weight, flag); changed
profiles report grant-level added/removed lists plus the weight move —
"which grants grew" is the actionable question, not "how big is
everything".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import (AgentEntry, Inventory, ProfileEntry, ServerEntry,
                    ToolBudgetAuditError, UNITS)

AGENT_FIELDS = ("name", "tool_profile", "description_words",
                "inline_tool_segments", "weight", "flag")


@dataclass
class Delta:
    old_ref: dict
    new_ref: dict
    agents_added: list[AgentEntry] = field(default_factory=list)
    agents_removed: list[AgentEntry] = field(default_factory=list)
    agents_changed: list[dict] = field(default_factory=list)   # {path, fields}
    profiles_added: list[ProfileEntry] = field(default_factory=list)
    profiles_removed: list[ProfileEntry] = field(default_factory=list)
    profiles_changed: list[dict] = field(default_factory=list)  # {name, ...}
    servers_added: list[ServerEntry] = field(default_factory=list)
    servers_removed: list[ServerEntry] = field(default_factory=list)
    unchanged: dict = field(default_factory=dict)
    totals_old: dict = field(default_factory=dict)
    totals_new: dict = field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        return bool(self.agents_added or self.agents_removed
                    or self.agents_changed or self.profiles_added
                    or self.profiles_removed or self.profiles_changed
                    or self.servers_added or self.servers_removed)

    def change_count(self) -> int:
        return (len(self.agents_added) + len(self.agents_removed)
                + len(self.agents_changed) + len(self.profiles_added)
                + len(self.profiles_removed) + len(self.profiles_changed)
                + len(self.servers_added) + len(self.servers_removed))

    def totals_delta(self) -> dict:
        """Only the totals keys that actually moved, {key: {old, new}}."""
        moved = {}
        for key in sorted(set(self.totals_old) | set(self.totals_new)):
            old, new = self.totals_old.get(key), self.totals_new.get(key)
            if old != new:
                moved[key] = {"old": old, "new": new}
        return moved

    def as_dict(self) -> dict:
        return {
            "tool": "tool_budget_audit",
            "mode": "delta",
            "units": UNITS,
            "old": self.old_ref,
            "new": self.new_ref,
            "changes": {
                "agents": {
                    "added": [a.as_dict() for a in self.agents_added],
                    "removed": [a.as_dict() for a in self.agents_removed],
                    "changed": self.agents_changed,
                },
                "profiles": {
                    "added": [p.as_dict() for p in self.profiles_added],
                    "removed": [p.as_dict() for p in self.profiles_removed],
                    "changed": self.profiles_changed,
                },
                "servers": {
                    "added": [s.as_dict() for s in self.servers_added],
                    "removed": [s.as_dict() for s in self.servers_removed],
                },
            },
            "unchanged": dict(self.unchanged),
            "totals": {
                "old": self.totals_old,
                "new": self.totals_new,
                "moved": self.totals_delta(),
            },
            "has_changes": self.has_changes,
        }


def _ref(inv: Inventory) -> dict:
    return {"created_at": inv.created_at, "commit": inv.commit,
            "root": inv.root}


def _agent_field_deltas(old: AgentEntry, new: AgentEntry) -> dict:
    fields: dict = {}
    pairs = {
        "name": (old.name, new.name),
        "tool_profile": (old.profile, new.profile),
        "description_words": (old.description_words, new.description_words),
        "inline_tool_segments": (old.inline_tool_segments,
                                 new.inline_tool_segments),
        "weight": (old.weight, new.weight),
        "flag": (old.flag, new.flag),
    }
    for key, (a, b) in pairs.items():
        if a != b:
            fields[key] = {"old": a, "new": b}
    return fields


def _profile_change(old: ProfileEntry, new: ProfileEntry) -> dict:
    old_grants, new_grants = set(old.grants), set(new.grants)
    return {
        "name": new.name,
        "grants_added": [g for g in new.grants if g not in old_grants],
        "grants_removed": [g for g in old.grants if g not in new_grants],
        "weight": {"old": old.weight, "new": new.weight},
        "tool_segments": {"old": old.tool_segments, "new": new.tool_segments},
        "flag": {"old": old.flag, "new": new.flag},
    }


def compare(old: Inventory, new: Inventory) -> Delta:
    """Delta-only comparison; raises on schema mismatch (fail-closed —
    a delta over snapshots of different units/versions is meaningless)."""
    for label, inv in (("old", old), ("new", new)):
        if not isinstance(inv, Inventory):
            raise ToolBudgetAuditError(f"{label} snapshot is not an Inventory")
    old_agents = {a.path: a for a in old.agents}
    new_agents = {a.path: a for a in new.agents}
    old_profiles = {p.name: p for p in old.profiles}
    new_profiles = {p.name: p for p in new.profiles}
    old_servers = {s.name: s for s in old.servers}
    new_servers = {s.name: s for s in new.servers}

    delta = Delta(old_ref=_ref(old), new_ref=_ref(new))
    delta.agents_added = [new_agents[k] for k in sorted(set(new_agents) - set(old_agents))]
    delta.agents_removed = [old_agents[k] for k in sorted(set(old_agents) - set(new_agents))]
    for path in sorted(set(old_agents) & set(new_agents)):
        fields = _agent_field_deltas(old_agents[path], new_agents[path])
        if fields:
            delta.agents_changed.append({"path": path, "fields": fields})

    delta.profiles_added = [new_profiles[k] for k in sorted(set(new_profiles) - set(old_profiles))]
    delta.profiles_removed = [old_profiles[k] for k in sorted(set(old_profiles) - set(new_profiles))]
    for name in sorted(set(old_profiles) & set(new_profiles)):
        if old_profiles[name] != new_profiles[name]:
            delta.profiles_changed.append(
                _profile_change(old_profiles[name], new_profiles[name]))

    delta.servers_added = [new_servers[k] for k in sorted(set(new_servers) - set(old_servers))]
    delta.servers_removed = [old_servers[k] for k in sorted(set(old_servers) - set(new_servers))]

    delta.unchanged = {
        "agents": len(set(old_agents) & set(new_agents))
                  - len(delta.agents_changed),
        "profiles": len(set(old_profiles) & set(new_profiles))
                    - len(delta.profiles_changed),
        "servers": len(set(old_servers) & set(new_servers)),
    }
    delta.totals_old = old.totals
    delta.totals_new = new.totals
    return delta
