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
Since CR-091 (line D) the same generator also validates the ``review:``
composition section and renders a second managed region (markers
``agent-org-structure:review-begin/end``) with the resolved panel table;
build mode inserts that region after the mapping block when its markers
are absent — ``--check`` reports the absence as drift. Determinism: renders
are sorted and timestamp-free; the unit test compares two renders inside one
interpreter, so the cross-process pin is this ``--check`` drift leg itself —
it re-renders in a fresh interpreter (fresh hash seed) against committed
bytes on every ``make verify``.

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
REVIEW_MARKER_BEGIN = "<!-- agent-org-structure:review-begin -->"
REVIEW_MARKER_END = "<!-- agent-org-structure:review-end -->"
REVIEW_HEADING = "## Review panel composition (generated)"

# ── review: grammar (CR-091, ArchCom 2026-12-29 line D, decisions D2/D3/D5) ──
# Closed sets — the machine source may only use these; anything else is a
# composition failure, never a fallback. The grammar lives HERE and in the
# tests only; org-structure.yaml carries data.
REVIEW_KINDS = frozenset({"signer", "advisory-required", "advisory-optional"})
REVIEW_ROW_KEYS = frozenset({"seat", "kind", "note", "disposition", "never-sole-accept"})
REVIEW_SEAT_KEYS = frozenset({"agent", "resolver"})
REVIEW_PANEL_FORMS = frozenset({"same_as", "extends", "add", "instrument"})
REVIEW_INSTRUMENTS = frozenset({"cr-056-consilium"})
REVIEW_PINS = frozenset({
    "signer_never_false", "signer_resolves_to_post",
    "advisory_required_absent", "security_seat_required",
})
# Seats that may never carry kind: signer (CR-091 D2/D4): the critic seat
# consolidates but does not sign; the advisory mechanisms are verdict-line
# seats, not signature seats — flipping one to signer would silently reverse
# the D4 demotion or mint a signature without an accountable post.
REVIEW_SIGNER_FORBIDDEN_SEATS = frozenset({
    "quality-arch", "domain-peer", "integrator-advisory", "co-verifier",
})
# Static resolvers: resolver -> the named senior post (agent body under
# agents/). The seat NEVER resolves to a fast aspect (senior-security-seat
# is the SSE post, not the cr-specialist-reviewer `security` aspect — D7).
REVIEW_RESOLVER_POSTS = {
    "tech-lead-role": "tech-lead",
    "senior-security-seat": "senior-security-engineer",
    "process-critic-slot": "code-reviewer",
}
# Dynamic resolvers: mechanisms resolved per slice at runtime. They can
# never carry a `signer` row (a runtime assignment is not a signature).
REVIEW_DYNAMIC_RESOLVERS = frozenset({
    "group-leader-of-author", "peer-ladder", "tl-assigned",
})
# The peer ladder (D5): finite, ordered, closed; the TL-assigned
# co-verifier is the terminal fallback rung.
PEER_LADDER_RUNGS = (
    "same-language-leaf-non-author",
    "same-group-neighbor-language",
    "group-leader-non-author",
    "borrow-surface-tag",
    "tl-assigned-co-verifier",
)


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


def resolve_signer(org: dict, seat_name: str) -> tuple[str, set[str]]:
    """Resolve one review seat to (mechanism, legal ids) — the SINGLE join
    grammar shared with validation and rendering (contract §3). Mechanisms:

    - ``named-agent`` / ``named-post`` — the seat names an agent body
      (an org-recognized senior seat); ids = {agent}.
    - ``group-join`` — ``group-leader-of-author``; ids = the set of
      ``groups[].leader`` role ids (the same join the roster validation
      builds: a leader must itself be a role).
    - ``ladder`` / ``tl-assigned`` — runtime mechanisms with no static id;
      legal for advisory seats only, never for a signer row.

    Raises KeyError/ValueError on an unknown seat or a resolver outside
    the closed set — an advisory id (e.g. the integrator) can still be a
    legal seat; what makes it illegal is `kind: signer`, checked by the
    caller against the signer:false role ids.
    """
    review = org.get("review") or {}
    seats = review.get("seats") or {}
    if seat_name not in seats:
        raise KeyError(f"seat '{seat_name}' is not in review.seats")
    seat = seats[seat_name]
    if not isinstance(seat, dict) or len(seat) != 1 or not set(seat) <= REVIEW_SEAT_KEYS:
        raise ValueError(
            "a seat needs exactly one of 'agent' / 'resolver' "
            f"(got {sorted(seat) if isinstance(seat, dict) else seat!r})"
        )
    if "agent" in seat:
        return "named-agent", {str(seat["agent"])}
    resolver = str(seat["resolver"])
    if resolver in REVIEW_RESOLVER_POSTS:
        return "named-post", {REVIEW_RESOLVER_POSTS[resolver]}
    if resolver == "group-leader-of-author":
        leaders = {g["leader"] for g in org.get("groups") or [] if g.get("leader")}
        return "group-join", leaders
    if resolver == "peer-ladder":
        return "ladder", set()
    if resolver == "tl-assigned":
        return "tl-assigned", set()
    raise ValueError(
        f"resolver '{resolver}' is not in the closed set "
        f"{sorted(set(REVIEW_RESOLVER_POSTS) | set(REVIEW_DYNAMIC_RESOLVERS))}"
    )


def panel_composition(org: dict, panel_name: str) -> tuple[str, list]:
    """Resolve a panel to (form, rows): form in {cast, same_as, extends,
    instrument}. same_as aliases a declared cast; extends yields the base
    cast plus ADDITIVE rows (no base seat may be re-declared); instrument
    is a pointer row (CR-056 consilium stands unchanged). Raises on any
    dangling or mixed form — one grammar, no fallback."""
    panels = (org.get("review") or {}).get("panels") or {}
    if panel_name not in panels:
        raise KeyError(f"panel '{panel_name}' is not in review.panels")
    spec = panels[panel_name]
    if isinstance(spec, list):
        return "cast", list(spec)
    if isinstance(spec, dict) and set(spec) <= REVIEW_PANEL_FORMS:
        if "same_as" in spec:
            if set(spec) != {"same_as"}:
                raise ValueError("same_as must be the only key of the panel")
            base, rows = panel_composition(org, str(spec["same_as"]))
            if base != "cast":
                raise ValueError(f"same_as target '{spec['same_as']}' is not a declared cast")
            return "same_as", rows
        if "extends" in spec:
            if set(spec) != {"extends", "add"}:
                raise ValueError("extends requires exactly {extends, add}")
            base, rows = panel_composition(org, str(spec["extends"]))
            if base != "cast":
                raise ValueError(f"extends target '{spec['extends']}' is not a declared cast")
            add = spec["add"]
            if not isinstance(add, list) or not add:
                raise ValueError("extends requires a non-empty add list (aditive only)")
            base_seats = {r.get("seat") for r in rows if isinstance(r, dict)}
            for r in add:
                if isinstance(r, dict) and r.get("seat") in base_seats:
                    raise ValueError(
                        f"add seat '{r.get('seat')}' re-declares a base seat — "
                        "extends is additive, never an override"
                    )
            return "extends", rows + list(add)
        if "instrument" in spec:
            if set(spec) != {"instrument"}:
                raise ValueError("instrument must be the only key of the panel")
            return "instrument", [str(spec["instrument"])]
    raise ValueError("panel must be a cast list or exactly one of same_as/extends/instrument")


def validate_review(org: dict) -> list[str]:
    """Composition invariants of the review: section (contract §1/§3).
    Mirrors the pytest suite — one source of truth for both."""
    errors: list[str] = []
    review = org.get("review")
    if not isinstance(review, dict):
        return ["review: the section is missing — the panel composition machine source is required (CR-091)"]
    for key in ("kinds", "seats", "panels", "peer_ladder", "pins"):
        if key not in review:
            errors.append(f"review: required key '{key}' missing")
    if errors:
        return errors

    kinds = review["kinds"]
    if not isinstance(kinds, list) or {str(k) for k in kinds} != set(REVIEW_KINDS):
        errors.append("review.kinds: must be exactly the closed enum [signer, advisory-required, advisory-optional]")

    pins = review["pins"]
    if not isinstance(pins, dict):
        errors.append("review.pins: must be a mapping")
        pins = {}
    for pin in sorted(set(REVIEW_PINS) - set(pins)):
        errors.append(f"review.pins: '{pin}' missing")
    for unknown in sorted(set(pins) - REVIEW_PINS):
        errors.append(f"review.pins: '{unknown}' is not in the closed pin set")
    for pin in ("signer_never_false", "signer_resolves_to_post", "security_seat_required"):
        if pins.get(pin) is not True:
            errors.append(f"review.pins.{pin}: must be true")
    if pins.get("advisory_required_absent") != "fail-wave":
        errors.append("review.pins.advisory_required_absent: must be 'fail-wave'")

    role_ids = {r["id"] for r in org.get("roles") or []}
    non_signer_roles = {r["id"] for r in org.get("roles") or [] if r.get("signer") is False}
    seats = review["seats"]
    if not isinstance(seats, dict) or not seats:
        errors.append("review.seats: must be a non-empty mapping")
        seats = {}
    for name in sorted(seats):
        try:
            mechanism, ids = resolve_signer(org, name)
        except (KeyError, ValueError) as exc:
            errors.append(f"review.seats.{name}: {exc}")
            continue
        if mechanism in ("named-agent", "named-post"):
            for aid in sorted(ids):
                if not (ROOT / "agents" / f"{aid}.agent.md").exists():
                    errors.append(f"review.seats.{name}: agent body agents/{aid}.agent.md not found")
        elif mechanism == "group-join":
            if not ids:
                errors.append(f"review.seats.{name}: no group leaders to join")
            for lid in sorted(ids - role_ids):
                errors.append(f"review.seats.{name}: leader '{lid}' is not a role")

    ladder = review["peer_ladder"]
    if not isinstance(ladder, list) or not ladder:
        errors.append("review.peer_ladder: must be a non-empty finite list")
        ladder = []
    rungs = [str(r) for r in ladder]
    if len(rungs) != len(set(rungs)):
        errors.append("review.peer_ladder: duplicate rungs")
    for unknown in sorted(set(rungs) - set(PEER_LADDER_RUNGS)):
        errors.append(f"review.peer_ladder: rung '{unknown}' is not in the closed ladder set")
    if rungs and rungs[-1] != "tl-assigned-co-verifier":
        errors.append("review.peer_ladder: the ladder must terminate with the TL-assigned co-verifier fallback")
    if "borrow-surface-tag" in rungs:
        role_tags = {r["id"]: {str(t) for t in (r.get("tags") or [])} for r in org.get("roles") or []}
        for g in org.get("groups") or []:
            for b in g.get("borrowed") or []:
                tag, rid = str(b.get("surface_tag") or ""), b.get("role")
                if not tag or tag not in role_tags.get(rid, set()):
                    errors.append(
                        f"review.peer_ladder: borrow rung — group '{g.get('name')}' borrows "
                        f"'{rid}' under surface_tag '{tag}' the role does not register"
                    )
        if "ui-cross-platform" not in role_tags.get("developer-csharp", set()):
            errors.append(
                "review.peer_ladder: borrow rung without developer-csharp tag "
                "'ui-cross-platform' — the reverse UI borrow is unexpressible (SFE hole reopens)"
            )

    panels = review["panels"]
    if not isinstance(panels, dict) or not panels:
        errors.append("review.panels: must be a non-empty mapping")
        panels = {}
    triggered: list[str] = []
    for name in sorted(panels):
        try:
            form, rows = panel_composition(org, name)
        except (KeyError, ValueError) as exc:
            errors.append(f"review.panels.{name}: {exc}")
            continue
        if form == "instrument":
            if rows[0] not in REVIEW_INSTRUMENTS:
                errors.append(f"review.panels.{name}: instrument '{rows[0]}' is not in the closed instrument set")
            continue
        triggered.append(name)
        by_seat: dict[str, dict] = {}
        for row in rows:
            if not isinstance(row, dict) or "seat" not in row or "kind" not in row \
                    or not set(row) <= REVIEW_ROW_KEYS:
                errors.append(f"review.panels.{name}: malformed row {row!r}")
                continue
            seat, kind = str(row["seat"]), str(row["kind"])
            if kind not in REVIEW_KINDS:
                errors.append(f"review.panels.{name}: kind '{kind}' is not in the closed enum")
            if row.get("disposition") not in (None, "required"):
                errors.append(f"review.panels.{name}: disposition must be 'required' when present")
            if seat in by_seat:
                errors.append(f"review.panels.{name}: seat '{seat}' declared twice")
                continue
            by_seat[seat] = row
            if seat not in seats:
                errors.append(f"review.panels.{name}: seat '{seat}' is not in review.seats")
                continue
            try:
                mechanism, ids = resolve_signer(org, seat)
            except (KeyError, ValueError):
                continue  # already reported on the seat
            if kind == "signer":
                if seat in REVIEW_SIGNER_FORBIDDEN_SEATS:
                    errors.append(
                        f"review.panels.{name}: seat '{seat}' may never sign "
                        "(signer_resolves_to_post — the critic seat consolidates, "
                        "it does not sign; advisory mechanisms carry verdict "
                        "lines, not signatures; CR-091 D2/D4)"
                    )
                if mechanism in ("ladder", "tl-assigned"):
                    errors.append(
                        f"review.panels.{name}: seat '{seat}' is a runtime mechanism "
                        "and can never be a signer (signer_resolves_to_post)"
                    )
                bad = sorted(ids & non_signer_roles)
                if bad:
                    errors.append(
                        f"review.panels.{name}: signer seat '{seat}' resolves to non-signer "
                        f"id(s) {bad} (signer_never_false — mechanical refusal)"
                    )
                if mechanism == "group-join":
                    leaders = {g["leader"] for g in org.get("groups") or [] if g.get("leader")}
                    if not ids <= leaders:
                        errors.append(
                            f"review.panels.{name}: signer seat '{seat}' joins outside groups[].leader"
                        )
        if pins.get("security_seat_required") is True and "security" not in by_seat:
            errors.append(
                f"review.panels.{name}: security seat missing in a triggered panel "
                "(security_seat_required — absence is owner-word only, with a brief record)"
            )
        dp = by_seat.get("domain-peer")
        if not dp or str(dp.get("kind")) != "advisory-required" or dp.get("disposition") != "required":
            errors.append(
                f"review.panels.{name}: domain-peer must be an advisory-required seat "
                "with disposition: required (D3 — every triggered slice)"
            )
        for need in (("seam", "integrator-advisory"), ("multi_hand", "co-verifier")):
            if name == need[0]:
                row = by_seat.get(need[1])
                if not row or str(row.get("kind")) != "advisory-required" \
                        or row.get("disposition") != "required":
                    errors.append(
                        f"review.panels.{name}: '{need[1]}' must be an advisory-required seat "
                        "with disposition: required (D3)"
                    )
        if "author-leader" in by_seat:
            al = by_seat["author-leader"]
            if str(al.get("kind")) == "signer" and al.get("never-sole-accept") is not True:
                errors.append(
                    f"review.panels.{name}: author-leader signer must pin never-sole-accept: true "
                    "(D2 veto layer — a leader never sole-accepts his own slice)"
                )
    return errors


def render_review_block(org: dict) -> str:
    """The generated panel table — resolved compositions, sorted everywhere,
    no timestamps (determinism doctrine). Markdown is the output format only;
    this block, not the prose, is the machine reading."""
    review = org.get("review") or {}
    panels = review.get("panels") or {}
    seats = review.get("seats") or {}

    header = "| Panel | Form | Seat | Kind | Disposition | Note |"
    sep = "|---|---|---|---|---|---|"
    rows = [header, sep]
    for name in sorted(panels):
        form, comp = panel_composition(org, name)
        if form == "instrument":
            rows.append(
                f"| {name} | instrument: {comp[0]} | - | pointer | - | "
                "the CR-056 consilium cast stands; the panel adds no seat |"
            )
            continue
        spec = panels[name]
        if form == "same_as":
            form_cell = f"same_as: {spec['same_as']}"
        elif form == "extends":
            form_cell = f"extends: {spec['extends']}"
        else:
            form_cell = "cast"
        for row in sorted(comp, key=lambda r: (str(r.get("seat")), str(r.get("kind")))):
            note = str(row.get("note", "-"))
            if row.get("never-sole-accept") is True:
                note = note + ", never-sole-accept" if note != "-" else "never-sole-accept"
            rows.append(
                f"| {name} | {form_cell} | {row['seat']} | {row['kind']} | "
                f"{row.get('disposition', '-')} | {note} |"
            )

    # a non-blank caption line between the two tables: the MD056 checker
    # keeps table state across blank lines, adjacency would collide widths
    rows += ["", "**Seat resolvers.**", "",
              "| Seat | Resolves to | Mechanism |", "|---|---|---|"]
    for name in sorted(seats):
        mechanism, ids = resolve_signer(org, name)
        if mechanism == "ladder":
            target = ", ".join(str(r) for r in review.get("peer_ladder") or [])
            rows.append(f"| {name} | {target} | peer-ladder (D5) |")
        elif mechanism == "tl-assigned":
            rows.append(f"| {name} | TL-assigned co-verifier | tl-assigned |")
        elif mechanism == "group-join":
            rows.append(f"| {name} | {', '.join(sorted(ids))} | group-leaders join |")
        else:
            rows.append(f"| {name} | {', '.join(sorted(ids))} | {mechanism} |")

    note = (
        "<!-- generated by scripts/gen_org_mapping.py from org-structure.yaml "
        "— DO NOT EDIT between markers -->"
    )
    return "\n".join(rows + ["", note])


def replace_block(text: str, block: str,
                  begin: str = MARKER_BEGIN, end: str = MARKER_END) -> str:
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
    if not pattern.search(text):
        raise LookupError("markers not found")
    return pattern.sub(lambda m: f"{begin}\n\n{block}\n\n{end}", text)


def read_managed(text: str, block: str, begin: str, end: str) -> bool:
    """True when the region between begin/end is byte-identical to block."""
    current = re.search(
        re.escape(begin) + r"\n\n(.*?)\n\n" + re.escape(end), text, re.DOTALL
    )
    return current is not None and current.group(1) == block


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only, no writes")
    ap.add_argument("--root", type=Path, default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    org = load_yaml(ORG_FILE)
    profiles = load_profiles()

    failures = validate(org, profiles) + validate_review(org)
    block = render_block(org)
    review_block = None
    if not failures:
        try:
            review_block = render_review_block(org)
        except (KeyError, ValueError) as exc:  # defensive: validated above
            failures.append(f"cannot render review block: {exc}")

    changed = 0
    for target in INSTRUCTION_TARGETS:
        if not target.exists():
            failures.append(f"target instruction missing: {target}")
            continue
        text = target.read_text(encoding="utf-8")
        if MARKER_BEGIN not in text or MARKER_END not in text:
            failures.append(f"managed-block markers missing in {target.name}")
            continue
        if not read_managed(text, block, MARKER_BEGIN, MARKER_END):
            if args.check:
                failures.append(f"managed block stale in {target.name}")
            else:
                text = replace_block(text, block)
                target.write_text(text, encoding="utf-8")
                changed += 1
        if review_block is None:
            continue
        if REVIEW_MARKER_BEGIN in text and REVIEW_MARKER_END in text:
            if not read_managed(text, review_block, REVIEW_MARKER_BEGIN, REVIEW_MARKER_END):
                if args.check:
                    failures.append(f"review panel block stale in {target.name}")
                else:
                    text = replace_block(text, review_block, REVIEW_MARKER_BEGIN, REVIEW_MARKER_END)
                    target.write_text(text, encoding="utf-8")
                    changed += 1
        elif args.check:
            failures.append(
                f"review panel markers missing in {target.name} "
                "(run scripts/gen_org_mapping.py to insert the managed region)"
            )
        else:
            # build mode owns marker insertion: the region is appended after
            # the mapping block, heading included — one generated unit, never
            # hand-placed prose.
            insertion = (
                f"\n\n{REVIEW_HEADING}\n\n{REVIEW_MARKER_BEGIN}\n\n"
                f"{review_block}\n\n{REVIEW_MARKER_END}"
            )
            text = text.replace(MARKER_END, MARKER_END + insertion, 1)
            target.write_text(text, encoding="utf-8")
            changed += 1

    if failures:
        for f in failures:
            print(f"FAIL  {f}", file=sys.stderr)
        return 1
    if args.check:
        print(f"OK  org mapping block fresh in {len(INSTRUCTION_TARGETS)} targets; "
              f"{len(org.get('roles') or [])} roles executable")
        print("OK  review panel block fresh (CR-091 composition validated)")
        return 0
    print(f"OK  org mapping block written ({changed} file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
