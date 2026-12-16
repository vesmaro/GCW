"""``open`` — one run: one leg, one pass kind, one zone pack, its own worktree.

Design §4.3 and the attestation rule of §4.1. The refusals, in order:
``CONSENT-MISSING`` (the first open of a ledger carries the owner's word or
nothing starts), ``RUN-NOT-OPEN`` (a ``--resume`` of a run that is not open),
``RUN-ID-INVALID`` (a run id no path may carry — the ``--resume`` id comes
from the ledger, cross-boundary data, SEC-11-1, and the fresh id is
re-checked before anything consumes it), ``NO-SHELL`` (a resume of a run with
no attestation since its latest opening
— the remedy is ``close --abort`` and a fresh run), ``USAGE`` (a fresh open
without wave, pass, leg, pack or model), ``MAX-OPEN``, ``UNKNOWN-PACK``,
then the render's ``BRIEF-REF-MISSING`` and ``BRIEF-OVER-BUDGET`` — the last
two leave nothing behind: the ledger is untouched and a freshly created
worktree is removed again.

Nothing is written until every check has passed; then one transaction
appends ``run_opened`` with every field of design §4.1. The dispatch message
(the pointer prompt, at most six lines) is printed for the Tech Lead; the
brief itself is written to ``<state>/briefs/<run-id>.md``.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import re
import sys
from pathlib import Path

from gcw_cascade import CascadeError, Refused, emit
from gcw_cascade import brief as brief_mod
from gcw_cascade.gitutil import GitError, refs_state, rev_parse, shared_git_state, worktree_add, worktree_prune, worktree_registered, worktree_remove
from gcw_cascade.ledger import LEGS, Context, LedgerError, Rules, atomic_write, run_id_check, v
from gcw_cascade.primitives import digest_file

_WORKTREE_DIR = "wt"


def open_shared_git(repo: Path) -> dict[str, str]:
    """The shared ``.git`` state recorded at opening: the strict trio + refs.

    ``config``, ``hooks`` and ``info/exclude`` are refused changed at close
    (``GIT-SHARED-DIRTY``); the refs digest is a warning there — a live
    project legally moves branches while a run is out.
    """
    state = shared_git_state(repo)
    refs = "\n".join(f"{name} {oid}" for name, oid in sorted(refs_state(repo).items()))
    state["refs"] = digest_file(refs.encode("utf-8"))
    return state


def _refused_or_str(value: object, flag: str) -> str:
    if value is None:
        raise Refused("USAGE", f"open needs --{flag}")
    return str(value)


def run_worktree(repo: Path, run_id: str) -> Path:
    """The run's worktree: ``<project>/wt/cas-<run-id>``, detached at the pin."""
    return repo / _WORKTREE_DIR / f"cas-{run_id}"


def _remove_created_worktree(repo: Path, worktree: Path, run_id: str) -> str | None:
    """Remove a worktree a refused open created, reporting every refusal.

    R15-4 (the CASC-13-1 class, canon rule 6: fix the class, not the
    instance): the three open-side cleanup sites — the render failure, the
    brief-write failure, the rollback — ran the same removal-and-map
    template inline; this one helper replaces the triplication. The
    mapping keeps the close compensator's vocabulary: a busy worktree is
    WORKTREE-IN-USE, a refused removal returned as a reason is
    WORKTREE-KEPT with that reason (those are the messages the inline
    templates printed), and a raised GitError takes the close
    compensator's plain ``WORKTREE-KEPT: {exc.detail}`` shape — a raised
    GitError is not always a git refusal (the tool's not-a-linked-worktree
    guard, GIT-TIMEOUT, GIT-MISSING), so no refusal is claimed there — on
    stderr, flushed. W11-Q3/QW-12-2 discipline: the removal's own failure is a
    stderr warning with git's detail and NEVER the primary failure — the
    helper never raises, so a cleanup leg stays a cleanup leg. The helper is
    module-local on purpose: the close module's mapping is its private
    (ARC9-9 — a foreign private helper is never imported), and a local one
    keeps the open side's copy from drifting.

    OBS wave A: the warnings end in the machine-checkable state of the
    leftover instead of a human instruction ("remove the leftovers by
    hand" — a directive an automated consumer cannot execute and must not
    improvise destructively). The mapped code is RETURNED so the caller
    can fold it into the refusal it raises when the rollback could not
    clean up — the command then ends fail-closed with the explicit code,
    not with prose: the primary refusal stays what the command reports
    (W11-Q3/QW-12-2), the fold only names the kept-worktree condition
    beside it.
    """
    kept: str | None = None
    try:
        reason = worktree_remove(repo, worktree)
    except GitError as exc:
        # A raised GitError takes the close compensator's plain
        # WORKTREE-KEPT: {exc.detail} shape — a raised GitError is not
        # always a git refusal (the not-a-linked-worktree guard,
        # GIT-TIMEOUT, GIT-MISSING), so no refusal is claimed here — and
        # it is never the failure the command itself reports.
        kept = f"WORKTREE-KEPT: {exc.detail}"
        print(
            f"warning: {kept} — the open rollback "
            f"of {run_id} failed to remove the worktree {worktree}; the "
            "leftover stays on disk and a fresh open of the id removes "
            "or re-uses the path",
            file=sys.stderr,
            flush=True,
        )
        return kept
    except Exception as exc:  # noqa: BLE001 — the compensator never raises
        kept = f"WORKTREE-KEPT: {exc}"
        print(
            f"warning: {kept} — the open rollback of {run_id} failed "
            f"to remove the worktree {worktree}; the leftover stays on "
            "disk and a fresh open of the id removes or re-uses the path",
            file=sys.stderr,
            flush=True,
        )
        return kept
    if reason == "busy":
        kept = "WORKTREE-IN-USE"
        print(
            f"warning: WORKTREE-IN-USE — the open rollback of {run_id} left "
            f"the worktree {worktree}: a process stands inside it; the "
            "leftover stays on disk and a fresh open of the id removes "
            "or re-uses the path",
            file=sys.stderr,
            flush=True,
        )
    elif reason is not None:
        kept = f"WORKTREE-KEPT: {reason}"
        print(
            f"warning: {kept} — the open rollback of {run_id} "
            f"left the worktree {worktree}: git refused the removal; the "
            "leftover stays on disk and a fresh open of the id removes "
            "or re-uses the path",
            file=sys.stderr,
            flush=True,
        )
    return kept


def fresh_run_id(ctx: Context, wave: int, pass_kind: str, leg: str, pack: str) -> str:
    """``w<wave>-<pass>-<leg>-<pack>``, made unique in the ledger."""
    base = f"w{wave}-{pass_kind.lower()}-{leg}-{pack}"
    if base not in ctx.runs:
        return base
    index = 2
    while f"{base}-{index}" in ctx.runs:
        index += 1
    return f"{base}-{index}"


def cores_slice(ctx: Context, slot: int) -> str:
    """The ``taskset -c`` list of one run: an equal share per open slot.

    The share is ``[limits] cores / max_open``; slot 0 is the first open run.
    With fewer cores than open slots the hardware is the limit: the shares
    overlap and the brief says so by naming the same list.
    """
    total = max(1, ctx.rules.limits.cores if ctx.rules else 1)
    share = max(1, total // max(1, ctx.max_open))
    start = min(slot * share, total - 1)
    end = min(start + share - 1, total - 1)
    return str(start) if start == end else f"{start}-{end}"


def _done_zones(run_dir: Path, pack_zones: tuple[str, ...]) -> tuple[tuple[str, ...], int]:
    """The pack zones already fully read, and the next free local finding id.

    Both come from the run's own quarantine directory: the last
    ``coverage.tsv`` row per zone wins, and the highest local ``F-n`` of
    ``findings.md`` sets ``FINDING_NEXT``. A fresh run has neither file.
    """
    done: list[str] = []
    counts: dict[str, str] = {}
    try:
        coverage_text = (run_dir / "coverage.tsv").read_text(encoding="utf-8")
    except FileNotFoundError:
        coverage_text = ""  # a fresh run: no quarantine yet (F-10)
    except OSError as exc:
        raise Refused(
            "RUN-DIR-UNREADABLE",
            f"{run_dir / 'coverage.tsv'}: {exc.strerror} — fix the run directory, then resume",
        ) from None
    for line in coverage_text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) == 4 and fields[2] == "fully":
            counts[fields[0]] = fields[0]
        elif len(fields) == 4:
            counts.pop(fields[0], None)
    done = [zone for zone in pack_zones if zone in counts]
    highest = 0
    try:
        findings_text = (run_dir / "findings.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        findings_text = ""  # a fresh run: no quarantine yet
    except OSError as exc:
        raise Refused(
            "RUN-DIR-UNREADABLE",
            f"{run_dir / 'findings.md'}: {exc.strerror} — fix the run directory, then resume",
        ) from None
    for line in findings_text.splitlines():
        match = re.match(r"#{2,6} F-(\d+)", line)
        if match:
            highest = max(highest, int(match.group(1)))
    return tuple(done), highest + 1


def _exclusive_create(path: Path, payload: bytes) -> None:
    """Create ``path`` exclusively and write ``payload``; FileExistsError when taken.

    The atomic step is the creation (O_CREAT|O_EXCL): two concurrent opens
    of one run id cannot both create the brief — the loser's FileExistsError
    becomes the BRIEF-EXISTS refusal before any ledger movement. The payload
    write follows the exclusive create, so a crash between the two leaves an
    empty brief the next open ADOPTS (a brief on disk at the read is the
    adopt path, never a clobber).
    """
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(fd, view)
            view = view[written:]
    finally:
        os.close(fd)


def open_(session, ns) -> int:  # noqa: ANN001 — the frozen Handler shape
    """The handler of ``open``; returns the exit code."""
    ctx = session.ctx
    rules = session.rules or ctx.rules
    repo = session.toplevel
    state = session.state
    assert isinstance(rules, Rules)  # cli refuses a rules problem before this

    resume = getattr(ns, "resume", None)
    if resume:
        run = ctx.runs.get(resume)
        if run is None or not run.is_open:
            raise Refused("RUN-NOT-OPEN", f"no open run {resume!r} to resume")
        # SEC-11-1: the id came from the ledger — cross-boundary data. It
        # names the worktree, the run directory and the brief of this very
        # command; nothing of it is consumed before the charset holds.
        run_id_check(run.id)
        if run.attestations == 0:
            raise Refused(
                "NO-SHELL",
                f"run {resume} has no attestation since its latest opening — "
                "close it with --abort and open a fresh run",
            )
        # A resume continues the run it names; re-targeting it would put
        # the coverage cells of one run under another run's wave and leg
        # (design D-4). W10-5: --pass/--leg domains belong to argparse's
        # choices — the dead handler-side re-checks are gone.
        conflicts = [
            f"{flag} {given} (the run records {recorded})"
            for flag, given, recorded in (
                ("--wave", ns.wave, run.wave),
                ("--pass", getattr(ns, "pass", None), run.pass_kind),
                ("--leg", ns.leg, run.leg),
                ("--pack", ns.pack, run.pack),
            )
            if given is not None and str(given) != str(recorded)
        ]
        if conflicts:
            raise Refused("RESUME-MISMATCH", "a resume does not re-target the run: " + "; ".join(conflicts))
        run_id = resume
        reported_pass = getattr(ns, "pass", None)
        wave = run.wave if ns.wave is None else ns.wave
        pass_kind = run.pass_kind if reported_pass is None else reported_pass
        leg = run.leg if ns.leg is None else ns.leg
        pack_name = run.pack if ns.pack is None else ns.pack
        model = run.model if ns.model is None else ns.model
    else:
        if ctx.consent == "" and not ns.consent:
            raise Refused(
                "CONSENT-MISSING",
                "the first open of a ledger needs the owner's word: --consent REF",
            )
        if len(ctx.open_runs()) >= ctx.max_open:
            raise Refused(
                "MAX-OPEN",
                f"{len(ctx.open_runs())} runs are open, the cap is {ctx.max_open}",
            )
        wave = _refused_or_int(ns.wave, "wave")
        if wave > ctx.wave + 1:
            raise Refused(
                "WAVE-SKIP",
                f"wave {wave} is above wave {ctx.wave} + 1 — the convergence walk visits the waves in order",
            )
        pass_kind = _refused_choice(getattr(ns, "pass", None), "pass", ("R", "P", "V"))
        leg = _refused_choice(ns.leg, "leg", LEGS)
        pack_name = _refused_or_str(ns.pack, "pack")
        model = _refused_or_str(ns.model, "model")
        run_id = fresh_run_id(ctx, wave, pass_kind, leg, pack_name)
        # SEC-W12-1 (belt and suspenders): the rules file validated every
        # name with the same whole-string charset check, but THIS id is what
        # the paths are built from — re-checked here, before anything
        # consumes it, so a name that slipped past the loader cannot name a
        # worktree, a run directory or a brief outside its own root.
        run_id_check(run_id)

    pack = brief_mod.pack_view(rules, ctx, repo, pack_name)
    worktree = run_worktree(repo, run_id)
    # The worktree parent (SEC F-3): a repo-committed ``wt`` symlink or a
    # plain file would materialize the run checkout outside the tree.
    wt_dir = repo / _WORKTREE_DIR
    if wt_dir.is_symlink() or (wt_dir.exists() and not wt_dir.is_dir()):
        raise Refused(
            "WORKTREE-DIR",
            f"{wt_dir} is not a directory — remove it, then repeat the open",
        )
    created = False
    registered = worktree_registered(repo, worktree)
    if not (worktree / ".git").exists() or not registered:
        if (worktree / ".git").exists() or worktree.is_dir():
            # SEC S4-4: the path exists but is not THIS repo's registered
            # worktree (a crafted .git pointer, a same-user leg planting a
            # predictable run-id path) — never read content from it.
            shutil.rmtree(worktree, ignore_errors=True)
        worktree_prune(repo)  # clear stale registrations
        worktree_add(repo, worktree, ctx.pin)
        created = True
    else:
        # DESIGN F-3: a reused worktree (a crash mid-open left it behind)
        # is only reusable when it sits AT the pin — anything else is
        # stale content masquerading as the reviewed tree.
        try:
            reused_head = rev_parse(worktree, "HEAD")
        except CascadeError:  # a detached/broken leftover: unusable
            reused_head = None
        if reused_head != ctx.pin:
            # SEC S4-4: the checkout is stale OR its .git pointer was
            # swapped — either way the registration may not survive a
            # plain remove; prune clears it and the content is deleted.
            shutil.rmtree(worktree, ignore_errors=True)
            worktree_prune(repo)
            worktree_add(repo, worktree, ctx.pin)
            created = True

    run_dir = state / "runs" / run_id
    try:
        # One catalogue read serves the render and the run_opened event (Q8-3):
        # inside the try, so a read failure still removes the created worktree.
        catalogue, catalogue_sha = brief_mod.catalogue_block(state)
        rendered = _render_brief(
            session=session,
            ctx=ctx,
            rules=rules,
            repo=repo,
            state=state,
            run_id=run_id,
            wave=wave,
            pass_kind=pass_kind,
            leg=leg,
            pack=pack,
            model=model,
            worktree=worktree,
            catalogue=catalogue,
            resume=bool(resume),
        )
    except Exception:
        if created:
            # CASC-13-1 class (canon rule 6): the removal reports its
            # refusal by return value — a busy or git-refused removal must
            # not leave the created worktree behind without a word; the
            # shared helper maps it the compensator's way (R15-4).
            _remove_created_worktree(repo, worktree, run_id)
        raise

    shared_git = open_shared_git(repo)
    brief_rel = f"briefs/{run_id}.md"
    briefs_dir = state / "briefs"
    briefs_dir.mkdir(parents=True, exist_ok=True)
    brief_path = briefs_dir / f"{run_id}.md"
    previous_brief = brief_path.read_bytes() if brief_path.is_file() else None
    brief_created = False
    try:
        if previous_brief is None:
            _exclusive_create(brief_path, rendered.text.encode("utf-8"))
            brief_created = True
        else:
            atomic_write(brief_path, rendered.text.encode("utf-8"))
    except FileExistsError:
        # The concurrent-owner corner: refuse, do not overwrite (design
        # D-5: the first writer owns). Symmetric with the write-failure
        # handler: the created worktree is the shared helper's business,
        # its mapped kept-code riding in the refusal detail.
        detail = f"{brief_path} already exists — a concurrent open of run {run_id} owns it"
        if created:
            kept = _remove_created_worktree(repo, worktree, run_id)
            if kept:
                detail += f" — {kept}"
        raise Refused("BRIEF-EXISTS", detail) from None
    except OSError as exc:
        # Q4-3: the write failure must not leak the created worktree;
        # CASC-13-1 class (canon rule 6): a busy or git-refused removal is
        # reported the compensator's way (the shared helper, R15-4), never
        # discarded — and when the removal could not clean up, its mapped
        # code rides in the refusal detail (OBS wave A: the command ends
        # fail-closed with the explicit kept-worktree code).
        detail = f"{brief_path}: {exc.strerror}"
        if created:
            kept = _remove_created_worktree(repo, worktree, run_id)
            if kept:
                detail += f" — {kept}"
        raise Refused("BRIEF-WRITE-FAILED", detail) from None

    def _rollback_open() -> str | None:
        """Roll the side effects back: a refused open leaves no worktree and
        no brief of its own. W11-Q2: BOTH handlers run it — the LedgerError
        handler consumes the exception before the BaseException handler
        could, so the compensator cannot live only there (the discipline
        runs_close keeps). Ownership (design D-5): a brief that was
        already on disk belongs to whoever wrote it first — a concurrent
        open of the same id may have bound it — so a fresh open removes
        only a brief it created, and a resume restores the exact bytes it
        read before overwriting. QW-12-2: the rollback's own failure is
        guarded the way W11-Q3 guards the close compensator — an exception
        of the restore is a stderr warning, and the primary refusal the
        command reports never becomes the rollback's. CASC-13-1/R15-4:
        ``worktree_remove`` reports its refusal by RETURN VALUE ("busy" /
        "git-refused: ...") and a raised GitError is guarded inside the
        shared ``_remove_created_worktree`` helper, which maps either to
        the close compensator's codes (WORKTREE-IN-USE for a busy
        worktree, WORKTREE-KEPT with the reason otherwise) and never
        raises — so the removal sits BEFORE the guard below, which is the
        brief restore's own. Returns the helper's mapped kept-worktree
        code, or None when the removal succeeded (or nothing was removed):
        OBS wave A — the LedgerError handler folds a non-None code into the
        ID-COLLISION detail, so the duplicate-id refusal carries the
        explicit kept-worktree code of its destructive branch."""
        kept: str | None = None
        if created:
            # The removal is the shared helper's business: it reports its
            # refusals itself and never raises, so it cannot mask the
            # refusal this rollback serves (R15-4).
            kept = _remove_created_worktree(repo, worktree, run_id)
        try:
            if resume:
                if previous_brief is not None:
                    atomic_write(brief_path, previous_brief)
            elif brief_created:
                brief_path.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001 — a rollback failure is never the refusal
            # R17-1/R18-1/R19b-3: the worktree clause is composed on the
            # open's shape, three cases — a worktree this open created is
            # either already removed or its own warning above reports why
            # it remains (the helper's business, R15-4); a reused one is
            # never removed on this path, so the warning names it as left
            # in place — on a resume it belongs to the run being resumed;
            # on a fresh open it came from an earlier open, and the reuse
            # is reachable from two corners: a crashed-open leftover no
            # run recorded (no run exists to own it) and a duplicate
            # run_opened refused under the lock (the live run of that id
            # still owns the worktree and the brief) — either way the
            # clause only names the earlier open and removes nothing this
            # open did not create.
            worktree_clause = (
                "the worktree this open created is either already removed "
                "or its own warning above reports why it remains"
                if created
                else "the worktree was reused and is left in place — it belongs to the run"
                if resume
                else "the worktree was reused from an earlier open and is left in place"
            )
            print(
                f"warning: the open rollback of {run_id} failed ({exc}); the brief "
                f"{brief_path} stays as the refused open left it, and {worktree_clause}",
                file=sys.stderr,
                flush=True,
            )
        return kept

    # The refusal predicates are re-checked INSIDE the transaction, against
    # the state the lock sees: another command may have opened, closed or
    # resumed a run between the first look and here (design F-3). The run id
    # itself is unique by the ledger's identified-kind guard — a duplicate
    # run_opened refuses under the lock, it never folds as a resume.
    try:
        with session.ledger.transaction("tech-lead") as tx:
            if resume:
                live = tx.ctx.runs.get(resume)
                if live is None or not live.is_open:
                    raise Refused("RUN-NOT-OPEN", f"no open run {resume!r} to resume")
                if live.attestations == 0:
                    raise Refused(
                        "NO-SHELL",
                        f"run {resume} has no attestation since its latest opening — "
                        "close it with --abort and open a fresh run",
                    )
            else:
                if tx.ctx.consent == "" and not ns.consent:
                    raise Refused(
                        "CONSENT-MISSING",
                        "the first open of a ledger needs the owner's word: --consent REF",
                    )
                if len(tx.ctx.open_runs()) >= tx.ctx.max_open:
                    raise Refused(
                        "MAX-OPEN",
                        f"{len(tx.ctx.open_runs())} runs are open, the cap is {tx.ctx.max_open}",
                    )
                if wave > tx.ctx.wave + 1:
                    raise Refused(
                        "WAVE-SKIP",
                        f"wave {wave} is above wave {tx.ctx.wave} + 1 — the convergence walk visits the waves in order",
                    )
            if tx.ctx.pin != ctx.pin:
                raise Refused(
                    "PIN-MOVED",
                    f"the pin moved while the run was being opened ({ctx.pin[:12]} → {tx.ctx.pin[:12]}): "
                    "re-run open against the current pin",
                )
            # Q4-3: the brief on disk must be the bytes THIS process
            # rendered — a concurrent open's write would otherwise be
            # bound into this run and spurious BRIEF-CHANGED at close.
            if brief_path.read_bytes() != rendered.text.encode("utf-8"):
                raise Refused(
                    "BRIEF-WRITE-RACED",
                    f"{brief_path} was rewritten by another command while the run was opened: re-run open",
                )
            # The state's rules file as the lock sees it vs at plan time:
            # the init-recorded sha never changes, the file can.
            if tx.ctx.rules is None or ctx.rules is None or tx.ctx.rules.sha256 != ctx.rules.sha256:
                raise Refused(
                    "RULES-CHANGED",
                    tx.ctx.rules_problem
                    or "the rules file changed while the run was being opened: re-run open",
                )
            tx.append(
                "run_opened",
                {
                    "run": v("instrument", run_id),
                    "resumes": v("instrument", resume or ""),
                    "wave": v("reported", wave),
                    "pass": v("reported", pass_kind),
                    "leg": v("reported", leg),
                    "pack": v("reported", pack_name),
                    "zones": v("instrument", [zone.name for zone in pack.zones]),
                    "commit": v("instrument", ctx.pin),
                    "worktree": v("instrument", str(worktree)),
                    "brief": v(
                        "instrument",
                        {"path": brief_rel, "sha256": _sha256_file(state / brief_rel)},
                    ),
                    "inlined": v("instrument", rendered.inlined),
                    "catalogue_sha256": v("instrument", catalogue_sha),
                    "model": v("reported", model),
                    "consent": v("reported", ns.consent if ns.consent else ctx.consent),
                    "shared_git": v("instrument", shared_git),
                },
            )
    except LedgerError as exc:
        kept = _rollback_open()
        # A benign race on the next id (two opens reading the same state)
        # is a retryable refusal, not a schema error (QW-11).
        if exc.code == "SCHEMA" and "already in the ledger" in exc.detail:
            detail = "another open recorded the same id first: re-run, the next id is free"
            if kept:
                # OBS wave A: the destructive branch of the duplicate-id
                # refusal names its own outcome — when the rollback could
                # not remove the worktree this open created, the mapped
                # kept-worktree code rides in the detail (the helper's
                # stderr warning stays the full story).
                detail += f" — {kept}"
            raise Refused("ID-COLLISION", detail) from None
        raise
    except BaseException:
        _rollback_open()
        raise

    worker = f"gcw-cascade-{leg}"
    emit(
        session.json,
        {
            "run": run_id,
            "resumed": bool(resume),
            "worktree": str(worktree),
            "brief": str(state / brief_rel),
            "pack": pack_name,
            "zones": [zone.name for zone in pack.zones],
            "pointer": rendered.pointer.splitlines(),
        },
        f"run {run_id}",
        f"brief {state / brief_rel}",
        f"worktree {worktree} (detached at {ctx.pin[:12]})",
        f"Dispatch worker {worker} with this message:",
        rendered.pointer,
    )
    return 0


def _refused_or_int(ns_value, flag: str) -> int:  # noqa: ANN001
    if ns_value is None:
        raise Refused("USAGE", f"open needs --{flag}")
    if not isinstance(ns_value, int) or ns_value < 0:
        raise Refused("USAGE", f"--{flag} must be an integer >= 0")
    return ns_value


def _refused_choice(value: object, flag: str, choices: tuple[str, ...]) -> str:
    if value is None:
        raise Refused("USAGE", f"open needs --{flag}")
    if value not in choices:
        raise Refused("USAGE", f"--{flag} must be one of {', '.join(choices)}")
    return str(value)


def _sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _render_brief(
    *,
    session,
    ctx: Context,
    rules: Rules,
    repo: Path,
    state: Path,
    run_id: str,
    wave: int,
    pass_kind: str,
    leg: str,
    pack: brief_mod.PackView,
    model: str,
    worktree: Path,
    catalogue: str,
    resume: bool,
):
    """Assemble every input of the render (design §4.7) and render the brief."""
    run_dir = state / "runs" / run_id
    if resume:
        done, finding_next = _done_zones(run_dir, tuple(z.name for z in pack.zones))
        open_zones = [z for z in pack.zones if z.name not in done]
        listed = brief_mod.PackView(name=pack.name, zones=tuple(open_zones))
    else:
        done, finding_next = (), 1
        listed = pack

    project = state.name
    asvs = (
        brief_mod.asvs_block()
        if leg == "security" and brief_mod.pack_web_facing(rules, pack.name, pack)
        else None
    )
    aspect, aspect_sources = brief_mod.aspect_block(leg)
    scalars = {
        "RUN_ID": run_id,
        "WAVE": str(wave),
        "PASS": pass_kind,
        "LEG": leg,
        "PACK": pack.name,
        "PIN": ctx.pin,
        "PROJECT": project,
        "MODEL": model,
        "REPO": str(repo),
        "TREE": str(worktree),
        "STATE": str(state),
        "RUN_DIR": str(run_dir),
        "BRIEF": str(state / f"briefs/{run_id}.md"),
        "PYTHON": sys.executable,  # the interpreter that runs {{TOOL}} (DOCS F-1)
        "TOOL": str(brief_mod.TOOL_DIR / "gcw_cascade.py"),
        "CORES": cores_slice(ctx, slot_of(ctx, run_id, resume)),
        "MEMORY_GB": str(rules.limits.memory_gb),
        "PROBE_PATTERN": f"*{run_id}*",
        "FINDING_NEXT": str(finding_next),
        "ZONES_DONE": ", ".join(done) if done else "none",
    }
    decided = decided_block(ctx, pass_kind)
    # The profiles the brief actually inlines join the inlined set (Q-5):
    # close re-hashes every name it holds, so the digest set covers every
    # reference that entered the brief.
    stack_profiles: list[Path] = []
    return brief_mod.render(
        scalars=scalars,
        zones_block=brief_mod.zones_block(listed),
        aspect_block=aspect,
        aspect_sources=aspect_sources,
        pass_kinds_block=brief_mod.pass_kinds_block(),
        scenario_block=brief_mod.scenario_block(),
        catalogue_block=catalogue,
        stack_block=brief_mod.stack_profiles_block(listed, track=stack_profiles),
        decided_block=decided,
        budget=brief_mod.budget_tokens(rules, leg),
        asvs_block=asvs,
        tracked_profiles=stack_profiles,
    )


def slot_of(ctx: Context, run_id: str, resume: bool) -> int:
    """This run's core slot: its place among the open runs by opening order."""
    open_runs = sorted(ctx.open_runs(), key=lambda run: run.opened_seq)
    if resume:
        for index, run in enumerate(open_runs):
            if run.id == run_id:
                return index
        return len(open_runs)
    return len(open_runs)


def decided_block(ctx: Context, pass_kind: str) -> str:
    """The ``{{DECIDED}}`` block: the register of standing closures.

    Passes R and P carry it; a V brief carries no priors of any kind (rule 5
    of design §3.3): its register is always ``none``.
    """
    if pass_kind == "V":
        return "none"
    rows = []
    for closure in ctx.closures():
        finding = ctx.findings.get(closure.finding)
        klass = finding.finding_class if finding else ""
        rows.append(
            f"- {closure.id} · {closure.finding} · {closure.severity} · {klass} · "
            f"{closure.outcome} · {closure.authority} · {closure.evidence}"
        )
    return "\n".join(rows) if rows else "none"
