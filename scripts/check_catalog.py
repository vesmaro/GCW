#!/usr/bin/env python3
"""check_catalog.py — catalog gate of the skill catalog (M-class, [ORG-v2]/S2).

Hard step of `make verify` (architectural committee 2026-12-10, contract
§3.2 and §4 ORG-S2; ADR 0040). Stdlib only; verdict rows in the
gcw_ci_gates glue style; fail-closed — a leg that cannot be evaluated is
a FAIL, never a silent pass. Leg numbering: skill stocktake 2026-12-10 §1.

  2c  canonical <-> sync map, both ways: every skills-canonical/<n>.SKILL.md
      has a SHARED_SKILLS entry (scripts/sync_shared_skills.py) and every
      entry has its file. A canonical file outside the map is the
      unmanaged drift the stocktake found.
  2d  unmanaged legs: a skill carried by 2+ plugins with no map entry has
      no sync to hold it — every file of its directory must be
      byte-identical (MD5) across all legs and the hub copy skills/<n>/.
  2e  docs registry <-> catalog: docs/en/registry/skills.md lists exactly
      the canonical files and exactly the plugin-local legs, both ways.
  2s  shipped surfaces (skills/, agents/, instructions/,
      .github/instructions/, plugins/): no pointer to a concrete internal
      draft or scratch file, no machine path. A trust-class glob pattern
      (`drafts/**`, `scratch/**` — exemption class W-1) is a
      classification, not a pointer, and passes; a generic home-relative
      path (`~/.gcw/…`) names no desk and passes. The precedent patterns
      are imported from the one portability-policy module, so the VS Code
      plugin validator and this gate cannot drift apart.
  2t  plugin manifests <-> plugin-local skill legs, both ways
      ([ORG-v2]/S3 secondment registry): every skill directory under
      plugins/<p>/skills/ must be declared in that plugin's plugin.json
      `skills:` (a copy without a declaration = FAIL with its path —
      committee verdict on II.4), and every `skills:` entry must have its
      plugin-local leg (a declaration without a copy = FAIL). A plugin
      directory without plugin.json is a FAIL: the declaration registry
      must be complete.

Exit codes: 0 = every leg PASS; 1 = at least one leg FAIL; 2 = usage or
configuration error (unknown argument; a tree without plugins/ and
skills/; a sync map that cannot be loaded).

Usage: python3 scripts/check_catalog.py [--root DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from installer.vscode_plugin_build import DRAFTS_PATH_RE, HOME_PATH_RE  # noqa: E402

PASS, FAIL = "PASS", "FAIL"
EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2
FLAT = ".SKILL.md"
SYNC_MAP = Path("scripts") / "sync_shared_skills.py"
REGISTRY = Path("docs") / "en" / "registry" / "skills.md"
SURFACES = ("skills", "agents", "instructions", ".github/instructions", "plugins")
CANONICAL_SECTION, LOCAL_SECTION = "## Canonical skills", "## Plugin-local skills"
# Same shape as the precedent drafts pattern (ADR-0039 sanitization).
SCRATCH_PATH_RE = re.compile(r"(?<![\w/.@-])scratch/[\w.@/-]*", re.IGNORECASE)
POINTER_PATTERNS = (
    ("internal draft", DRAFTS_PATH_RE),
    ("scratch", SCRATCH_PATH_RE),
    ("machine path", HOME_PATH_RE),
)
GLOB = "*"  # first character after `drafts/` in a trust-class pattern (`drafts/**`)


class GateError(Exception):
    """The gate cannot run on this tree (exit 2)."""


@dataclass
class Leg:
    gate: str
    source: str
    detail: str = ""
    findings: list[str] = field(default_factory=list)

    @property
    def state(self) -> str:
        return FAIL if self.findings else PASS


@dataclass
class Catalog:
    root: Path
    legs: dict[str, list[tuple[str, Path]]]  # skill -> [(plugin, skill dir)]
    hub: dict[str, Path]                     # skill -> skills/<name>/
    canonical: dict[str, Path]               # skill -> skills-canonical/<name>.SKILL.md
    shared: dict[str, str]                   # SHARED_SKILLS: skill -> canonical file name


def load_catalog(root: Path) -> Catalog:
    """Index the tree; the sync map is read from the tree under check."""
    if not (root / "plugins").is_dir() or not (root / "skills").is_dir():
        raise GateError(f"not a GCW checkout (no plugins/ and skills/): {root}")
    legs: dict[str, list[tuple[str, Path]]] = {}
    for skill_md in sorted(root.glob("plugins/*/skills/*/SKILL.md")):
        legs.setdefault(skill_md.parent.name, []).append((skill_md.parts[-4], skill_md.parent))
    hub = {p.parent.name: p.parent for p in root.glob("skills/*/SKILL.md")}
    canonical = {p.name[: -len(FLAT)]: p for p in root.glob(f"skills-canonical/*{FLAT}")}
    spec = importlib.util.spec_from_file_location("catalog_sync_map", root / SYNC_MAP)
    try:
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        shared = dict(module.SHARED_SKILLS)
    except (AttributeError, OSError, SyntaxError, TypeError, ValueError) as exc:
        raise GateError(f"sync map cannot be loaded: {SYNC_MAP} ({exc})") from exc
    return Catalog(root, legs, hub, canonical, shared)


def leg_sync_map(cat: Catalog) -> Leg:
    """2c — every canonical file is mapped and every map entry has its file."""
    leg = Leg("2c", "canonical<->sync-map")
    for name in sorted(set(cat.canonical) - set(cat.shared)):
        rel = cat.canonical[name].relative_to(cat.root).as_posix()
        leg.findings.append(f"canonical file outside SHARED_SKILLS (unmanaged drift): {rel}")
    for name, filename in sorted(cat.shared.items()):
        if name not in cat.canonical:
            leg.findings.append(f"SHARED_SKILLS entry without canonical file: {name} -> {filename}")
        elif cat.canonical[name].name != filename:
            leg.findings.append(f"SHARED_SKILLS file name does not name the skill: {name} -> {filename}")
    leg.detail = f"{len(cat.canonical)} canonical file(s), {len(cat.shared)} map entries"
    return leg


def _md5(path: Path) -> str | None:
    return hashlib.md5(path.read_bytes()).hexdigest() if path.is_file() else None


def leg_unmanaged_parity(cat: Catalog) -> Leg:
    """2d — unmanaged multi-plugin skills: every file identical across legs and hub."""
    leg = Leg("2d", "unmanaged-leg-parity")
    unmanaged = sorted(n for n, legs in cat.legs.items() if n not in cat.shared and len(legs) >= 2)
    for name in unmanaged:
        parties = [(f"plugins/{plugin}", skill_dir) for plugin, skill_dir in cat.legs[name]]
        if name in cat.hub:
            parties.append(("skills", cat.hub[name]))
        else:
            leg.findings.append(f"{name}: no hub copy skills/{name}/SKILL.md")
        names = sorted(
            {f.relative_to(d).as_posix() for _, d in parties for f in d.rglob("*") if f.is_file()}
        )
        for rel in names:
            missing = [label for label, d in parties if not (d / rel).is_file()]
            if missing:
                leg.findings.append(f"{name}/{rel}: missing in {', '.join(missing)}")
            elif len({_md5(d / rel) for _, d in parties}) > 1:
                leg.findings.append(f"{name}/{rel}: divergent MD5 across {', '.join(l for l, _ in parties)}")
    leg.detail = f"{len(unmanaged)} unmanaged multi-plugin skill(s): {', '.join(unmanaged) or 'none'}"
    return leg


def _registry_rows(text: str, heading: str, width: int) -> set[tuple[str, ...]] | None:
    """First `width` cells of every table row under `heading`; None if the section is absent."""
    rows: set[tuple[str, ...]] = set()
    section = seen = False
    for line in text.splitlines():
        if line.startswith("## "):
            section = line.startswith(heading)
            seen = seen or section
        elif section and line.startswith("| ") and not line.startswith("| Skill"):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if len(cells) >= width:
                rows.add(tuple(cells[:width]))
    return rows if seen else None


def leg_registry(cat: Catalog) -> Leg:
    """2e — the docs registry and the catalog name the same skills, both ways."""
    leg = Leg("2e", "docs-registry<->catalog")
    path = cat.root / REGISTRY
    if not path.is_file():
        leg.findings.append(f"registry missing: {REGISTRY} (run `make registry`)")
        return leg
    text = path.read_text(encoding="utf-8", errors="replace")
    listed_canonical = _registry_rows(text, CANONICAL_SECTION, 1)
    listed_local = _registry_rows(text, LOCAL_SECTION, 2)
    if listed_canonical is None or listed_local is None:
        leg.findings.append(f"registry section not found under {REGISTRY} (generator format changed?)")
        return leg
    listed_canonical = {row[0] for row in listed_canonical}
    local = {
        (name, plugin)
        for name, legs in cat.legs.items() if name not in cat.canonical
        for plugin, _ in legs
    }
    for name in sorted(listed_canonical - set(cat.canonical)):
        leg.findings.append(f"registry canonical row without canonical file: {name}")
    for name in sorted(set(cat.canonical) - listed_canonical):
        leg.findings.append(f"canonical file without registry row: {name}")
    for name, plugin in sorted(listed_local - local):
        leg.findings.append(f"registry plugin-local row without leg: plugins/{plugin}/skills/{name}")
    for name, plugin in sorted(local - listed_local):
        leg.findings.append(f"plugin leg without registry row: plugins/{plugin}/skills/{name}")
    leg.detail = f"{len(listed_canonical)} canonical + {len(listed_local)} plugin-local row(s) vs catalog"
    return leg


def leg_surfaces(cat: Catalog) -> Leg:
    """2s — shipped surfaces carry no internal-draft/scratch pointer, no machine path."""
    leg = Leg("2s", "shipped-surfaces")
    scanned = 0
    for surface in SURFACES:
        for path in sorted((cat.root / surface).rglob("*")):
            if not path.is_file():
                continue
            data = path.read_bytes()
            if b"\0" in data[:8192]:
                continue  # binary asset
            scanned += 1
            where = path.relative_to(cat.root).as_posix()
            for lineno, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
                for label, pattern in POINTER_PATTERNS:
                    for match in pattern.finditer(line):
                        if label != "machine path" and line[match.end():].startswith(GLOB):
                            continue  # trust-class pattern: a classification, not a pointer
                        leg.findings.append(f"{where}:{lineno}: {label} pointer `{match.group(0)}`")
    leg.detail = f"{scanned} text file(s) under {', '.join(SURFACES)}"
    return leg


def leg_manifest_declarations(cat: Catalog) -> Leg:
    """2t — plugin-local skill legs <-> plugin.json `skills:`, both ways.

    [ORG-v2]/S3 secondment registry (committee verdict on II.4): the
    declaration, not a manual removal, is the only legal way for a copy
    to stop existing, so the check fails closed in both directions and
    names the path of every divergence.
    """
    leg = Leg("2t", "manifest<->plugin-legs")
    declared: dict[str, set[str]] = {}
    for pdir in sorted((cat.root / "plugins").iterdir()):
        if not pdir.is_dir():
            continue
        rel = pdir.relative_to(cat.root).as_posix()
        mpath = pdir / "plugin.json"
        if not mpath.is_file():
            leg.findings.append(f"{rel}: plugin directory without plugin.json")
            declared[pdir.name] = set()
            continue
        try:
            data = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            leg.findings.append(f"{rel}: unreadable manifest ({exc})")
            declared[pdir.name] = set()
            continue
        skills = data.get("skills", []) if isinstance(data, dict) else []
        if not isinstance(skills, list) or not all(isinstance(x, str) for x in skills):
            leg.findings.append(f"{rel}: malformed `skills` - expected a list of skill names")
            skills = []
        declared[pdir.name] = set(skills)
    # direction A: a copy/quote without a declaration
    for name, parties in sorted(cat.legs.items()):
        for plugin, skill_dir in parties:
            if name not in declared.get(plugin, set()):
                leg.findings.append(
                    f"plugin skill leg without declaration: "
                    f"{skill_dir.relative_to(cat.root).as_posix()}"
                )
    # direction B: a declaration without a copy/quote
    for plugin, names in sorted(declared.items()):
        for name in sorted(names):
            if not (cat.root / "plugins" / plugin / "skills" / name / "SKILL.md").is_file():
                leg.findings.append(
                    f"declaration without plugin skill leg: plugins/{plugin}/skills/{name} "
                    f"(plugin.json skills: '{name}')"
                )
    leg.detail = (
        f"{len(declared)} plugin manifest(s), "
        f"{sum(len(v) for v in declared.values())} declared skill(s)"
    )
    return leg


LEGS = (leg_sync_map, leg_unmanaged_parity, leg_registry, leg_surfaces, leg_manifest_declarations)


def run_gate(root: Path) -> list[Leg]:
    """One Leg per check, in gate order; raises GateError when the tree cannot be indexed."""
    catalog = load_catalog(root)
    return [leg(catalog) for leg in LEGS]


def render(legs: list[Leg], root: Path) -> str:
    out = [
        f"CATALOG GATE ([ORG-v2]/S2) - root {root}",
        f"{'gate':<6} {'verdict':<7} {'source':<24} detail",
    ]
    for leg in legs:
        out.append(f"{leg.gate:<6} {leg.state:<7} {leg.source:<24} {leg.detail}")
        out.extend(f"    - {finding}" for finding in leg.findings)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Catalog gate of the skill catalog ([ORG-v2]/S2).")
    parser.add_argument("--root", type=Path, default=REPO, help="repository root to check (default: this repo)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        legs = run_gate(root)
    except GateError as exc:
        print(f"CATALOG GATE: cannot run - {exc}", file=sys.stderr)
        return EXIT_USAGE
    print(render(legs, root))
    red = [leg.gate for leg in legs if leg.state == FAIL]
    if red:
        print(f"VERDICT: FAIL - {len(red)} leg(s) red: {', '.join(red)}")
        return EXIT_FAIL
    print("VERDICT: PASS")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
