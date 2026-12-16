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
    rebuild                  rebuild the wave-1 fingerprint store via
                             ``secrets_boundary.build_registry`` and refresh
                             the shield cache; prints a JSON summary

``--derived``/``--no-derived`` force matching of base64/hex encoded forms
on/off; default comes from ``GCW_ARGV_SHIELD_DERIVED`` (unset = on).
Store rotation hygiene (``purge``) lives in the store owner's CLI:
``python3 -m secrets_boundary purge [--older-than DAYS]``.

Values are NEVER printed: output carries pids, comm names, argv positions,
source labels and counters only.
"""
from __future__ import annotations

import argparse
import json
import sys

from .matcher import ShieldError
from .registry_cache import cache_path, load_index, source_path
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
