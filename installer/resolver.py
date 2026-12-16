"""Resolver (design §2.1, F2): seed -> deterministic plan + listings.

Wraps plan.build_plan (the F1 closure/topo core) with the F2 contract:

- channel handling (channel.parse_channel): release@<tag> (Ф3) demands the
  release staging index (source_epoch guard; the fetch contour lives in
  installer.release);
- exact-match version pins of plugin `dependencies[]` (spec §5.4(6)):
  a pin whose version differs from the source plugin's version is an
  unresolvable dependency — hard DEP-UNKNOWN, fail-closed (the
  archcom-rejected range solver stays rejected; there is no resolution
  search, only equality);
- `related:` listing (design §6 mode table / в.6): cross-links never
  enter the graph (spec §4.5); they are LISTED in the resolve report and
  installed only behind the explicit --with-related opt-in, resolved
  through the same fail-closed pipeline (an unknown related target is a
  hard DEP-UNKNOWN, never a warning);
- compact listing of what the seed PULLS (contract §4, Ф2): the
  requested refs plus everything the closure dragged in; the full tree
  is --verbose territory of the caller;
- R2 degradation report ([ORG-v2] rules R2/R6, ADR 0040): after the
  closure, the generated bundle link matrix (installer.bundle_matrix,
  "генерат-подача" — the committed docs/en/registry/bundle-matrix.json,
  never a hand-maintained file) renders the K1/K2 operational losses BY
  NAME: recommends not pulled, @GCW call targets not installed. Advisory
  forever — the report never changes the plan, and operational edges
  never become hard dependencies.

Determinism: inherited from plan.build_plan — stable Kahn topo order,
tie-break (kind, id) for components, name for plugins (spec §6.3).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from installer.bundle_matrix import BundleMatrix, DegradationReport, compute_degradation
from installer.channel import Channel, parse_channel
from installer.errors import DEP_UNKNOWN, RELEASE_CHANNEL, InstallerError, RefusedError
from installer.index import SourceIndex
from installer.plan import PlanStep, Seed, build_plan, plugin_node


@dataclass
class ResolveResult:
    """Everything the lock and the mode reports need (design §2.1 output)."""

    seed: Seed
    plan: list[PlanStep]
    channel: Channel
    requested: list[str] = field(default_factory=list)  # "kind:id" / "plugin:name"
    pulled: list[str] = field(default_factory=list)  # compact listing beyond requested
    related: list[str] = field(default_factory=list)  # listed only (в.6)
    repo_sha: str = ""  # dev channel: HEAD at resolve time ("" = not a repo)
    # R2 ([ORG-v2]/S4): advisory degradation report over the generated
    # matrix; None only when a caller resolves without a matrix at all.
    degradation: DegradationReport | None = None

    def verbose_plan(self) -> list[str]:
        """Full tree for --verbose: one line per step in install order."""
        return [
            f"{s.plugin_name} ({s.reason}; via {s.installed_via})"
            if s.is_plugin
            else f"{s.node[0]}:{s.node[1]} ({s.reason}; via {s.installed_via})"
            for s in self.plan
        ]


def _repo_sha(root) -> str:
    import subprocess

    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _check_dependency_pins(index: SourceIndex, plan: list[PlanStep]) -> None:
    """Exact-match enforcement of plugin dependency pins (spec §5.4(6)).

    A pinned dependency resolves only when the source plugin carries the
    pinned version; anything else is DEP-UNKNOWN with the mismatch named
    (fail-closed — no nearest-version search, no ranges).
    """
    for step in plan:
        if not step.is_plugin:
            continue
        plugin = index.plugins.get(step.plugin_name)
        if plugin is None:  # defensive: plan nodes always exist in the index
            raise InstallerError(DEP_UNKNOWN, f"plugin:{step.plugin_name} vanished from the index")
        for dep_name, pinned in sorted(plugin.dependency_pins.items()):
            target = index.plugins.get(dep_name)
            actual = target.version if target else None
            if actual != pinned:
                raise InstallerError(
                    DEP_UNKNOWN,
                    f"plugin:{plugin.name} pins dependency {dep_name} at {pinned} "
                    f"(exact-match), but the source tree carries "
                    f"{actual or 'nothing'} — unresolvable dependency",
                )


def _requested_refs(seed: Seed, index: SourceIndex) -> list[str]:
    if seed.kind == "all":
        return ["all"]
    if seed.kind == "plugin":
        return [plugin_node(seed.id or "")]
    return [f"{seed.kind}:{seed.id}"]


def _parse_related_ref(ref: str, where: str) -> tuple[str, str]:
    if ":" not in ref:
        raise InstallerError(
            DEP_UNKNOWN,
            f"{where}: related ref {ref!r} is not kind:id — related entries "
            "must reference a component or be left as prose",
        )
    kind, _, rid = ref.partition(":")
    return kind, rid


def _channel_epoch_guard(channel: Channel, index: SourceIndex) -> None:
    """Ф3: a release-channel plan may only be annotated over the digest-
    verified staging tree of THAT release. resolve() never fetches — an
    index over dev bytes (or another release's staging) refuses here, so
    a release@ annotation can never ride foreign bytes."""
    if channel.kind != "release":
        return
    expected = f"release:{channel.pin}"
    if index.source_epoch != expected:
        raise RefusedError(
            RELEASE_CHANNEL,
            f"resolve channel {channel.spec} demands the release staging tree "
            f"({expected}); this index carries epoch "
            f"{index.source_epoch or 'dev (worktree)'} — fetch and unpack the "
            "release first (installer.release.install_from_release)",
        )


def resolve(
    index: SourceIndex,
    seed: Seed,
    *,
    channel_spec: str | None = None,
    with_related: bool = False,
    source_root=None,
    matrix: BundleMatrix | None = None,
) -> ResolveResult:
    """Resolve one seed into a plan + report listings (design §2.1).

    `matrix` ([ORG-v2]/S4): the generated bundle link matrix; the R2
    degradation report (K1/K2 losses, advisory) is computed from it AFTER
    the closure — the plan itself never changes with or without it."""
    channel = parse_channel(channel_spec)
    _channel_epoch_guard(channel, index)
    plan = build_plan(index, seed)
    _check_dependency_pins(index, plan)

    requested = _requested_refs(seed, index)
    pulled: list[str] = []
    for step in plan:
        ref = step.plugin_name if step.is_plugin else f"{step.node[0]}:{step.node[1]}"
        if ref not in requested and seed.kind != "all":
            pulled.append(ref)

    # related: listing of the REQUESTED components (в.6) — display only
    # unless --with-related turns each resolvable ref into an extra seed.
    related_refs: list[str] = []
    related_seeds: list[Seed] = []
    if seed.kind != "all":
        req_nodes: list[tuple[str, str]] = []
        for step in plan:
            if not step.is_plugin:
                req_nodes.append(step.comp_key)
        # TODO(Ф3): with a plugin seed this still walks EVERY non-plugin plan
        # node, i.e. wider than в.6 (deps pulled by the plugin count as
        # requested). Display-only today; restrict req_nodes to the members
        # of the REQUESTED plugin (includes_resolved) in Ф3.
        if seed.kind != "plugin":
            req_nodes = [(seed.kind, seed.id or "")]
        for kind, rid in req_nodes:
            comp = index.component(kind, rid)
            if comp is None or not comp.related:
                continue
            for ref in comp.related:
                if ref not in related_refs:
                    related_refs.append(ref)
                if with_related:
                    rkind, rrid = _parse_related_ref(ref, f"{kind}:{rid} related:")
                    related_seeds.append(Seed.component(rkind, rrid))

    if related_seeds:
        merged = _merge_plans(index, [seed, *related_seeds])
        plan = merged

    return ResolveResult(
        seed=seed,
        plan=plan,
        channel=channel,
        requested=requested,
        pulled=pulled,
        related=related_refs,
        repo_sha=_repo_sha(source_root) if source_root is not None else "",
        degradation=compute_degradation(matrix, plan, index=index),
    )


def resolve_many(
    index: SourceIndex,
    seeds: list[Seed],
    *,
    channel_spec: str | None = None,
    source_root=None,
) -> ResolveResult:
    """Resolve several seeds into ONE merged plan (update mode §6).

    The update base is the installed set: every plugin and standalone
    component of the current lock re-resolves together, duplicates
    collapse, and the topo order stays deterministic.
    """
    channel = parse_channel(channel_spec)
    _channel_epoch_guard(channel, index)
    plan = _merge_plans(index, seeds)
    _check_dependency_pins(index, plan)
    requested = []
    for s in seeds:
        requested.extend(_requested_refs(s, index))
    return ResolveResult(
        seed=Seed(kind="all") if len(seeds) > 1 else seeds[0],
        plan=plan,
        channel=channel,
        requested=requested,
        pulled=[],
        related=[],
        repo_sha=_repo_sha(source_root) if source_root is not None else "",
    )


def _merge_plans(index: SourceIndex, seeds: list[Seed]) -> list[PlanStep]:
    """One deterministic plan over the union closure of several seeds.

    Re-runs the F1 closure per seed into a shared node/edge/via/reason
    graph, then a single topo pass. First seed to claim a node wins its
    provenance (standalone requested beats dep-pulled), mirroring
    build_plan's per-seed semantics.
    """
    from installer.plan import (  # local import: reuse of the F1 internals
        _component_deps,
        _plugin_prereqs,
        _topo,
    )

    from installer.errors import PLUGIN_REF

    nodes: dict = {}
    edges: dict = {}
    via: dict = {}
    reasons: dict = {}

    def absorb_component(node) -> None:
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
            via.setdefault(cur, "standalone")
            reasons.setdefault(cur, "")
            stack.extend(edges[cur])

    for seed in seeds:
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
            continue
        if seed.kind == "plugin":
            pname = seed.id
            assert pname is not None
            if pname not in index.plugins:
                raise InstallerError(
                    DEP_UNKNOWN, f"plugin:{pname} does not exist in the source tree"
                )
            stack = [(pname, None, None)]
            while stack:
                cur_name, reached_via, includer = stack.pop()
                node = plugin_node(cur_name)
                if node in nodes:
                    continue
                if cur_name not in index.plugins:
                    raise InstallerError(
                        PLUGIN_REF,
                        f"plugin:{cur_name} referenced by "
                        f"{f'plugin:{includer}' if includer else 'the seed'} "
                        "does not exist in the source tree",
                    )
                plugin = index.plugins[cur_name]
                nodes[node] = plugin
                edges[node] = _plugin_prereqs(plugin)
                if cur_name == pname:
                    via[node] = "standalone"
                    reasons[node] = "requested"
                elif reached_via == "include":
                    via[node] = f"bundle:{includer}"  # [ORG-v2]/S4 enum: bundle attribution
                    reasons[node] = f"includes-of:{includer}"
                else:
                    via[node] = "standalone"
                    reasons[node] = f"dep-plugin-of:{includer}"
                for kind, ids in plugin.members.items():
                    for comp_id in ids:
                        member = (kind, comp_id)
                        absorb_component(member)
                        if member not in via:
                            via[member] = f"plugin:{cur_name}"
                            reasons[member] = f"member-of:{cur_name}"
                for dep_name in plugin.dependencies:
                    stack.append((dep_name, "dependency", cur_name))
                for inc in plugin.includes:
                    stack.append((inc, "include", cur_name))
            continue
        comp = index.components.get((seed.kind, seed.id or ""))
        if comp is None:
            raise InstallerError(
                DEP_UNKNOWN, f"{seed.kind}:{seed.id} does not exist in the source tree"
            )
        start = (seed.kind, seed.id or "")
        absorb_component(start)
        for node in nodes:
            if isinstance(node, tuple):
                if node == start:
                    via[node] = "standalone"
                    if not reasons.get(node):
                        reasons[node] = "requested"
                elif not reasons.get(node):
                    reasons[node] = f"dep-of:{seed.kind}:{seed.id}"

    missing: list[str] = []
    for node, targets in edges.items():
        for t in targets:
            if t not in nodes:
                missing.append(
                    f"{node if isinstance(node, str) else f'{node[0]}:{node[1]}'} -> "
                    f"{t if isinstance(t, str) else f'{t[0]}:{t[1]}'}"
                )
    if missing:
        raise InstallerError(
            DEP_UNKNOWN, "unresolvable references in source tree: " + "; ".join(sorted(set(missing)))
        )
    order = _topo(nodes, edges)
    return [
        PlanStep(node=n, reason=reasons.get(n, ""), installed_via=via.get(n, "standalone"))
        for n in order
    ]
