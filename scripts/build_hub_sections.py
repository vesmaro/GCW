#!/usr/bin/env python3
"""build_hub_sections.py — fill top-level hub sections from canonical carriers.

hub-architecture epic, phase F1 (lane B). Spec: drafts/spec-component-v1.md
rev 3 — section 2 (corpus numbers), 6.2 (canonical home + resolve order),
7 (carrier granularity), 8.2 (implicit kind by location).

Hub sections (skills/, agents/, instructions/ at the repo root) appear NEXT
TO the legacy carriers; legacy carriers stay until F4. Every hub file is an
exact byte copy of its canonical carrier:

  skills/<name>/SKILL.md        131 unique skills. Canonical home per the
                                resolve order: flat skills-canonical/<n>.SKILL.md
                                first, else the first plugin copy in the
                                installer's canonical plugin order
                                (iter_plugins_ordered). Carrier granularity =
                                directory (spec section 7, F-06): every file of
                                the canonical skill dir is copied, so skills
                                with extra assets (stack-profile/*.md,
                                mcp-builder/server-template/...) land complete.
  instructions/<n>.instructions.md
                                34 global instructions from
                                .github/instructions/. (The plugin-scoped
                                instruction under plugins/<p>/instructions/ is
                                NOT a global instruction and is not copied.)
  agents/<name>.agent.md        46 deployable agents from plugins/*/agents/.
                                Agent identity = file stem (spec F-01).
                                Generator templates (e.g.
                                plugins/gcw-docs/templates/AGENT_TEMPLATE.agent.md)
                                are NOT agents and are never copied.

Deterministic and idempotent: iterations are sorted, output carries no
timestamps, and a re-run over an in-sync tree performs zero writes ("already
in sync"). An existing hub file that diverges byte-wise from its canonical
carrier is an ERROR — never silently overwritten (fail-closed, spec VG-09
spirit). Extra files inside a hub skill dir that the carrier does not have
are reported as drift as well (reported, never deleted). A hub copy the
carrier plan expects but that is ABSENT is an error in --check mode too
(in build mode it is simply created) — `make verify` runs the --check form,
so either kind of drift fails the gate.

Usage:
  python3 scripts/build_hub_sections.py           # build: create missing files
  python3 scripts/build_hub_sections.py --check   # verify only, no writes

Exit codes: 0 = hub in sync (or build completed), 1 = divergence / missing
carrier / missing or diverging hub copy / extra hub file, 2 = usage error.
"""
from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

SKILLS_CANONICAL_DIR = REPO / "skills-canonical"
PLUGINS_DIR = REPO / "plugins"
INSTRUCTIONS_LEGACY_DIR = REPO / ".github" / "instructions"

SKILLS_HUB_DIR = REPO / "skills"
INSTRUCTIONS_HUB_DIR = REPO / "instructions"
AGENTS_HUB_DIR = REPO / "agents"

# Single source of truth for the canonical plugin picker order (spec 6.2:
# "plugins/* in the installer's canonical order"). Reuse the installer's own
# iterator instead of re-implementing GCW_PLUGIN_ORDER here — the two must
# never drift. Import-safe: manage_customizations.py has no module-level
# side effects (main() is __main__-guarded).
sys.path.insert(0, str(REPO / "scripts"))
from manage_customizations import iter_plugins_ordered  # noqa: E402


class HubDivergence(Exception):
    """An existing hub file/carrier relationship failed the byte check."""


def _iter_plugin_dirs_ordered():
    """Yield plugin dirs in the installer's canonical order."""
    for plugin_dir, _data in iter_plugins_ordered():
        yield plugin_dir


def skill_names() -> list[str]:
    """All unique skill names: flat canonical stems + plugin skill dirs.

    Spec 2.1 union formula. integrations/pi is a generated deploy mirror,
    not a source — excluded (spec 6.2 resolve chain: hub -> flat -> plugins).
    """
    names: set[str] = set()
    if SKILLS_CANONICAL_DIR.is_dir():
        for flat in SKILLS_CANONICAL_DIR.glob("*.SKILL.md"):
            names.add(flat.name[: -len(".SKILL.md")])
    for plugin_dir in _iter_plugin_dirs_ordered():
        nested = plugin_dir / "skills"
        if not nested.is_dir():
            continue
        for d in sorted(nested.iterdir()):
            if d.is_dir() and (d / "SKILL.md").exists():
                names.add(d.name)
    return sorted(names)


def resolve_skill_carrier(name: str) -> tuple[str, Path] | None:
    """Canonical carrier of a skill name per spec 6.2 resolve order.

    Sourcing order when the hub itself is being built: skills-canonical/
    first, then plugins/* in the installer's canonical order. Returns
    (carrier_label, carrier_path); carrier_path is a flat file for the
    skills-canonical form and a directory for the plugin form.
    """
    flat = SKILLS_CANONICAL_DIR / f"{name}.SKILL.md"
    if flat.exists():
        return ("skills-canonical", flat)
    for plugin_dir in _iter_plugin_dirs_ordered():
        cand = plugin_dir / "skills" / name
        if (cand / "SKILL.md").exists():
            return (f"plugins/{plugin_dir.name}", cand)
    return None


def instruction_carriers() -> dict[str, Path]:
    """Global instructions: name stem -> legacy source file."""
    carriers: dict[str, Path] = {}
    if INSTRUCTIONS_LEGACY_DIR.is_dir():
        for f in sorted(INSTRUCTIONS_LEGACY_DIR.glob("*.instructions.md")):
            carriers[f.name[: -len(".instructions.md")]] = f
    return carriers


def agent_carriers() -> dict[str, Path]:
    """Deployable agents: stem -> legacy source file (spec 2.1 method).

    Only plugins/<p>/agents/*.agent.md counts; all stems must stay unique.
    Templates living outside agents/ dirs are structurally excluded.
    """
    carriers: dict[str, Path] = {}
    for plugin_dir in _iter_plugin_dirs_ordered():
        agents_dir = plugin_dir / "agents"
        if not agents_dir.is_dir():
            continue
        for f in sorted(agents_dir.glob("*.agent.md")):
            stem = f.stem.replace(".agent", "")
            if stem in carriers:
                prev = carriers[stem]
                if prev.read_bytes() != f.read_bytes():
                    raise HubDivergence(
                        f"agent stem '{stem}' has diverging carriers: "
                        f"{prev.relative_to(REPO)} vs {f.relative_to(REPO)}"
                    )
                continue  # byte-identical legacy copy — canonical pick stands
            carriers[stem] = f
    return carriers


def _match_mode(src: Path, dst: Path) -> None:
    """Align dst's permission bits with the carrier's (e.g. exec scripts)."""
    src_mode = stat.S_IMODE(src.stat().st_mode)
    if stat.S_IMODE(dst.stat().st_mode) != src_mode:
        os.chmod(dst, src_mode)


def sync_file(src: Path, dst: Path, *, check_only: bool) -> str:
    """Make dst an exact byte copy of src. Returns one of the status words.

    in-sync  — dst exists and is already byte-identical (zero content writes;
               permission bits are still aligned with the carrier)
    created  — dst was missing and got the carrier bytes (and mode)
    missing  — check_only mode, dst absent (counted as an error by caller)
    Raises HubDivergence when dst exists with different bytes.
    """
    try:
        data = src.read_bytes()
    except OSError as e:
        raise HubDivergence(f"carrier unreadable: {src.relative_to(REPO)} — {e}") from e
    if dst.exists():
        if dst.is_dir():
            raise HubDivergence(
                f"hub path is a directory where a file is required: "
                f"{dst.relative_to(REPO)}"
            )
        if dst.read_bytes() == data:
            if not check_only:
                _match_mode(src, dst)
            return "in-sync"
        raise HubDivergence(
            f"hub file diverges from its canonical carrier "
            f"(remove it or re-align the carrier, NOT auto-overwritten): "
            f"{dst.relative_to(REPO)} != {src.relative_to(REPO)}"
        )
    if check_only:
        return "missing"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    _match_mode(src, dst)
    return "created"


def _missing_error(dst: Path) -> str:
    """Error text for a hub copy the carrier plan expects but that is absent."""
    return f"missing hub copy (run the regenerator): {dst.relative_to(REPO)}"


def sync_dir_carrier(src: Path, dst: Path, *, check_only: bool) -> tuple[dict[str, int], list[str]]:
    """Sync a directory-form carrier: every carrier file, byte-exact.

    Returns (status counter, [findings]). Findings: extra files present in
    the hub dir but absent from the carrier (drift — reported, never
    deleted), and in check_only mode also missing hub copies (errors — the
    hub copy must mirror the carrier exactly).
    """
    counts = {"created": 0, "in-sync": 0, "missing": 0}
    drift: list[str] = []
    carrier_files = sorted(p for p in src.rglob("*") if p.is_file())
    for f in carrier_files:
        hub_path = dst / f.relative_to(src)
        status = sync_file(f, hub_path, check_only=check_only)
        counts[status] += 1
        if check_only and status == "missing":
            drift.append(_missing_error(hub_path))
    if dst.is_dir():
        carrier_rel = {f.relative_to(src) for f in carrier_files}
        for p in sorted(dst.rglob("*")):
            if p.is_file() and p.relative_to(dst) not in carrier_rel:
                drift.append(
                    f"extra file in hub skill dir (not in carrier "
                    f"{src.relative_to(REPO)}): {p.relative_to(REPO)}"
                )
    return counts, drift


def build_plan() -> dict[str, dict[str, tuple[str, Path, str]]]:
    """Resolve the full hub plan: section -> name -> (label, carrier, form).

    form: "flat-skill" (carrier is a skills-canonical file -> lands at
    skills/<name>/SKILL.md), "dir-skill" (carrier is a plugin skill dir ->
    every file lands under skills/<name>/), "file" (instruction/agent ->
    lands at <section>/<src.name>).
    """
    plan: dict[str, dict[str, tuple[str, Path, str]]] = {
        "skills": {},
        "instructions": {},
        "agents": {},
    }
    for name in skill_names():
        carrier = resolve_skill_carrier(name)
        if carrier is None:
            raise HubDivergence(f"no carrier found for skill '{name}' (spec 6.2 resolve failed)")
        label, src = carrier
        form = "flat-skill" if src.is_file() else "dir-skill"
        plan["skills"][name] = (label, src, form)
    for name, src in instruction_carriers().items():
        plan["instructions"][name] = (".github/instructions", src, "file")
    for stem, src in agent_carriers().items():
        plan["agents"][stem] = (src.parent.relative_to(REPO).as_posix(), src, "file")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify hub sections against canonical carriers without writing",
    )
    args = parser.parse_args()

    try:
        plan = build_plan()
    except HubDivergence as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 1

    errors: list[str] = []
    summary: dict[str, dict[str, int]] = {}

    for section, hub_dir in (
        ("skills", SKILLS_HUB_DIR),
        ("instructions", INSTRUCTIONS_HUB_DIR),
        ("agents", AGENTS_HUB_DIR),
    ):
        counts = {"created": 0, "in-sync": 0, "missing": 0}
        files_total = 0
        for name in sorted(plan[section]):
            label, carrier, form = plan[section][name]
            if form == "dir-skill":
                c, drift = sync_dir_carrier(carrier, hub_dir / name, check_only=args.check)
                errors.extend(drift)
                for k in counts:
                    counts[k] += c[k]
                files_total += sum(c.values())
            elif form == "flat-skill":
                dst = hub_dir / name / "SKILL.md"
                status = sync_file(carrier, dst, check_only=args.check)
                counts[status] += 1
                files_total += 1
                if args.check and status == "missing":
                    errors.append(_missing_error(dst))
            else:  # "file" — instruction / agent
                dst = hub_dir / carrier.name
                status = sync_file(carrier, dst, check_only=args.check)
                counts[status] += 1
                files_total += 1
                if args.check and status == "missing":
                    errors.append(_missing_error(dst))
        summary[section] = {"names": len(plan[section]), "files": files_total, **counts}

    mode = "CHECK" if args.check else "BUILD"
    for section in ("skills", "instructions", "agents"):
        s = summary[section]
        state = "missing" if s["missing"] else ("created" if s["created"] else "already in sync")
        print(
            f"{mode} {section:<12} components={s['names']:<4} files={s['files']:<4} "
            f"created={s['created']:<4} in-sync={s['in-sync']:<4} missing={s['missing']:<4} "
            f"[{state}]"
        )

    if errors:
        print(f"\n✗ Hub parity FAILED — {len(errors)} drift/divergence finding(s):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    total = sum(summary[s]["files"] for s in summary)
    print(
        f"✓ Hub sections in sync: {summary['skills']['names']} skills, "
        f"{summary['instructions']['names']} instructions, "
        f"{summary['agents']['names']} agents ({total} files)"
        + (" — check passed, nothing written" if args.check else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
