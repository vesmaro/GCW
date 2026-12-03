"""Ф2 CI-gate test support (hub-architecture F2, lane B).

Technique: tiny synthetic source trees (same shapes as the hub_f1
fixture corpus) that build_index resolves cleanly; each defect test
applies ONE spec violation to a fresh copy and asserts the fail-closed
code + its VG attribution (spec §7 table). The metrics-tree fixture is a
static, reviewed tree with exact expected counter values.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent
METRICS_TREE = FIXTURES / "metrics-tree"

CANON_REGISTRY = """# fixture canon registry

## Records

### CR-001

- **Rule:** Fixture rule for broken-tree canon pin.
- **Scope:** tests/fixtures/hub_f2_ci
- **Trigger:** always-on
- **Source:** tests/fixtures/hub_f2_ci
- **Status:** active
- **Always-on:** true
- **Class:** M
- **Distillation:** Fixture rule distillation.
"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def canon_manifest(root: Path) -> dict:
    return {
        "algorithm": "sha256",
        "file": "canon/registry.md",
        "maintainer": "gcw-agent-architect",
        "sha256": hashlib.sha256((root / "canon" / "registry.md").read_bytes()).hexdigest(),
        "updated": "2026-11-17",
    }


def make_broken_tree(tmp: Path, mutate=None) -> Path:
    """A minimal VALID tree; `mutate(root)` then applies one spec defect.

    Valid baseline: 1 legacy skill, 1 legacy instruction, two empty-ish
    plugins, canon registry + matching manifest pin.
    """
    root = Path(tmp) / "tree"
    root.mkdir(parents=True, exist_ok=True)
    write(root / "skills" / "good" / "SKILL.md", (
        "---\n"
        "name: good\n"
        "description: (GCW fixture) Baseline legacy skill.\n"
        "user-invocable: false\n"
        "---\n\n# good\n\nFixture body.\n"
    ))
    write(root / ".github" / "instructions" / "one.instructions.md", (
        "---\n"
        "applyTo: '**'\n"
        "description: Fixture baseline instruction.\n"
        "---\n\nFixture body.\n"
    ))
    write(root / "plugins" / "p1" / "plugin.json", json.dumps({
        "name": "p1",
        "description": "Fixture plugin p1 (broken-tree base).",
        "version": "0.1.0",
        "skills": ["good"],
        "agents": [],
    }, indent=2))
    write(root / "plugins" / "p2" / "plugin.json", json.dumps({
        "name": "p2",
        "description": "Fixture plugin p2 (broken-tree base).",
        "version": "0.2.0",
        "skills": [],
        "agents": [],
    }, indent=2))
    write(root / "canon" / "registry.md", CANON_REGISTRY)
    write(root / "canon" / "manifest.json", json.dumps(canon_manifest(root), indent=2))
    if mutate is not None:
        mutate(root)
    return root


def copy_metrics_tree(tmp: Path) -> Path:
    dest = Path(tmp) / "metrics-tree"
    shutil.copytree(METRICS_TREE, dest)
    return dest


def passported_skill(name: str, version: str, deps: list[str] | None = None,
                     applies_to: list[str] | None = None) -> str:
    lines = [
        "---",
        f"name: {name}",
        f"description: (GCW fixture) Passported skill {name}.",
        "user-invocable: false",
        "kind: skill",
        f"version: {version}",
    ]
    if deps:
        lines.append("deps:")
        lines.extend(f'  - "{d}"' for d in deps)
    if applies_to:
        lines.append("applies-to:")
        lines.extend(f"  - '{a}'" for a in applies_to)
    lines.append("---")
    lines.append("")
    lines.append(f"# {name}")
    lines.append("")
    lines.append("Fixture body.")
    return "\n".join(lines) + "\n"


# -- defect mutators (ONE spec violation each) --------------------------------

def mut_bad_slug(root: Path) -> None:
    write(root / "skills" / "Bad_Slug!" / "SKILL.md", (
        "---\nname: Bad_Slug!\ndescription: bad slug id\n---\n\nbody\n"
    ))


def mut_bad_version(root: Path) -> None:
    write(root / "skills" / "verless" / "SKILL.md", passported_skill("verless", "1.0"))


def mut_dep_format(root: Path) -> None:
    write(root / "skills" / "fmtless" / "SKILL.md",
          passported_skill("fmtless", "1.0.0", deps=["not-a-ref"]))


def mut_dep_plugin(root: Path) -> None:
    write(root / "skills" / "hooked" / "SKILL.md",
          passported_skill("hooked", "1.0.0", deps=["plugin:p1"]))


def mut_dep_self(root: Path) -> None:
    write(root / "skills" / "selfy" / "SKILL.md",
          passported_skill("selfy", "1.0.0", deps=["skill:selfy"]))


def mut_dep_unknown(root: Path) -> None:
    write(root / "skills" / "lonely" / "SKILL.md",
          passported_skill("lonely", "1.0.0", deps=["skill:ghost"]))


def mut_dep_cycle(root: Path) -> None:
    write(root / "skills" / "aa-first" / "SKILL.md",
          passported_skill("aa-first", "1.0.0", deps=["skill:bb-second"]))
    write(root / "skills" / "bb-second" / "SKILL.md",
          passported_skill("bb-second", "1.0.0", deps=["skill:aa-first"]))


def mut_name_dup(root: Path) -> None:
    write(root / "plugins" / "p1" / "skills" / "twin" / "SKILL.md", (
        "---\nname: twin\ndescription: twin body A\n---\n\nbody A\n"
    ))
    write(root / "plugins" / "p2" / "skills" / "twin" / "SKILL.md", (
        "---\nname: twin\ndescription: twin body B (DIFFERENT bytes)\n---\n\nbody B\n"
    ))


def mut_applies_missing(root: Path) -> None:
    write(root / ".github" / "instructions" / "bad.instructions.md", (
        "---\ndescription: instruction with no applies-to/applyTo\n---\n\nbody\n"
    ))


def mut_applies_on_skill(root: Path) -> None:
    write(root / "skills" / "scoped" / "SKILL.md",
          passported_skill("scoped", "1.0.0", applies_to=["docs/**"]))


def mut_plugin_ref(root: Path) -> None:
    data = json.loads((root / "plugins" / "p1" / "plugin.json").read_text())
    data["includes"] = ["ghost-plugin"]
    write(root / "plugins" / "p1" / "plugin.json", json.dumps(data, indent=2))


def mut_plugin_overlap(root: Path) -> None:
    data = json.loads((root / "plugins" / "p1" / "plugin.json").read_text())
    data["includes"] = ["p2"]
    data["dependencies"] = ["p2"]
    write(root / "plugins" / "p1" / "plugin.json", json.dumps(data, indent=2))


def mut_pin_range(root: Path) -> None:
    data = json.loads((root / "plugins" / "p1" / "plugin.json").read_text())
    data["dependencies"] = [{"name": "p2", "version": "^1.0.0"}]
    write(root / "plugins" / "p1" / "plugin.json", json.dumps(data, indent=2))


def mut_pin_hash(root: Path) -> None:
    data = json.loads((root / "plugins" / "p1" / "plugin.json").read_text())
    data["sha256"] = "deadbeef"
    write(root / "plugins" / "p1" / "plugin.json", json.dumps(data, indent=2))


def mut_skill_name_mismatch(root: Path) -> None:
    """Lane-A-scope defect (VG-02): harness name != dir name on a skill.

    F1's index records display_name without judging it; the narrowed
    verify_repo section 1-2 rule (installer.verify, lane A) must flag it.
    """
    write(root / "skills" / "mismatch" / "SKILL.md", (
        "---\nname: not-the-dir-name\ndescription: name/dir mismatch\n---\n\nbody\n"
    ))
