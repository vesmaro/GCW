#!/usr/bin/env bash
# lib_release.sh — shared helpers for the Ф3 release pipeline job
# (gate contract: GWS proposal §3 as relayed in the TL brief 2026-11-24;
# blocking gates: secret-scan BEFORE zip = step 4, digest rehearsal with
# negative test = step 7).
#
# Shell hygiene: set -euo pipefail is the caller's duty; helpers never cd;
# all paths absolute; secrets never echoed (gitleaks runs with --redact,
# the auth token lives only in a 0600 temp file, cleaned by trap).
#
# Stream discipline: LOGS go to stderr, ALWAYS. A helper's stdout is a
# RESULT the caller captures with $( ) — bootstrap_gitleaks returns the
# binary path that way — so any log line printed to stdout inside such a
# helper corrupts the captured result (the cold-cache gitleaks bootstrap
# once returned a log line + a checksum line + the path; bash then
# executed that three-line "path" → rc=127). Helpers that must also
# record state (tmpdir_make) take a target VARIABLE instead of printing.

# Source pins.env relative to this lib.
_GCW_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=pins.env
source "${_GCW_LIB_DIR}/pins.env"

GCW_STATE_ROOT="${GCW_STATE_ROOT:-${HOME}/.local/state/gcw/release-ci}"
GCW_TOOLS_DIR="${GCW_STATE_ROOT}/tools"

# ── logging / gates ──────────────────────────────────────────────────────────

_log() { printf '[release-job] %s\n' "$*" >&2; }

gate_start() { _log "GATE ${1}: START — ${2}"; }

gate_pass() { _log "GATE ${1}: PASS"; }

# gate_fail <id> <reason...> — fail-loud; prints reason, exits 1.
# The reason must never contain secret material (callers pass identifiers,
# paths, counts — never matched values; gitleaks findings are redacted).
gate_fail() {
  local id="$1"; shift
  _log "GATE ${id}: FAIL — $*"
  exit 1
}

# die prints to STDERR: helpers often run inside $( ) command substitution,
# where stdout is captured — a fatal must never be swallowed silently.
# (Exit code 2 travels through the substitution to the caller's `|| die`.)
die() { printf '[release-job] FATAL: %s\n' "$*" >&2; exit 2; }

require_bin() {
  command -v "$1" >/dev/null 2>&1 || die "required tool not on PATH: $1"
}

# ── temp dirs (0700, trap-cleaned; never cd into them) ──────────────────────

_GCW_TMP_DIRS=()
_GCW_PREV_EXIT_TRAP=""

# tmpdir_make <var> — create a 0700 temp dir, REGISTER it for cleanup and
# assign its real path to the variable <var> IN THE CALLER'S SHELL:
#
#     tmpdir_make WORK            # then use "$WORK"
#
# Never `WORK="$(tmpdir_make)"`: command substitution runs the function in
# a subshell, the registration below dies with that subshell and the EXIT
# trap has nothing to clean (one fixture run used to leave three
# gcw-release.* dirs behind while the job reported "self-cleans").
tmpdir_make() {
  # ${1:-}: a no-arg call must reach die, not die on `set -u` (unbound var)
  local var="${1:-}" d phys
  [ "$#" -eq 1 ] && [ -n "$var" ] \
    || die "tmpdir_make: exactly one argument — the target variable name (tmpdir_make WORK)"
  d="$(mktemp -d "${TMPDIR:-/tmp}/gcw-release.XXXXXXXX")" || die "mktemp failed"
  # Real path: TMPDIR may be a symlink or relative; the registration, the
  # cleanup and the caller must all see the path mktemp really created.
  if phys="$(cd "$d" && pwd -P)"; then
    d="$phys"
  fi
  chmod 700 "$d"
  _GCW_TMP_DIRS+=("$d")
  printf -v "$var" '%s' "$d"
}

cleanup_tmpdirs() {
  local d prev
  for d in "${_GCW_TMP_DIRS[@]:-}"; do
    if [ -n "$d" ] && [ -d "$d" ]; then
      rm -rf -- "$d" || _log "WARN: could not remove temp dir ${d}"
    fi
  done
  _GCW_TMP_DIRS=()
  # A trap the caller had set before sourcing this lib runs AFTER the
  # cleanup — never silently dropped by our trap. It is cleared first so
  # it cannot re-enter, and it may still `exit` with its own code.
  if [ -n "${_GCW_PREV_EXIT_TRAP:-}" ]; then
    prev="$_GCW_PREV_EXIT_TRAP"
    _GCW_PREV_EXIT_TRAP=""
    eval "$prev"
  fi
  # Trap runs at EXIT: its last command status becomes the script's exit
  # status — end with true so cleanup can never mask the real verdict.
  true
}

# This lib owns the EXIT trap of every shell that sources it (temp-dir
# cleanup). `eval set` lets bash re-parse its own `trap -p` output, so a
# previous handler is captured verbatim — no hand-parsing of quotes.
_gcw_capture_prev_exit_trap() {
  local prev
  prev="$(trap -p EXIT || true)"
  [ -n "$prev" ] || return 0
  case "$prev" in *cleanup_tmpdirs*) return 0 ;; esac   # sourced twice
  eval "set -- $prev"          # -> trap -- <command> EXIT
  _GCW_PREV_EXIT_TRAP="$3"
}
_gcw_capture_prev_exit_trap
trap cleanup_tmpdirs EXIT
# Deliberately NO INT/TERM/HUP traps: bash runs the EXIT trap when a fatal
# signal terminates the shell, so cleanup already happens on a kill. An
# explicit signal trap would make it WORSE — bash defers a handler until
# the foreground child exits, so a killed gate would hang on its child
# before cleaning up.

# ── pinned gitleaks bootstrap (checksum-verified, cache re-verified) ────────

# bootstrap_gitleaks <staging_dir> -> prints path to the gitleaks binary.
# Honors GITLEAKS_BIN override: the override is still pinned — its version
# must equal ${GITLEAKS_VERSION} or the gate fails loud.
bootstrap_gitleaks() {
  local staging="$1"
  local bin dir tgz sums ver bindigest

  if [ -n "${GITLEAKS_BIN:-}" ]; then
    [ -x "$GITLEAKS_BIN" ] || die "GITLEAKS_BIN set but not executable: ${GITLEAKS_BIN}"
    ver="$("$GITLEAKS_BIN" version 2>/dev/null)" || die "GITLEAKS_BIN version check failed"
    ver="${ver#v}"  # some builds print "8.30.1", others "v8.30.1"
    [ "$ver" = "${GITLEAKS_VERSION}" ] || \
      die "GITLEAKS_BIN pin mismatch: got ${ver}, pin ${GITLEAKS_VERSION}"
    printf '%s' "$GITLEAKS_BIN"
    return 0
  fi

  dir="${GCW_TOOLS_DIR}/gitleaks/${GITLEAKS_VERSION}"
  bin="${dir}/gitleaks"
  bindigest="${dir}/gitleaks.sha256"

  if [ ! -x "$bin" ]; then
    mkdir -p "$staging" "$dir"
    tgz="${staging}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"
    sums="${staging}/gitleaks_${GITLEAKS_VERSION}_checksums.txt"
    _log "bootstrapping gitleaks v${GITLEAKS_VERSION} (checksum-pinned)"
    curl -fsSL --retry 3 --retry-delay 2 \
      -o "$tgz" \
      "${GITLEAKS_URL_BASE}/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz" \
      || die "gitleaks download failed (pinned v${GITLEAKS_VERSION})"
    curl -fsSL --retry 3 --retry-delay 2 \
      -o "$sums" \
      "${GITLEAKS_URL_BASE}/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_checksums.txt" \
      || die "gitleaks checksums.txt download failed"
    # Stream discipline: coreutils prints BOTH the per-file "OK" (--quiet
    # drops it) and the per-file "FAILED" line on STDOUT — only the summary
    # WARNING goes to stderr. Inside $( ) none of that may reach the
    # captured result, on ANY path: check quietly, send the rest to stderr.
    # A mismatch still exits non-zero → die.
    echo "${GITLEAKS_SHA256}  ${tgz}" \
      | sha256sum --check --quiet --strict - >&2 \
      || die "GITLEAKS CHECKSUM MISMATCH — refusing to run scanner"
    tar -xzf "$tgz" -C "$staging" gitleaks || die "gitleaks extract failed"
    mv "${staging}/gitleaks" "$bin"
    chmod 755 "$bin"
    # Pin the extracted binary's own digest at install time (the release
    # checksum covers the tarball; the cache re-check below uses the
    # binary digest recorded from the verified tarball).
    sha256sum "$bin" | cut -d' ' -f1 > "$bindigest"
    chmod 644 "$bindigest"
  fi

  # Re-verify the cached binary EVERY run against the digest recorded at
  # install-from-verified-tarball time (defends cache poisoning).
  expected="$(cat "$bindigest" 2>/dev/null)" || die "cached gitleaks digest record missing"
  actual="$(sha256sum "$bin" | cut -d' ' -f1)"
  [ "$actual" = "$expected" ] || \
    die "cached gitleaks binary digest mismatch (${actual}) — refusing"

  ver="$("$bin" version 2>/dev/null)" || die "gitleaks version check failed"
  ver="${ver#v}"  # normalize: prints "8.30.1" or "v8.30.1" depending on build
  [ "$ver" = "${GITLEAKS_VERSION}" ] || \
    die "gitleaks pin mismatch: got ${ver}, pin ${GITLEAKS_VERSION}"

  printf '%s' "$bin"
}
