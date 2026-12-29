"""CLI for the argv shield: ``python3 -m argv_shield`` (or the direct-file
mode used by the shell hook — see ``__main__.py``).

Commands and the exit-code contract (cron-friendly):

    sweep [--json] [--no-env] [--derived|--no-derived]
                             scan /proc argv + environ of the current UID
                             against the registry; exit 0 clean, 1 match(es),
                             2 error
    check [--json] [--derived|--no-derived] [--] ...
                             pre-spawn check of the given argv (the shell
                             hook); same exit codes; the human report goes
                             to stderr so it survives any stdout piping
    exec [--] BIN ARGS...    (v3) spawn BIN, moving every argv credential-
                             env flag whose value is registered into a
                             private 0600 --env-file first (see
                             ``argv_shield.rewrite``); the child's exit
                             code / death-by-signal is propagated; exit 2
                             only for shield errors (store missing in
                             strict mode), 127/126 for not-found /
                             not-executable BIN — exactly the codes the
                             shell without the shield would return.
    shield-env               (v3) export the CALLING environment's
                             credential entries into a private 0600
                             --env-file; stdout line 1 = file path
                             (empty when nothing moved or the store is
                             broken), line 2 = moved variable names.
                             Consumed by the distrobox-enter patch
                             (shell/install_distrobox_envfile.sh).
    rebuild                  rebuild the wave-1 fingerprint store via
                             ``secrets_boundary.build_registry`` and refresh
                             the shield cache; prints a JSON summary

``--derived``/``--no-derived`` force matching of base64/hex encoded forms
on/off; default comes from ``GCW_ARGV_SHIELD_DERIVED`` (unset = on).
Store rotation hygiene (``purge``) lives in the store owner's CLI:
``python3 -m secrets_boundary purge [--older-than DAYS]``.

``exec`` modes follow the shell-hook doctrine: default rewrites and runs;
``GCW_ARGV_SHIELD=strict`` additionally refuses when the store is
unusable or a matched key cannot be moved collision-free;
``GCW_ARGV_SHIELD=off`` and the loop-guard env (``GCW_ARGV_SHIELD_SHIM=1``,
set for the child) exec the target verbatim; hook failure in the default
mode runs the command unchecked with a loud stderr warning.

Values are NEVER printed: output carries pids, comm names, argv positions,
source labels and counters only.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import signal
import sys
import time
from pathlib import Path

from .matcher import ShieldError
from .registry_cache import cache_path, load_index, source_path
from .rewrite import apply_rewrite, plan_rewrite, write_env_file
from .scanner import sweep_proc

PROG = "python3 -m argv_shield"


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))


def cmd_sweep(json_out: bool = False, include_environ: bool = True,
              derived: bool | None = None) -> int:
    load = load_index(derived=derived)
    report = sweep_proc(load.index, include_environ=include_environ)
    if json_out:
        _print_json({
            "uid": report.uid,
            "own_pid": report.own_pid,
            "root": report.root,
            "pids_seen": report.pids_seen,
            "pids_scanned": report.pids_scanned,
            "pids_other_uid": report.pids_other_uid,
            "pids_unreadable": report.pids_unreadable,
            "args_checked": report.args_checked,
            "environ_checked": report.environ_checked,
            "environ_unreadable": report.environ_unreadable,
            "include_environ": include_environ,
            "derived": load.index.derived,
            "registry_values": load.index.literal_value_count,
            "hits": [hit._asdict() for hit in report.hits],
        })
    else:
        print(
            f"argv_shield: sweep uid={report.uid} root={report.root} "
            f"pids_seen={report.pids_seen} scanned={report.pids_scanned} "
            f"other_uid={report.pids_other_uid} unreadable={report.pids_unreadable} "
            f"args={report.args_checked} env={report.environ_checked} "
            f"derived={'on' if load.index.derived else 'off'} "
            f"registry_values={load.index.literal_value_count}"
        )
        for hit in report.hits:
            print(f"argv_shield: MATCH pid={hit.pid} comm={hit.comm} "
                  f"label={hit.label} occurrences={hit.occurrences} "
                  f"match={hit.match} surface={hit.surface}")
        print(f"argv_shield: result: {report.hit_count} hit(s)")
    return 1 if report.hits else 0


def cmd_check(rest: list[str]) -> int:
    """Pre-spawn hook. Args are taken verbatim (after optional leading
    ``--json`` / ``--derived`` / ``--no-derived`` and a ``--``): wrapper
    argv may contain arbitrary dashes, which argparse cannot represent —
    hence the hand dispatch in :func:`main`."""
    json_out = False
    derived: bool | None = None
    while rest and rest[0] in ("--json", "--derived", "--no-derived"):
        flag = rest.pop(0)
        if flag == "--json":
            json_out = True
        elif flag == "--derived":
            derived = True
        else:
            derived = False
    if rest and rest[0] == "--":
        rest = rest[1:]
    load = load_index(derived=derived)
    hits = load.index.match_argv(rest)
    if json_out:
        _print_json({"count": len(hits),
                     "derived": load.index.derived,
                     "hits": [hit._asdict() for hit in hits]})
    else:
        for hit in hits:
            print(f"[argv_shield] argv[{hit.index}] matches {hit.label} "
                  f"({hit.match})", file=sys.stderr)
    return 1 if hits else 0


#: Loop guard set in the child environment of ``exec`` (and honoured at
#: the top of ``cmd_exec``): a second shield pass over an already-
#: rewritten argv is never needed and would double the fork depth.
SHIM_GUARD_ENV = "GCW_ARGV_SHIELD_SHIM"
#: Directory holding the private env-files of in-flight guarded spawns.
RUN_DIR = "~/.local/state/gcw/argv-shield/run"
#: Stale env-file age after which every ``exec`` run unlinks leftovers
#: (crash fallback; the normal path is unlink-after-waitpid).
REAP_ENV = "GCW_ARGV_SHIELD_REAP_S"
DEFAULT_REAP_S = 3600


def _run_dir() -> Path:
    return Path(RUN_DIR).expanduser()


def _reap_stale(run_dir: Path, now: float) -> int:
    """Unlink shield env-files older than the reap window. Best-effort:
    a vanished/foreign file is simply not ours."""
    try:
        raw = os.environ.get(REAP_ENV)
        reap_s = int(raw) if raw and raw.isdigit() else DEFAULT_REAP_S
    except ValueError:
        reap_s = DEFAULT_REAP_S
    if reap_s < 0:
        return 0
    removed = 0
    try:
        entries = list(run_dir.iterdir())
    except OSError:
        return 0
    for entry in entries:
        if not entry.name.startswith("env-") or not entry.name.endswith(".env"):
            continue
        try:
            if now - entry.stat().st_mtime > reap_s:
                entry.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def _exec_verbatim(binary: str, argv: list[str], env: dict[str, str]) -> int:
    """Replace this process with the target (nothing to rewrite).

    Failure exit codes mirror what the calling shell would have produced
    WITHOUT the shield: exec-ENOENT -> 127 (command not found), EACCES ->
    126. This is load-bearing, not cosmetics: host-spawn / distrobox
    -host-exec retry loops key on the not-found status; any other code
    (e.g. 2) reads as "transient failure" and those loops re-feed the
    shielded command line into fresh container re-entries (measured
    2026-12-29 on the reference machine: 51k distrobox-enter processes
    from a timer wave before the shim was removed). Other OSError -> 2
    (shield error)."""
    try:
        os.execvpe(binary, argv, env)
    except FileNotFoundError:
        print(f"argv_shield: {binary}: command not found in this namespace",
              file=sys.stderr)
        return 127
    except PermissionError:
        print(f"argv_shield: {binary}: not executable in this namespace",
              file=sys.stderr)
        return 126
    except OSError as exc:
        print(f"argv_shield: exec failed: {exc.__class__.__name__} "
              f"(errno {exc.errno})", file=sys.stderr)
        return 2
    return 2  # unreachable


def cmd_exec(rest: list[str]) -> int:
    """Spawn with the credential-env rewrite (v3). Args are taken
    verbatim after an optional ``--`` (same hand dispatch as ``check``).
    Exit code mirrors the guarded process; 2 is reserved for shield
    errors."""
    if rest and rest[0] == "--":
        rest = rest[1:]
    if not rest:
        print("argv_shield: exec needs BIN and its ARGS", file=sys.stderr)
        return 2
    binary, argv = rest[0], rest
    child_env = dict(os.environ)
    child_env[SHIM_GUARD_ENV] = "1"
    strict = os.environ.get("GCW_ARGV_SHIELD", "") == "strict"
    off = os.environ.get("GCW_ARGV_SHIELD", "") == "off"

    if off or os.environ.get(SHIM_GUARD_ENV) == "1":
        return _exec_verbatim(binary, argv, child_env)

    try:
        load = load_index()
    except ShieldError as exc:
        if strict:
            print(f"argv_shield: strict: hook failure, refusing to run "
                  f"{binary}: {exc}", file=sys.stderr)
            return 2
        print(f"[argv_shield] hook failure; running {binary} unchecked — "
              f"fix the fingerprint store (argv_shield_rebuild)", file=sys.stderr)
        return _exec_verbatim(binary, argv, child_env)

    # Crash fallback for env-files orphaned by killed guards — every run
    # sweeps its own private dir, not only rewrite runs.
    _reap_stale(_run_dir(), time.time())
    plan = plan_rewrite(load.index, argv)
    if plan.empty:
        for entry in plan.kept_hits:
            print(f"[argv_shield] argv[{entry.flag_index}] matches "
                  f"{entry.label} ({entry.match})", file=sys.stderr)
        if plan.kept_hits and strict:
            print("argv_shield: strict: refusing — registered value on "
                  "the command line cannot be moved collision-free",
                  file=sys.stderr)
            return 1
        return _exec_verbatim(binary, argv, child_env)

    run_dir = _run_dir()
    env_file = write_env_file(plan.values, run_dir)
    _reap_stale(run_dir, time.time())
    new_argv = apply_rewrite(argv, plan, env_file)
    print(f"[argv_shield] {len(plan.moved)} credential env flag(s) moved "
          f"from argv to a private --env-file", file=sys.stderr)
    for entry in plan.kept_hits:
        print(f"[argv_shield] WARN: argv[{entry.flag_index}] still carries "
              f"a registered value for {entry.key!r} (key collision — not "
              f"rewritten; {entry.label})", file=sys.stderr)
    if plan.kept_hits and strict:
        env_file.unlink(missing_ok=True)
        print("argv_shield: strict: refusing — an unmovable registered "
              "value stays on the command line", file=sys.stderr)
        return 1

    # Fork so the env-file can be unlinked when the guarded process is
    # done; the child replaces itself with the real binary. The parent is
    # a pure conduit: fds (stdin/tty included) are inherited directly.
    pid = os.fork()
    if pid == 0:
        try:
            os.execvpe(binary, new_argv, child_env)
        except FileNotFoundError:
            os._exit(127)
        except PermissionError:
            os._exit(126)
        except OSError:
            os._exit(126)
        os._exit(126)  # unreachable
    try:
        while True:
            try:
                _, status = os.waitpid(pid, 0)
                break
            except OSError as exc:
                if exc.errno == errno.EINTR:
                    continue
                raise
    finally:
        try:
            env_file.unlink()
        except OSError:
            pass
    if os.WIFSIGNALED(status):
        sig = os.WTERMSIG(status)
        signal.signal(sig, signal.SIG_DFL)
        os.kill(os.getpid(), sig)
        return 1
    return os.WEXITSTATUS(status)


#: Names distrobox-enter intentionally filters out of its env dump;
#: moving them into an --env-file would CHANGE container behaviour
#: (PATH/XDG_* are container-derived, HOME is pinned at create), so
#: shield-env must never take them even when their value matches.
DISTROBOX_DUMP_DENY = frozenset({
    "CONTAINER_ID", "FPATH", "HOST", "HOSTNAME", "HOME", "PATH",
    "PROFILEREAD", "PWD", "SHELL", "XDG_SEAT", "XDG_VTNR",
})
#: Characters distrobox's printenv filter drops (multiline/quote/
#: expansion forms): leaving them to the original dump path keeps the
#: in-container env byte-identical before/after the patch.
DISTROBOX_VALUE_SKIP = ('"', "`", "$", "\n")


def cmd_shield_env() -> int:
    """Env-file export for the distrobox-enter patch (v3, compose-side).

    Reads the CALLING environment (the distrobox-enter process), moves
    every registered-value variable that distrobox would otherwise dump
    as an ``--env=NAME=value`` argv token into a private 0600 env-file.

    Output contract (stdout, two lines, consumed by the patched
    distrobox-enter): line 1 = env-file path (empty when nothing moved
    or the store is broken), line 2 = the moved variable names
    (space-separated) so the caller can ``unset`` them before printenv
    runs. Values never appear on stdout. Always exits 0: a broken store
    degrades to the unpatched behaviour, never to a failed box entry.
    """
    try:
        load = load_index()
    except ShieldError:
        print("")
        print("")
        return 0
    _reap_stale(_run_dir(), time.time())
    index = load.index
    names: list[str] = []
    values: list[tuple[str, str]] = []
    for name in sorted(os.environ):
        if name in DISTROBOX_DUMP_DENY or name.startswith("_"):
            continue
        if name.startswith("XDG_") and name.endswith("_DIRS"):
            continue
        if name in (SHIM_GUARD_ENV, "GCW_ARGV_SHIELD", "DISTROBOX_ENTER_PATH"):
            continue
        value = os.environ[name]
        if not value or any(ch in value for ch in DISTROBOX_VALUE_SKIP):
            continue
        if index.match_str(value):
            names.append(name)
            values.append((name, value))
    if not values:
        print("")
        print("")
        return 0
    path = write_env_file(values, _run_dir())
    print(str(path))
    print(" ".join(names))
    return 0


def cmd_rebuild() -> int:
    """Explicit rebuild of the wave-1 store + shield cache (slow path by
    design: reads env + credential files; run interactively or from cron
    maintenance, never implicitly inside a guarded command)."""
    try:
        from secrets_boundary.registry import build_registry
    except ImportError as exc:
        raise ShieldError(
            "secrets_boundary is not importable — run with PYTHONPATH=scripts "
            "or use the direct-file mode of __main__.py"
        ) from exc
    registry = build_registry()
    load = load_index(refresh=True)
    _print_json({
        "source": str(source_path()),
        "cache": str(cache_path()),
        "cache_written": bool(load.cache_written),
        "records": load.index.record_count,
        "derived_records": load.index.derived_record_count,
        "values": load.index.literal_value_count,
        "skipped_records": load.index.skipped_records,
        "registry_parse_failures": len(registry.stats["parse_failures"]),
        "values_persisted": False,
    })
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if args and args[0] == "check":
            return cmd_check(args[1:])
        if args and args[0] == "exec":
            # exec returns only when the spawn itself failed; on success
            # the process image is replaced (os.exec*) or the forked
            # conduit exits with the guarded child's status.
            return cmd_exec(args[1:])
        if args and args[0] == "shield-env":
            return cmd_shield_env()
        parser = argparse.ArgumentParser(
            prog=PROG,
            description="GCW argv shield: keep registered secrets out of "
                        "process argv (detection sweep + pre-spawn check)",
        )
        subparsers = parser.add_subparsers(dest="command", required=True)
        sweep_parser = subparsers.add_parser(
            "sweep", help="scan same-UID /proc argv + environ against the "
                          "registry (exit 0 clean / 1 found / 2 error)")
        sweep_parser.add_argument("--json", action="store_true",
                                  help="JSON report on stdout")
        sweep_parser.add_argument("--no-env", dest="include_environ",
                                  action="store_false", default=True,
                                  help="skip /proc/<pid>/environ (argv only)")
        derived_group = sweep_parser.add_mutually_exclusive_group()
        derived_group.add_argument("--derived", dest="derived",
                                   action="store_true", default=None,
                                   help="match base64/hex encoded forms")
        derived_group.add_argument("--no-derived", dest="derived",
                                   action="store_false",
                                   help="skip base64/hex encoded forms")
        # exec is dispatched by hand above (its ARGS may contain arbitrary
        # dashes argparse cannot represent); this entry only documents it.
        subparsers.add_parser(
            "exec", add_help=False,
            help="spawn BIN ARGS with credential env flags moved to a "
                 "private --env-file (composer entry point)")
        subparsers.add_parser(
            "shield-env", add_help=False,
            help="move calling-env credentials to a private --env-file, "
                 "print path + names (distrobox-enter patch)")
        subparsers.add_parser(
            "rebuild", help="rebuild the wave-1 fingerprint store and the "
                            "shield cache, print a JSON summary")
        parsed = parser.parse_args(args)
        if parsed.command == "sweep":
            return cmd_sweep(parsed.json, parsed.include_environ, parsed.derived)
        return cmd_rebuild()
    except ShieldError as exc:
        print(f"argv_shield: error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # cron-safe boundary: exit code, not a traceback
        # invariant (cascade v2 note): raisers must never put argv text into
        # exception messages — keep messages to type names and paths only.
        print(f"argv_shield: unexpected error: {exc.__class__.__name__}: {exc}",
              file=sys.stderr)
        return 2
