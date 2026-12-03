#!/usr/bin/env python3
"""Pi render-parity check (Ф3 oracle): fresh legacy bridge vs engine render.

Since the Ф3 decommit the repo carries no committed pi artifacts
(integrations/pi/agents|skills were removed from git), so the honesty of
the pi pipeline rests on the TWO render implementations agreeing:

- the LEGACY bridge assembly (integrations/pi/build-bridge.py main():
  pass 1 name registry, pass 2 agent assembly, pass 3 skill mirroring),
  rendered fresh into a temp dir via
  installer.profiles._legacy.bridge_render();
- the ENGINE pi profile (installer/profiles/pi.py render_component), which
  imports the bridge's transform primitives but runs its own assembly —
  the implementation that actually deploys on install.

Byte disagreement between the two is the cutover finding-A class (the
2026-11-24 plugin-skills attachment loss rendered 46 drifted agents while
the skill gates stayed green). This check is the repo-scale net for that
class, runnable standalone:

    python3 scripts/pi_render_check.py            # repo root
    python3 scripts/pi_render_check.py --root DIR # another source tree

Exit codes: 0 = renders byte-identical, 1 = drift/missing (fail closed),
2 = usage error. Nothing is ever written to the source tree.

Machine consumers: the Makefile `pi-render-check` target and the
release-train mirror gate (scripts/release_preflight.py pi_mirror_gate).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[1]
if str(REPO_DEFAULT) not in sys.path:
    sys.path.insert(0, str(REPO_DEFAULT))  # the `installer` package lives here


def engine_render(source_root: Path) -> dict[tuple[str, str, str], bytes]:
    """The engine pi profile's render over `source_root`, in memory.

    Same geometry as the bridge render keys: ("agent", "<slug>.md", "") and
    ("skill", "<name>", "<relfile>"). Nothing is written anywhere: the
    render_component deployments are collected, not executed, and the
    profile's targets dirs point into a throwaway temp root. A fresh empty
    Ownership registry = no consumed-foreign skips (a pure render, the
    dual-run geometry)."""
    from installer.index import build_index
    from installer.engine import RunContext
    from installer.ownership import Ownership
    from installer.plan import PlanStep
    from installer.profiles import get_profile, resolve_targets

    root = Path(source_root)
    idx = build_index(root)
    with tempfile.TemporaryDirectory(prefix="gcw-pi-render-targets-") as td:
        targets = resolve_targets(
            "pi",
            agents_dir=str(Path(td) / "agents"),
            agent_dir=str(Path(td) / "agent"),
            source_root=root,
        )
        ctx = RunContext(index=idx, source_root=root, repo_canonical="pi-render-check")
        ctx.state["ownership"] = Ownership()
        profile = get_profile("pi")()
        profile.begin_run(ctx, targets)
        rendered: dict[tuple[str, str, str], bytes] = {}
        for key in sorted(idx.components):
            kind = key[0]
            if kind not in ("agent", "skill"):
                continue  # instruction/rule/prompt have no pi file channel
            comp = idx.components[key]
            step = PlanStep(node=comp.key, reason="all", installed_via="pi-render-check")
            for dep in profile.render_component(step, targets, ctx):
                for fname, data in dep.files.items():
                    if dep.is_dir:
                        rendered[("skill", dep.final.name, fname)] = data
                    else:
                        rendered[("agent", fname, "")] = data
        return rendered


def pi_exclusions(source_root: Path) -> tuple[str, ...]:
    """The pi "native skill wins" skip-set (integrations/pi/exclusions.txt).

    The engine deliberately does NOT deploy these names; the bridge
    mirrors whatever the source corpus carries. A name that is excluded
    AND absent from the corpus is a no-op, so this only matters when the
    corpus still carries one — reported as a contract line, not a diff."""
    path = Path(source_root) / "integrations" / "pi" / "exclusions.txt"
    if not path.is_file():
        return ()
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return tuple(names)


def compare(
    root: Path,
    *,
    bridge: dict[tuple[str, str, str], bytes] | None = None,
    engine: dict[tuple[str, str, str], bytes] | None = None,
) -> tuple[int, str]:
    """Render-parity verdict over one source tree.

    Returns (rc, report): rc 0 = byte-identical (exclusions reported as
    contract lines), rc 1 = any drift, missing renderer, or empty render
    (a silently empty oracle is a coverage hole, never a pass)."""
    from installer.pi_bridge import bridge_render

    root = Path(root)
    lines: list[str] = []
    try:
        bridge = bridge_render(root) if bridge is None else bridge
    except Exception as e:  # InstallerError(RENDER_DRIFT) and import-time failures
        return 1, f"pi render check: bridge render unavailable — {e}"
    try:
        engine = engine_render(root) if engine is None else engine
    except Exception as e:
        return 1, f"pi render check: engine render unavailable — {e}"
    if not bridge or not engine:
        return 1, (
            "pi render check: empty render (bridge "
            f"{len(bridge)} entries, engine {len(engine)} entries) — fail closed"
        )

    excluded = set(pi_exclusions(root))
    contract_lines: list[str] = []
    diffs: list[str] = []

    def _key_label(key: tuple[str, str, str]) -> str:
        kind, name, rel = key
        return f"agent {name}" if kind == "agent" else f"skill {name}/{rel}"

    for key in sorted(set(bridge) - set(engine)):
        if key[0] == "skill" and key[1] in excluded:
            contract_lines.append(
                f"  contract: skill {key[1]} excluded (native Pi skill wins) — "
                "the bridge mirrors it, the engine skips it by design"
            )
            continue
        diffs.append(f"{_key_label(key)} (bridge renders it, engine does not)")
    for key in sorted(set(engine) - set(bridge)):
        diffs.append(f"{_key_label(key)} (engine renders it, bridge does not)")
    for key in sorted(set(bridge) & set(engine)):
        if bridge[key] != engine[key]:
            diffs.append(f"{_key_label(key)} (byte drift)")

    agents = sum(1 for k in bridge if k[0] == "agent")
    skills = {k[1] for k in bridge if k[0] == "skill"}
    lines.append(f"bridge render: {agents} agents, {len(skills)} skills")
    agents_e = sum(1 for k in engine if k[0] == "agent")
    skills_e = {k[1] for k in engine if k[0] == "skill"}
    lines.append(f"engine render: {agents_e} agents, {len(skills_e)} skills")
    lines.extend(contract_lines)
    if diffs:
        lines.append(f"pi render check: FAIL — {len(diffs)} diffs")
        lines.extend(f"  {d}" for d in diffs)
        lines.append(
            "The two pi render pipelines disagree (cutover finding-A class). "
            "Fix the engine profile or the bridge assembly, then re-run."
        )
        return 1, "\n".join(lines)
    lines.append(
        f"pi render check: PASS — 0 diffs over {agents} agents and "
        f"{len(skills)} skills (byte-identical renders)"
    )
    return 0, "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None, help="source tree root (default: the repo this script lives in)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_DEFAULT
    rc, report = compare(root)
    print(report)
    return rc


if __name__ == "__main__":
    sys.exit(main())
