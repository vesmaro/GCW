#!/usr/bin/env python3
"""sync_shared_skills.py — propagate canonical shared skills to every plugin.

Shared skills live in `skills-canonical/<name>.SKILL.md` (flat files, the
canonical source of truth). This script copies each canonical file into
every plugin that declares the skill in its `plugin.json` `skills:` array,
overwriting the physical copy at `plugins/<p>/skills/<name>/SKILL.md`.

Why installer-level dedup (not symlinks):
  - `_resolve_skill_source` in manage_customizations.py expects a real
    directory per plugin; symlinks would break the verifier.
  - VS Code skill discovery symlink-following is not verified across
    platforms (Windows needs admin/dev mode for symlinks).
  - Keeping N physical copies is portable; the canonical source + this
    sync script make propagation automatic and verifiable.

Usage:
  python3 scripts/sync_shared_skills.py            # sync all
  python3 scripts/sync_shared_skills.py --check    # dry-run, report drift only
  python3 scripts/sync_shared_skills.py --list     # list shared skills + copy counts
  python3 scripts/sync_shared_skills.py --skill feedback-report  # sync one skill

Exit codes:
  0 — all copies in sync (or sync completed successfully)
  1 — drift detected (--check mode) or sync error
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / "skills-canonical"
PLUGINS_DIR = REPO_ROOT / "plugins"

# Skills that are shared across multiple plugins and have a canonical
# source in skills-canonical/. Add a skill here when you create its
# canonical file. Each entry maps skill-name -> canonical filename.
SHARED_SKILLS: dict[str, str] = {
    "feedback-report": "feedback-report.SKILL.md",
    "self-verify-before-report": "self-verify-before-report.SKILL.md",
    "shadow-sync": "shadow-sync.SKILL.md",
    "competency-matrix": "competency-matrix.SKILL.md",
    "team-workflow-protocol": "team-workflow-protocol.SKILL.md",
    "clarifying-questions": "clarifying-questions.SKILL.md",
    "gcw-senior-charter": "gcw-senior-charter.SKILL.md",
    "gcw-scope-discipline": "gcw-scope-discipline.SKILL.md",
    "gcw-team-directory": "gcw-team-directory.SKILL.md",
    "gcw-tool-profiles": "gcw-tool-profiles.SKILL.md",
    "git-workflow-detailed": "git-workflow-detailed.SKILL.md",
    "model-routing": "model-routing.SKILL.md",
    "response-style-examples": "response-style-examples.SKILL.md",
    "terminal-safety-examples": "terminal-safety-examples.SKILL.md",
    "user-profile": "user-profile.SKILL.md",
    "silent-failure-hunt": "silent-failure-hunt.SKILL.md",
    "spec-mining": "spec-mining.SKILL.md",
    "project-management": "project-management.SKILL.md",
    "release-notes": "release-notes.SKILL.md",
    # [ORG-v2]/S2 (2026-12-10): multi-plugin skills that used to be held
    # byte-identical by hand alone. Single-file skills only — a skill
    # that carries files next to its SKILL.md cannot take the flat form
    # (the engine index raises NAME-DUP for a flat carrier vs directory
    # carriers of one name); such skills stay parity-gated by
    # scripts/check_catalog.py until a directory-form canonical exists.
    "a11y-audit": "a11y-audit.SKILL.md",
    "clean-architecture-rules": "clean-architecture-rules.SKILL.md",
    "diagram-authoring": "diagram-authoring.SKILL.md",
    "dev-self-check": "dev-self-check.SKILL.md",
    # AA-P8 (dev-org wave): CR-087 procedure skill — carrier stays
    # gcw-qa (line-A landing, its manifest untouched); consumers
    # gcw-engineering + gcw-frontend cite it (leader/leaf bodies and
    # skill dev-self-check), so it takes the managed flat form
    # (spec-mining precedent).
    "test-integrity": "test-integrity.SKILL.md",
    "docs-style-guide": "docs-style-guide.SKILL.md",
    "frontend-designer": "frontend-designer.SKILL.md",
    "markdown-authoring": "markdown-authoring.SKILL.md",
    "observability-correlation": "observability-correlation.SKILL.md",
}


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _plugins_declaring_skill(skill_name: str) -> list[Path]:
    """Return plugin dirs whose plugin.json lists the skill in `skills:`."""
    out: list[Path] = []
    if not PLUGINS_DIR.exists():
        return out
    for plugin_dir in sorted(PLUGINS_DIR.iterdir()):
        if not plugin_dir.is_dir():
            continue
        manifest = plugin_dir / "plugin.json"
        if not manifest.exists():
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if skill_name in data.get("skills", []):
            out.append(plugin_dir)
    return out


def _canonical_path(skill_name: str) -> Path:
    return CANONICAL_DIR / SHARED_SKILLS[skill_name]


def sync_skill(skill_name: str, *, dry_run: bool = False) -> tuple[int, int, list[str]]:
    """Sync one skill. Returns (synced, skipped, messages)."""
    if skill_name not in SHARED_SKILLS:
        return (0, 0, [f"  ⚠ '{skill_name}' is not a known shared skill — skipping"])
    canonical = _canonical_path(skill_name)
    if not canonical.exists():
        return (0, 0, [f"  ⚠ canonical source missing: {canonical}"])
    canonical_hash = _md5(canonical)
    plugins = _plugins_declaring_skill(skill_name)
    synced = 0
    skipped = 0
    msgs: list[str] = []
    for plugin_dir in plugins:
        dst = plugin_dir / "skills" / skill_name / "SKILL.md"
        if not dst.parent.exists():
            # New plugin declaring a shared skill — create the skill dir
            # so the canonical SKILL.md can land. This is the normal path
            # when a plugin's plugin.json lists a shared skill but the
            # physical skill directory hasn't been scaffolded yet.
            if dry_run:
                msgs.append(f"  [dry-run] would create {plugin_dir.name}/skills/{skill_name}/ and sync")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(canonical, dst)
                msgs.append(f"  ✓ created + synced {skill_name} → {plugin_dir.name}")
            synced += 1
            continue
        if dst.exists() and _md5(dst) == canonical_hash:
            skipped += 1
            continue
        if dry_run:
            msgs.append(f"  [dry-run] would sync {skill_name} → {plugin_dir.name}")
        else:
            shutil.copy2(canonical, dst)
            msgs.append(f"  ✓ synced {skill_name} → {plugin_dir.name}")
        synced += 1
    return (synced, skipped, msgs)


def check_drift() -> tuple[int, list[str]]:
    """Report drift between canonical and plugin copies. Returns (drift_count, messages)."""
    drift = 0
    msgs: list[str] = []
    for skill_name in sorted(SHARED_SKILLS):
        canonical = _canonical_path(skill_name)
        if not canonical.exists():
            msgs.append(f"  ⚠ {skill_name}: canonical source missing ({canonical})")
            drift += 1
            continue
        canonical_hash = _md5(canonical)
        plugins = _plugins_declaring_skill(skill_name)
        drifted_plugins: list[str] = []
        missing_plugins: list[str] = []
        for plugin_dir in plugins:
            dst = plugin_dir / "skills" / skill_name / "SKILL.md"
            if not dst.exists():
                missing_plugins.append(plugin_dir.name)
                drift += 1
            elif _md5(dst) != canonical_hash:
                drifted_plugins.append(plugin_dir.name)
                drift += 1
        if drifted_plugins or missing_plugins:
            status = []
            if drifted_plugins:
                status.append(f"drifted in {len(drifted_plugins)}: {', '.join(drifted_plugins)}")
            if missing_plugins:
                status.append(f"missing in {len(missing_plugins)}: {', '.join(missing_plugins)}")
            msgs.append(f"  ✗ {skill_name}: {'; '.join(status)}")
        else:
            msgs.append(f"  ✓ {skill_name}: in sync across {len(plugins)} plugins")
    return (drift, msgs)


def list_shared() -> list[str]:
    """List shared skills with copy counts."""
    msgs: list[str] = []
    for skill_name in sorted(SHARED_SKILLS):
        canonical = _canonical_path(skill_name)
        exists = "✓" if canonical.exists() else "✗"
        plugins = _plugins_declaring_skill(skill_name)
        msgs.append(f"  {exists} {skill_name} — {len(plugins)} plugin copies")
    return msgs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Report drift only; do not modify files.")
    parser.add_argument("--list", action="store_true", help="List shared skills and copy counts.")
    parser.add_argument("--skill", metavar="NAME", help="Sync only the named skill.")
    args = parser.parse_args(argv)

    if args.list:
        print("Shared skills (canonical source → plugin copies):")
        for line in list_shared():
            print(line)
        return 0

    if args.check:
        print("Checking shared-skill drift (canonical vs plugin copies):")
        drift, msgs = check_drift()
        for line in msgs:
            print(line)
        if drift:
            print(f"\n✗ {drift} drift(s) detected. Run `make sync-shared-skills` to fix.")
            return 1
        print("\n✓ All shared skills in sync.")
        return 0

    # Default: sync
    skills = [args.skill] if args.skill else list(SHARED_SKILLS)
    if args.skill and args.skill not in SHARED_SKILLS:
        print(f"✗ '{args.skill}' is not a known shared skill. Known: {', '.join(sorted(SHARED_SKILLS))}")
        return 1

    total_synced = 0
    total_skipped = 0
    for skill_name in sorted(skills):
        print(f"Syncing {skill_name}:")
        synced, skipped, msgs = sync_skill(skill_name)
        for line in msgs:
            print(line)
        total_synced += synced
        total_skipped += skipped
    print(f"\n✓ Synced {total_synced} copy(ies), {total_skipped} already in sync.")
    return 0


if __name__ == "__main__":
    sys.exit(main())