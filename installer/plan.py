"""Resolve: seed closure + deterministic topo order (design §2.1, §6).

F1 scope: seeds component / plugin / all over the built index; deps
closure where a passport carries one, legacy components are leaves.
The full resolver (exact-match version pinning of dependency targets,
update deltas, rollback targets) lands in F2 — here the closure is
"current source bytes for every node in the closure".

Determinism: stable topological order (Kahn), ready set sorted by
(kind, id) for components and name for plugins — reproducible plans for
dual-run and the F2 lock (spec §6.3).

Provenance (F-10, `installed_via`): the requested node -> standalone;
component deps -> standalone (a dependency outlives the dependent);
plugin members -> plugin:<name>; plugins pulled by includes[] ->
bundle:<bundle> (the [ORG-v2]/S4 enum surface for the bundle
attribution — bundle uninstall cascades, legacy parity
manage_customizations.py:1100-1148); plugins pulled by dependencies[]
-> standalone (spec §5.2: uninstalling the dependent does not remove
the dependency); seed all -> all.
"""

from __future__ import annotations

from dataclasses import dataclass

from installer.errors import DEP_CYCLE, DEP_UNKNOWN, PLUGIN_REF, InstallerError
from installer.index import Component, Plugin, SourceIndex

Comp = tuple[str, str]  # (kind, id) component node
PLUGIN = "plugin"


def plugin_node(name: str) -> str:
    return f"{PLUGIN}:{name}"


@dataclass(frozen=True)
class Seed:
    """Resolve seed (design §6): kind:id | plugin:<name> | all."""

    kind: str
    id: str | None = None

    @classmethod
    def component(cls, kind: str, comp_id: str) -> "Seed":
        return cls(kind=kind, id=comp_id)

    @classmethod
    def plugin(cls, name: str) -> "Seed":
        return cls(kind="plugin", id=name)

    @classmethod
    def all(cls) -> "Seed":
        return cls(kind="all", id=None)


@dataclass
class PlanStep:
    """One install unit: a component or a plugin (registry-level step)."""

    node: Comp | str  # (kind, id) | plugin:<name>
    reason: str  # requested | dep-of:<ref> | member-of:<n> | includes-of:<n>
    #             | dep-plugin-of:<n> | all
    installed_via: str  # standalone | plugin:<name> | bundle:<name> | all (F-10)

    @property
    def is_plugin(self) -> bool:
        return isinstance(self.node, str)

    @property
    def plugin_name(self) -> str:
        assert isinstance(self.node, str)
        return self.node.split(":", 1)[1]

    @property
    def comp_key(self) -> Comp:
        assert isinstance(self.node, tuple)
        return self.node

    def sort_key(self) -> tuple:
        if isinstance(self.node, str):
            return (1, 0, self.node)
        kind, comp_id = self.node
        return (0, kind, comp_id)


def _fmt(node) -> str:
    return node if isinstance(node, str) else f"{node[0]}:{node[1]}"


def _ready_key(n):
    if isinstance(n, str):
        return (1, 0, n)
    kind, comp_id = n
    return (0, kind, comp_id)


def _component_deps(index: SourceIndex, comp: Component) -> list[Comp]:
    return [(dep.partition(":")[0], dep.partition(":")[2]) for dep in comp.deps]


def _closure_for_component(index: SourceIndex, kind: str, comp_id: str) -> tuple[dict, dict]:
    """Component + recursive deps closure (deps only; related: is prose)."""
    nodes: dict = {}
    edges: dict = {}
    stack = [(kind, comp_id)]
    while stack:
        node = stack.pop()
        if node in nodes:
            continue
        comp = index.components.get(node)
        if comp is None:
            continue  # surfaced by DEP-UNKNOWN
        nodes[node] = comp
        targets = _component_deps(index, comp)
        edges[node] = targets
        stack.extend(targets)
    return nodes, edges


def _plugin_prereqs(plugin: Plugin) -> list:
    prereq: list = []
    for kind, ids in plugin.members.items():
        prereq.extend((kind, i) for i in ids)
    prereq.extend(plugin_node(d) for d in plugin.dependencies)
    prereq.extend(plugin_node(i) for i in plugin.includes)
    return prereq


def _topo(nodes: dict, edges: dict) -> list:
    """Deterministic Kahn over `edges` (node -> [prerequisites])."""
    indegree = {n: 0 for n in nodes}
    dependents: dict = {n: [] for n in nodes}
    for node, targets in edges.items():
        for t in targets:
            indegree[node] += 1
            dependents[t].append(node)
    ready = sorted([n for n, d in indegree.items() if d == 0], key=_ready_key)
    order: list = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        for m in dependents[n]:
            indegree[m] -= 1
            if indegree[m] == 0:
                ready.append(m)
                ready.sort(key=_ready_key)
    if len(order) != len(nodes):
        stuck = sorted((n for n in nodes if indegree[n] > 0), key=_ready_key)
        raise InstallerError(DEP_CYCLE, f"dependency cycle detected: {_cycle_route(stuck, edges, set(order))}")
    return order


def _cycle_route(stuck: list, edges: dict, ordered: set) -> str:
    """Render one concrete cycle path a -> b -> ... -> a (spec §6.4)."""
    remaining = set(stuck)
    while remaining:
        start = min(remaining, key=_ready_key)
        route = [start]
        seen = {start}
        cur = start
        while True:
            nxt = None
            for t in edges.get(cur, []):
                if t in remaining:
                    nxt = t
                    break
            if nxt is None:
                remaining.discard(cur)
                break
            if nxt in seen:
                route.append(nxt)
                i = route.index(nxt)
                return " -> ".join(_fmt(n) for n in route[i:])
            route.append(nxt)
            seen.add(nxt)
            cur = nxt
    return ", ".join(_fmt(n) for n in stuck)


def _missing_refs(index: SourceIndex, nodes: dict, edges: dict) -> None:
    """DEP-UNKNOWN: every unresolvable ref at once (VG-05, fail-closed)."""
    missing: list[str] = []
    for node, targets in edges.items():
        for t in targets:
            if t not in nodes:
                missing.append(f"{_fmt(node)} -> {_fmt(t)}")
    if missing:
        raise InstallerError(
            DEP_UNKNOWN,
            "unresolvable references in source tree: " + "; ".join(sorted(set(missing))),
        )


def build_plan(index: SourceIndex, seed: Seed) -> list[PlanStep]:
    """Resolve a seed into a deterministic, topo-ordered plan."""
    nodes: dict = {}
    edges: dict = {}
    via: dict = {}  # node -> installed_via (F-10)
    reasons: dict = {}  # node -> reason

    if seed.kind == "all":
        for (kind, comp_id), comp in sorted(index.components.items()):
            node = (kind, comp_id)
            nodes[node] = comp
            edges[node] = _component_deps(index, comp)
            via[node] = "all"
            reasons[node] = "all"
        for pname in sorted(index.plugins):
            node = plugin_node(pname)
            nodes[node] = index.plugins[pname]
            edges[node] = _plugin_prereqs(index.plugins[pname])
            via[node] = "all"
            reasons[node] = "all"
    elif seed.kind == "plugin":
        assert seed.id is not None
        if seed.id not in index.plugins:
            raise InstallerError(
                DEP_UNKNOWN, f"plugin:{seed.id} does not exist in the source tree"
            )
        stack = [(seed.id, None, None)]  # (plugin, reached_via, includer)
        while stack:
            pname, reached_via, includer = stack.pop()
            node = plugin_node(pname)
            if node in nodes:
                continue
            if pname not in index.plugins:
                # Normally unreachable (the index refuses unknown refs at
                # build time); the resolve-side guard keeps a hand-built
                # or stale index from turning into a KeyError (§6.4).
                raise InstallerError(
                    PLUGIN_REF,
                    f"plugin:{pname} referenced by "
                    f"{f'plugin:{includer}' if includer else 'the seed'} "
                    "does not exist in the source tree",
                )
            plugin = index.plugins[pname]
            nodes[node] = plugin
            edges[node] = _plugin_prereqs(plugin)
            if pname == seed.id:
                via[node] = "standalone"
                reasons[node] = "requested"
            elif reached_via == "include":
                via[node] = f"bundle:{includer}"  # [ORG-v2]/S4 enum: bundle attribution
                reasons[node] = f"includes-of:{includer}"
            else:  # dependency: outlives the dependent (spec §5.2)
                via[node] = "standalone"
                reasons[node] = f"dep-plugin-of:{includer}"
            for kind, ids in plugin.members.items():
                for comp_id in ids:
                    member = (kind, comp_id)
                    if member not in nodes:
                        absorb_component(index, member, nodes, edges)
                    if member not in via:
                        via[member] = f"plugin:{pname}"
                        reasons[member] = f"member-of:{pname}"
            for dep_name in plugin.dependencies:
                stack.append((dep_name, "dependency", pname))
            for inc in plugin.includes:
                stack.append((inc, "include", pname))
    else:
        assert seed.id is not None
        comp = index.components.get((seed.kind, seed.id))
        if comp is None:
            raise InstallerError(
                DEP_UNKNOWN, f"{seed.kind}:{seed.id} does not exist in the source tree"
            )
        nodes_c, edges_c = _closure_for_component(index, seed.kind, seed.id)
        nodes.update(nodes_c)
        edges.update(edges_c)
        for node in nodes:
            if node == (seed.kind, seed.id):
                via[node] = "standalone"
                reasons[node] = "requested"
            else:
                via[node] = "standalone"
                reasons[node] = f"dep-of:{seed.kind}:{seed.id}"

    _missing_refs(index, nodes, edges)
    order = _topo(nodes, edges)
    return [
        PlanStep(node=node, reason=reasons.get(node, ""), installed_via=via.get(node, "standalone"))
        for node in order
    ]


def absorb_component(
    index: SourceIndex, node: Comp, nodes: dict, edges: dict
) -> None:
    """Pull one component + its dep closure into the plan graph."""
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur in nodes:
            continue
        comp = index.components.get(cur)
        if comp is None:
            continue
        nodes[cur] = comp
        edges[cur] = _component_deps(index, comp)
        stack.extend(edges[cur])
