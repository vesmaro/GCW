# argv_shield shell guards — GCW argv-shield wave-2 (opt-in, manual).
#
# NOTHING is auto-installed and no rc file is touched: to guard a shell,
# source this file by hand (e.g. from your ~/.bashrc):
#
#   source /path/to/GCW/scripts/argv_shield/shell/argv_shield.sh
#
# This shadows `podman` and `distrobox` with functions that run a
# pre-spawn check of "$@" against the registered fingerprint store
# BEFORE the real binary starts (incident #103 class: secrets in argv
# are readable via /proc/<pid>/cmdline by any same-UID process).
#
# Modes:
#   default (WARN)  — report matching argv on stderr and run the command;
#   GCW_ARGV_SHIELD=strict — refuse to run (rc 1) until the secret is
#                     removed from the command line;
#   hook failure    — WARN runs unchecked (with a warning), strict refuses.
#
# Prerequisite: a fingerprint store (built once and after credential
# changes):
#   PYTHONPATH=scripts python3 -m secrets_boundary build
#   # or: argv_shield_rebuild
#
# Values are never printed by the hook — only argv positions and source
# labels.

# Internal: resolve the package dir from this file's location.
_argv_shield_package_dir() {
  cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd
}

# Internal: pre-spawn check. Prints its report on stderr.
# rc: 0 clean, 1 registered value in argv, 2 hook failure.
_argv_shield_check() {
  local pkg_dir hook
  pkg_dir="$(_argv_shield_package_dir)" || return 2
  hook="$pkg_dir/__main__.py"
  if [ ! -r "$hook" ]; then
    printf '[argv_shield] hook missing: %s\n' "$hook" >&2
    return 2
  fi
  command python3 -I "$hook" check -- "$@"
}

# Internal: guard a binary: check argv, then decide.
_argv_shield_run() {
  local binary="$1"
  shift
  local rc=0
  _argv_shield_check "$@" || rc=$?
  case "$rc" in
    0)
      command "$binary" "$@"
      ;;
    1)
      if [ "${GCW_ARGV_SHIELD:-}" = "strict" ]; then
        printf '[argv_shield] strict: refusing to run %s until the secret is removed from the command line\n' "$binary" >&2
        return 1
      fi
      printf '[argv_shield] WARN: %s argv carries a registered value; continuing (export GCW_ARGV_SHIELD=strict to refuse)\n' "$binary" >&2
      command "$binary" "$@"
      ;;
    *)
      if [ "${GCW_ARGV_SHIELD:-}" = "strict" ]; then
        printf '[argv_shield] strict: hook failure (rc %s); refusing to run %s\n' "$rc" "$binary" >&2
        return 1
      fi
      printf '[argv_shield] hook failure (rc %s); running %s unchecked — fix the fingerprint store (argv_shield_rebuild)\n' "$rc" "$binary" >&2
      command "$binary" "$@"
      ;;
  esac
}

podman()    { _argv_shield_run podman "$@"; }
distrobox() { _argv_shield_run distrobox "$@"; }

# Convenience: point-in-time sweep of same-UID /proc argv (exit 0/1/2).
argv_shield_sweep() {
  local pkg_dir
  pkg_dir="$(_argv_shield_package_dir)" || return 2
  command python3 -I "$pkg_dir/__main__.py" sweep "$@"
}

# Convenience: rebuild the wave-1 fingerprint store + shield cache.
argv_shield_rebuild() {
  local pkg_dir
  pkg_dir="$(_argv_shield_package_dir)" || return 2
  command python3 -I "$pkg_dir/__main__.py" rebuild
}
