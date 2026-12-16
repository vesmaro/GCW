"""Cache prune: N5 hygiene — old ``gcw@agent-plugins`` cache versions (sync S5).

Design §3/N5 (``drafts/sync-automation-design-2026-12-15.md``): keep the
ACTIVE version + N-1 (the rollback slot); cleanup is an OWNERSHIP-scoped
tool — only the plugin-cache version directories of ``gcw@agent-plugins``
are ever removed; nothing foreign (other plugins, other marketplaces,
other roots) is touched (the engine-ownership doctrine). The vendor itself
never prunes (S3 §2, SY-06: install/update leave every past version in
place), so this tool owns the movement. NOTE: the engine's own
``installer cache gc`` (``installer/cache.py``) cleans the ENGINE artifact
cache (``<engine state_root>/cache``) — a DIFFERENT cache; do not confuse
the roots.

    python3 -m installer.cache_prune [--state-root DIR] [--apply] [--json]

Default mode is PLAN ONLY (the wave's P2 pattern; drift_board is the
read-only precedent): candidates are listed, nothing is deleted.
``--apply`` executes the deletions.

Exit semantics (ratified for TL review; drift_board §3.3 is the precedent,
but exit 1 means «cleanup candidates exist» here, not drift):

    0  plan: nothing to prune;  apply: success or nothing to do;
    1  plan: candidates exist (actionable for automation);
    2  refusal / degradation — the active version is unreadable, a symlink
       sits in the ownership scope, the state root fails containment, or
       an apply-time ownership check refused BEFORE the first deletion.
       NOTHING is ever deleted on 2 (fail-closed; automation must not
       retry silently). A guard refusal surfacing MID-apply — after
       partial deletions, i.e. the external-mutation (TOCTOU) window the
       re-validation exists for — is NOT a 2: it re-raises as
       PruneInterrupted (exit 3, honest partial state), keeping the
       «zero deletions on 2» invariant unconditional (W3-F1);
    3  internal crash — a crash must never read as a verdict (drift_board
       F3 precedent: output faults included).

Reuse discipline (the wave's same-package private reuse, pinned by ``is``
tests): the active version comes from
``installer.drift_board.read_cache`` (strict JSON + the F1 installPath
gate), the retain rule from ``installer.drift_board._hygiene_extras``,
version normalization from the SY-10 bridge
``installer.profiles.zcode_plugin.normalize_version`` (fail-closed), the
ordering from ``_version_key``. The directory walk below is NOT a duplicate
of the retain logic: ``read_cache`` returns version strings, not
version→path mappings, and a ``v``-prefixed directory name normalizes to a
DIFFERENT string than its basename — so the exact paths must come from the
walk itself.

Engine-root-leak guard (the S3 §3.6 lesson): the default state root is the
VENDOR plugin state (``~/.zcode/cli/plugins``), never the engine's
``_default_state_root()`` (``~/.gcw``). This module does not read
``GCW_STATE_ROOT`` and does not import the engine root helper (source-pin
test).

Ownership guards (all mandatory; every refusal is loud and deletes
nothing):

  1. only ``<state_root>/cache/agent-plugins/gcw/<X.Y.Z>`` directories are
     ever removed (depth exactly 3; the name must pass the SY-10 bridge);
  2. the active version — by the record AND by installPath — is never a
     candidate;
  3. a symlink directory in the owning scope refuses the run (FC-5);
     two directories normalizing to one version refuse it too (ambiguous
     surface — fail-closed, never guess which one is real);
  4. unparseable directory names are listed in the details, never deleted;
  5. foreign plugins (bathys, jira-tempo-mcp, vesma, a2a-orchestrator, …)
     and foreign marketplace directories are not touched — the walk never
     leaves the owning scope;
  6. state-root containment (FC-8): the filesystem root, $HOME, ancestors
     of $HOME, the GCW repo root (and its ancestors), and existing profile
     roots are refused;
  7. the engine-root-leak guard above (S3 §3.6).

Read-only by default: a plan run writes nothing anywhere. ``--apply``
removes exactly the validated candidate directories with ``shutil.rmtree``
(symlink-safe by construction — candidates are validated non-symlink
directories; rmtree never follows symlinked children).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from installer.errors import InstallerError
# SY-10: the ONLY version bridge + the numeric comparator (S2 F-1) — never
# re-implemented here (pinned by `is` tests, the wave's private-reuse pin).
from installer.profiles.zcode_plugin import _version_key, normalize_version
# Same-package private reuse from the S3 drift board (pinned by `is` tests):
from installer.drift_board import (
    MARKETPLACE_ID,
    MARKETPLACE_ENTRY_NAME,
    PLUGIN_RECORD_ID,
    ST_OK,
    _hygiene_extras,
    _load_strict,
    read_cache,
)

# ── contract constants ───────────────────────────────────────────────────────

# The owning scope: <state_root>/cache/<marketplace>/<plugin> — depth 3 to a
# version directory.
_CACHE_SEGMENTS = ("cache", MARKETPLACE_ID, MARKETPLACE_ENTRY_NAME)

EXIT_CLEAN = 0
EXIT_CANDIDATES = 1
EXIT_REFUSED = 2
EXIT_CRASH = 3

# Module-local refusal class code until TL ratifies its promotion into
# installer/errors.py (this slice touches no other files; the code name
# follows the errors.py runtime-code style).
PRUNE_REFUSED = "CACHE-PRUNE-REFUSED"

_MODE_PLAN = "ПЛАН (ничего не удаляется; для исполнения добавь --apply)"
_MODE_APPLY = "ПРИМЕНЕНИЕ (--apply)"


class PruneRefused(InstallerError):
    """A guard refused the run BEFORE any mutation (fail-closed, loud)."""

    def __init__(self, message: str) -> None:
        super().__init__(PRUNE_REFUSED, message)


class PruneInterrupted(Exception):
    """The deletion loop died mid-way; carries the honest partial state.
    An interrupted apply is a CRASH, never a verdict (exit 3). Two causes,
    honestly distinct (W3-F1): an OS error during rmtree (a system fault),
    and a re-validation guard refusing AFTER partial deletions (the world
    mutated under the validated plan — the TOCTOU case). The latter must
    not surface as a refusal (exit 2 «НИЧЕГО НЕ УДАЛЕНО»), because
    deletions already happened; exit 2 is reserved for refusals that
    deleted nothing (the pre-deletion validation pass)."""

    def __init__(self, message: str, removed: list[str], freed_bytes: int) -> None:
        super().__init__(message)
        self.removed = removed
        self.freed_bytes = freed_bytes


# ── roots (the engine-root-leak guard, S3 §3.6) ──────────────────────────────


def _user_home() -> Path:
    """$HOME seam (the FC-8 precedent; tests patch this)."""
    return Path.home()


def _default_state_root() -> Path:
    """The VENDOR plugin state root — NOT the engine's ``_default_state_root()
    (``~/.gcw``): the S3 §3.6 lesson. ``GCW_STATE_ROOT`` is never read here
    (a source-pin test guards the leak)."""
    return _user_home() / ".zcode" / "cli" / "plugins"


def _containment_refusal(state_root: Path) -> str | None:
    """FC-8 (the builders' ``_out_containment_guard`` precedent): refuse a
    state root that must never host deletions — the filesystem root, $HOME,
    an ancestor of $HOME, the GCW repo root (or its ancestor), or an
    existing profile root. Both sides go through ``realpath`` (P2-1: on
    Fedora-atomic-style setups /home is a symlink into /var/home, and an
    unresolved spelling would miss the equality)."""
    real = Path(os.path.realpath(state_root))
    home = Path(os.path.realpath(_user_home()))
    if real == Path("/"):
        return f"корень состояния — корень файловой системы ({real}); удаление запрещено (FC-8)"
    if real == home:
        return f"корень состояния — $HOME ({real}); удаление запрещено (FC-8)"
    if real in home.parents:
        return f"корень состояния — предок $HOME ({real}); удаление запрещено (FC-8)"
    for profile_root in (".zcode", ".zcode/cli", ".gcw", ".agents", ".copilot"):
        candidate = home / profile_root
        if candidate.exists() and real == Path(os.path.realpath(candidate)):
            return f"корень состояния — существующий корень профилей ({candidate}); удаление запрещено (FC-8)"
    repo_root = Path(__file__).resolve().parents[1]
    if real == repo_root:
        return f"корень состояния — корень репо GCW ({real}); удаление запрещено (FC-8)"
    try:
        repo_root.relative_to(real)
    except ValueError:
        pass
    else:
        return f"корень состояния содержит корень репо GCW ({real}); удаление запрещено (FC-8)"
    return None


# ── the owning scope walk ────────────────────────────────────────────────────


def _scan_scope(
    state_root: Path,
) -> tuple[dict[str, Path], list[str], list[str], str | None, bool]:
    """Walk ``<state_root>/cache/agent-plugins/gcw`` — the ONLY territory this
    tool ever touches. Returns ``({version: dir}, unparseable, skipped,
    refusal_reason, cache_missing)``. Symlink directories refuse the whole
    run (FC-5: an unreadable scope is an unreliable scope); unparseable
    names and non-directories are listed and never deleted; a collision
    (two names normalizing to one version) refuses — which directory is
    real is not guessable."""
    cache_dir = state_root.joinpath(*_CACHE_SEGMENTS)
    if cache_dir.is_symlink():
        return {}, [], [], f"каталог владения — symlink ({cache_dir}); структура кэша недостоверна (FC-5)", False
    if not cache_dir.is_dir():
        return {}, [], [], None, True
    for parent in (cache_dir.parent, cache_dir.parent.parent):
        if parent.is_symlink():
            return (
                {},
                [],
                [],
                f"промежуточный каталог владения — symlink ({parent}); структура кэша недостоверна (FC-5)",
                False,
            )
    dirmap: dict[str, Path] = {}
    unparseable: list[str] = []
    skipped: list[str] = []
    for child in sorted(cache_dir.iterdir(), key=lambda p: p.name):
        if child.is_symlink() and child.is_dir():
            return {}, [], [], f"каталог версии — symlink ({child}); отказ (FC-5)", False
        if not child.is_dir():
            skipped.append(child.name)
            continue
        try:
            version = normalize_version(child.name)
        except InstallerError:
            unparseable.append(child.name)
            continue
        if version in dirmap:
            return (
                {},
                [],
                [],
                (
                    f"каталоги {dirmap[version].name!r} и {child.name!r} нормализуются в одну "
                    f"версию {version}; поверхность неоднозначна — отказ (fail-closed)"
                ),
                False,
            )
        dirmap[version] = child
    return dirmap, unparseable, skipped, None, False


def _record_install_path_version(state_root: Path, notes: list[str]) -> str | None:
    """The normalized installPath basename (SY-10 over the vendor record) or
    None with a tolerant note — the F1 semantics of the drift board's CACHE
    surface. ``read_cache`` has already run the F1 gate by the time this is
    called; the second read exists to NAME the installPath version for the
    never-a-candidate guard (guard 2)."""
    installed_path = state_root / "installed_plugins.json"
    try:
        installed, _ = _load_strict(installed_path)
    except (OSError, ValueError) as exc:
        notes.append(
            f"installed_plugins.json перечитать не удалось ({type(exc).__name__}) — "
            "installPath-гвард остаётся по записи version"
        )
        return None
    records = installed.get("plugins") if isinstance(installed, dict) else None
    record = next(
        (p for p in records or [] if isinstance(p, dict) and p.get("id") == PLUGIN_RECORD_ID),
        None,
    )
    if record is None:
        return None  # unreachable after read_cache returned OK — honest no-op
    install_path = record.get("installPath")
    if not isinstance(install_path, str):
        notes.append("в записи нет installPath — активная по записи version")
        return None
    basename = Path(install_path).name
    try:
        return normalize_version(basename)
    except InstallerError:
        notes.append(f"installPath ({basename}) не нормализуется (SY-10) — активная по записи version")
        return None


def _tree_bytes(root: Path) -> int:
    """Byte size of a candidate tree without following symlinks (links are
    removed as links by rmtree; their targets are never counted nor
    touched)."""
    total = 0
    for dirpath, _dirnames, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            try:
                total += os.lstat(os.path.join(dirpath, name)).st_size
            except OSError:
                continue
    return total


# ── plan (pure, testable) ────────────────────────────────────────────────────


@dataclass
class PrunePlan:
    """What a run would do. ``candidates`` is oldest-first (``_version_key``)."""

    state_root: Path
    active: str
    install_path_version: str | None
    retained: list[str]
    candidates: list[Path]
    candidate_bytes: dict[str, int]
    unparseable: list[str]
    skipped: list[str]
    notes: list[str]
    freed_bytes: int

    @property
    def protected(self) -> set[str]:
        """Versions that must never be a candidate: the active one (by the
        record) and the installPath one (guard 2)."""
        return _protected_versions(self.active, self.install_path_version)


def _protected_versions(active: str, install_path_version: str | None) -> set[str]:
    """The never-a-candidate set (guard 2), shared by build_plan and the
    dataclass property."""
    return {active, *(v for v in (install_path_version,) if v is not None)}


def build_plan(state_root: Path) -> tuple[PrunePlan | None, str | None]:
    """Build the cleanup plan, or refuse. ``(None, reason)`` means REFUSED:
    nothing may be deleted on this state (fail-closed, both modes)."""
    refusal = _containment_refusal(state_root)
    if refusal:
        return None, refusal
    surface = read_cache(state_root)  # strict JSON + F1 installPath gate (S3)
    active = surface.get("active")
    if surface.get("status") != ST_OK or not isinstance(active, str):
        return None, (
            "активная версия нечитаема — чистить нельзя (fail-closed): "
            f"{surface.get('detail', '')}"
        )
    notes: list[str] = []
    install_path_version = _record_install_path_version(state_root, notes)
    if install_path_version is not None and install_path_version != active:
        # Unreachable while read_cache is ST_OK (its F1 gate refuses first) —
        # kept as defense in depth against a future read_cache change.
        return None, (
            f"installPath ({install_path_version}) расходится с записью version ({active}); "
            "вендор исполняет контент installPath — по записи верифицировать нельзя (F1)"
        )
    dirmap, unparseable, skipped, scope_refusal, cache_missing = _scan_scope(state_root)
    if scope_refusal:
        return None, scope_refusal
    if cache_missing:
        notes.append(
            f"каталог кэша отсутствует ({state_root.joinpath(*_CACHE_SEGMENTS)}) — чистить нечего"
        )
    versions = sorted(dirmap, key=_version_key)
    if active not in dirmap and not cache_missing:
        notes.append(
            f"каталога активной версии ({active}) нет в кэше — кандидаты определяются только сверх retain"
        )
    extras = _hygiene_extras(versions, active)  # the retain rule (N5), reused
    protected = _protected_versions(active, install_path_version)
    candidate_versions = [v for v in extras if v not in protected]
    retained = [v for v in versions if v not in set(extras)]
    candidates = [dirmap[v] for v in candidate_versions]
    prefix_real = Path(os.path.realpath(state_root.joinpath(*_CACHE_SEGMENTS)))
    for cand in candidates:
        resolved = Path(os.path.realpath(cand))
        if resolved != prefix_real / cand.name or prefix_real not in resolved.parents:
            return None, f"кандидат {cand} вне каталога владения ({prefix_real}); отказ"
    candidate_bytes = {cand.name: _tree_bytes(cand) for cand in candidates}
    plan = PrunePlan(
        state_root=state_root,
        active=active,
        install_path_version=install_path_version,
        retained=retained,
        candidates=candidates,
        candidate_bytes=candidate_bytes,
        unparseable=unparseable,
        skipped=skipped,
        notes=notes,
        freed_bytes=sum(candidate_bytes.values()),
    )
    return plan, None


# ── apply (validate everything, then delete) ─────────────────────────────────


def _validate_candidate(cand: Path, prefix_real: Path, protected: set[str]) -> None:
    """Every ownership guard, per candidate. Applied to ALL candidates before
    the first deletion and re-applied right before each rmtree. The
    protected check goes through the SY-10 bridge (W3-F2): ``protected``
    holds NORMALIZED versions, so a ``v``-prefixed directory name must
    normalize before the membership check — the raw name would slip past.
    A non-normalizable name refuses outright (unparseable names are never
    deleted — guard 4); such a name cannot be a plan candidate today, the
    guard stays fail-closed as the second line of defence. The containment
    check below deliberately uses the RAW name: it compares against the
    directory as it exists on disk, not against its normalized form."""
    try:
        version = normalize_version(cand.name)
    except InstallerError:
        raise PruneRefused(
            f"кандидат {cand}: имя {cand.name!r} не нормализуется (SY-10) — непарсимые имена не удаляются"
        ) from None
    if version in protected:
        raise PruneRefused(
            f"версия {version} защищена retain-правилом (активная/откат) — удаление запрещено"
        )
    if cand.is_symlink():
        raise PruneRefused(f"кандидат {cand} — symlink; отказ (FC-5)")
    if not cand.is_dir():
        raise PruneRefused(f"кандидат {cand} — не каталог; удаляются только каталоги версий")
    resolved = Path(os.path.realpath(cand))
    if resolved != prefix_real / cand.name or prefix_real not in resolved.parents:
        raise PruneRefused(f"кандидат {cand} резолвится вне каталога владения ({prefix_real}); отказ")


def execute_plan(state_root: Path, plan: PrunePlan) -> tuple[list[str], int]:
    """Delete the plan's candidates (oldest first). Validation runs over the
    whole set BEFORE the first deletion; a refusal from THAT pass deletes
    nothing (PruneRefused → exit 2, the contract intact). A guard firing
    MID-LOOP — after partial deletions, the external-mutation (TOCTOU)
    window the re-validation exists for — is an interrupted apply, not a
    refusal: it re-raises as PruneInterrupted with the honest partial
    state (exit 3), same as an OS error mid-way. Exit 2 therefore always
    means zero deletions (W3-F1)."""
    prefix_real = Path(os.path.realpath(state_root.joinpath(*_CACHE_SEGMENTS)))
    for cand in plan.candidates:
        _validate_candidate(cand, prefix_real, plan.protected)
    removed: list[str] = []
    freed = 0
    for cand in plan.candidates:
        try:
            _validate_candidate(cand, prefix_real, plan.protected)
        except PruneRefused as exc:
            # Honest partial-state carrier, crash class (exit 3): distinct
            # from the OSError branch below — here the WORLD changed under
            # the validated plan, there the system faulted; both mean «the
            # apply did not complete», never a verdict.
            raise PruneInterrupted(
                f"гвард отказал на {cand} после частичных удалений: {exc}; "
                f"удалено до отказа: {removed or 'ничего'}",
                removed,
                freed,
            ) from None
        try:
            shutil.rmtree(cand)
        except OSError as exc:
            raise PruneInterrupted(
                f"удаление прервано на {cand}: {exc}; удалено до сбоя: {removed or 'ничего'}",
                removed,
                freed,
            ) from None
        removed.append(cand.name)
        freed += plan.candidate_bytes.get(cand.name, 0)
    return removed, freed


# ── rendering ────────────────────────────────────────────────────────────────


def _human_bytes(num: int) -> str:
    value = float(num)
    for unit, factor in (("Б", 1.0), ("KB", 1024.0), ("MB", 1024.0**2), ("GB", 1024.0**3)):
        if value < factor * 1024.0 or unit == "GB":
            return f"{int(value)} {unit}" if unit == "Б" else f"{value / factor:.1f} {unit}"
    return f"{value} Б"


def render_plan(plan: PrunePlan, *, mode: str) -> str:
    lines = [
        f"Режим: {mode}",
        f"Корень: {plan.state_root}",
        f"Активная: {plan.active} (запись {PLUGIN_RECORD_ID})",
        "Правило retain: активная + N-1 (откат)",
    ]
    if plan.retained:
        lines.append("Оставляем: " + ", ".join(plan.retained))
    for cand in plan.candidates:
        size = plan.candidate_bytes.get(cand.name, 0)
        lines.append(f"Кандидат чистки: {cand.name} — {cand} ({_human_bytes(size)})")
    if plan.unparseable:
        lines.append("Детали: непарсимые имена каталогов (не удаляются): " + ", ".join(plan.unparseable))
    if plan.skipped:
        lines.append(f"Детали: пропущено не-каталогов ({len(plan.skipped)}): " + ", ".join(plan.skipped))
    for note in plan.notes:
        lines.append(f"Примечание: {note}")
    if plan.candidates:
        lines.append(
            f"Итог: кандидатов {len(plan.candidates)} на {_human_bytes(plan.freed_bytes)}"
            " — прогон с --apply удалит их (exit 1)"
        )
    else:
        lines.append("Итог: кандидатов нет — чистить нечего (exit 0)")
    return "\n".join(lines)


def render_apply_result(plan: PrunePlan, removed: list[str], freed: int) -> str:
    scope = plan.state_root.joinpath(*_CACHE_SEGMENTS)
    lines = []
    for name in removed:
        real = Path(os.path.realpath(scope / name))
        lines.append(f"удалён: {real} ({_human_bytes(plan.candidate_bytes.get(name, 0))})")
    if removed:
        lines.append(
            f"Итог: удалено {len(removed)} каталог(ов), освобождено {_human_bytes(freed)}; "
            f"осталось в кэше: {', '.join(plan.retained) or '—'} (exit 0)"
        )
    else:
        lines.append("Итог: удалять нечего — кэш уже в retain-правиле (exit 0)")
    return "\n".join(lines)


def _json_payload(
    plan: PrunePlan,
    *,
    mode: str,
    exit_code: int,
    removed: list[str] | None = None,
    freed_removed: int | None = None,
) -> dict:
    payload = {
        "status": "ok",
        "mode": mode,
        "state_root": str(plan.state_root),
        "active": plan.active,
        "install_path_version": plan.install_path_version,
        "retained": plan.retained,
        "candidates": [str(cand) for cand in plan.candidates],
        "candidate_bytes": plan.candidate_bytes,
        "freed_bytes_plan": plan.freed_bytes,
        "unparseable": plan.unparseable,
        "skipped": plan.skipped,
        "notes": plan.notes,
        "exit_code": exit_code,
    }
    if removed is not None:
        payload["removed"] = removed
        payload["freed_bytes"] = freed_removed or 0
    return payload


# ── CLI ──────────────────────────────────────────────────────────────────────


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="installer.cache_prune",
        description=(
            "Чистка старых версий кэша gcw@agent-plugins (N5; retain «активная + N-1»; "
            "по умолчанию — только план, удаления исполняет --apply)"
        ),
    )
    parser.add_argument(
        "--state-root",
        default=str(_default_state_root()),
        help="корень плагин-состояния вендора (по умолчанию ~/.zcode/cli/plugins; НЕ корень движка ~/.gcw)",
    )
    parser.add_argument("--apply", action="store_true", help="исполнить удаления (без флага — только план)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _emit_refusal(args: argparse.Namespace, state_root: Path, reason: str) -> int:
    """A refusal is loud on stderr in BOTH modes; the human mode also gets the
    line on stdout. Nothing is ever deleted on a refusal."""
    message = f"ОТКАЗ: {reason} — НИЧЕГО НЕ УДАЛЕНО"
    print(f"cache_prune: {message}", file=sys.stderr)
    if args.json:
        try:
            print(
                json.dumps(
                    {
                        "status": "refused",
                        "mode": "apply" if args.apply else "plan",
                        "state_root": str(state_root),
                        "reason": reason,
                        "removed": [],
                        "exit_code": EXIT_REFUSED,
                    },
                    ensure_ascii=False,
                    indent=1,
                )
            )
        except (OSError, ValueError):
            pass  # the loud stderr line above already carries the refusal
    else:
        print(message)
    return EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    state_root = Path(args.state_root)
    try:
        plan, refusal = build_plan(state_root)
        if refusal is not None or plan is None:
            return _emit_refusal(args, state_root, refusal or "план не построен")
        exit_code = EXIT_CANDIDATES if plan.candidates else EXIT_CLEAN
        removed: list[str] | None = None
        freed_removed = 0
        if args.apply:
            try:
                removed, freed_removed = execute_plan(state_root, plan)
            except PruneRefused as exc:
                return _emit_refusal(args, state_root, str(exc))
            except PruneInterrupted as exc:
                # Honest partial state, but NOT a verdict: exit 3.
                print(f"cache_prune: {exc}", file=sys.stderr)
                print("cache_prune: удаление прервано — частичный итог не вердикт", file=sys.stderr)
                return EXIT_CRASH
            exit_code = EXIT_CLEAN
        try:
            if args.json:
                print(
                    json.dumps(
                        _json_payload(
                            plan,
                            mode="apply" if args.apply else "plan",
                            exit_code=exit_code,
                            removed=removed,
                            freed_removed=freed_removed,
                        ),
                        ensure_ascii=False,
                        indent=1,
                    )
                )
            else:
                mode = _MODE_APPLY if args.apply else _MODE_PLAN
                human = render_plan(plan, mode=mode)
                if args.apply and removed is not None:
                    human += "\n" + render_apply_result(plan, removed, freed_removed)
                print(human)
        except BrokenPipeError:
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            except (OSError, ValueError):
                pass  # e.g. a capture-replaced stdout without a real fd
            print("cache_prune: вывод оборван читателем (BrokenPipe) — не вердикт", file=sys.stderr)
            return EXIT_CRASH
        except Exception:  # noqa: BLE001 — output faults are crash-class (F3)
            print("cache_prune: ошибка вывода (не вердикт)", file=sys.stderr)
            import traceback

            traceback.print_exc()
            return EXIT_CRASH
        return exit_code
    except Exception:  # noqa: BLE001 — the crash net: a crash must never read as a verdict
        print("cache_prune: внутренняя ошибка (не вердикт)", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return EXIT_CRASH


if __name__ == "__main__":
    sys.exit(main())
