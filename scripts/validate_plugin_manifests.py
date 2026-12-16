#!/usr/bin/env python3
"""validate_plugin_manifests.py — plugin manifest schema gate ([ORG-v2]/S3).

Hard step of `make verify` (architectural committee 2026-12-10, contract
§3.2/§4 ORG-S3; ADR 0040). Validates every plugins/*/plugin.json against
schemas/plugin-json.schema.json (jsonschema — an existing dev dependency,
installed by the verify guard) and adds the cross-file rules JSON Schema
cannot express:

  - dangling dependency: every dependency name must resolve to an
    existing plugin manifest. The cascade manifest (dependencies ->
    gcw-code-review + gcw-security) is the first live case. The installer
    enforces the same rule at resolve time (PLUGIN-REF,
    installer/index.py:527); this gate catches it at wave gate time.
  - includes ∩ dependencies ≠ ∅ (mirror of the installer PLUGIN_OVERLAP
    gate, installer/index.py:503). [ORG-v2] model: departments hold
    gcw-core in dependencies, bundles hold members in includes.
  - self-reference: a manifest must not name itself (PLUGIN-REF shape).
  - department -> base unit (rule R1, [ORG-v2]/S4 enforcing — the TL
    decision from the ORG-S3 tail): a manifest with type=department
    must declare gcw-core in dependencies (gcw-core itself is exempt —
    it does not declare itself; bundles are exempt — they hold members
    in includes; untyped consoles are exempt until their class is
    finalized, ORG-S6). Until this gate the rule was data without a
    check.

Verdict rows in the check_catalog glue style; fail-closed — a manifest
that cannot be read is a FAIL with its path, never a silent pass.

Exit codes: 0 = every manifest PASS; 1 = at least one manifest FAIL;
2 = usage or configuration error (unknown argument; a tree without
plugins/; the schema missing or not compilable; jsonschema missing).

Usage: python3 scripts/validate_plugin_manifests.py [--root DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCHEMA = Path("schemas") / "plugin-json.schema.json"
PLUGINS = "plugins"

PASS, FAIL = "PASS", "FAIL"
EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


class GateError(Exception):
    """The gate cannot run on this tree (exit 2)."""


@dataclass
class Row:
    manifest: str
    detail: str = ""
    findings: list[str] = field(default_factory=list)

    @property
    def state(self) -> str:
        return FAIL if self.findings else PASS


def _load_validator(root: Path):
    path = root / SCHEMA
    if not path.is_file():
        raise GateError(f"schema missing: {SCHEMA}")
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateError(f"schema cannot be loaded: {SCHEMA} ({exc})") from exc
    try:
        import jsonschema
    except ImportError as exc:
        raise GateError(
            "jsonschema not installed - run `make verify` once (it installs "
            "requirements-dev.txt) or `pip install jsonschema`"
        ) from exc
    try:
        jsonschema.Draft7Validator.check_schema(schema)
    except jsonschema.SchemaError as exc:
        raise GateError(f"schema is not a valid draft-07 document: {SCHEMA} ({exc.message})") from exc
    return jsonschema.Draft7Validator(schema)


def _dep_names(data: object, findings: list[str]) -> list[str]:
    """Dependency names from slug strings and {name, version} records."""
    names: list[str] = []
    deps = data.get("dependencies", []) if isinstance(data, dict) else []
    if not isinstance(deps, list):
        return names  # a non-list is the schema's finding, not ours
    for i, dep in enumerate(deps):
        if isinstance(dep, str):
            names.append(dep)
        elif isinstance(dep, dict) and isinstance(dep.get("name"), str):
            names.append(dep["name"])
        else:
            findings.append(
                f"malformed dependencies[{i}] - expected a slug string or a {{name, version}} record"
            )
    return names


def _include_names(data: object) -> list[str]:
    includes = data.get("includes", []) if isinstance(data, dict) else []
    if not isinstance(includes, list):
        return []  # schema violation, already reported
    return [str(x) for x in includes]


def run_gate(root: Path) -> list[Row]:
    plugins_dir = root / PLUGINS
    if not plugins_dir.is_dir():
        raise GateError(f"not a GCW checkout (no plugins/): {root}")
    validator = _load_validator(root)

    rows: list[Row] = []
    per_row: list[tuple[Row, str, object]] = []  # (row, dir name, manifest data)
    parsed: dict[str, str] = {}  # manifest "name" -> dir name (NAME_DUP mirror)
    for pdir in sorted(plugins_dir.iterdir()):
        if not pdir.is_dir():
            continue
        rel = pdir.relative_to(root).as_posix()
        mpath = pdir / "plugin.json"
        if not mpath.is_file():
            rows.append(Row(rel, detail="no manifest", findings=[f"{rel}: plugin directory without plugin.json"]))
            continue
        try:
            data = json.loads(mpath.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            rows.append(Row(rel, detail="unreadable", findings=[f"{rel}: unreadable manifest ({exc})"]))
            continue
        if not isinstance(data, dict):
            rows.append(Row(rel, detail="unreadable", findings=[f"{rel}: manifest is not a JSON object"]))
            continue
        findings = [
            f"schema violation at {'/'.join(str(p) for p in error.absolute_path) or '(root)'} - {error.message}"
            for error in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
        ]
        row = Row(rel, findings=findings)
        rows.append(row)
        name = str(data.get("name", pdir.name))
        if name in parsed:
            row.findings.append(f"plugin name {name!r} declared twice (also in plugins/{parsed[name]})")
        else:
            parsed[name] = pdir.name
        per_row.append((row, pdir.name, data))

    for row, dirname, data in per_row:
        name = str(data.get("name", dirname))
        deps = _dep_names(data, row.findings)
        includes = _include_names(data)
        row.detail = f"{len(deps)} dependency(ies), {len(includes)} include(s)"
        for dep in deps:
            if dep == name:
                row.findings.append(f"manifest references itself in dependencies: {dep!r}")
            elif dep not in parsed:
                row.findings.append(f"dangling dependency {dep!r} - no plugins/{dep}/plugin.json")
        for inc in sorted(set(includes)):
            if inc == name:
                row.findings.append(f"manifest references itself in includes: {inc!r}")
            elif inc in deps:
                row.findings.append(
                    f"includes ∩ dependencies ≠ ∅ ({inc}) - departments hold gcw-core in "
                    "dependencies, bundles hold members in includes ([ORG-v2] S3)"
                )
        # Rule R1 enforcing ([ORG-v2]/S4, TL decision from the ORG-S3 tail):
        # type=department ⇒ the base unit gcw-core is a structural
        # dependency. The base unit itself does not declare itself;
        # bundles hold members in includes; untyped consoles stay exempt
        # until ORG-S6 finalizes their class.
        if data.get("type") == "department" and name != "gcw-core" and "gcw-core" not in deps:
            row.findings.append(
                "department without the base unit dependency: dependencies must "
                "declare 'gcw-core' (rule R1, [ORG-v2] S4)"
            )
    return rows


def render(rows: list[Row], root: Path) -> str:
    out = [
        f"MANIFEST SCHEMA GATE ([ORG-v2]/S3) - root {root}",
        f"{'manifest':<24} {'verdict':<7} {'detail':<36} findings",
    ]
    for row in rows:
        out.append(f"{row.manifest:<24} {row.state:<7} {row.detail:<36} {'-'}")
        out.extend(f"    - {finding}" for finding in row.findings)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plugin manifest schema gate ([ORG-v2]/S3)."
    )
    parser.add_argument("--root", type=Path, default=REPO, help="repository root to check (default: this repo)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        rows = run_gate(root)
    except GateError as exc:
        print(f"MANIFEST SCHEMA GATE: cannot run - {exc}", file=sys.stderr)
        return EXIT_USAGE
    print(render(rows, root))
    red = [row.manifest for row in rows if row.state == FAIL]
    if red:
        print(f"VERDICT: FAIL - {len(red)} manifest(s) red: {', '.join(red)}")
        return EXIT_FAIL
    print(f"VERDICT: PASS - {len(rows)} manifest(s)")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
