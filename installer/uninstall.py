"""R3 uninstall pre-check ([ORG-v2] rule R3, ADR 0040 / contract §3.2).

Rule R3: uninstalling the base unit (or any structurally depended-upon
plugin) while dependents live = REFUSED with enumeration. Two hard
requirements from the committee verdict:

- the dependents' closure is computed over the INSTALLED SET — the
  profile lock (gcw.lock), never the fresh source tree. A manifest that
  newly declares a dependency must not cause a false refusal (the
  "ложный отказ" precedent);
- the legal full teardown seed ``all`` survives: R3 guards a
  TARGETED removal, never the whole-installation teardown.

Mechanics reuse the F1 graph internals (installer.plan): a plugin's
structural prereqs are ``_plugin_prereqs`` (members + ``dependencies[]``
+ ``includes[]``), and the consumers' closure is a plain BFS over those
edges restricted to the installed plugin set.

The file-removal flow itself arrives with F2 uninstall scope (design §6
mode table); this module is the gate that boundary runs BEFORE any
removal exists — ``python3 -m installer uninstall plugin:gcw-core``
refuses with the enumeration today, and ``uninstall all`` passes the
pre-check by design.
"""

from __future__ import annotations

from pathlib import Path

from installer.errors import (
    InstallerError,
    R3_DEPENDENTS,
    RefusedError,
)
from installer.index import SourceIndex
from installer.lock import LockParseError, load as load_lock
from installer.plan import _plugin_prereqs, plugin_node


def installed_dependents(
    index: SourceIndex, installed: set[str], target: str
) -> dict[str, list[str]]:
    """Consumers of `target` among the INSTALLED plugin set, with chains.

    Returns ``{consumer_name: [plugin names, consumer ... target]}`` —
    one shortest structural chain per consumer, over dependency+include
    edges restricted to `installed` (the lock, not the fresh tree)."""
    consumers: dict[str, list[str]] = {name: [] for name in installed}
    for name in sorted(installed):
        plugin = index.plugins.get(name)
        if plugin is None:
            continue  # installed but vanished from the tree: no edges to walk
        for prereq in _plugin_prereqs(plugin):
            if isinstance(prereq, str) and prereq.startswith("plugin:"):
                dep = prereq.split(":", 1)[1]
                if dep != name and dep in installed:
                    consumers[dep].append(name)
    # BFS from target along the consumer adjacency; parent map for chains
    target_ref = plugin_node(target)
    chains: dict[str, list[str]] = {}
    reached: dict[str, list[str]] = {target: [target]}
    frontier = [target]
    while frontier:
        cur = frontier.pop(0)
        for consumer in sorted(consumers.get(cur, [])):
            if consumer in reached:
                continue
            reached[consumer] = reached[cur] + [consumer]
            frontier.append(consumer)
    for consumer, chain in reached.items():
        if consumer != target:
            chains[consumer] = chain
    return chains


def guard_uninstall(index: SourceIndex, lock_path: Path, target_ref: str) -> list[str]:
    """The R3 pre-check for one uninstall request.

    - ``all``: the legal full teardown — always passes (R3 does not
      apply to removing the whole installation at once);
    - ``plugin:<name>`` (or a bare plugin name): REFUSED (R3-DEPENDENTS)
      with the per-consumer enumeration when any INSTALLED plugin still
      reaches the target structurally; an unreadable lock refuses
      fail-closed (the installed set cannot be known).

    Returns the enumeration (and is a no-op pass) when the removal is
    not structurally blocked."""
    target_ref = (target_ref or "").strip()
    if not target_ref or target_ref == "all":
        return []  # full teardown: R3 never applies (rule R3 wording)
    target = target_ref.split(":", 1)[1] if target_ref.startswith("plugin:") else target_ref
    if not lock_path.is_file():
        return []  # nothing installed through this engine profile
    try:
        lock = load_lock(lock_path)
    except LockParseError as exc:
        raise InstallerError(
            "LOCK-UNPARSEABLE",
            f"{lock_path} is not a parseable gcw.lock — the R3 installed-set "
            f"closure cannot be computed (fail-closed): {exc}",
        ) from exc
    installed = set(lock.plugin_map())
    if target not in installed:
        return []  # not engine-installed: nothing to guard (surface is foreign)
    chains = installed_dependents(index, installed, target)
    if not chains:
        return []
    lines = [
        f"uninstall {plugin_node(target)} REFUSED (R3, [ORG-v2]): "
        f"{len(chains)} installed plugin(s) still depend on it structurally",
        "closure computed over the INSTALLED set (the profile lock), not the fresh tree:",
    ]
    for consumer in sorted(chains):
        # chains[consumer] runs target -> ... -> consumer (BFS parents);
        # the enumeration reads consumer -> ... -> target.
        chain = " -> ".join(plugin_node(n) for n in reversed(chains[consumer]))
        lines.append(f"  - {chain}")
    lines.append(
        "uninstall the dependents first, or use the full teardown seed 'all' "
        "(the only legal way to remove the whole installation at once)"
    )
    raise RefusedError(R3_DEPENDENTS, "\n".join(lines))
