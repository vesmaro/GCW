#!/usr/bin/env bash
# sync-check.sh — verify that installed Copilot customizations match the repo
# Exit 0 if in sync, exit 1 with details if drift detected.
#
# NOTE: Skills are deduplicated by name across plugins (shared skills are copied
# once per plugin during install, but the installer collapses them). We count
# unique skill names, not raw file occurrences.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${0}")/.." && pwd)"
COPILOT_DIR="${HOME}/.copilot"

drift_found=0

echo "🔍 Checking sync between repo and installed Copilot customizations..."

# ── 1. Check plugins ──
repo_plugins=$(find "${REPO_ROOT}/plugins" -maxdepth 1 -mindepth 1 -type d | sort)
installed_plugins=$(find "${COPILOT_DIR}/installed-plugins/_local" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | sort || true)

repo_count=$(echo "${repo_plugins}" | grep -c '.' || true)
installed_count=$(echo "${installed_plugins}" | grep -c '.' || true)

if [ "${repo_count}" -ne "${installed_count}" ]; then
    echo "  ⚠️  Plugin count mismatch: repo=${repo_count}, installed=${installed_count}"
    drift_found=1
fi

# ── 2. Check agents (unique filenames) ──
repo_agents=$(find "${REPO_ROOT}/plugins" -path "*/agents/*.agent.md" -exec basename {} \; | sort -u | wc -l)
installed_agents=$(find "${COPILOT_DIR}/agents" -name "*.agent.md" -exec basename {} \; 2>/dev/null | sort -u | wc -l || true)

if [ "${repo_agents}" -ne "${installed_agents}" ]; then
    echo "  ⚠️  Agent count mismatch: repo=${repo_agents}, installed=${installed_agents}"
    drift_found=1
fi

# ── 3. Check skills (unique skill names, not raw files) ──
# Shared skills exist in multiple plugins; installer collapses to one copy.
repo_skills=$(find "${REPO_ROOT}/plugins" -path "*/skills/*/SKILL.md" | sed 's|.*/skills/\([^/]*\)/SKILL.md|\1|' | sort -u | wc -l)
installed_skills=$(find "${COPILOT_DIR}/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sort -u | wc -l || true)

if [ "${repo_skills}" -ne "${installed_skills}" ]; then
    echo "  ⚠️  Skill count mismatch: repo=${repo_skills}, installed=${installed_skills}"
    drift_found=1
fi

# ── 4. Check instructions ──
repo_instructions=$(find "${REPO_ROOT}/.github/instructions" -name "*.instructions.md" | wc -l)
installed_instructions=$(find "${COPILOT_DIR}/instructions" -name "*.instructions.md" 2>/dev/null | wc -l || true)

if [ "${repo_instructions}" -ne "${installed_instructions}" ]; then
    echo "  ⚠️  Instruction count mismatch: repo=${repo_instructions}, installed=${installed_instructions}"
    drift_found=1
fi

# ── 5. Check prompts (unique filenames) ──
repo_prompts=$(find "${REPO_ROOT}/plugins" -path "*/prompts/*.prompt.md" -exec basename {} \; | sort -u | wc -l)
installed_prompts=$(find "${COPILOT_DIR}/prompts" -name "*.prompt.md" -exec basename {} \; 2>/dev/null | sort -u | wc -l || true)

if [ "${repo_prompts}" -ne "${installed_prompts}" ]; then
    echo "  ⚠️  Prompt count mismatch: repo=${repo_prompts}, installed=${installed_prompts}"
    drift_found=1
fi

# ── 6. Foreign files in deploy targets (visibility only, NOT drift) ──
# Files present in the deploy targets WITHOUT a GCW install-manifest record
# (e.g. a task-manager agent from another tool, canon-record agents). Foreign output of
# other tools is legitimate: this section only makes it visible — it never
# deletes anything and never sets the drift flag. Where a per-target
# manifest exists (agents, instructions) it is authoritative; where it does
# not (skills, prompts) the repo universe is used as the GCW-owned set.
echo ""
echo "🌐 Foreign files in deploy targets (report-only, not drift):"
python3 - "${REPO_ROOT}" "${COPILOT_DIR}" <<'PY'
import json
import sys
from pathlib import Path

repo, copilot = Path(sys.argv[1]), Path(sys.argv[2])
total = 0


def report(kind: str, names: set[str]) -> None:
    global total
    for n in sorted(names):
        print(f"  foreign {kind}: {n}")
        total += 1


def manifest_names(target: Path, key: str) -> set[str] | None:
    p = target / ".gcw-manifest.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None
    items = data.get(key) if isinstance(data, dict) else None
    return {str(i) for i in items} if isinstance(items, list) else None


# agents — manifest-backed
d = copilot / "agents"
managed = manifest_names(d, "agents")
if d.is_dir() and managed is not None:
    installed = {p.name[: -len(".agent.md")] for p in d.glob("*.agent.md")}
    report("agent", installed - managed)

# instructions — manifest-backed
d = copilot / "instructions"
managed = manifest_names(d, "instructions")
if d.is_dir() and managed is not None:
    installed = {p.name for p in d.glob("*.instructions.md")}
    report("instruction", installed - managed)

# skills / prompts — no per-target manifest yet: repo universe as owned set
d = copilot / "skills"
if d.is_dir():
    owned = {p.parent.name for p in (repo / "plugins").glob("*/skills/*/SKILL.md")}
    report("skill", {p.name for p in d.iterdir() if p.is_dir()} - owned)

d = copilot / "prompts"
if d.is_dir():
    owned = {p.name for p in (repo / "plugins").glob("*/prompts/*.prompt.md")}
    report("prompt", {p.name for p in d.glob("*.prompt.md")} - owned)

if total == 0:
    print("  (none — deploy targets carry only GCW-owned files)")
else:
    print(f"  {total} foreign item(s) — visible only, never deleted, not drift.")
PY

# ── Summary ──
echo ""
if [ "${drift_found}" -eq 0 ]; then
    echo "✅ All customizations are in sync."
    exit 0
else
    echo "❌ Drift detected. Run 'make install-all' to synchronize."
    exit 1
fi
