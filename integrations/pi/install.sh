#!/usr/bin/env bash
# GCW → Pi bridge installer.
# Copies the generated Pi-format agents and skills (from integrations/pi/agents,
# integrations/pi/skills) into Pi's user discovery locations so
# `subagent({ action: "list" })` picks them up.
#
# Targets (user scope, global):
#   agents  -> ~/.agents/<name>.md           (Pi subagent user-agent files)
#   skills  -> ~/.agents/skills/<name>/      (Pi skill discovery dir)
#   canon core -> ${PI_AGENT_DIR:-$HOME/.pi/agent}/AGENTS.md
#
# Targets are overridable: PI_AGENTS_DIR (agents+skills) and PI_AGENT_DIR
# (canon core). installer-home-hardening (2026-11-10): on a machine with
# several distrobox homes carrying Pi profiles, write modes REFUSE to
# guess and require these vars explicitly (fail-fast, nothing written).
#
# Modes:
#   install (default)  copy agents+skills into ~/.agents/, write canon core
#   --link            symlink instead of copy (live edits in repo propagate)
#   --uninstall       remove only the files this bridge installed (integrations/pi/installed.json)
#                     + strip the GCW canon core from Pi's global AGENTS.md
#   --list            show what the bridge installed + cross-check vs ~/.agents
#   --dry-run         print actions, write nothing
#   --connect-project <path>  write the GCW bridge block into <path>/AGENTS.md
#                     (one-step project connection; idempotent, marker-bounded)
#
# Canon core (pi-native-canon wave): install also writes the generated
# "Always-on canon core" (same source + markers as the zcode installer) into
# Pi's global instructions file ${PI_AGENT_DIR:-$HOME/.pi/agent}/AGENTS.md.
# Guards propagate from the zcode installer: a dirty canon/registry.md REFUSES
# the install (CR-045), a registry/manifest sha256 mismatch warns loudly.
# Opt out with --skip-canon; force past the dirty gate with --force-canon.
#
# Usage:
#   ./integrations/pi/install.sh           # install (copy)
#   ./integrations/pi/install.sh --dry-run  # print actions, write nothing
#   ./integrations/pi/install.sh --uninstall  # remove only what this bridge installed (integrations/pi/installed.json)
#   ./integrations/pi/install.sh --link     # symlink (live edits in repo propagate to Pi)
#
# Re-running is idempotent: it overwrites agent files and skill dirs, and an
# ownership-diff against the previous installed.json removes agents/skills
# that left the bridge set (no manual --uninstall needed for entity removal).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"   # repo root (unused at runtime; kept for reference)
AGENTS_SRC="$SCRIPT_DIR/agents"
SKILLS_SRC="$SCRIPT_DIR/skills"
MANIFEST="$SCRIPT_DIR/manifest.json"
INSTALLED_LOG="$SCRIPT_DIR/installed.json"
EXCLUSIONS="$SCRIPT_DIR/exclusions.txt"

HOME_AGENTS="${PI_AGENTS_DIR:-$HOME/.agents}"
HOME_AGENTS_SKILLS="$HOME_AGENTS/skills"

# ── installer-home-hardening wave (2026-11-10) ──────────────────────────────
# Fail-fast on ambiguous HOME. Tool shells flip between the host and
# distrobox homes between calls; one untargeted deploy once landed in a
# foreign profile (v0.40.1 deviation 2). When no explicit target vars are
# given and this machine keeps a Pi profile (.agents or .pi) in MORE THAN
# ONE home of the distrobox topology, write modes refuse with the
# candidate list — BEFORE the canon phase, before any mkdir/copy, so a
# refusal writes nothing. Preview (--dry-run) and read (--list) modes
# stay ungated: they write nothing and their output names the profile
# they looked at.
pi_candidate_homes() {
  # $HOME itself + the host home + every .distrobox/<box>/home of the
  # same topology. On a plain single-home machine this prints one line.
  printf '%s\n' "$HOME"
  case "$HOME" in
    */.distrobox/*/home)
      local host="${HOME%%/.distrobox/*}" d
      printf '%s\n' "$host"
      for d in "$host"/.distrobox/*/home; do
        [[ -d "$d" ]] && printf '%s\n' "$d"
      done
      ;;
  esac
}

guard_ambiguous_home() {
  # Explicit vars for every ACTIVE surface → the operator has said where
  # everything goes. The canon surface is active only when canon_core.py
  # sits next to install.sh (a deployed bridge copy skips the canon phase
  # entirely — its pinned contract); then PI_AGENTS_DIR alone suffices.
  if [[ -f "${CANON_HELPER:-}" ]]; then
    [[ -n "${PI_AGENTS_DIR:-}" && -n "${PI_AGENT_DIR:-}" ]] && return 0
  else
    [[ -n "${PI_AGENTS_DIR:-}" ]] && return 0
  fi
  # Previews and read-only diagnostics are never gated.
  [[ $DRY_RUN -eq 1 || $MODE == "list" ]] && return 0
  local others=() h
  while IFS= read -r h; do
    [[ -d "$h" ]] || continue
    [[ -d "$h/.agents" || -d "$h/.pi" ]] || continue
    [[ "$h" == "$HOME" ]] && continue
    others+=("$h")
  done < <(pi_candidate_homes)
  [[ ${#others[@]} -eq 0 ]] && return 0
  {
    echo "REFUSED: ambiguous HOME — nothing was written."
    echo "Default targets would be:"
    echo "  agents+skills -> ${PI_AGENTS_DIR:-$HOME/.agents}"
    echo "  canon core    -> ${PI_AGENT_DIR:-$HOME/.pi/agent}/AGENTS.md"
    echo "but this machine also has Pi profiles in:"
    printf '  - %s\n' "${others[@]}"
    echo "Tool shells flip between host and distrobox homes between calls;"
    echo "the installer refuses to guess. Re-run with explicit targets:"
    echo "  make pi-install PI_AGENTS_DIR=<dir> PI_AGENT_DIR=<dir>"
    echo "(command form only — a 'VAR=x make ...' prefix does not survive"
    echo "the distrobox make shim on this machine; when invoking"
    echo "install.sh directly, export PI_AGENTS_DIR/PI_AGENT_DIR first)."
  } >&2
  exit 2
}

MODE="install"
DRY_RUN=0
CONNECT_PROJECT=""
SKIP_CANON=0
FORCE_CANON=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --uninstall) MODE="uninstall" ;;
    --link) MODE="link" ;;
    --list) MODE="list" ;;
    --connect-project) CONNECT_PROJECT="$2"; shift ;;
    --skip-canon) SKIP_CANON=1 ;;
    --force-canon) FORCE_CANON=1 ;;
    -h|--help)
      sed -n '2,34p' "$0"; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

run() { echo "+ $*"; if [[ $DRY_RUN -eq 0 ]]; then "$@"; fi; }

# One-step project connection — no bridge install required (canon bridge
# lives in the project's AGENTS.md; the digest itself stays in the global
# cores, so the project pointer cannot go stale).
if [[ -n "$CONNECT_PROJECT" ]]; then
  run python3 "$SCRIPT_DIR/connect_project.py" "$CONNECT_PROJECT"
  exit 0
fi

# Pi global instructions file (the Pi agent directory's AGENTS.md).
PI_AGENT_DIR="${PI_AGENT_DIR:-$HOME/.pi/agent}"
CANON_TARGET="$PI_AGENT_DIR/AGENTS.md"
CANON_HELPER="$SCRIPT_DIR/canon_core.py"

# ── Ф3 thin bootstrap (hub-architecture design §8): engine-only pi deploy ────
# Since the decommit of the generated artifacts (integrations/pi/agents,
# integrations/pi/skills and manifest.json are out of git), THIS repo no
# longer carries a deploy source for the legacy copy path. The install
# mode bootstraps to the GCW engine (python3 -m installer), which renders
# the pi form at the install step — with the ownership-registry/lock
# bookkeeping the legacy path bypassed (its off-engine shelf writes were
# exactly the SHELF-STALE incident class of 2026-11-24).
# --uninstall/--list/--connect-project stay legacy: they work off
# installed.json / connect_project.py, which remain committed. A DEPLOYED
# bridge copy (install.sh + agents/ + skills/ + manifest.json copied
# together — the synthetic-bridge contract pinned by tests) keeps the
# legacy path. --link refuses: a legacy-path-only mode with no engine
# equivalent yet (dev=link lands with Ф4).
if [[ $MODE == "install" || $MODE == "link" ]]; then
  if [[ ! -d "$AGENTS_SRC" || ! -f "$MANIFEST" ]]; then
    if [[ $MODE == "link" ]]; then
      echo "REFUSED: --link is a legacy-path mode and the generated bridge sources are gone (Ф3 decommit)." >&2
      echo "The engine has no link mode yet (dev=link lands with Ф4); use the engine install:" >&2
      echo "  python3 -m installer install all --profile pi --source \"$REPO_DIR\"" >&2
      exit 2
    fi
    echo "~ Ф3: generated pi sources absent from this tree — bootstrapping to the GCW engine (engine-only pi deploy)."
    if [[ $SKIP_CANON -eq 1 || $FORCE_CANON -eq 1 ]]; then
      echo "~ NOTE: --skip-canon/--force-canon are legacy-path flags; the engine's canon guards (F-07 surfaces) are integral to its install."
    fi
    guard_ambiguous_home
    dry_flag=""
    [[ $DRY_RUN -eq 1 ]] && dry_flag="--dry-run"
    cd "$REPO_DIR"
    exec python3 -m installer install all --profile pi --source "$REPO_DIR" $dry_flag
  fi
fi

canon_core() {
  # A DEPLOYED bridge copy (install.sh copied without the repo) has no
  # canon helper — agents+skills must still install (contract pinned by
  # tests/test_pi_bridge.py synthetic-bridge cycle). The guards themselves
  # (dirty registry refusal, sha256 warning) fail LOUDLY when the helper
  # exists — a refusal aborts the install BEFORE any deployment.
  if [[ ! -f "$CANON_HELPER" ]]; then
    echo "~ NOTE: canon_core.py not found next to install.sh — skipping canon core (agents+skills still install)"
    return 0
  fi
  local pass_through=("$@") extra=()
  [[ $DRY_RUN -eq 1 ]] && extra+=(--dry-run)
  [[ $FORCE_CANON -eq 1 ]] && extra+=(--force)
  python3 "$CANON_HELPER" --target "$CANON_TARGET" "${pass_through[@]}" "${extra[@]}"
}

install_one_agent() {
  local src="$1" dst="$2"
  if [[ $MODE == "link" ]]; then
    run rm -f "$dst"; run ln -s "$src" "$dst"
  else
    run cp -f "$src" "$dst"
  fi
}

install_one_skill() {
  local src_dir="$1" name="$2"
  local dst_dir="$HOME_AGENTS_SKILLS/$name"
  run rm -rf "$dst_dir"
  run mkdir -p "$dst_dir"
  if [[ $MODE == "link" ]]; then
    # symlink each file in the skill dir
    for f in "$src_dir"/*; do
      [[ -f "$f" ]] || continue
      run ln -s "$(cd "$(dirname "$f")" && pwd)/$(basename "$f")" "$dst_dir/$(basename "$f")"
    done
  else
    run cp -rf "$src_dir"/. "$dst_dir"/
  fi
}

# installer-home-hardening (2026-11-10): the ambiguity guard must pass
# before ANY home mutation (canon core, mkdir, orphan purge, copies) in
# the write modes install / link / uninstall. Placed after the canon
# helper's location is known (the guard's active-surface logic reads it)
# and before the mode dispatch — --connect-project already exited above
# (it targets a project path, not a home); --dry-run and --list are
# exempt inside the guard.
guard_ambiguous_home

if [[ $MODE == "list" ]]; then
  if [[ ! -f "$INSTALLED_LOG" ]]; then
    echo "Bridge not installed (no $INSTALLED_LOG). Run './integrations/pi/install.sh' first."; exit 1
  fi
  python3 - "$INSTALLED_LOG" "$HOME_AGENTS" <<'PY'
import json, os, sys
log = json.load(open(sys.argv[1]))
home = sys.argv[2]
agents = [a["pi_file"].split("/")[-1] for a in log.get("agents", [])]
skills = [s["name"] for s in log.get("skills", [])]
print(f"GCW→Pi bridge — installed state")
print(f"  target dir : {home}")
print(f"  agents     : {len(agents)} recorded")
missing_a = [a for a in agents if not (os.path.isfile(os.path.join(home,a)) or os.path.islink(os.path.join(home,a)))]
present_a = [a for a in agents if (os.path.isfile(os.path.join(home,a)) or os.path.islink(os.path.join(home,a)))]
print("               %d present, %d missing" % (len(present_a), len(missing_a)))
if missing_a:
    print("  MISSING agents: " + ", ".join(missing_a))
# extra gcw-* agent files in home not in manifest
extra_a = sorted(f for f in os.listdir(home) if f.startswith("gcw-") and f.endswith(".md") and f not in agents) if os.path.isdir(home) else []
if extra_a:
    print("  EXTRA agents (in dir, not in manifest): " + ", ".join(extra_a))
print(f"  skills     : {len(skills)} recorded")
sk_dir = os.path.join(home, "skills")
missing_s = [s for s in skills if not os.path.isdir(os.path.join(sk_dir,s))]
present_s = [s for s in skills if os.path.isdir(os.path.join(sk_dir,s))]
print("               %d present, %d missing" % (len(present_s), len(missing_s)))
if missing_s:
    print("  MISSING skills: " + ", ".join(missing_s))
print()
print("Agents (first 10): " + ", ".join(sorted(present_a)[:10]) + (" ..." if len(present_a) > 10 else ""))
print("Skills (first 10): " + ", ".join(sorted(present_s)[:10]) + (" ..." if len(present_s) > 10 else ""))
PY
  exit 0
fi

if [[ $MODE == "uninstall" ]]; then
  if [[ ! -f "$INSTALLED_LOG" ]]; then
    echo "nothing to uninstall ($INSTALLED_LOG missing)"; exit 0
  fi
  # remove agents
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    if [[ -f "$HOME_AGENTS/$f" || -L "$HOME_AGENTS/$f" ]]; then
      run rm -f "$HOME_AGENTS/$f"
    fi
  done < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); [print(a["pi_file"].split("/")[-1]) for a in d.get("agents",[])]' "$INSTALLED_LOG" 2>/dev/null)
  # remove skills
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    run rm -rf "$HOME_AGENTS_SKILLS/$name"
  done < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); [print(s["name"]) for s in d.get("skills",[])]' "$INSTALLED_LOG" 2>/dev/null)
  # strip the GCW canon core from Pi's global AGENTS.md (marker-bounded —
  # only our block is removed, the operator's own rules stay)
  canon_core --strip
  run rm -f "$INSTALLED_LOG"
  echo "uninstalled."
  exit 0
fi

# install
# GCW always-on canon core → Pi's global instructions. Runs FIRST — before
# the target mkdir, the orphan purge and any agent/skill copy — so a guard
# refusal (dirty canon registry, CR-045) aborts with the home dir genuinely
# untouched (re-review P2-2). Same generated core as the zcode installer;
# pi-native-canon wave, 2026-10-31.
if [[ $SKIP_CANON -eq 0 ]]; then
  canon_core
else
  echo "~ skip canon core (--skip-canon)"
fi

mkdir -p "$HOME_AGENTS" "$HOME_AGENTS_SKILLS"
installed_agents=()
installed_skills=()

# Ownership-diff: remove what a PREVIOUS install of this bridge deployed
# (recorded in installed.json) but that has since left the bridge set
# (integrations/pi/agents + skills minus exclusions.txt). Files without our
# record are never touched — same doctrine as the Copilot installer's
# manifest-driven orphan purge. This makes entity removal (an agent leaves
# the GCW set) converge with a single install run, no manual --uninstall.
if [[ -f "$INSTALLED_LOG" ]]; then
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    if [[ -f "$HOME_AGENTS/$name" || -L "$HOME_AGENTS/$name" ]]; then
      if [[ $DRY_RUN -eq 1 ]]; then
        echo "~ [dry-run] would remove orphan agent ${name%.md} (left the GCW set)"
      else
        echo "~ removed orphan agent ${name%.md} (left the GCW set)"
      fi
      run rm -f "$HOME_AGENTS/$name"
    fi
  done < <(python3 - "$INSTALLED_LOG" "$AGENTS_SRC" <<'PY'
import json, os, sys
log_path, agents_src = sys.argv[1], sys.argv[2]
try:
    log = json.load(open(log_path))
except (json.JSONDecodeError, OSError):
    sys.exit(0)
old = {a.get("pi_file", "").split("/")[-1] for a in log.get("agents", [])}
old.discard("")
cur = {f for f in os.listdir(agents_src) if f.endswith(".md")} if os.path.isdir(agents_src) else set()
for name in sorted(old - cur):
    print(name)
PY
  )
  while IFS= read -r name; do
    [[ -n "$name" ]] || continue
    if [[ -d "$HOME_AGENTS_SKILLS/$name" ]]; then
      if [[ $DRY_RUN -eq 1 ]]; then
        echo "~ [dry-run] would remove orphan skill $name (left the GCW set)"
      else
        echo "~ removed orphan skill $name (left the GCW set)"
      fi
      run rm -rf "$HOME_AGENTS_SKILLS/$name"
    fi
  done < <(python3 - "$INSTALLED_LOG" "$SKILLS_SRC" "$EXCLUSIONS" <<'PY'
import json, os, sys
log_path, skills_src, excl_path = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    log = json.load(open(log_path))
except (json.JSONDecodeError, OSError):
    sys.exit(0)
# Excluded names are the "native Pi skill wins" skip-set, not removals —
# their files are never force-deleted here (mirrors HANDOFF_SKILLS in the
# zcode installer); they are simply not re-recorded in the new log.
excluded = set()
if os.path.isfile(excl_path):
    with open(excl_path) as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                excluded.add(line)
old = {s.get("name", "") for s in log.get("skills", [])}
old.discard("")
cur = {d for d in os.listdir(skills_src) if os.path.isdir(os.path.join(skills_src, d))} if os.path.isdir(skills_src) else set()
for name in sorted(old - cur - excluded):
    print(name)
PY
  )
fi

# agents
shopt -s nullglob
for f in "$AGENTS_SRC"/*.md; do
  name="$(basename "$f")"
  install_one_agent "$f" "$HOME_AGENTS/$name"
  installed_agents+=("$name")
done

# skills (skip names listed in exclusions.txt — native Pi skill wins)
EXCLUDE=()
if [[ -f "$EXCLUSIONS" ]]; then
  while IFS= read -r line; do
    [[ -z "$line" || "$line" == \#* ]] && continue
    EXCLUDE+=("$line")
  done < "$EXCLUSIONS"
fi
is_excluded() { local n="$1"; for x in "${EXCLUDE[@]:-}"; do [[ "$x" == "$n" ]] && return 0; done; return 1; }
SKIPPED_SKILLS=()
for d in "$SKILLS_SRC"/*/; do
  name="$(basename "$d")"
  if is_excluded "$name"; then
    SKIPPED_SKILLS+=("$name")
    echo "~ skip skill '$name' (native Pi skill wins)"
    continue
  fi
  install_one_skill "$d" "$name"
  installed_skills+=("$name")
done

# write installed.json manifest (for clean uninstall)
if [[ $DRY_RUN -eq 0 ]]; then
  python3 - "$MANIFEST" "$INSTALLED_LOG" <<'PY'
import json, sys
manifest = json.load(open(sys.argv[1]))
out = {"agents": manifest["agents"], "skills": manifest["skills"], "mode": "install"}
json.dump(out, open(sys.argv[2],"w"), indent=2)
PY
fi

echo
echo "Installed $(printf '%s\n' "${installed_agents[@]}" | grep -c . || true) agents and ${#installed_skills[@]} skills -> $HOME_AGENTS"
echo "Canon core   -> $CANON_TARGET (always-on GCW core; regenerate: make pi-install)"
echo "Connect a project:  ./integrations/pi/install.sh --connect-project /path/to/project"
echo "Verify in Pi:  subagent({ action: \"list\" })   (GCW agents appear as gcw-* )"