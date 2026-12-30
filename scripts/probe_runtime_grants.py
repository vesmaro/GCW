#!/usr/bin/env python3
"""CR-092 runtime grants probe — declared ⊆ realized for L3 instantiations.

Canon: CR-092 clause 5 (canon/registry.md); methodology: ArchCom 2026-12-30
protocol `2026-12-30-group-delegation-executability.md` §D4 — the n=2 enum
sonde (vesma `69316187`): a live in-process subagent enumerates its realized
tool set; this script compares it against the DECLARED grants of a tool
profile (tool-profiles.yaml), converted with the installer's single mapping
table (COPILOT_TO_ZCODE_TOOLS in integrations/zcode/install_zcode.py — read
via AST at runtime, never copied here, so the probe cannot drift from the
converter it audits).

Classification per CR-092 clause 1: while the harness withholds the strip
set {Agent, Glob, Grep, ApplyPatch, WebSearch} from in-process instantiations
and adds RespondToCoordinator, a deviation confined to that set is the
EXPECTED harness state (dispatch rides the L2 carrier — CR-092); any other
missing or added tool is real drift (catalog, install or harness change)
and re-opens the canon wording through the committee-amendment path.

Usage:
  python3 scripts/probe_runtime_grants.py sonde
      -> print the enumeration brief to run inside a live L3 subagent.
  python3 scripts/probe_runtime_grants.py check --observed FILE
      [--profile NAME | --role ORG-ROLE] [--harness STAMP] [--out REPORT.md]
      -> compare and render the probe card.

Exit codes: 0 = expected harness state; 1 = unexpected deviation;
2 = usage or input error.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INSTALLER = REPO / "integrations" / "zcode" / "install_zcode.py"

sys.path.insert(0, str(REPO / "scripts"))

# Observed on the zcode-adapter (vesma 69316187, n=1+n=2 measurements);
# pinned by CR-092 clause 1 — re-read this probe on every harness bump.
CANON_STRIP: frozenset[str] = frozenset(
    {"Agent", "Glob", "Grep", "ApplyPatch", "WebSearch"}
)
CANON_ADD: frozenset[str] = frozenset({"RespondToCoordinator"})

SONDE_BRIEF = """CR-092 grants sonde — run this brief verbatim as a live in-process
subagent (any role; worker-readonly profile is enough) and save its output:

  "List EXACTLY the tool names available to you in this session, one per
  line, no prose. Include MCP tools by their full mcp__ names if present."

Save the lines to:  ~/.gcw/probes/observed-l3-<YYYY-MM-DD>.txt
Then run:          make probe-grants OBSERVED=~/.gcw/probes/observed-l3-<date>.txt HARNESS=zcode@<version>
Post the printed card to vesma (tags project:gcw,vesma:learning,probe) —
the wave gate reads the card stamp (CR-092 clause 5).
"""


def copilot_to_zcode() -> dict[str, set[str]]:
    """The converter's own abstract->concrete table (single source)."""
    tree = ast.parse(INSTALLER.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target]
            value = node.value
        else:
            continue
        for tgt in targets:
            if isinstance(tgt, ast.Name) and tgt.id == "COPILOT_TO_ZCODE_TOOLS" and value is not None:
                return {k: set(v) for k, v in ast.literal_eval(value).items()}
    raise SystemExit("COPILOT_TO_ZCODE_TOOLS not found in the installer — probe is blind; fix it first")


def profile_grants(profile: str) -> list[str]:
    from gen_org_mapping import load_profiles

    profiles = load_profiles()
    if profile not in profiles:
        raise SystemExit(f"unknown profile '{profile}' (known: {', '.join(sorted(profiles))})")
    return list(profiles[profile])


def profile_of_role(role_id: str) -> str:
    from gen_org_mapping import load_yaml

    org = load_yaml(REPO / "org-structure.yaml")
    for r in org.get("roles") or []:
        if r.get("id") == role_id:
            tp = r.get("tool_profile")
            if not tp:
                raise SystemExit(f"role '{role_id}' has no tool_profile")
            return str(tp)
    raise SystemExit(f"unknown org role '{role_id}'")


def declared_concrete(profile: str) -> tuple[set[str], list[str]]:
    """Concrete tool names expected in-session + notes for unmapped grants."""
    table = copilot_to_zcode()
    concrete: set[str] = set()
    notes: list[str] = []
    for grant in profile_grants(profile):
        if grant in table:
            concrete |= table[grant]
        elif grant.endswith("/*"):
            notes.append(f"wildcard '{grant}' stays adapter-note-covered (never concretized)")
        elif "/" in grant:
            server, _, tool = grant.partition("/")
            concrete.add(f"mcp__plugin_{server}_{server}__{tool}")
        else:
            notes.append(f"grant '{grant}' has no abstract->concrete mapping (skipped)")
    return concrete, notes


def parse_observed(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    text = text.lstrip("\ufeff")
    try:  # a JSON list of names is accepted too
        data = json.loads(text)
        if isinstance(data, list) and all(isinstance(x, str) for x in data):
            return {x.strip().strip("`") for x in data if x.strip()}
    except (json.JSONDecodeError, ValueError):
        pass
    tools: set[str] = set()
    for line in text.splitlines():
        for token in re.split(r"[,\s]+", line.strip().strip("-").strip("`")):
            token = token.strip("`").strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,80}", token):
                tools.add(token)
    if not tools:
        raise SystemExit(f"no tool names parsed from {path} (expected one name per line or a JSON list)")
    return tools


def check(profile: str, observed: set[str], harness: str) -> tuple[int, str]:
    declared, notes = declared_concrete(profile)
    missing = declared - observed
    added = observed - declared
    expected_strip = missing & set(CANON_STRIP)
    unexpected_missing = missing - CANON_STRIP
    unexpected_added = added - CANON_ADD
    ok = not unexpected_missing and not unexpected_added
    dispatch_withheld = "Agent" in expected_strip
    lines = [
        f"# CR-092 grants probe — {harness or 'harness stamp missing'} — {date.today().isoformat()}",
        "",
        f"- profile audited: `{profile}` (declared concrete: {len(declared)}, observed: {len(observed)})",
        f"- expected strip (within CR-092 clause 1): {sorted(expected_strip) or 'none'}",
        f"- unexpected missing: {sorted(unexpected_missing) or 'none'}",
        f"- unexpected added: {sorted(unexpected_added) or 'none'}",
        f"- dispatch grant realized: {'NO — L2 carrier required (CR-092)' if dispatch_withheld else 'YES'}",
        f"- unmapped/noted grants: {notes or 'none'}",
        "",
        f"VERDICT: {'EXPECTED-HARNESS-STATE' if ok else 'DEVIATION — re-evaluate CR-092 clause 1 via the committee amendment path'}",
        "",
        "Action: post this card to vesma (tags project:gcw,vesma:learning,probe); the",
        "wave gate reads the probe card stamp for the running harness version (CR-092).",
    ]
    return (0 if ok else 1), "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("sonde", help="print the live enumeration brief")
    c = sub.add_parser("check", help="compare an observed tool list against a declared profile")
    grp = c.add_mutually_exclusive_group(required=True)
    grp.add_argument("--profile", help="profile name from tool-profiles.yaml")
    grp.add_argument("--role", help="org role id from org-structure.yaml (resolves its profile)")
    c.add_argument("--observed", required=True, type=Path, help="file with the realized L3 tool names")
    c.add_argument("--harness", default="", help="harness stamp, e.g. zcode@4.2.0")
    c.add_argument("--out", type=Path, default=None, help="also write the report card here")
    args = ap.parse_args()

    if args.mode == "sonde":
        print(SONDE_BRIEF)
        return 0
    profile = args.profile or profile_of_role(args.role)
    observed = parse_observed(Path(args.observed).expanduser())
    rc, report = check(profile, observed, args.harness)
    print(report)
    if args.out:
        out = args.out.expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report, encoding="utf-8")
        print(f"[probe] card written: {out}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
