"""CLI scaffold (design §6): python3 -m installer <mode> --profile ...

Modes: install (component | plugin:<name> | all seed), update, rollback,
resolve (listing only), lock (--write/--check), verify, cache gc.
No PATH installation and no make wrappers here — lane B owns the
Makefile layer (the CI entry points are ``python3 -m installer.lock
--check`` and ``python3 -m installer.verify``).

Defaults: source root = the repo holding this package; state root =
$GCW_STATE_ROOT or ~/.gcw (design §5 F-15: ``<state>/<profile>/`` +
shared cache). Profile homes resolve arg > env > ~/.default (§1).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[1]


def _default_state_root() -> Path:
    return Path(os.environ.get("GCW_STATE_ROOT") or (Path.home() / ".gcw"))


def _parse_seed(target: str):
    from installer.plan import Seed

    if target == "all":
        return Seed.all()
    if ":" not in target:
        raise SystemExit(f"target must be kind:id, plugin:<name>, or all — got {target!r}")
    kind, _, ident = target.partition(":")
    if kind == "plugin":
        return Seed.plugin(ident)
    return Seed.component(kind, ident)


def _print_resolve(result, verbose: bool) -> None:
    req = ", ".join(result.requested)
    print(f"channel: {result.channel.spec}" + (f" repo_sha={result.repo_sha[:12]}" if result.repo_sha else ""))
    print(f"requested: {req}")
    print(f"pulled: {len(result.pulled)}")
    for ref in result.pulled:
        print(f"  + {ref}")
    if result.related:
        print(f"related (listing only, install with --with-related): {len(result.related)}")
        for ref in result.related:
            print(f"  ~ {ref}")
    # R2 ([ORG-v2]/S4, rules R2/R6): the degradation report renders at
    # resolve/install/dry-run — advisory forever, never a plan change.
    if result.degradation is not None:
        lines = result.degradation.render()
        if lines:
            print("degradation report (R2 advisory — operational edges stay soft):")
            for line in lines:
                print(line)
    if verbose:
        print("plan:")
        for line in result.verbose_plan():
            print(f"  - {line}")


def _make_engine(args, profile: str):
    from installer.engine import Engine
    from installer.profiles import get_profile, resolve_targets

    targets = resolve_targets(
        profile,
        home=args.home,
        agents_dir=args.agents_dir,
        agent_dir=args.agent_dir,
        source_root=args.source,
    )
    # The provenance line of generated artifacts must name the REAL repo
    # canonical, never a per-run temp root: the rollback mode renders from
    # a snapshot tree (design §7), and an unset canonical lets the legacy
    # bridge stamp the ephemeral snapshot path into every deployed agent
    # (live-gate finding 2026-11-16). The legacy resolution (env override
    # > module default, /run/host-normalized) is the same one `make
    # verify-zcode` compares against.
    from installer.translations import repo_display

    return Engine(
        profile=get_profile(profile)(),
        source_root=Path(args.source),
        state_root=Path(args.state_root),
        targets=targets,
        repo_canonical=repo_display(),
    )


def _run_install(args) -> int:
    from installer.channel import parse_channel

    if args.profile == "vscode-plugin":
        return _run_vsp(args, "install")
    engine = _make_engine(args, args.profile)
    seed = _parse_seed(args.target)
    channel = parse_channel(args.channel)
    if channel.kind == "release":
        return _run_install_release(args, engine, seed, channel)
    from installer.resolver import resolve
    from installer.bundle_matrix import load_repo_matrix

    index = engine.index()
    result = resolve(
        index, seed, channel_spec=args.channel, with_related=args.with_related,
        source_root=engine.source_root,
        matrix=load_repo_matrix(engine.source_root),
    )
    if args.dry_run:
        # D-MH1 G1 (contract §3): the dry run goes THROUGH
        # engine.install(dry_run=True) — the SAME root-collision
        # preflight as a mutating run, read-only; ROOT-COLLISION /
        # UNCLAIMED-ROOT verdicts refuse it (non-zero exit via the
        # fail-closed error surface).
        _print_resolve(result, verbose=True)
        outcome = engine.install(
            plan=result.plan,
            seed_label=result.requested[0],
            dry_run=True,
            adopt_root=getattr(args, "adopt_root", False),
        )
        _print_outcome(outcome)
        print("dry-run: nothing installed")
        return 0
    outcome = engine.install(
        plan=result.plan,
        seed_label=result.requested[0],
        adopt_root=getattr(args, "adopt_root", False),
    )
    _print_resolve(result, args.verbose)
    _print_outcome(outcome)
    return 0


def _run_install_release(args, engine, seed, channel) -> int:
    """Ф3: the release contour (fetch -> verify -> unpack -> Г-3 ->
    §1.3 match -> standard install; installer.release.install_from_release)."""
    from installer.release import install_from_release

    rep = install_from_release(
        engine, seed, tag=channel.pin,
        with_related=args.with_related, dry_run=args.dry_run,
        adopt_root=getattr(args, "adopt_root", False),
    )
    if args.dry_run:
        _print_resolve(rep.result, verbose=True)
        print("dry-run: nothing installed")
        return 0
    _print_resolve(rep.result, args.verbose)
    origin = "release-zip cache" if rep.zip_from_cache else "release object"
    print(f"  release: {rep.manifest.tag} zip sha256={rep.zip_sha256[:12]}… (from {origin}; "
          f"manifest repo_commit {rep.manifest.repo_commit[:12]}…)")
    _print_outcome(rep.outcome)
    return 0


def _print_outcome(outcome) -> None:
    for line in outcome.installed:
        print(f"  installed: {line}")
    for line in outcome.skipped_no_churn:
        print(f"  no-churn: {line}")
    for line in outcome.consumed_foreign:
        print(f"  consumed-foreign: {line}")
    for line in outcome.removed:
        print(f"  removed: {line}")
    for line in getattr(outcome, "orphans", []):
        print(f"  orphan-cleanup: {line}")
    for line in getattr(outcome, "adopted_root", []) or []:
        print(f"  adopted-root: {line}")
    for line in getattr(outcome, "claims_applied", []) or []:
        print(f"  claimed-exclude: {line}")
    for w in outcome.warnings:
        print(f"  warning: {w}", file=sys.stderr)
    print(outcome.summary())
    print(f"lock: {outcome.lock_path}")


def _run_engine_uninstall_guard(args) -> int:
    """R3 pre-check boundary ([ORG-v2]/S4, rule R3): uninstalling a
    structurally depended-upon plugin while dependents live is REFUSED
    with per-consumer enumeration; the closure counts the INSTALLED set
    (the profile lock), never the fresh tree, and the full teardown seed
    'all' passes by design. The file-removal flow itself arrives with F2
    uninstall scope — until then a passing pre-check honestly reports
    that nothing was removed."""
    from installer.uninstall import guard_uninstall

    engine = _make_engine(args, args.profile)
    index = engine.index()
    target = args.target or "all"
    lock_path = engine.state_root / engine.profile.name / "gcw.lock"
    guard_uninstall(index, lock_path, target)
    raise SystemExit(
        "R3 pre-check passed (no structural dependents in the installed set); "
        "engine removal flows are not wired for profile "
        f"{args.profile!r} yet (F2 uninstall scope) — nothing was removed"
    )


def _run_vsp(args, mode: str) -> int:
    """The vscode-plugin surface (S2a-v1): build → publish → consume is a
    whole-tree flow, not the component pipeline — dispatched to the profile
    module before the Engine is ever constructed."""
    from installer.profiles.vscode_plugin import run_mode

    if mode == "install" and args.target not in ("all", "plugin:gcw"):
        raise SystemExit(
            f"the vscode-plugin surface has no sub-targets — use 'all' or 'plugin:gcw', got {args.target!r}"
        )
    if getattr(args, "channel", None):
        raise SystemExit("--from does not apply to --profile vscode-plugin (the marketplace remote is the channel)")
    if getattr(args, "with_related", False):
        raise SystemExit("--with-related does not apply to --profile vscode-plugin")
    return run_mode(
        mode,
        home=args.home,
        source_root=args.source,
        state_root=args.state_root,
        dry_run=getattr(args, "dry_run", False),
    )


def _run_update(args) -> int:
    from installer.maintenance import update

    if args.profile == "vscode-plugin":
        return _run_vsp(args, "update")
    engine = _make_engine(args, args.profile)
    report = update(engine, verbose=args.verbose)
    for line in report.render():
        print(line)
    for w in getattr(report.outcome, "warnings", []) or []:
        print(f"  warning: {w}", file=sys.stderr)
    return 0


def _run_rollback(args) -> int:
    from installer.maintenance import rollback

    if args.profile == "vscode-plugin":
        raise SystemExit(
            "rollback does not apply to --profile vscode-plugin: the consumer clone is a "
            "git mirror of the marketplace remote (pin an older dist with the publish "
            "tooling instead); the engine keeps no lock archives for this surface"
        )
    if not args.previous and not args.to:
        print("rollback needs --previous or --to <archive|release@tag>", file=sys.stderr)
        return 2
    if args.to and args.to.startswith("release@") and args.previous:
        print("rollback --previous and --to are mutually exclusive", file=sys.stderr)
        return 2
    engine = _make_engine(args, args.profile)
    report = rollback(engine, previous=args.previous, to=args.to, verbose=args.verbose)
    for line in report.render():
        print(line)
    for w in getattr(report.outcome, "warnings", []) or []:
        print(f"  warning: {w}", file=sys.stderr)
    return 0


def _run_resolve(args) -> int:
    from installer.index import build_index
    from installer.resolver import resolve
    from installer.bundle_matrix import load_repo_matrix

    index = build_index(Path(args.source))
    result = resolve(
        index, _parse_seed(args.target),
        channel_spec=args.channel, with_related=args.with_related,
        source_root=Path(args.source),
        matrix=load_repo_matrix(Path(args.source)),
    )
    _print_resolve(result, args.verbose)
    return 0


# ── install-claims (board card ffeabe0d; contract §4) ─────────────────────


def _print_claim_record(claim) -> None:
    """The full record for the confirm gate / the stored confirmation."""
    from installer.claims import claim_expiry_date

    print("claim record:")
    print(f"  path: {claim.path}")
    print(f"  reason: {claim.reason}")
    print(f"  claimed_at: {claim.claimed_at}")
    print(f"  ttl_days: {claim.ttl_days} (expires {claim_expiry_date(claim)})")
    print(f"  fingerprint: {claim.fingerprint[:19]}… ({claim.fingerprint})")


def _confirm(action: str, prompt: str, *, assume_yes: bool) -> bool:
    """§4.3 confirm semantics: --yes IS the recorded confirm act; a TTY
    gets the exact prompt ('y'/'Y' alone proceeds); a non-TTY without
    --yes refuses (explicit confirm is mandatory — no default-yes)."""
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"refusing to {action} without --yes (non-interactive)")
        return False
    try:
        answer = input(prompt)
    except EOFError:
        return False
    return answer.strip() in ("y", "Y")


def _run_claims(args) -> int:
    from installer.claims import (
        CLAIMS_SCHEMA_VERSION,
        claims_file_path,
        load_document,
    )
    from installer.errors import INSTALL_CLAIMS, InstallerError

    if args.claims_cmd == "add":
        from installer import claims as claims_mod

        # §4.2: validate + build the record first (cheapest refutation
        # first) — a refusal raises INSTALL_CLAIMS to the fail-closed
        # surface (exit 1) before any prompt.
        claim = claims_mod.prepare_claim(
            path=args.path,
            reason=args.reason,
            ttl_days=args.ttl_days,
            state_root=Path(args.state_root),
        )
        _print_claim_record(claim)
        if not _confirm("add", "add this claim? [y/N] ", assume_yes=args.yes):
            return 2
        stored = claims_mod.add_claim(
            path=args.path,
            reason=args.reason,
            ttl_days=args.ttl_days,
            state_root=Path(args.state_root),
        )
        _print_claim_record(stored)
        print(f"stored: {claims_file_path()} (schema_version {CLAIMS_SCHEMA_VERSION})")
        return 0
    # remove (§4.4): load -> exact-name lookup -> confirm -> atomic
    # rewrite minus the record; re-arm is immediate.
    doc_path = claims_file_path()
    if not doc_path.exists():
        raise InstallerError(
            INSTALL_CLAIMS, f"no claims manifest at {doc_path} - nothing to remove"
        )
    doc = load_document(doc_path)
    if args.path not in doc.claims:
        raise InstallerError(INSTALL_CLAIMS, f"no claim for '{args.path}'")
    _print_claim_record(doc.claims[args.path])
    if not _confirm("remove", "remove this claim? [y/N] ", assume_yes=args.yes):
        return 2
    from installer import claims as claims_mod

    removed = claims_mod.remove_claim(path=args.path)
    print(f"removed claim: {removed.path} (re-armed: the gate refuses '{removed.path}' again)")
    return 0


def _run_cache(args) -> int:
    from installer.cache import Cache, cache_lock

    state_root = Path(args.state_root)
    if args.cache_cmd != "gc":
        print("only `cache gc` is wired in F2", file=sys.stderr)
        return 2
    with cache_lock(state_root, exclusive=True):
        rep = Cache(state_root).gc(
            state_root,
            max_versions_per_component=args.max_versions,
            max_total_mb=args.max_mb,
            keep_releases=args.keep_releases,
        )
    for v in rep.removed_versions:
        print(f"evicted: {v}")
    for r in rep.removed_releases:
        print(f"evicted release: {r}")
    print(f"protected versions (locks + archives): {rep.protected}; bytes after: {rep.total_bytes_after}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python3 -m installer",
        description="GCW installer engine (resolve -> lock -> install; design rev 3)",
    )
    sub = ap.add_subparsers(dest="mode", required=True)

    def add_common(p, *, profile=True):
        if profile:
            p.add_argument("--profile", required=True, choices=("copilot", "zcode", "pi", "vscode-plugin"))
        p.add_argument("--source", default=str(REPO_DEFAULT), help="source tree root")
        p.add_argument("--state-root", default=str(_default_state_root()))
        p.add_argument("--home", default=None, help="profile storage root override (zhome/.copilot; vscode-plugin: the user-home root)")
        p.add_argument("--agents-dir", default=None, help="pi: agents root (PI_AGENTS_DIR)")
        p.add_argument("--agent-dir", default=None, help="pi: canon-core dir (PI_AGENT_DIR)")
        p.add_argument("--verbose", action="store_true")

    p_install = sub.add_parser("install", help="install a kind:id / plugin:<name> / all")
    add_common(p_install)
    p_install.add_argument("target")
    p_install.add_argument("--from", dest="channel", default=None,
                           help="git | git@<sha> | release@<tag> (Ф3 digest-manifest contour)")
    p_install.add_argument("--with-related", action="store_true", help="opt-in: install related: listings too (в.6)")
    p_install.add_argument("--dry-run", action="store_true")
    p_install.add_argument(
        "--adopt-root", action="store_true",
        help="D-MH1 G1: named unlock for UNCLAIMED-ROOT — re-claim this "
             "profile's unrecorded GCW artifacts as ownership records "
             "(records only, files untouched, I5)",
    )

    p_update = sub.add_parser("update", help="delta update of the installed set (А-4 report)")
    add_common(p_update)

    p_rb = sub.add_parser("rollback", help="§7: return to a lock archive (--previous | --to)")
    add_common(p_rb)
    p_rb.add_argument("--previous", action="store_true")
    p_rb.add_argument("--to", default=None,
                      help="gcw.lock.<ts> name, sha256 prefix, or release@<tag> (Ф3 zip epoch)")

    p_rm = sub.add_parser("remove", aliases=["uninstall"],
                          help="vscode-plugin: remove the consumer registration; "
                               "other profiles: R3 pre-check only (removal flows "
                               "arrive with F2 uninstall scope)")
    add_common(p_rm)
    p_rm.add_argument("target", nargs="?", default=None,
                      help="non-vscode profiles: plugin:<name> or all (R3 pre-check target)")
    p_rm.add_argument("--dry-run", action="store_true")

    p_res = sub.add_parser("resolve", help="listing only: plan, pulled, related")
    p_res.add_argument("target")
    p_res.add_argument("--source", default=str(REPO_DEFAULT))
    p_res.add_argument("--from", dest="channel", default=None)
    p_res.add_argument("--with-related", action="store_true")
    p_res.add_argument("--verbose", action="store_true")

    p_lock = sub.add_parser("lock", help="repo lock: --write (regenerate) / --check (VG-14 gate)")
    p_lock.add_argument("--write", action="store_true")
    p_lock.add_argument("--check", action="store_true")
    p_lock.add_argument("--root", default=str(REPO_DEFAULT))
    p_lock.add_argument("--lock", default=None)
    p_lock.add_argument("--quiet", action="store_true")

    p_ver = sub.add_parser("verify", help="VG-01..14 gates (see python3 -m installer.verify -h); "
                                           "--profile vscode-plugin|zcode-plugin runs a marketplace "
                                           "surface check instead")
    p_ver.add_argument("--profile", default=None, choices=("vscode-plugin", "zcode-plugin"),
                       help="surface verify: vscode-plugin (marketplace checks) | zcode-plugin "
                            "(published-vs-installed drift board, sync S3)")
    p_ver.add_argument("--home", default=None, help="vscode-plugin: the user-home root to verify")
    p_ver.add_argument("--state-root", default=None,
                       help="zcode-plugin: vendor plugin-state root for the drift board "
                            "(default: the vendor's ~/.zcode/cli/plugins)")
    p_ver.add_argument("--source", default=str(REPO_DEFAULT),
                       help="source tree root (forwarded as verify --root)")
    p_ver.add_argument("--gate", action="append",
                       help="run only these gates (repeatable, e.g. --gate VG-10)")
    p_ver.add_argument("--json", action="store_true", help="machine-readable output")
    p_ver.add_argument("--vg10-warn", action="store_true",
                       help="VG-10 dev-channel mode (mismatch = warning, not a block)")
    p_ver.add_argument("--vg11-baseline", type=int, default=None,
                       help="legacy inventory ratchet (default: the fixated repo baseline)")
    p_ver.add_argument("--vg09-state-root", default=None,
                       help="engine state root for the VG-09' surface checks")
    p_ver.add_argument("--vg09-agents-dir", default=None,
                       help="pi agents root (shelf) for the VG-09' surface checks")

    p_cache = sub.add_parser("cache", help="cache maintenance")
    p_cache.add_argument("cache_cmd", choices=("gc",))
    p_cache.add_argument("--state-root", default=str(_default_state_root()))
    p_cache.add_argument("--max-versions", type=int, default=20)
    p_cache.add_argument("--max-mb", type=int, default=500)
    p_cache.add_argument("--keep-releases", type=int, default=3)

    # install-claims (board card ffeabe0d): the operator-authored EXCLUDE
    # manifest for foreign top-level dirs. Explicit per-record confirm —
    # there is no default-yes (contract §4.3).
    from installer.claims import (
        CLAIMS_DEFAULT_TTL_DAYS,
        CLAIMS_TTL_MAX,
        CLAIMS_TTL_MIN,
        claims_file_path,
    )

    p_claims = sub.add_parser(
        "claims",
        help="install-claims manifest: add/remove a claimed foreign "
        f"top-level dir (manifest: {claims_file_path()})",
    )
    claims_sub = p_claims.add_subparsers(dest="claims_cmd", required=True)
    p_claims_add = claims_sub.add_parser(
        "add",
        help="claim ONE existing foreign top-level dir (EXCLUDE, zero ops "
        "at install; explicit confirm)",
    )
    p_claims_add.add_argument(
        "--path", required=True,
        help="bare top-level name (no globs, no traversal, no absolute, "
        "not engine-internal)",
    )
    p_claims_add.add_argument(
        "--reason", required=True,
        help="why this foreign territory is claimed (recorded verbatim)",
    )
    p_claims_add.add_argument(
        "--ttl-days", type=int, default=CLAIMS_DEFAULT_TTL_DAYS,
        help=f"claim TTL in days, default {CLAIMS_DEFAULT_TTL_DAYS} "
        f"(bounds {CLAIMS_TTL_MIN}..{CLAIMS_TTL_MAX})",
    )
    p_claims_add.add_argument(
        "--yes", action="store_true",
        help="explicit confirm (non-interactive runs)",
    )
    p_claims_add.add_argument(
        "--state-root", default=str(_default_state_root()),
        help="engine state root for the add-time recorded-ownership check",
    )
    p_claims_rm = claims_sub.add_parser(
        "remove",
        help="remove a claim (immediate re-arm: the dir refuses again; "
        "explicit confirm)",
    )
    p_claims_rm.add_argument("--path", required=True, help="bare top-level name of the claim")
    p_claims_rm.add_argument("--yes", action="store_true", help="explicit confirm (non-interactive runs)")
    p_claims_rm.add_argument("--state-root", default=str(_default_state_root()))

    args = ap.parse_args(argv)

    if args.mode == "lock":
        from installer.lock import main as lock_main

        largs = ["--root", args.root]
        if args.write:
            largs.append("--write")
        if args.check:
            largs.append("--check")
        if args.lock:
            largs.extend(["--lock", args.lock])
        if args.quiet:
            largs.append("--quiet")
        return lock_main(largs)
    if args.mode == "verify":
        if args.profile == "vscode-plugin":
            from installer.profiles.vscode_plugin import run_mode

            return run_mode(
                "verify",
                home=args.home,
                source_root=args.source,
                state_root=_default_state_root(),
            )
        if args.profile == "zcode-plugin":
            from installer.drift_board import main as drift_main

            # The drift board reads the VENDOR plugin state and defaults to
            # ~/.zcode/cli/plugins on its own — the engine's
            # _default_state_root() (~/.gcw) is a different root and must
            # not leak here. VG-flags stay with the VG gate family and are
            # not forwarded (sync S3, §3.6 wiring).
            board_args = []
            if args.state_root:
                board_args.extend(["--state-root", args.state_root])
            return drift_main(board_args)
        from installer.verify import main as verify_main

        # Forward the full verify CLI (mirror of the lock dispatch above):
        # the subparser declares the same flags as installer.verify, so the
        # §6 CI entry `python3 -m installer verify` never diverges from the
        # module entry (F2b cutover: the dispatcher read args.source while
        # the parser defined no flags -> AttributeError).
        vargs = ["--root", args.source]
        for g in args.gate or []:
            vargs.extend(["--gate", g])
        if args.json:
            vargs.append("--json")
        if args.vg10_warn:
            vargs.append("--vg10-warn")
        if args.vg11_baseline is not None:
            vargs.extend(["--vg11-baseline", str(args.vg11_baseline)])
        if args.vg09_state_root:
            vargs.extend(["--vg09-state-root", args.vg09_state_root])
        if args.vg09_agents_dir:
            vargs.extend(["--vg09-agents-dir", args.vg09_agents_dir])
        return verify_main(vargs)
    if args.mode == "install":
        return _run_install(args)
    if args.mode == "update":
        return _run_update(args)
    if args.mode == "rollback":
        return _run_rollback(args)
    if args.mode in ("remove", "uninstall"):
        if args.profile == "vscode-plugin":
            if args.target:
                raise SystemExit(
                    f"the vscode-plugin surface has no sub-targets — got {args.target!r}"
                )
            return _run_vsp(args, "remove")
        return _run_engine_uninstall_guard(args)
    if args.mode == "resolve":
        return _run_resolve(args)
    if args.mode == "cache":
        return _run_cache(args)
    if args.mode == "claims":
        return _run_claims(args)
    ap.error(f"unknown mode {args.mode}")
    return 2


def cli_entry() -> int:
    try:
        return main()
    except Exception as e:  # fail-closed surface: CODE: message
        from installer.errors import InstallerError

        if isinstance(e, InstallerError):
            print(f"{e.code}: {e.message}", file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(cli_entry())
