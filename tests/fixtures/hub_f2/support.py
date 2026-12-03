"""F2 test support: git-backed fixture sources, engines, state helpers.

The F2 scenarios exercise resolve -> lock -> install -> update -> rollback
over a temp COPY of the fixture sourcetree that is a real git repo with
two commits (v1 = pristine fixture, v2 = the mutated tree) — rollback's
F2-interim byte source is the repo history at the pinned repo_sha, so the
fixture must carry actual history.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent
SOURCETREE = FIXTURES / "sourcetree"

REPO_CANONICAL = "/gcw-hub-f2-fixture"

# v2 mutation markers (must_must_4/5 scenarios)
V2_SKILL_MARKER = "(v2 edit)"
V2_REGISTRY_MARKER = "(v2 registry edit)"

_GIT_ENV = {"PATH": "/usr/bin:/bin"}


def make_source(tmp: Path, *, history: bool = True) -> Path:
    """A fresh fixture copy; with history: a git repo with one commit."""
    src = tmp / "src"
    if src.exists():
        shutil.rmtree(src)
    shutil.copytree(SOURCETREE, src)
    if history:
        _git(src, "init", "-q", ".")
        _git(src, "config", "user.email", "fixture@example.com")
        _git(src, "config", "user.name", "fixture")
        _git(src, "add", ".")
        _git(src, "commit", "-qm", "fixture v1")
    return src


def _git(src: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(src), *args], check=True, capture_output=True, env=_GIT_ENV
    )


def git_sha(src: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(src), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        env=_GIT_ENV,
    )
    return proc.stdout.strip()


def mutate_v2(src: Path) -> list[str]:
    """The v2 tree: base-skill body+version bump, registry CR-042 text edit
    (canon manifest re-pinned), a NEW skill added to gcw-f2-dep. Returns
    the changed component refs."""
    skill = src / "plugins" / "gcw-f2-base" / "skills" / "base-skill" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    skill.write_text(
        text.replace("version: 1.0.0", "version: 1.1.0").replace(
            "Applies the f2 instruction", f"Applies the f2 instruction {V2_SKILL_MARKER}"
        ),
        encoding="utf-8",
    )
    registry = src / "canon" / "registry.md"
    reg_text = registry.read_text(encoding="utf-8")
    registry.write_text(
        reg_text.replace("update reports name changed CR-ids", f"update reports name changed CR-ids {V2_REGISTRY_MARKER}"),
        encoding="utf-8",
    )
    import hashlib as _h

    manifest = src / "canon" / "manifest.json"
    digest = _h.sha256(registry.read_bytes()).hexdigest()
    manifest.write_text(
        json.dumps({"sha256": digest, "updated": "2026-11-17"}, indent=2) + "\n",
        encoding="utf-8",
    )
    new_skill = src / "plugins" / "gcw-f2-dep" / "skills" / "late-arrival" / "SKILL.md"
    new_skill.parent.mkdir(parents=True, exist_ok=True)
    new_skill.write_text(
        "---\n"
        "name: late-arrival\n"
        "description: (GCW fixture) F2 skill added in the v2 tree.\n"
        "user-invocable: false\n"
        "kind: skill\n"
        "version: 1.0.0\n"
        "---\n\n# late-arrival\n\nPresent only in v2 (rollback removal case).\n",
        encoding="utf-8",
    )
    dep_manifest = src / "plugins" / "gcw-f2-dep" / "plugin.json"
    dep = json.loads(dep_manifest.read_text(encoding="utf-8"))
    dep["skills"] = sorted(dep["skills"] + ["late-arrival"])
    # NOTE: the plugin VERSION stays 2.1.0 — gcw-f2-pin pins it exact-match
    # (spec 5.4(6)); bumping it would rightly refuse the update with
    # DEP-UNKNOWN (pin integrity is exercised in the resolver units).
    dep_manifest.write_text(json.dumps(dep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _git(src, "add", ".")
    _git(src, "commit", "-qm", "fixture v2")
    return ["skill:base-skill", "rule:CR-041", "rule:CR-042", "plugin:gcw-f2-dep"]


def make_engine(profile_name: str, source_root: Path, state_root: Path, *, home: Path | None = None):
    """Engine over a temp domain; the shared root (~/.agents/skills) of
    zcode's mirror and pi's agents root lands under the SAME tmp home, so
    the two profiles genuinely collide there (А-3 geometry)."""
    from installer.engine import Engine
    from installer.profiles import get_profile, resolve_targets

    tmp = Path(state_root).parent
    if profile_name == "zcode":
        targets = resolve_targets("zcode", home=str(home or tmp / ".zcode"))
    elif profile_name == "copilot":
        targets = resolve_targets("copilot", home=str(home or tmp / ".copilot"))
    else:
        targets = resolve_targets(
            "pi",
            agents_dir=str(home or tmp / ".agents"),
            agent_dir=str(tmp / ".pi-agent"),
            source_root=source_root,
        )
    return Engine(
        profile=get_profile(profile_name)(),
        source_root=Path(source_root),
        state_root=Path(state_root),
        targets=targets,
        repo_canonical=REPO_CANONICAL,
    )


def ownership_digests(state_root: Path, profile: str | None = None) -> dict[str, str]:
    """{deployed path: digest} from the ownership registry (optionally one
    profile's records) — the byte-identity oracle for rollback gates."""
    reg = json.loads((Path(state_root) / "ownership.json").read_text(encoding="utf-8"))
    return {
        r["path"]: r["digest"]
        for r in reg["records"]
        if profile is None or r["profile"] == profile
    }


# Known metadata churn (F1 precedent, support.is_metadata): the copilot
# plugin registry's _meta.json embeds installed_at epoch seconds — a
# legacy byte-shape (manage_customizations.py:902-913), rewritten on
# every registration run. Its digest change is a SANCTIONED difference;
# the payload (plugin.json) must still compare byte-identical.
METADATA_BASENAMES = {"_meta.json", ".gcw-manifest.json", ".gitkeep"}


def deployed_file_digests(home: Path) -> dict[str, str]:
    """{rel path under home: sha256} excluding metadata files."""
    out: dict[str, str] = {}
    for p in sorted(Path(home).rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(home).as_posix()
        if p.name in METADATA_BASENAMES or any(
            part in (".gcw-backup",) or part.startswith(".gcw-stage-") for part in rel.split("/")
        ):
            continue
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def file_sha(path: Path) -> str:
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()
