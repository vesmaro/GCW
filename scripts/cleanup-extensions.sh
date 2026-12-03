#!/usr/bin/env bash
# cleanup-extensions.sh — remove duplicate and obsolete VS Code extensions
# Run from the workspace root or any directory.

set -euo pipefail

EXT_DIR="${HOME}/.vscode/extensions"
OBSOLETE_FILE="${EXT_DIR}/.obsolete"

echo "🔍 Scanning ${EXT_DIR} for duplicates and obsolete extensions..."

# ── 1. Detect duplicate extensions (same publisher.name, multiple versions) ──
declare -A latest_versions
declare -A all_versions

for dir in "${EXT_DIR}"/*; do
    [ -d "${dir}" ] || continue
    basename=$(basename "${dir}")
    # Skip special files
    [[ "${basename}" == ".obsolete" ]] && continue
    # Parse publisher.name-version pattern
    if [[ "${basename}" =~ ^([^.]+\.[^-]+)-([0-9]+\.[0-9]+\.[0-9]+.*)$ ]]; then
        key="${BASH_REMATCH[1]}"
        version="${BASH_REMATCH[2]}"
        all_versions["${key}"]+="${version} "
        # Track latest version (simple string comparison works for semver-like)
        if [[ -z "${latest_versions[${key}]:-}" ]] || [[ "${version}" > "${latest_versions[${key}]}" ]]; then
            latest_versions["${key}"]="${version}"
        fi
    fi
done

# ── 2. Remove old versions, keep latest ──
removed_count=0
for key in "${!all_versions[@]}"; do
    latest="${latest_versions[${key}]}"
    for v in ${all_versions[${key}]}; do
        if [[ "${v}" != "${latest}" ]]; then
            target="${EXT_DIR}/${key}-${v}"
            if [ -d "${target}" ]; then
                echo "  🗑️  Removing old version: ${key}-${v} (keeping ${latest})"
                rm -rf "${target}"
                ((removed_count++)) || true
            fi
        fi
    done
done

# ── 3. Clean up .obsolete entries that no longer exist on disk ──
if [ -f "${OBSOLETE_FILE}" ]; then
    echo "🧹 Cleaning .obsolete registry..."
    # Read .obsolete as JSON, remove entries whose directories no longer exist
    python3 -c "
import json, os, sys
ext_dir = '${EXT_DIR}'
obsolete_file = '${OBSOLETE_FILE}'
try:
    with open(obsolete_file, 'r') as f:
        data = json.load(f)
except Exception:
    data = {}

cleaned = {}
for key in data:
    target_dir = os.path.join(ext_dir, key)
    if os.path.exists(target_dir):
        cleaned[key] = data[key]
    else:
        print(f'  🗑️  Removing stale .obsolete entry: {key}')

with open(obsolete_file, 'w') as f:
    json.dump(cleaned, f, indent=2)
    f.write('\n')
" || echo "  ⚠️  Could not clean .obsolete (python3 not available)"
fi

# ── 4. Summary ──
echo ""
if [ "${removed_count}" -gt 0 ]; then
    echo "✅ Removed ${removed_count} duplicate extension version(s)."
else
    echo "✅ No duplicate extensions found."
fi
echo "🔄 Restart VS Code to apply changes."
