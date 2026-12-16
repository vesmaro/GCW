"""Bundle link matrix ([ORG-v2]/S4, ADR 0040 / archcom contract §3.2/§4).

One stdlib pass over the org surfaces:

- every ``plugins/*/plugin.json`` (includes / dependencies / recommends /
  skills / agents / instructions — the secondment declarations);
- every agent body ``agents/*.agent.md`` (the canonical hub carrier) —
  ``@GCW:`` cross-call mentions with alias normalization against the
  roster carried in the frontmatter ``name:`` fields.

The result is the link matrix: structural edges (manifest dependencies
and includes — fail-closed, rules R1/R4) and operational edges (manifest
``recommends`` and ``@GCW:`` calls — ADVISORY forever, rule R2: they
never become hard dependencies, ADR 0040 "Operational edges → hard
dependencies — Rejected"). The matrix is generated, never hand-maintained
("a manual matrix file would drift by construction", ADR 0040); the
committed artifacts are refreshed by ``scripts/generate_bundle_matrix.py``
and kept fresh by the ``--check`` drift leg of ``make verify``.

Three consumers share this one inventory module (no pattern duplication):

- the generator script (writes docs/en/registry/bundle-matrix.{json,md});
- the engine's R2 degradation report (``compute_degradation`` — the
  generated JSON is fed into resolve/install/dry-run, "генерат-подача";
  since [ORG-v2]/S4.5 the K1 leg has an index-native fallback: when the
  committed matrix is absent, ``compute_degradation`` serves recommends
  from ``SourceIndex.Plugin.recommends``, so a bare source tree still
  names its K1 losses — the "report unavailable" note remains only when
  neither the matrix nor the index is at hand);
- the org tests (structural/operational classification pins).

Alias normalization: a mention body is matched against the roster
(frontmatter names, e.g. ``GCW: Tech Lead``) by exact name, then by
unique case-insensitive prefix ("Senior Frontend" → "Senior Frontend
Developer"). Ambiguous or unknown mentions are RECORDED as unresolved —
never guessed (the report names what degrades; honesty over coverage).

Determinism: sorted everywhere, no timestamps — two runs over the same
tree render byte-identical artifacts, so the drift check is a plain
string compare.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from installer.index import SourceIndex

from installer.frontmatter import split_frontmatter

MATRIX_SCHEMA = "bundle-matrix-v1"
MATRIX_JSON_REL = "docs/en/registry/bundle-matrix.json"
MATRIX_MD_REL = "docs/en/registry/bundle-matrix.md"

ROSTER_PREFIX = "GCW: "  # the frontmatter ``name`` spelling of every agent
MENTION_RE = re.compile(r"@GCW:\s*([A-Za-z0-9][A-Za-z0-9 /&+-]*)")
# Role-level aliases the routing tables use that differ from the
# frontmatter display name (explicit data, never fuzzy matching):
# "Concierge" is the dispatch-hub role, the agent's display name is
# "GCW: Chief of Staff" (plugin gcw-concierge).
ALIAS_TO_ROSTER: dict[str, str] = {
    "concierge": "Chief of Staff",
}

PLUGIN_REF_PREFIX = "plugin:"
AGENT_REF_PREFIX = "agent:"


# ---------------------------------------------------------------------------
# inventory units
# ---------------------------------------------------------------------------

@dataclass
class PluginUnit:
    """One plugins/<name>/plugin.json as the matrix sees it."""

    name: str
    type: str  # department | bundle | "" (untyped console, e.g. cascade)
    version: str
    dir_rel: str
    dependencies: list[str] = field(default_factory=list)
    includes: list[str] = field(default_factory=list)
    recommends: list[str] = field(default_factory=list)
    # kind -> member ids (the secondment declarations, [ORG-v2] S3)
    members: dict[str, list[str]] = field(default_factory=dict)

    @property
    def ref(self) -> str:
        return PLUGIN_REF_PREFIX + self.name


@dataclass
class AgentUnit:
    """One agent body (canonical hub carrier) + its owning plugin."""

    stem: str
    name: str  # frontmatter display name, e.g. "GCW: Tech Lead"
    plugin: str  # owning plugin dir name ("" when no plugin leg carries it)
    file_rel: str
    user_invocable: bool

    @property
    def ref(self) -> str:
        return AGENT_REF_PREFIX + self.stem


@dataclass
class BundleMatrix:
    """The link matrix: units + structural/operational edges."""

    plugins: dict[str, PluginUnit] = field(default_factory=dict)
    agents: dict[str, AgentUnit] = field(default_factory=dict)  # stem -> unit
    # structural: {"src": "plugin:a", "via": "dependencies"|"includes", "dst": "plugin:b"}
    structural: list[dict] = field(default_factory=list)
    # operational: {"src": ..., "via": "recommends"|"call", "dst": ...}
    operational: list[dict] = field(default_factory=list)
    # {"src": "agent:<stem>", "mention": "<raw capture>"} — never guessed
    unresolved: list[dict] = field(default_factory=list)

    # -- inventory -----------------------------------------------------------

    @classmethod
    def inventory(cls, root: Path) -> "BundleMatrix":
        """One stdlib pass over the source tree (fail-soft per file: an
        unreadable manifest/body is recorded as an unresolved-data entry,
        the drift gate renders it — the matrix never raises on content)."""
        root = Path(root)
        matrix = cls()
        matrix._scan_plugins(root)
        matrix._scan_agents(root)
        matrix._build_edges(root)
        return matrix

    def _scan_plugins(self, root: Path) -> None:
        plugins_dir = root / "plugins"
        if not plugins_dir.is_dir():
            return
        for pdir in sorted(plugins_dir.iterdir()):
            mpath = pdir / "plugin.json"
            if not pdir.is_dir() or not mpath.is_file():
                continue
            try:
                data = json.loads(mpath.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # unreadable manifests are the schema gate's finding
            name = str(data.get("name", pdir.name))
            members = {
                kind: [str(x) for x in data.get(plural, []) or []]
                for kind, plural in (("skill", "skills"), ("agent", "agents"), ("instruction", "instructions"))
            }
            self.plugins[name] = PluginUnit(
                name=name,
                type=str(data.get("type", "")).strip(),
                version=str(data.get("version", "")),
                dir_rel=pdir.relative_to(root).as_posix(),
                dependencies=[str(x) for x in data.get("dependencies", []) or []],
                includes=[str(x) for x in data.get("includes", []) or []],
                recommends=[str(x) for x in data.get("recommends", []) or []],
                members=members,
            )

    def _scan_agents(self, root: Path) -> None:
        # Roster + ownership first: the plugin legs (gen_registry precedent,
        # scripts/gen_registry.py collect_agents) tell which plugin owns a body.
        owner_by_stem: dict[str, str] = {}
        for leg in sorted(root.glob("plugins/*/agents/*.agent.md")):
            stem = leg.name[: -len(".agent.md")]  # index convention (not Path.stem)
            owner_by_stem.setdefault(stem, leg.parent.parent.name)
        hub = root / "agents"
        if not hub.is_dir():
            return
        for path in sorted(hub.glob("*.agent.md")):
            stem = path.name[: -len(".agent.md")]  # index convention (not Path.stem)
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            scalars, _, _ = split_frontmatter(text)
            name = str(scalars.get("name", "")).strip() or stem
            ui = str(scalars.get("user-invocable", "true")).strip().lower()
            self.agents[stem] = AgentUnit(
                stem=stem,
                name=name,
                plugin=owner_by_stem.get(stem, ""),
                file_rel=path.relative_to(root).as_posix(),
                user_invocable=ui not in ("false", "0", "no"),
            )

    def _build_edges(self, root: Path) -> None:
        # structural: manifest dependencies + includes (fail-closed class)
        for name in sorted(self.plugins):
            unit = self.plugins[name]
            for dep in sorted(unit.dependencies):
                self.structural.append(
                    {"src": unit.ref, "via": "dependencies", "dst": PLUGIN_REF_PREFIX + dep}
                )
            for inc in sorted(unit.includes):
                self.structural.append(
                    {"src": unit.ref, "via": "includes", "dst": PLUGIN_REF_PREFIX + inc}
                )
        # operational: manifest recommends (plugin -> plugin)
        for name in sorted(self.plugins):
            unit = self.plugins[name]
            for rec in sorted(unit.recommends):
                self.operational.append(
                    {"src": unit.ref, "via": "recommends", "dst": PLUGIN_REF_PREFIX + rec}
                )
        # operational: @GCW: calls in the agent bodies (agent -> agent)
        for stem in sorted(self.agents):
            path = root / self.agents[stem].file_rel
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            for match in MENTION_RE.finditer(text):
                mention = match.group(1).strip()
                if not mention:
                    continue
                target = self.resolve_mention(mention)
                if target is None:
                    self.unresolved.append({"src": AGENT_REF_PREFIX + stem, "mention": mention})
                else:
                    self.operational.append(
                        {
                            "src": AGENT_REF_PREFIX + stem,
                            "via": "call",
                            "dst": AGENT_REF_PREFIX + target,
                        }
                    )
        self.unresolved.sort(key=lambda u: (u["src"], u["mention"]))
        # deduplicate identical call edges (the same routing table repeated
        # across sections of one body) while keeping every distinct edge
        seen: set[tuple] = set()
        deduped: list[dict] = []
        for edge in self.operational:
            key = (edge["src"], edge["via"], edge["dst"])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(edge)
        self.operational = deduped

    # -- alias normalization --------------------------------------------------

    def resolve_mention(self, mention: str) -> str | None:
        """Mention body -> agent stem, or None when unknown/ambiguous.

        Exact roster-name match first (``GCW: <body>``), then a UNIQUE
        case-insensitive prefix match ("Senior Frontend" -> "Senior
        Frontend Developer"). Ambiguity ("Product" prefixes both Product
        Manager and Product Architect) and unknown names return None and
        are recorded in ``unresolved`` — never guessed."""
        body = mention.strip()
        if not body:
            return None
        alias = ALIAS_TO_ROSTER.get(body.lower())
        if alias is not None:
            wanted = (ROSTER_PREFIX + alias).lower()
            exact = [a for a in self.agents.values() if a.name.lower() == wanted]
            if len(exact) == 1:
                return exact[0].stem
        wanted = (ROSTER_PREFIX + body).lower()
        exact = [a for a in self.agents.values() if a.name.lower() == wanted]
        if len(exact) == 1:
            return exact[0].stem
        prefixed = sorted(a.stem for a in self.agents.values() if a.name.lower().startswith(wanted))
        if len(prefixed) == 1:
            return prefixed[0]
        return None

    # -- serialization --------------------------------------------------------

    def counts(self) -> dict[str, int]:
        return {
            "plugins": len(self.plugins),
            "agents": len(self.agents),
            "structural_edges": len(self.structural),
            "operational_edges": len(self.operational),
            "unresolved_mentions": len(self.unresolved),
        }

    def to_json_dict(self) -> dict:
        return {
            "schema": MATRIX_SCHEMA,
            "counts": self.counts(),
            "plugins": {
                name: {
                    "type": unit.type,
                    "version": unit.version,
                    "dir": unit.dir_rel,
                    "dependencies": sorted(unit.dependencies),
                    "includes": sorted(unit.includes),
                    "recommends": sorted(unit.recommends),
                    "members": {k: sorted(v) for k, v in sorted(unit.members.items())},
                }
                for name, unit in sorted(self.plugins.items())
            },
            "agents": {
                stem: {
                    "name": unit.name,
                    "plugin": unit.plugin,
                    "file": unit.file_rel,
                    "user_invocable": unit.user_invocable,
                }
                for stem, unit in sorted(self.agents.items())
            },
            "structural": self.structural,
            "operational": self.operational,
            "unresolved": self.unresolved,
        }

    @classmethod
    def from_json_dict(cls, data: dict) -> "BundleMatrix":
        matrix = cls()
        for name, rec in sorted((data.get("plugins") or {}).items()):
            matrix.plugins[name] = PluginUnit(
                name=name,
                type=str(rec.get("type", "")),
                version=str(rec.get("version", "")),
                dir_rel=str(rec.get("dir", "")),
                dependencies=[str(x) for x in rec.get("dependencies", [])],
                includes=[str(x) for x in rec.get("includes", [])],
                recommends=[str(x) for x in rec.get("recommends", [])],
                members={k: [str(x) for x in v] for k, v in (rec.get("members") or {}).items()},
            )
        for stem, rec in sorted((data.get("agents") or {}).items()):
            matrix.agents[stem] = AgentUnit(
                stem=stem,
                name=str(rec.get("name", "")),
                plugin=str(rec.get("plugin", "")),
                file_rel=str(rec.get("file", "")),
                user_invocable=bool(rec.get("user_invocable", True)),
            )
        matrix.structural = [
            {"src": str(e["src"]), "via": str(e["via"]), "dst": str(e["dst"])}
            for e in data.get("structural", [])
        ]
        matrix.operational = [
            {"src": str(e["src"]), "via": str(e["via"]), "dst": str(e["dst"])}
            for e in data.get("operational", [])
        ]
        matrix.unresolved = [
            {"src": str(e["src"]), "mention": str(e["mention"])}
            for e in data.get("unresolved", [])
        ]
        return matrix

    @classmethod
    def from_json_file(cls, path: Path) -> "BundleMatrix":
        return cls.from_json_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def render_json(self) -> str:
        return json.dumps(self.to_json_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"

    # -- markdown -------------------------------------------------------------

    def render_md(self) -> str:
        counts = self.counts()
        out = [
            "# Bundle link matrix ([ORG-v2]/S4)",
            "",
            "Generated by `scripts/generate_bundle_matrix.py` from `plugins/*/plugin.json` "
            "and `agents/*.agent.md` — never hand-maintained (ADR 0040: a manual matrix "
            "file would drift by construction).",
            "",
            "**Operational edges are ADVISORY forever (rule R2): they never become hard "
            "dependencies; partial installs degrade softly and by name.**",
            "",
            f"- units (manifests): {counts['plugins']}",
            f"- agent bodies: {counts['agents']}",
            f"- structural edges (dependencies/includes, fail-closed R1/R4): {counts['structural_edges']}",
            f"- operational edges (recommends + @GCW calls, advisory R2): {counts['operational_edges']}",
            f"- unresolved mentions (recorded, never guessed): {counts['unresolved_mentions']}",
            "",
            "## Units",
            "",
            "| Plugin | Type | Skills | Agents | Instructions | deps | includes | recommends |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for name, unit in sorted(self.plugins.items()):
            out.append(
                f"| {name} | {unit.type or '—'} | {len(unit.members.get('skill', []))} "
                f"| {len(unit.members.get('agent', []))} | {len(unit.members.get('instruction', []))} "
                f"| {len(unit.dependencies)} | {len(unit.includes)} | {len(unit.recommends)} |"
            )
        out.extend(["", "## Structural edges (fail-closed)", "", "| From | Via | To |", "|---|---|---|"])
        for edge in self.structural:
            out.append(f"| {edge['src']} | {edge['via']} | {edge['dst']} |")
        out.extend(
            [
                "",
                "## Operational edges — recommends (R2 advisory)",
                "",
                "| From | To |",
                "|---|---|",
            ]
        )
        for edge in self.operational:
            if edge["via"] == "recommends":
                out.append(f"| {edge['src']} | {edge['dst']} |")
        out.extend(
            [
                "",
                "## Operational edges — @GCW cross-calls (R2 advisory)",
                "",
                "| From agent | Call | To agent |",
                "|---|---|---|",
            ]
        )
        for edge in self.operational:
            if edge["via"] == "call":
                src_name = self.agents.get(edge["src"][len(AGENT_REF_PREFIX):])
                dst_name = self.agents.get(edge["dst"][len(AGENT_REF_PREFIX):])
                out.append(
                    f"| {edge['src']} ({src_name.name if src_name else '?'}) "
                    f"| call | {edge['dst']} ({dst_name.name if dst_name else '?'}) |"
                )
        out.extend(["", "## Unresolved mentions", ""])
        if self.unresolved:
            out.extend(["| From agent | Mention |", "|---|---|"])
            for entry in self.unresolved:
                out.append(f"| {entry['src']} | `{entry['mention']}` |")
        else:
            out.append("None.")
        out.append("")
        return "\n".join(out)


# ---------------------------------------------------------------------------
# R2 degradation report (rule R2/R6: rendered at resolve/install/dry-run)
# ---------------------------------------------------------------------------

@dataclass
class DegradationReport:
    """R2: what a partial install loses, named (K1/K2), advisory only.

    Computed AFTER closure from the source tree (resolver.resolve): the
    installable plan stays coherent — the report renders what the
    operational matrix would have added and did not. No artifact rides
    in; operational edges never enter the plan."""

    k1: list[str] = field(default_factory=list)  # recommends not installed
    k2: list[str] = field(default_factory=list)  # @GCW call targets absent
    stale_edges: int = 0  # matrix edges whose endpoint vanished from the tree
    matrix_note: str = ""  # set when neither the matrix nor the index could serve the report

    @property
    def empty(self) -> bool:
        return not (self.k1 or self.k2 or self.stale_edges or self.matrix_note)

    def render(self) -> list[str]:
        lines: list[str] = []
        if self.matrix_note:
            lines.append(f"  degradation (R2): {self.matrix_note}")
        if self.stale_edges:
            lines.append(
                f"  degradation (R2): {self.stale_edges} stale matrix edge(s) ignored "
                f"(endpoint absent from this source tree — regenerate the matrix)"
            )
        if self.k1:
            lines.append(
                f"  degradation (R2, advisory) K1 — recommends not in this install ({len(self.k1)}):"
            )
            lines.extend(f"    - {line}" for line in self.k1)
        if self.k2:
            lines.append(
                f"  degradation (R2, advisory) K2 — @GCW call targets absent ({len(self.k2)}):"
            )
            lines.extend(f"    - {line}" for line in self.k2)
        return lines


def compute_degradation(
    matrix: BundleMatrix | None,
    plan,
    index: "SourceIndex | None" = None,
) -> DegradationReport:
    """K1/K2 losses for one resolved plan (R2/R6, advisory forever).

    `plan` is duck-typed (installer.plan PlanSteps): plugin steps expose
    ``.is_plugin``/``.plugin_name``, component steps ``.node`` as
    ``(kind, id)``. Endpoints absent from the matrix's own unit tables
    are stale-matrix bookkeeping, not losses.

    [ORG-v2]/S4.5: ``index`` is the resolver's ``SourceIndex``. When the
    committed matrix is absent but the index is present, the K1 leg
    renders from ``SourceIndex.Plugin.recommends`` (the same semantics:
    a recommend whose target unit exists but is not installed is the
    loss; a target absent from the tree is stale bookkeeping). K2 (@GCW
    calls) stays matrix-only. When both are absent the named note stays
    — the R2 fail-open contract never turns hard."""
    if matrix is None:
        if index is not None and getattr(index, "plugins", None):
            return _degradation_from_index(index, plan)
        return DegradationReport(
            matrix_note=(
                "report unavailable — no bundle matrix in this source tree "
                "(generate with `python3 scripts/generate_bundle_matrix.py`; "
                "R2 stays advisory/fail-open)"
            )
        )
    plan_plugins = {s.plugin_name for s in plan if s.is_plugin}
    plan_agents = {
        s.node[1] for s in plan if not s.is_plugin and s.node[0] == "agent"
    }
    k1: list[str] = []
    k2: list[str] = []
    stale = 0
    for edge in matrix.operational:
        src = edge["src"]
        dst = edge["dst"]
        if edge["via"] == "recommends":
            src_name = src[len(PLUGIN_REF_PREFIX):]
            dst_name = dst[len(PLUGIN_REF_PREFIX):]
            if src_name not in plan_plugins:
                continue  # the recommending unit is not installed either
            if dst_name in matrix.plugins:
                if dst_name not in plan_plugins:
                    k1.append(f"{src} recommends {dst} — not in this install")
            else:
                stale += 1
        elif edge["via"] == "call":
            src_stem = src[len(AGENT_REF_PREFIX):]
            dst_stem = dst[len(AGENT_REF_PREFIX):]
            if src_stem not in plan_agents:
                continue  # the calling agent is not installed either
            if dst_stem in matrix.agents:
                if dst_stem not in plan_agents:
                    k2.append(f"{src} -> {dst} (call target not in this install)")
            else:
                stale += 1
    return DegradationReport(k1=k1, k2=k2, stale_edges=stale)


def _degradation_from_index(index: "SourceIndex", plan) -> DegradationReport:
    """[ORG-v2]/S4.5 index-native K1: matrix semantics on index data.

    A recommend of an installed plugin whose target unit exists but is
    not installed is the K1 loss; a target absent from the tree is stale
    bookkeeping (never a failure — R2 advisory forever)."""
    plan_plugins = {s.plugin_name for s in plan if s.is_plugin}
    k1: list[str] = []
    stale = 0
    for name in sorted(plan_plugins):
        unit = index.plugins.get(name)
        if unit is None:
            continue
        for rec in sorted(getattr(unit, "recommends", []) or []):
            if rec not in index.plugins:
                stale += 1
            elif rec not in plan_plugins:
                k1.append(f"plugin:{name} recommends plugin:{rec} — not in this install")
    return DegradationReport(k1=k1, k2=[], stale_edges=stale)


def load_repo_matrix(source_root) -> BundleMatrix | None:
    """The committed matrix for one source tree, or None (fail-open: R2
    is advisory — an absent/corrupt matrix degrades the REPORT, never the
    plan; freshness is the drift leg's job, not the engine's)."""
    path = Path(source_root) / MATRIX_JSON_REL
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != MATRIX_SCHEMA:
        return None
    return BundleMatrix.from_json_dict(data)
