#!/bin/sh
# GCW argv-shield wave-3 — compose-side patch for distrobox-enter.
#
# WHY this instead of a podman PATH shim: on a machine whose host PATH
# is consumed by self-re-entering chains (flatpak host-spawn ->
# distrobox-host-exec -> re-entry), a wrapper named `podman` changes
# `command -v podman` answers in every re-entry namespace and its
# failure codes feed those loops. Measured 2026-12-29: the podman PATH
# shim fork-bombed the reference machine (51k distrobox-enter processes
# from a timer wave) even with correct 127 semantics. The compose-side
# patch touches only the one line that creates the exposure —
# distrobox-enter's own `$(printenv | ... | sed 's/^/--env=/')` dump —
# and leaves every podman/docker discovery path byte-identical.
#
# WHAT it does: before distrobox builds its env dump, the patched block
# calls `python3 -I <pkg>/__main__.py shield-env`, which moves every
# fingerprint-registered environment value into a private 0600
# --env-file and prints the moved names; the block appends
# `--env-file=<path>` to the podman command and unsets those names, so
# the classic printenv dump can no longer see them. Container env
# semantics are preserved (--env-file is applied before --env flags;
# distrobox's own explicit --env lines still override). Values never
# appear in argv, stdout or logs.
#
# Usage (run on the machine that owns the distrobox copy):
#   sh install_distrobox_envfile.sh                 # patch ~/.local/bin/distrobox-enter
#   sh install_distrobox_envfile.sh --file PATH     # patch a specific copy
#   sh install_distrobox_envfile.sh --uninstall [--file PATH]
#
# Idempotent; keeps one backup (<file>.pre-gcw-envfile); validates with
# sh -n and rolls back on failure. If distrobox is later REINSTALLED or
# upgraded, the anchor check fails loudly and nothing is touched —
# re-run this installer then.

set -eu

SCRIPT_DIR="$(cd -- "$(dirname -- "${0}")" && pwd)"
PKG_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
TARGET="${HOME}/.local/bin/distrobox-enter"
MODE=apply
BACKUP_SUFFIX=".pre-gcw-envfile"
MARKER="GCW-ARGV-SHIELD-ENVFILE v3"

while [ $# -gt 0 ]; do
  case "$1" in
    --uninstall) MODE=uninstall; shift ;;
    --file)
        if [ $# -lt 2 ] || [ -z "${2:-}" ]; then
          printf 'install_distrobox_envfile: --file needs a path argument\n' >&2
          exit 2
        fi
        TARGET="$2"; shift 2 ;;
    -h|--help) sed -n '2,28p' "$0"; exit 0 ;;
    *) printf 'install_distrobox_envfile: unknown argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if [ ! -f "$TARGET" ]; then
  printf 'install_distrobox_envfile: target not found: %s\n' "$TARGET" >&2
  exit 2
fi

if [ "$MODE" = "uninstall" ]; then
  if grep -q "$MARKER" "$TARGET" 2>/dev/null; then
    if [ -f "${TARGET}${BACKUP_SUFFIX}" ]; then
      cp -p "${TARGET}${BACKUP_SUFFIX}" "$TARGET"
      printf 'argv-shield: distrobox-enter restored from %s\n' "${TARGET}${BACKUP_SUFFIX}"
    else
      printf 'argv-shield: patched but no backup at %s — removing the block by hand may be needed\n' "${TARGET}${BACKUP_SUFFIX}" >&2
      exit 2
    fi
  else
    printf 'argv-shield: no GCW envfile patch at %s — nothing to do\n' "$TARGET"
  fi
  exit 0
fi

if grep -q "$MARKER" "$TARGET" 2>/dev/null; then
  # already patched: refresh the block (idempotent re-apply)
  [ -f "${TARGET}${BACKUP_SUFFIX}" ] || cp -p "$TARGET" "${TARGET}${BACKUP_SUFFIX}"
  cp -p "${TARGET}${BACKUP_SUFFIX}" "$TARGET.tmp.$$"
  TARGET_ORIG="${TARGET}.tmp.$$"
  # strip previous block: from marker BEGIN line to marker END line
  awk -v m="$MARKER" '
    index($0, m " BEGIN") { skip = 1; next }
    index($0, m " END")   { skip = 0; next }
    !skip { print }
  ' "$TARGET_ORIG" > "$TARGET"
  rm -f "$TARGET_ORIG"
fi

# Anchor: the distrobox-enter env dump. Two stable fingerprints:
# the result_command continuation line and the printenv pipeline line.
DUMP_LN="$(grep -nE '\$\(printenv \| grep .=. \| grep -Ev' "$TARGET" | head -1 | cut -d: -f1 || true)"
if [ -z "$DUMP_LN" ]; then
  printf 'install_distrobox_envfile: anchor (printenv dump) not found in %s — distrobox version changed? NOT patched\n' "$TARGET" >&2
  exit 2
fi
RC_LN=$((DUMP_LN - 1))
RC_LINE="$(sed -n "${RC_LN}p" "$TARGET")"
case "$RC_LINE" in
  *'result_command="${result_command}'*) ;;
  *) printf 'install_distrobox_envfile: expected result_command line above the dump anchor (got different context) — NOT patched\n' >&2
     exit 2 ;;
esac

cp -p "$TARGET" "${TARGET}${BACKUP_SUFFIX}" 2>/dev/null || true

# Resolve a NON-PROXY interpreter, baked as an absolute path. The block
# runs inside distrobox-enter — on machines where the user bin-dir
# shadows python3 with a host-spawn proxy (measured on the reference
# host: ~/.local/bin/python3 = `exec distrobox-enter -n <box> --
# /usr/bin/python3 "$@"`), a bare PATH lookup re-enters the container
# from the block and fork-bombs (2026-12-29 second incident). A proxy is
# detected by content (a shell script mentioning distrobox/host-spawn),
# and by a real execution must stay silent-fast with the marker absent.
find_python() {
  for cand in "${GCW_PYTHON:-}" /usr/bin/python3 /usr/bin/python; do
    [ -n "$cand" ] || continue
    [ -x "$cand" ] || continue
    if head -c 512 "$cand" 2>/dev/null | grep -qiE "distrobox|host-spawn|host_exec"; then
      continue
    fi
    if "$cand" -c "pass" >/dev/null 2>&1; then
      printf '%s\n' "$cand"
      return 0
    fi
  done
  return 1
}
PY="$(find_python || true)"
if [ -z "$PY" ]; then
  printf 'install_distrobox_envfile: no usable non-proxy python3 found (set GCW_PYTHON=/abs/path) — refusing\n' >&2
  exit 2
fi

TMP="${TARGET}.gcw.$$"
# Insert the block BEFORE the result_command dump statement — the anchor
# line opens a multi-line quoted string that the dump line closes, so
# anything injected between them would land INSIDE the string. Before
# the statement, the unset happens while printenv has not yet run.
head -n $((RC_LN - 1)) "$TARGET" > "$TMP"
cat >> "$TMP" <<BLOCK
	# ${MARKER} BEGIN — inserted by install_distrobox_envfile.sh; --uninstall to remove.
	# Move fingerprint-registered env values out of the --env= argv dump
	# into a private 0600 --env-file (incident class 17.12 / 29.12).
	# The interpreter path below is baked at install time (never PATH
	# python3 — a host-spawn proxy on PATH re-enters the box from here).
	# Parsing of the two-line shield-env protocol uses ONLY shell builtins
	# and parameter expansion: no external text tool by PATH — a shadowed
	# helper in a bind-mounted bin-dir is the same re-entry hazard class
	# as the proxy interpreter.
	gcw_shield_out="\$(${PY} -I "${PKG_DIR}/__main__.py" shield-env 2>/dev/null || true)"
	gcw_nl='
'
	gcw_envfile="\${gcw_shield_out%%\${gcw_nl}*}"
	gcw_names="\${gcw_shield_out#*\${gcw_nl}}"
	[ "\$gcw_names" != "\$gcw_shield_out" ] || gcw_names=""
	if [ -n "\$gcw_envfile" ] && [ -f "\$gcw_envfile" ]; then
		result_command="\${result_command}
		--env-file=\${gcw_envfile}"
		for gcw_name in \$gcw_names; do
			unset "\$gcw_name"
		done
		unset gcw_name
	fi
	unset gcw_shield_out gcw_envfile gcw_names gcw_nl
	# ${MARKER} END
BLOCK
tail -n +"$RC_LN" "$TARGET" >> "$TMP"

if ! sh -n "$TMP" 2>/dev/null; then
  printf 'install_distrobox_envfile: patched file failed sh -n — NOT installed\n' >&2
  rm -f "$TMP"
  exit 2
fi
chmod 0755 "$TMP"
mv -f "$TMP" "$TARGET"
printf 'argv-shield: distrobox-enter patched: %s\n' "$TARGET"
printf 'argv-shield: backup: %s\n' "${TARGET}${BACKUP_SUFFIX}"
printf 'argv-shield: uninstall: sh "%s" --uninstall --file "%s"\n' "$0" "$TARGET"
