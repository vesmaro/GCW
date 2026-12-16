"""Core value types for tool_budget_audit: units, weights, inventory.

Contract anchors (ECC roadmap 2026-12-10 §3.2, card ECC/F0/S2; borrowing
list «З2», archcommittee 2026-12-05):

* the words×1.3 heuristic is a RELATIVE scale only — reports label the
  unit ``words×1.3`` and never convert it into absolute tokens: a
  tokenizer-dependent conversion would fake precision the heuristic
  does not have;
* the main signal is the DELTA between snapshots, not absolute numbers;
  every weight is reproducible (two runs over one tree produce
  identical counters — pinned by tests);
* ``heavy`` is a distribution-relative flag (weight ≥ 2× the median of
  the same kind), not a verdict; the cap gate lives in budget.py,
  where over-cap is ``warning`` and over critical-cap is ``bloated``;
* inventories never carry file contents — names, paths, counters and
  weights only, so a snapshot is always secret-free by construction.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from typing import Optional

#: Snapshot schema version (bumped on any incompatible shape change).
SNAPSHOT_VERSION = 1

#: The unit label every human report must carry verbatim. NEVER convert
#: to absolute tokens (contract: relative scale only).
UNITS = "words×1.3"

#: The single multiplier of the relative scale.
SCALE_FACTOR = 1.3

#: A profile/agent is ``heavy`` when its weight ≥ this × the median
#: weight of its own kind (profiles vs agents — separate medians).
HEAVY_MEDIAN_FACTOR = 2.0

#: Prose (descriptions) splits on whitespace; tool grants split on
#: identifier separators. Both then pay SCALE_FACTOR per unit.
_PROSE_SPLIT = re.compile(r"\s+")
_IDENT_SPLIT = re.compile(r"[\s/_.\-]+")

#: The closed set of heavy-flag values an entry may carry.
FLAGS = ("heavy",)


class ToolBudgetAuditError(Exception):
    """Operational error (bad target, corrupt snapshot, malformed
    budget block, CLI misuse). Never carries scanned file text — the
    CLI boundary maps it to exit code 3."""


def sha16(text: str) -> str:
    """First 16 hex chars of sha256 — integrity without readability."""
    import hashlib
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


def prose_words(text: str) -> int:
    """Whitespace-delimited word count of a prose field (description)."""
    return len([w for w in _PROSE_SPLIT.split(text) if w])


def ident_segments(text: str) -> int:
    """Identifier segment count of a tool grant
    (``vesma/vesma_search_graph`` → 4; ``read`` → 1)."""
    return len([p for p in _IDENT_SPLIT.split(text) if p])


def weight_of(words: int, segments: int) -> float:
    """The relative weight in ``words×1.3`` units — integers first,
    one rounding at the edge (deterministic across runs/platforms)."""
    return round((words + segments) * SCALE_FACTOR, 1)


def heavy_flags(weights: list[float]) -> list[bool]:
    """``heavy`` = weight ≥ HEAVY_MEDIAN_FACTOR × median (same kind only).

    The threshold is rounded to one decimal before comparing — weights
    carry one decimal themselves, and an unrounded float threshold
    would let a weight sitting exactly on the 2×median line flicker
    with binary noise (a reproducibility hazard for the T1 invariant).

    An empty list has no median — no flags. A list of one entry is not
    heavier than its own median — no flags.
    """
    if len(weights) < 2:
        return [False] * len(weights)
    median = statistics.median(weights)
    if median <= 0:
        return [False] * len(weights)
    threshold = round(HEAVY_MEDIAN_FACTOR * median, 1)
    return [w >= threshold for w in weights]


@dataclass(frozen=True)
class AgentEntry:
    """One agent's declaration weight (frontmatter description + any
    inline tools). Profile grants are counted ONCE, on the profile
    entry — an agent referencing ``tool_profile:`` adds no grant weight
    here (no double counting)."""

    path: str                       # repo-relative, forward slashes
    name: str                       # frontmatter name or path stem
    profile: Optional[str]          # tool_profile reference, when declared
    description_words: int
    inline_tool_segments: int
    flag: Optional[str] = None      # "heavy" | None (set by build_inventory)

    @property
    def weight(self) -> float:
        return weight_of(self.description_words, self.inline_tool_segments)

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "name": self.name,
            "profile": self.profile,
            "description_words": self.description_words,
            "inline_tool_segments": self.inline_tool_segments,
            "weight": self.weight,
            "flag": self.flag,
        }

    @staticmethod
    def from_dict(doc: dict) -> "AgentEntry":
        return AgentEntry(
            path=_req_str(doc, "path"),
            name=_req_str(doc, "name"),
            profile=doc.get("profile"),
            description_words=_req_int(doc, "description_words"),
            inline_tool_segments=_req_int(doc, "inline_tool_segments"),
            flag=_req_flag(doc),
        )


@dataclass(frozen=True)
class ProfileEntry:
    """One tool-profile's grant surface (tool-profiles.yaml)."""

    name: str
    grants: tuple[str, ...]
    tool_segments: int              # Σ ident_segments over grants
    flag: Optional[str] = None

    @property
    def weight(self) -> float:
        return weight_of(0, self.tool_segments)

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "grants": list(self.grants),
            "grant_count": len(self.grants),
            "tool_segments": self.tool_segments,
            "weight": self.weight,
            "flag": self.flag,
        }

    @staticmethod
    def from_dict(doc: dict) -> "ProfileEntry":
        grants = doc.get("grants")
        if not isinstance(grants, list) or not all(isinstance(g, str) for g in grants):
            raise ToolBudgetAuditError(
                f"snapshot profile entry with malformed grants: {doc.get('name')!r}")
        segments = doc.get("tool_segments")
        recomputed = sum(ident_segments(g) for g in grants)
        if segments != recomputed:
            raise ToolBudgetAuditError(
                f"snapshot integrity: tool_segments mismatch for profile "
                f"{doc.get('name')!r} ({segments} declared, {recomputed} derived)")
        return ProfileEntry(
            name=_req_str(doc, "name"),
            grants=tuple(grants),
            tool_segments=segments,
            flag=_req_flag(doc),
        )


@dataclass(frozen=True)
class ServerEntry:
    """One mcp.json server declaration. mcp.json names SERVERS, not
    tool inventories — per-server tool counts are runtime-known and
    deliberately absent (honest limitation, documented in README)."""

    name: str
    kind: str                       # "command" | "http" | "stdio" | ...

    def as_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind}

    @staticmethod
    def from_dict(doc: dict) -> "ServerEntry":
        return ServerEntry(name=_req_str(doc, "name"), kind=_req_str(doc, "kind"))


@dataclass(frozen=True)
class Inventory:
    """A full tool-declaration inventory of one tree at one moment."""

    created_at: str
    commit: Optional[str]
    root: str
    agents: tuple[AgentEntry, ...]
    profiles: tuple[ProfileEntry, ...]
    servers: tuple[ServerEntry, ...]

    @property
    def totals(self) -> dict:
        agent_weights = [a.weight for a in self.agents]
        profile_weights = [p.weight for p in self.profiles]
        grants = [g for p in self.profiles for g in p.grants]
        return {
            "units": UNITS,
            "agents_count": len(self.agents),
            "agents_weight": round(sum(agent_weights), 1),
            "heavy_agents": sum(1 for a in self.agents if a.flag == "heavy"),
            "profiles_count": len(self.profiles),
            "profiles_weight": round(sum(profile_weights), 1),
            "heavy_profiles": sum(1 for p in self.profiles if p.flag == "heavy"),
            "grants_total": len(grants),
            "grants_unique": len(set(grants)),
            "mcp_servers": len(self.servers),
            "surface_weight": round(sum(agent_weights) + sum(profile_weights), 1),
        }

    def profile_names(self) -> frozenset[str]:
        return frozenset(p.name for p in self.profiles)

    def canonical_payload(self) -> dict:
        """Everything the state_digest covers — volatile metadata
        (created_at) excluded, machine identity (root) excluded so a
        snapshot stays verifiable across checkouts."""
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "commit": self.commit,
            "agents": [a.as_dict() for a in self.agents],
            "profiles": [p.as_dict() for p in self.profiles],
            "servers": [s.as_dict() for s in self.servers],
            "totals": self.totals,
        }

    def state_digest(self) -> str:
        return sha16(json_dumps(self.canonical_payload()))

    def as_dict(self) -> dict:
        return {
            "tool": "tool_budget_audit",
            "snapshot_version": SNAPSHOT_VERSION,
            "units": UNITS,
            "created_at": self.created_at,
            "commit": self.commit,
            "root": self.root,
            "inventory": {
                "agents": [a.as_dict() for a in self.agents],
                "profiles": [p.as_dict() for p in self.profiles],
                "servers": [s.as_dict() for s in self.servers],
            },
            "totals": self.totals,
            "state_digest": self.state_digest(),
        }

    @staticmethod
    def from_dict(doc: dict) -> "Inventory":
        if not isinstance(doc, dict):
            raise ToolBudgetAuditError("snapshot is not a JSON object")
        if doc.get("tool") != "tool_budget_audit":
            raise ToolBudgetAuditError("snapshot was not produced by tool_budget_audit")
        if doc.get("snapshot_version") != SNAPSHOT_VERSION:
            raise ToolBudgetAuditError(
                f"snapshot unsupported version: {doc.get('snapshot_version')!r} "
                f"(this tool reads version {SNAPSHOT_VERSION})")
        if doc.get("units") != UNITS:
            raise ToolBudgetAuditError(
                f"snapshot units {doc.get('units')!r} do not match {UNITS!r}")
        inv = doc.get("inventory")
        if not isinstance(inv, dict):
            raise ToolBudgetAuditError("snapshot has no inventory object")
        agents = tuple(_from_list(inv, "agents", AgentEntry.from_dict))
        profiles = tuple(_from_list(inv, "profiles", ProfileEntry.from_dict))
        servers = tuple(_from_list(inv, "servers", ServerEntry.from_dict))
        inventory = Inventory(
            created_at=str(doc.get("created_at", "")),
            commit=doc.get("commit"),
            root=str(doc.get("root", "")),
            agents=agents, profiles=profiles, servers=servers,
        )
        stored = doc.get("state_digest")
        if not isinstance(stored, str) or not stored:
            raise ToolBudgetAuditError("snapshot has no state_digest (hand-edits refused)")
        if inventory.state_digest() != stored:
            raise ToolBudgetAuditError(
                "snapshot integrity check failed (state_digest mismatch) — "
                "hand-edits are refused, re-run `inventory` instead")
        stored_totals = doc.get("totals")
        if stored_totals != inventory.totals:
            raise ToolBudgetAuditError(
                "snapshot integrity check failed (totals mismatch) — "
                "hand-edits are refused, re-run `inventory` instead")
        return inventory


def json_dumps(payload: dict) -> str:
    import json
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _from_list(inv: dict, key: str, ctor) -> list:
    items = inv.get(key)
    if not isinstance(items, list):
        raise ToolBudgetAuditError(f"snapshot inventory has no {key} list")
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise ToolBudgetAuditError(f"snapshot {key} entry is not an object")
        out.append(ctor(item))
    return out


def _req_str(doc: dict, key: str) -> str:
    value = doc.get(key)
    if not isinstance(value, str) or not value:
        raise ToolBudgetAuditError(f"snapshot entry field {key!r} must be a non-empty string")
    return value


def _req_int(doc: dict, key: str) -> int:
    value = doc.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ToolBudgetAuditError(f"snapshot entry field {key!r} must be an int")
    return value


def _req_flag(doc: dict) -> Optional[str]:
    """The closed flag vocabulary: None or one of FLAGS — anything else
    is a tampered/foreign snapshot, refused at load."""
    flag = doc.get("flag")
    if flag is None:
        return None
    if flag not in FLAGS:
        raise ToolBudgetAuditError(
            f"snapshot entry flag {flag!r} is outside the known set {FLAGS}")
    return flag
