"""Engine core: plan -> fetch -> stage -> swap -> record (design §2, §4).

The engine is profile-agnostic: profiles (installer.profiles.*) render
each plan step into `Deployment`s (final path + exact bytes + surface)
and optional post-install marker blocks; the engine owns the fail-closed
pipeline around them:

- F-12: id/version re-validation before any path join;
- F-02: sediment-gated digest arbitration before every deployment
  (crash windows 4<->5 and 5->7), record order = ownership FIRST,
  lock LAST;
- F-03: profile mutex around the whole mutating run;
- F-13/F-14: fsync discipline + mode policy inside installer.atomic;
- Г-1: ownership check with surfaces before any mutation;
- batch semantics: failure at any step rolls back the whole commit
  stage — already-swapped deployments return to their backups in
  reverse order, journaled marker writes are undone, the ownership
  registry file is restored from its pre-run snapshot; the lock and
  the registry are written only after ALL swaps, in one commit stage
  (design §4.1 "все или ничего").
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from installer import atomic, claims as claims_mod, lock
from installer.errors import (
    DIGEST_MISMATCH,
    SHELF_SOURCE,
    SHELF_STALE,
    SPEC_FIELD,
    SPEC_VERSION,
    InstallerError,
)
from installer.frontmatter import SEMVER_RE, SLUG_RE, RULE_ID_RE
from installer.index import SourceIndex, file_digest, tree_digest
from installer.lock import LockComponent, LockConsumedForeign, LockData, LockPlugin
from installer.markers import write_marked_block, write_marked_block_bytes
from installer.mutex import ProfileMutex
from installer.ownership import Ownership, resolve_key
from installer.plan import PlanStep, Seed, build_plan
from installer import root_gate

if TYPE_CHECKING:  # pragma: no cover
    from installer.profiles.base import Profile


@dataclass
class Deployment:
    """One rendered surface of a component (final path + exact bytes)."""

    final: Path
    target_dir: Path  # dir that will contain the stage + backup (same FS)
    files: dict[str, bytes]  # rel-under-final -> bytes
    is_dir: bool
    surface: str
    label: str  # backup/artifact label, e.g. "skill-alpha-core"


@dataclass
class MarkerWrite:
    path: Path
    block: str
    marker_begin: str
    marker_end: str
    surface: str
    profile: str
    trusted_root: Path | None = None  # pre-resolve root for the CWE-367 gate


@dataclass
class PlannedRemoval:
    """A rollback-targeted removal of an OWN deployed entry (F2 rollback).

    Removal goes strictly along the engine's ownership records (design
    §7 boundary (а): foreign files are never touched). Mechanically the
    entry is renamed into the target dir's .gcw-backup (bytes survive
    until the commit point), dropped from the registry via a tombstone,
    and deleted for good only after the whole batch commits."""

    final: Path
    target_dir: Path
    is_dir: bool
    label: str
    kind: str
    comp_id: str


@dataclass
class RunContext:
    index: SourceIndex
    source_root: Path
    repo_canonical: str | None
    report: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    state: dict = field(default_factory=dict)  # profile-private per-run data


class Profile(Protocol):
    """What the engine needs from a harness profile (installer.profiles.*)."""

    name: str

    def patch_sources(self, source_root: Path, repo_canonical: str | None) -> object:
        """Context manager aligning legacy translation modules to the source."""

    def begin_run(self, ctx: RunContext, targets: object) -> None:
        """Build per-run registries (name->slug maps etc.); pi also reads
        the shared-shelf ownership state here (Г-4 exclusions, verdict E)."""

    def render_component(
        self, step: PlanStep, targets: object, ctx: RunContext
    ) -> list[Deployment]:
        ...

    def render_plugin(
        self, step: PlanStep, targets: object, ctx: RunContext
    ) -> list[Deployment]:
        ...

    def post_install(
        self, plan: list[PlanStep], targets: object, ctx: RunContext
    ) -> list[MarkerWrite]:
        ...

    def retired_surfaces(self) -> frozenset[str]:
        """Surfaces this profile has RETIRED (no longer deploys; SY-98).
        The engine prunes the CURRENT profile's records on these surfaces
        at the registry persist point — records only, never files. A
        profile with no retirement returns an empty frozenset."""

    def target_dirs(self, targets: object) -> list[Path]:
        """All dirs that can receive deployments (for crash sweeps)."""


@dataclass
class InstallOutcome:
    profile: str
    seed: str
    installed: list[str] = field(default_factory=list)
    recovered: list[str] = field(default_factory=list)
    skipped_foreign: list[str] = field(default_factory=list)
    skipped_no_churn: list[str] = field(default_factory=list)  # own bytes already present
    consumed_foreign: list[str] = field(default_factory=list)  # shelf names consumed, not written (E)
    removed: list[str] = field(default_factory=list)  # F2 rollback removals
    # SY-98 tail: retired-surface record prunes (records ONLY — no file is
    # touched; only the current profile's retired surfaces are pruned)
    pruned_retired: list[str] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)  # F2-tail orphan convergence
    # D-MH1 G1: entries re-claimed by the named --adopt-root pass
    # (records only — files untouched, I5)
    adopted_root: list[str] = field(default_factory=list)
    # install-claims (board card ffeabe0d): claimed foreign dirs excluded
    # by pass (г) — "name @ dir" entries; EXCLUDE, zero operations on the
    # claimed bytes
    claims_applied: list[str] = field(default_factory=list)
    rolled_back: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    lock_path: Path | None = None
    lock_bytes: bytes | None = None  # rendered new lock (report/verify hook)
    dry_run: bool = False

    def summary(self) -> str:
        parts = [f"profile={self.profile} seed={self.seed}"]
        parts.append(f"installed={len(self.installed)}")
        if self.skipped_no_churn:
            parts.append(f"no-churn={len(self.skipped_no_churn)}")
        if self.consumed_foreign:
            parts.append(f"consumed-foreign={len(self.consumed_foreign)}")
        if self.removed:
            parts.append(f"removed={len(self.removed)}")
        if self.pruned_retired:
            parts.append(f"pruned-retired={len(self.pruned_retired)}")
        if self.orphans:
            parts.append(f"orphans={len(self.orphans)}")
        if self.adopted_root:
            parts.append(f"adopted-root={len(self.adopted_root)}")
        if self.claims_applied:
            parts.append(f"claims={len(self.claims_applied)}")
        if self.recovered:
            parts.append(f"recovered={len(self.recovered)}")
        if self.skipped_foreign:
            parts.append(f"foreign-equal-skipped={len(self.skipped_foreign)}")
        if self.rolled_back:
            parts.append(f"rolled_back={len(self.rolled_back)}")
        return " ".join(parts)


def _revalidate_id_version(kind: str, comp_id: str, version: str | None) -> None:
    """F-12: re-validate at the engine boundary, before any path join."""
    pattern = RULE_ID_RE if kind == "rule" else SLUG_RE
    if not pattern.match(comp_id) or (kind != "rule" and len(comp_id) > 64):
        raise InstallerError(
            SPEC_FIELD, f"engine boundary: bad id {comp_id!r} for kind {kind} (F-12)"
        )
    if version is not None and not SEMVER_RE.match(version):
        raise InstallerError(
            SPEC_VERSION, f"engine boundary: bad version {version!r} (F-12, strict semver)"
        )


class Engine:
    def __init__(
        self,
        *,
        profile: Profile,
        source_root: Path,
        state_root: Path,
        targets: object,
        repo_canonical: str | None = None,
        stale_lock_seconds: int = 300,
    ) -> None:
        self.profile = profile
        self.source_root = Path(source_root)
        self.state_root = Path(state_root)
        self.targets = targets
        self.repo_canonical = repo_canonical
        self.stale_lock_seconds = stale_lock_seconds

    # -- public entry --------------------------------------------------------

    def install(
        self,
        seed: Seed | None = None,
        *,
        dry_run: bool = False,
        adopt_root: bool = False,
        plan: list[PlanStep] | None = None,
        seed_label: str | None = None,
        via_override: dict[str, str] | None = None,
        removals: list[PlannedRemoval] | None = None,
        previous_release: str | None = None,
        previous_lock_digest: str | None = None,
        repo_sha: str | None = None,
        release_tag: str | None = None,
    ) -> InstallOutcome:
        """Run one mutating batch (design §6 modes ride on this entry).

        F2 extensions over the F1 entry:
        - ``plan``: a caller-resolved plan (resolver.resolve_many for the
          update mode); default = build_plan(seed);
        - ``via_override``: installed_via per ref ("kind:id"/"plugin:name")
          — update preserves prior provenance, rollback restores the
          target lock's provenance (F-10);
        - ``removals``: OWN entries to remove (rollback of added
          components, §7) — renamed to .gcw-backup first, deleted after
          the commit point, tombstoned in the registry;
        - ``previous_release``/``previous_lock_digest``: §7 rollback
          pointer values for the new lock.

        Ф3 release channel: ``release_tag`` (set only by the release
        contour, installer.release) records ``channel: release`` +
        ``release: <tag>`` in the new lock and stamps per-component cache
        provenance ``release:<tag>`` — the release manifest's
        ``repo_commit`` rides in via ``repo_sha``."""
        index = self.index()
        if plan is None:
            if seed is None:
                seed = Seed.all()
            plan = build_plan(index, seed)
        outcome = InstallOutcome(
            profile=self.profile.name,
            seed=seed_label or (f"{seed.kind}:{seed.id}" if seed and seed.id else (seed.kind if seed else "plan")),
            dry_run=dry_run,
        )
        if dry_run:
            # Г-4 (verdict E): the plan stage reads the SAME fail-closed
            # name source as a mutating run — a corrupt/unreadable
            # ownership registry refuses the dry run too, never narrows
            # the exclusion set silently.
            ownership = Ownership.load(self.state_root / "ownership.json")
            self._preview(plan, outcome, ownership, adopt_root=adopt_root)
            return outcome
        mutex = ProfileMutex(self.state_root / self.profile.name, stale_seconds=self.stale_lock_seconds)
        with mutex:
            outcome.warnings.extend(mutex.warnings)
            from installer.cache import cache_lock

            with cache_lock(self.state_root, exclusive=False):  # §4.3: gc holds LOCK_EX
                return self._install_locked(
                    plan, outcome, via_override, removals,
                    previous_release, previous_lock_digest, repo_sha, release_tag,
                    adopt_root=adopt_root,
                )

    def _install_locked(
        self,
        plan: list[PlanStep],
        outcome: InstallOutcome,
        via_override: dict[str, str] | None,
        removals: list[PlannedRemoval] | None,
        previous_release: str | None,
        previous_lock_digest: str | None,
        repo_sha: str | None,
        release_tag: str | None = None,
        *,
        adopt_root: bool = False,
    ) -> InstallOutcome:
        """The mutex+cache-locked body of install() (§4.3, §5)."""
        index = self.index()
        registry_path = self.state_root / "ownership.json"
        ownership = Ownership.load(registry_path)
        ctx = RunContext(
            index=index,
            source_root=self.source_root,
            repo_canonical=self.repo_canonical,
        )
        if release_tag is not None:
            ctx.state["release_tag"] = release_tag
        # Г-4 (verdict E): the profile reads its shared-shelf exclusions
        # from THIS registry — the single explicit name source. load() is
        # the fail-closed read; the object handoff makes the source
        # unmissable for the profile's begin_run.
        ctx.state["ownership"] = ownership
        patch = self.profile.patch_sources(self.source_root, self.repo_canonical)
        with patch, atomic.Umask():
            self.profile.begin_run(ctx, self.targets)
            # D-MH1 G1 root-collision preflight (archcom contract §3):
            # Stage 1 declared roots + Stage 2 emitted finals, the
            # ownership ladder (а)/(б)/(б')/(в)/(г) and the samefile bind
            # check — all BEFORE _sweep_stages / Phase 0 / any mutation.
            # Fail-closed: a violation raises and nothing has been touched.
            finals = self._render_expected_finals(plan, ctx)
            # install-claims (board card ffeabe0d): the engine loads the
            # XDG manifest ONCE per run and passes it EXPLICITLY — the
            # gate never reads the environment itself (the direct gate
            # tests stay claims-free, contract §3.1). Fail-closed: a
            # defective manifest raises HERE, still before _sweep_stages
            # / Phase 0 / any mutation.
            claims = claims_mod.load_claims_for_gate()
            gate = root_gate.run_preflight(
                profile_name=self.profile.name,
                targets=self.targets,
                target_dirs=self.profile.target_dirs(self.targets),
                ownership=ownership,
                finals=finals,
                adopt_root=adopt_root,
                claims=claims,
            )
            outcome.adopted_root.extend(gate.adopted)
            outcome.claims_applied.extend(gate.claims_applied)
            outcome.warnings.extend(gate.claims_warn)
            # TOCTOU (contract §3): the post-merge assert rides on the
            # commit-stage registry save — assert → abort-or-proceed →
            # write files → save. A mid-run foreign record adoption
            # aborts the whole batch BEFORE any state is written.
            ownership.save_validator = root_gate.make_save_validator(
                profile_name=self.profile.name,
                targets=self.targets,
                finals=finals,
            )
            self._sweep_stages(ctx)
            # F2-tail: the orphan convergence consumes the SAME render
            # the G1 preflight made (keys view) — single render loop.
            expected_finals = finals.keys()
            done: list[tuple[Deployment, Path | None, str, bool]] = []
            removed_journal: list[tuple[PlannedRemoval, Path | None]] = []
            marker_journal: list[tuple[Path, bytes | None]] = []
            registry_snapshot = self._snapshot_registry(registry_path)
            try:
                # Phase 0 — removals (§7 rollback of since-added own
                # components): bytes survive as backups until commit.
                for removal in removals or []:
                    self._remove_entry(removal, ownership, outcome, removed_journal)
                # Phase 0.5 — orphan convergence (F2-tail, 2026-12-15
                # incident): recorded entries of THIS profile on the
                # profile's scoped surfaces, outside this run's install
                # set, are removed under the same §7 discipline (backup ->
                # tombstone -> reap after commit; the batch rollback
                # restores them). No-op for profiles declaring no scope.
                self._cleanup_orphans(expected_finals, ownership, outcome, removed_journal)
                # Phase 1 — swaps only; state records stay in memory
                # until the commit stage below.
                for step in plan:
                    if via_override is not None:
                        ref = (
                            f"plugin:{step.plugin_name}"
                            if step.is_plugin
                            else f"{step.node[0]}:{step.node[1]}"
                        )
                        step.installed_via = via_override.get(ref, step.installed_via)
                    if step.is_plugin:
                        self._install_plugin_step(step, ownership, outcome, done, ctx)
                    else:
                        self._install_component_step(step, ownership, outcome, done, ctx)
                # Phase 2 — the commit stage (§4.1 step 7 + §4.2):
                # ALL state writes happen here, after every swap; a
                # failure anywhere rolls the whole stage back (lock
                # and registry never describe a half-done batch).
                for mw in self.profile.post_install(plan, self.targets, ctx):
                    self._write_marker(mw, ownership, outcome, marker_journal)
                # Retired-surface prune (SY-98 tail, 2026-12-16): the
                # CURRENT profile's records on surfaces it declared retired
                # converge away at the persist point — records ONLY (no
                # file is ever touched), so old homes keep their bytes and
                # shared homes stay the shelf owner's territory. The prune
                # participates in the no-op decision below: a prune of N>0
                # records is a real registry change and saves; a converged
                # registry (second run) prunes 0 and stays a no-op.
                self._prune_retired_surfaces(ownership, outcome)
                # The no-op doctrine (MUST-4, 2026-12-03): a run that
                # swapped nothing, removed nothing, wrote no marker block
                # and adopted no state change must not touch the lock or
                # the registry — a rewrite with fresh timestamps made
                # every state digest diverge across a second boundary.
                # The lock build still runs first: it is the SHELF-STALE
                # detector (observed-vs-registered consumed digests) and
                # its verdict participates in the decision.
                state_mutated = (
                    any(not committed for (_d, _b, _dg, committed) in done)
                    or bool(removed_journal)
                    or bool(marker_journal)
                )
                data = self._build_lock_data(
                    plan,
                    outcome,
                    state_ctx=ctx,
                    previous_release=previous_release,
                    previous_lock_digest=previous_lock_digest,
                    repo_sha=repo_sha,
                    release_tag=release_tag,
                )
                lock_path = self.state_root / self.profile.name / "gcw.lock"
                if (
                    state_mutated
                    or ownership.render_bytes() != registry_snapshot
                    or not self._lock_content_matches(lock_path, data)
                ):
                    ownership.save()  # F-02 record order: registry FIRST...
                    self._write_lock(lock_path, data)  # ...lock LAST
            except BaseException:
                self._restore_markers(marker_journal)
                self._restore_removals(removed_journal, outcome)
                self._rollback(done, outcome)
                self._restore_registry(registry_path, registry_snapshot)
                raise
            # commit point passed: removal backups may be reaped
            for removal, backup in removed_journal:
                if backup is not None:
                    atomic.prune_backups(removal.target_dir, removal.label, keep=0)
        for w in ctx.warnings:
            outcome.warnings.append(w)
        for w in index.warnings:
            outcome.warnings.append(w)
        outcome.lock_path = self.state_root / self.profile.name / "gcw.lock"
        outcome.lock_bytes = outcome.lock_path.read_bytes() if outcome.lock_path.exists() else None
        return outcome

    def index(self) -> SourceIndex:
        from installer.index import build_index

        return build_index(self.source_root)

    # -- pipeline steps ------------------------------------------------------

    def _preview(
        self,
        plan: list[PlanStep],
        outcome: InstallOutcome,
        ownership: Ownership | None = None,
        *,
        adopt_root: bool = False,
    ) -> None:
        consumed: dict = {}
        if ownership is not None:
            # Profile-driven plan-stage consumption (Г-4): run begin_run so
            # the profile computes its dynamic exclusion state (pure work:
            # no targets are touched), then mark the plan-intersected
            # consumed names in the preview.
            ctx = RunContext(
                index=self.index(),
                source_root=self.source_root,
                repo_canonical=self.repo_canonical,
            )
            ctx.state["ownership"] = ownership
            patch = self.profile.patch_sources(self.source_root, self.repo_canonical)
            with patch:
                self.profile.begin_run(ctx, self.targets)
                # D-MH1 G1 (contract §3): the dry run executes the SAME
                # root-collision preflight, read-only — a verdict refuses
                # the dry run too (non-zero exit at the CLI). The render
                # stays INSIDE the patch context (the translations align
                # to the source root here, same as a mutating run). With
                # --adopt-root the would-be adoptions are REPORTED; the
                # records live only in this in-memory object (a preview
                # never saves), so the report says what the mutating run
                # WOULD adopt.
                finals = self._render_expected_finals(plan, ctx)
                # install-claims: the same explicit load + pass-through as
                # a mutating run — the dry run reports the identical
                # would-apply claims set (contract §3.6); a defective
                # manifest refuses the dry run too.
                claims = claims_mod.load_claims_for_gate()
                gate = root_gate.run_preflight(
                    profile_name=self.profile.name,
                    targets=self.targets,
                    target_dirs=self.profile.target_dirs(self.targets),
                    ownership=ownership,
                    finals=finals,
                    adopt_root=adopt_root,
                    claims=claims,
                )
                outcome.adopted_root.extend(gate.adopted)
                outcome.claims_applied.extend(gate.claims_applied)
                outcome.warnings.extend(gate.claims_warn)
                # F2-tail: the orphan dry-run report below consumes the
                # SAME render (keys view) — single render loop.
                expected_finals = finals.keys()
            consumed = _consumed_in_plan(ctx.state.get("consumed_foreign") or {}, plan)
        # SY-98 tail dry-run discipline: the dry run never prunes — it
        # reports the would-be prune count as a warning, the same loud
        # channel the mutating run's real prune is summarized through.
        retired = self.profile.retired_surfaces()
        if retired and ownership is not None:
            dormant = sum(
                1
                for rec in ownership.records.values()
                if rec.profile == self.profile.name and rec.surface in retired
            )
            if dormant:
                outcome.warnings.append(
                    f"SY-98 dry-run: {dormant} dormant {self.profile.name!r} record(s) "
                    f"on retired surfaces {sorted(retired)} would be pruned by a "
                    "mutating run (records only — no file is touched)"
                )
        for step in plan:
            label = step.plugin_name if step.is_plugin else f"{step.node[0]}:{step.node[1]}"
            if not step.is_plugin and step.comp_key in consumed:
                rec = consumed[step.comp_key]
                outcome.consumed_foreign.append(
                    _consumed_entry(step, rec)
                )
                continue
            outcome.installed.append(f"{label} ({step.reason}; via {step.installed_via})")
        # F2-tail dry-run: report the would-be orphan convergence without
        # mutating anything (legacy installer dry-run semantics — the
        # counted-and-reported, nothing-mutated contract).
        scope_factory = getattr(self.profile, "orphan_cleanup_scope", None)
        if ownership is not None and scope_factory is not None:
            scope = scope_factory(self.targets)
            if scope is not None and scope.dirs:
                from installer import orphans as orphans_mod
                from installer.orphans import select_orphans

                sel = select_orphans(
                    ownership,
                    profile=self.profile.name,
                    scope=scope,
                    expected_keys=expected_finals,
                    raw_paths=orphans_mod.raw_path_map(self.state_root / "ownership.json"),
                )
                outcome.warnings.extend(sel.drift)
                for rec in sel.phantoms:
                    outcome.orphans.append(
                        f"planned stale record prune: {rec.kind}:{rec.id} ({rec.path})"
                    )
                for rec in sel.orphans:
                    outcome.orphans.append(
                        f"planned orphan removal: {rec.kind}:{rec.id} -> {rec.path}"
                    )

    def _sweep_stages(self, ctx: RunContext) -> None:
        for d in self.profile.target_dirs(self.targets):
            atomic.sweep_dead_stages(d)

    def _render_expected_finals(self, plan: list[PlanStep], ctx: RunContext) -> dict[str, str]:
        """Resolved final paths this run's plan renders -> planned digests.

        The scratch RunContext keeps ctx.report free of duplicate skip
        lines — the caller renders again (render is deterministic; the
        only side effects it has are appends to its own ctx lists).

        D-MH1 G1 (contract §3, Stage 2 «emitted»): the root-collision
        preflight consumes the planned digests for the payload-equality
        ordering (a foreign record equal to THIS run's planned bytes is
        the Г-1 foreign-equal no-op, not a collision). The orphan
        convergence (F2-tail) shares this renderer: its expected-key set
        is ``keys()`` of this mapping.

        The F2-tail orphan convergence (fbbae952) shares this render:
        its expected-key set is ``keys()`` of this mapping — one render
        loop per run (resolved at the 0.55.0 landing merge, 17.12).
        """
        scratch = RunContext(
            index=ctx.index,
            source_root=ctx.source_root,
            repo_canonical=ctx.repo_canonical,
        )
        scratch.state = ctx.state  # name_registry etc. (read-only here)
        finals: dict[str, str] = {}
        for step in plan:
            if step.is_plugin:
                renders = self.profile.render_plugin(step, self.targets, scratch)
            else:
                comp = ctx.index.component(*step.comp_key)
                if comp is None:
                    raise InstallerError(
                        SPEC_FIELD, f"plan step {step.node} vanished from the index"
                    )
                if comp.kind == "rule":
                    continue  # not deployed as files; rides the AGENTS.md block
                renders = self.profile.render_component(step, self.targets, scratch)
            for deployment in renders:
                if deployment.is_dir:
                    digest = tree_digest(deployment.files)
                else:
                    digest = file_digest(next(iter(deployment.files.values())))
                finals[resolve_key(deployment.final)] = digest
        return finals

    def _prune_retired_surfaces(self, ownership: Ownership, outcome: InstallOutcome) -> None:
        """SY-98 tail: converge the current profile's retired-surface
        records (Ownership.prune_retired) and report each pruned record.
        Deliberately placed at the registry persist point (Phase 2), not
        beside the plan-phase flows: it is a state-only mutation with no
        deployment semantics, and its effect lands through the regular
        commit-stage save (snapshot restore covers the failure path)."""
        retired = self.profile.retired_surfaces()
        if not retired:
            return
        doomed = sorted(
            (
                rec
                for rec in ownership.records.values()
                if rec.profile == self.profile.name and rec.surface in retired
            ),
            key=lambda r: r.path,
        )
        if not doomed:
            return
        ownership.prune_retired(self.profile.name, retired)
        for rec in doomed:
            outcome.pruned_retired.append(
                f"{rec.kind}:{rec.id} -> {rec.path} (surface {rec.surface}; "
                "record only — file untouched)"
            )
    # -- orphan convergence (F2-tail) ----------------------------------------

    def _cleanup_orphans(
        self,
        expected_finals: set[str],
        ownership: Ownership,
        outcome: InstallOutcome,
        removed_journal: list[tuple[PlannedRemoval, Path | None]],
    ) -> None:
        """Phase 0.5 — orphan convergence (F2-tail; installer/orphans.py).

        Scoped by the profile's optional orphan_cleanup_scope(); profiles
        without the method (copilot, pi) converge nothing — behavior
        unchanged. Orphan removals reuse the §7 PlannedRemoval mechanics
        (bytes survive in .gcw-backup until the commit point; the batch
        rollback restores them via _restore_removals)."""
        from installer import orphans as orphans_mod
        from installer.orphans import select_orphans

        scope_factory = getattr(self.profile, "orphan_cleanup_scope", None)
        if scope_factory is None:
            return
        scope = scope_factory(self.targets)
        if scope is None or not scope.dirs:
            return
        sel = select_orphans(
            ownership,
            profile=self.profile.name,
            scope=scope,
            expected_keys=expected_finals,
            raw_paths=orphans_mod.raw_path_map(self.state_root / "ownership.json"),
        )
        outcome.warnings.extend(sel.drift)
        for rec in sel.phantoms:
            ownership.drop(rec.path)  # tombstoned; the commit-stage save persists it
            outcome.orphans.append(f"stale record pruned: {rec.kind}:{rec.id} ({rec.path})")
        for rec in sel.orphans:
            final = Path(rec.path)
            target_dir = self._scope_dir_of(final, scope)
            removal = PlannedRemoval(
                final=final,
                target_dir=target_dir,
                is_dir=final.is_dir() and not final.is_symlink(),
                label=f"{rec.kind}-{rec.id}",
                kind=rec.kind,
                comp_id=rec.id,
            )
            trusted = atomic.TrustedRoot.resolve(target_dir)
            atomic.guard_final_path(final)
            atomic.gate_ancestor_chain(trusted, final)
            backup = atomic.backup_final(final, target_dir, removal.label)
            ownership.drop(final)  # tombstoned (merge-safe, P2-6)
            removed_journal.append((removal, backup))
            outcome.orphans.append(f"removed orphan: {rec.kind}:{rec.id} -> {final}")

    def _scope_dir_of(self, final: Path, scope: "object") -> Path:
        """The raw scope dir containing `final` (selection guarantees one;
        a miss here is a selection/scope divergence — fail closed)."""
        key = resolve_key(final)
        for raw_dir, _surface in scope.dirs:  # type: ignore[attr-defined]
            prefix = resolve_key(raw_dir)
            if key == prefix or key.startswith(prefix + os.sep):
                return raw_dir
        raise InstallerError(
            "ORPHAN-SCOPE",
            f"orphan {final} matched no declared cleanup scope dir — refusing",
        )

    def _install_component_step(
        self,
        step: PlanStep,
        ownership: Ownership,
        outcome: InstallOutcome,
        done: list,
        ctx: RunContext,
    ) -> None:
        comp = ctx.index.component(*step.comp_key)
        if comp is None:
            raise InstallerError(SPEC_FIELD, f"plan step {step.node} vanished from the index")
        label = f"{comp.kind}-{comp.id}"
        _revalidate_id_version(comp.kind, comp.id, comp.version)
        for dep in comp.deps:
            dep_kind, dep_id = _dep_partition(dep)
            _revalidate_id_version(dep_kind, dep_id, None)
        if comp.kind == "rule":
            # Rules are not deployed as files; the canon digest rides in the
            # AGENTS.md marker block (profiles' post_install) and the lock.
            outcome.installed.append(f"{comp.kind}:{comp.id}")
            return
        self._cache_gate(comp, outcome, ctx)
        deployments = self.profile.render_component(step, self.targets, ctx)
        if not deployments:
            # E/Г-4 skip-with-consumption: the profile rendered nothing for
            # a plan step whose name is foreign-owned on the shared shelf —
            # report the consumption (the entry rides to the lock section).
            consumed = _consumed_in_plan(ctx.state.get("consumed_foreign") or {}, [step])
            if step.comp_key in consumed:
                outcome.consumed_foreign.append(_consumed_entry(step, consumed[step.comp_key]))
        for deployment in deployments:
            self._deploy(deployment, ownership, outcome, done, step, comp)

    def _install_plugin_step(
        self,
        step: PlanStep,
        ownership: Ownership,
        outcome: InstallOutcome,
        done: list,
        ctx: RunContext,
    ) -> None:
        for deployment in self.profile.render_plugin(step, self.targets, ctx):
            self._deploy_plugin_registry(deployment, ownership, outcome, done, step)

    def _cache_gate(self, comp, outcome: InstallOutcome, ctx: RunContext | None = None) -> None:
        """§5 cache contour: fetch-side digest at store, restore-side
        digest on every install. The cache is never trusted by itself:
        a poisoned entry is purged and re-fetched from the source
        (double digest discipline). Rules carry no artifacts; plugin
        manifests are re-read from source (aggregators, not artifacts).

        Ф3: the provenance line names the byte source — `git:<sha>` on
        the dev channel, `release:<tag>` for release-contour installs
        (ctx.state['release_tag'], set by installer.release)."""
        from installer.cache import Cache

        cache = Cache(self.state_root)
        version = comp.version or "0.0.0"
        if cache.has(kind=comp.kind, comp_id=comp.id, version=version, digest=comp.digest):
            try:
                cache.restore(kind=comp.kind, comp_id=comp.id, version=version, digest=comp.digest)
                return
            except InstallerError as e:
                if e.code != DIGEST_MISMATCH:
                    raise
                outcome.warnings.append(
                    f"cache poisoned for {comp.kind}:{comp.id}@{version} — purged, "
                    "re-fetching from the source (§5 restore digest arbitration)"
                )
                cache.purge(kind=comp.kind, comp_id=comp.id, version=version, digest=comp.digest)
        release_tag = (ctx.state.get("release_tag") if ctx is not None else None) or None
        fetched_from = (
            f"release:{release_tag}" if release_tag else f"git:{self._repo_sha() or 'tree'}"
        )
        cache.store(
            kind=comp.kind,
            comp_id=comp.id,
            version=version,
            digest=comp.digest,
            files=comp.files,
            fetched_from=fetched_from,
        )

    def _remove_entry(
        self,
        removal: PlannedRemoval,
        ownership: Ownership,
        outcome: InstallOutcome,
        journal: list[tuple[PlannedRemoval, Path | None]],
    ) -> None:
        """Phase 0 of rollback: remove an OWN entry; bytes survive in the
        backup until the commit point; a foreign path is refused (Г-1)."""
        ownership.check(removal.final, "<removal>", self.profile.name)  # foreign+unequal -> refuse
        trusted = atomic.TrustedRoot.resolve(removal.target_dir)
        atomic.guard_final_path(removal.final)
        atomic.gate_ancestor_chain(trusted, removal.final)
        backup = atomic.backup_final(removal.final, removal.target_dir, removal.label)
        ownership.drop(removal.final)  # tombstoned for this run (merge-safe)
        journal.append((removal, backup))
        outcome.removed.append(f"{removal.kind}:{removal.comp_id} -> {removal.final}")

    def _restore_removals(
        self, journal: list[tuple[PlannedRemoval, Path | None]], outcome: InstallOutcome
    ) -> None:
        """Batch failure: undo removals in reverse order."""
        for removal, backup in reversed(journal):
            if backup is not None:
                atomic.restore_backup(backup, removal.final, removal.target_dir)
            outcome.rolled_back.append(f"removal undone: {removal.final}")

    def _deploy(
        self,
        deployment: Deployment,
        ownership: Ownership,
        outcome: InstallOutcome,
        done: list,
        step: PlanStep,
        comp,
    ) -> None:
        label = deployment.label
        # Digest of the DEPLOYED form: raw file sha256 for single-file
        # components, order-stable tree digest for dir components — the
        # same formulas digest_of_path() uses at arbitration time (F-02).
        if deployment.is_dir:
            digest = tree_digest(deployment.files)
        else:
            digest = file_digest(next(iter(deployment.files.values())))
        verdict = ownership.check(deployment.final, digest, self.profile.name)
        if verdict == "foreign-equal":
            outcome.skipped_foreign.append(
                f"{deployment.final} (bytes equal to {comp.kind}:{comp.id} of another profile)"
            )
            return
        rec = ownership.records.get(resolve_key(deployment.final))  # P2-1: normalized key
        if (
            rec is not None
            and rec.profile == self.profile.name
            and rec.digest == digest
            and not deployment.final.is_symlink()
            and deployment.final.exists()
            and atomic.digest_of_path(deployment.final) == digest
        ):
            # Own record + own bytes already carry the planned digest:
            # no churn on disk (the no-churn doctrine), the record is
            # refreshed in memory only (provenance may have changed) —
            # refresh() keeps the original installed_at stamp so a
            # no-change run leaves the registry bytes untouched (MUST-4).
            # The exists() guard: a stale record over MISSING bytes (the
            # bytes were cleaned outside the engine) is NOT no-churn —
            # digest_of_path would crash the whole install with
            # FileNotFoundError; the normal deploy below rewrites the
            # file and the record converges.
            ownership.refresh(
                deployment.final,
                profile=self.profile.name,
                surface=deployment.surface,
                kind=comp.kind,
                comp_id=comp.id,
                digest=digest,
                installed_via=step.installed_via,
            )
            outcome.skipped_no_churn.append(f"{label} (own bytes already in place)")
            done.append((deployment, None, digest, True))
            return
        arbitration = atomic.arbitrate(
            deployment.final, deployment.target_dir, label, digest
        )
        if arbitration == "committed":
            # Record-completion shortcut (F-02): the planned bytes are
            # already in place. Only the in-memory record is adopted —
            # the single registry save happens in the commit stage.
            ownership.refresh(
                deployment.final,
                profile=self.profile.name,
                surface=deployment.surface,
                kind=comp.kind,
                comp_id=comp.id,
                digest=digest,
                installed_via=step.installed_via,
            )
            outcome.recovered.append(f"{label} (final already carries the planned digest)")
            done.append((deployment, None, digest, True))
            return
        if arbitration == "restore":
            outcome.recovered.append(f"{label} (restored from .gcw-backup)")
        trusted = atomic.TrustedRoot.resolve(deployment.target_dir)
        if deployment.is_dir:
            stage = atomic.new_stage_dir(deployment.target_dir)
            atomic.materialize_stage(stage, deployment.files)
            atomic.verify_stage(stage, deployment.files)
        else:
            # Single-file component: the stage IS the file (renaming a
            # stage DIR onto a file path would nest it).
            (name, data), = deployment.files.items()
            assert name == deployment.final.name, "single-file deployment must carry its own name"
            stage = atomic.new_stage_file(deployment.target_dir)
            atomic.fsync_write(stage, data)
            atomic.verify_stage_file(stage, data)
        atomic.guard_final_path(deployment.final)
        atomic.gate_ancestor_chain(trusted, deployment.final)
        # F-14 mode policy: capture the previous tree's modes NOW — after
        # the backup rename they are gone. Existing entries keep their
        # mode, new entries get 0644/0755.
        old_modes = _capture_modes(deployment.final, deployment.is_dir)
        backup = atomic.backup_final(deployment.final, deployment.target_dir, label)
        atomic.swap(stage, deployment.final, deployment.target_dir)
        _apply_modes(deployment, old_modes)
        # Record order (F-02): the ownership registry is saved FIRST in
        # the commit stage, the lock LAST — a crash in between leaves
        # "deployed + owned, lock stale", which digest arbitration
        # heals on the next run.
        ownership.adopt(
            deployment.final,
            profile=self.profile.name,
            surface=deployment.surface,
            kind=comp.kind,
            comp_id=comp.id,
            digest=digest,
            installed_via=step.installed_via,
        )
        atomic.prune_backups(deployment.target_dir, label, keep=1)
        outcome.installed.append(f"{comp.kind}:{comp.id} -> {deployment.final}")
        done.append((deployment, backup, digest, False))

    def _deploy_plugin_registry(
        self,
        deployment: Deployment,
        ownership: Ownership,
        outcome: InstallOutcome,
        done: list,
        step: PlanStep,
    ) -> None:
        label = deployment.label
        if deployment.is_dir:
            digest = tree_digest(deployment.files)
        else:
            digest = file_digest(next(iter(deployment.files.values())))
        verdict = ownership.check(deployment.final, digest, self.profile.name)
        if verdict == "foreign-equal":
            outcome.skipped_foreign.append(str(deployment.final))
            return
        rec = ownership.records.get(resolve_key(deployment.final))  # P2-1: normalized key
        if (
            rec is not None
            and rec.profile == self.profile.name
            and rec.digest == digest
            and not deployment.final.is_symlink()
            and deployment.final.exists()
            and atomic.digest_of_path(deployment.final) == digest
        ):
            # No-churn (see _deploy; the exists() guard covers the stale
            # record over MISSING bytes case): stamp-preserving refresh,
            # never a re-stamped adopt (MUST-4 no-op doctrine).
            ownership.refresh(
                deployment.final,
                profile=self.profile.name,
                surface=deployment.surface,
                kind="plugin",
                comp_id=step.plugin_name,
                digest=digest,
                installed_via=step.installed_via,
            )
            outcome.skipped_no_churn.append(f"{label} (own bytes already in place)")
            done.append((deployment, None, digest, True))
            return
        trusted = atomic.TrustedRoot.resolve(deployment.target_dir)
        if deployment.is_dir:
            stage = atomic.new_stage_dir(deployment.target_dir)
            atomic.materialize_stage(stage, deployment.files)
            atomic.verify_stage(stage, deployment.files)
        else:
            (name, data), = deployment.files.items()
            stage = atomic.new_stage_file(deployment.target_dir)
            atomic.fsync_write(stage, data)
            atomic.verify_stage_file(stage, data)
        atomic.guard_final_path(deployment.final)
        atomic.gate_ancestor_chain(trusted, deployment.final)
        old_modes = _capture_modes(deployment.final, deployment.is_dir)
        backup = atomic.backup_final(deployment.final, deployment.target_dir, label)
        atomic.swap(stage, deployment.final, deployment.target_dir)
        _apply_modes(deployment, old_modes)
        ownership.adopt(
            deployment.final,
            profile=self.profile.name,
            surface=deployment.surface,
            kind="plugin",
            comp_id=step.plugin_name,
            digest=digest,
            installed_via=step.installed_via,
        )
        atomic.prune_backups(deployment.target_dir, label, keep=1)
        outcome.installed.append(f"plugin:{step.plugin_name} -> {deployment.final}")
        done.append((deployment, backup, digest, False))

    def _write_marker(
        self,
        mw: MarkerWrite,
        ownership: Ownership,
        outcome: InstallOutcome,
        journal: list[tuple[Path, bytes | None]],
    ) -> None:
        # CWE-367 gate, same class as deployments: the final path must
        # not be a symlink and its ancestor chain must still match the
        # pre-resolved trusted root at write time (F-04).
        trusted = atomic.TrustedRoot.resolve(mw.trusted_root or mw.path.parent)
        atomic.guard_final_path(mw.path)
        atomic.gate_ancestor_chain(trusted, mw.path)
        prior = mw.path.read_bytes() if mw.path.exists() else None
        changed = write_marked_block(
            mw.path, mw.block, marker_begin=mw.marker_begin, marker_end=mw.marker_end
        )
        if changed:
            journal.append((mw.path, prior))
            outcome.installed.append(f"marker-block -> {mw.path}")
        else:
            outcome.installed.append(f"marker-block (no-churn) {mw.path}")

    def _build_lock_data(
        self,
        plan: list[PlanStep],
        outcome: InstallOutcome,
        *,
        state_ctx: RunContext,
        previous_release: str | None = None,
        previous_lock_digest: str | None = None,
        repo_sha: str | None = None,
        release_tag: str | None = None,
    ) -> LockData:
        """Build the run's LockData without writing anything.

        Split out of the former _record_lock for the no-op doctrine
        (MUST-4, 2026-12-03): the caller decides — by comparing this
        content against the current lock — whether anything needs to be
        written at all. Timestamps are PRESERVED from the current lock
        for records whose content is unchanged (same digest/version/
        provenance): a re-record of an unchanged state must not re-stamp
        installed_at/consumed_at, or the rendered lock bytes drift on
        every run while describing the same state. The consumed-foreign
        pass (with its SHELF-STALE detection) runs UNCONDITIONALLY — it
        is the Г-6 observed-digest check, and a drift participates in
        the write decision (a re-pinned observation is a real change).
        """
        state_dir = self.state_root / self.profile.name
        data = LockData(
            profile=self.profile.name,
            repo_sha=self._repo_sha() if repo_sha is None else repo_sha,
        )
        if release_tag is not None:
            # Ф3 release channel: the lock names the release epoch it
            # describes (the rollback zip leg keys off this pointer;
            # schemas/digest-manifest-v1.md §7). repo_sha arrives from
            # the release contour as manifest.repo_commit.
            data.channel = "release"
            data.release = release_tag
        lock_path = state_dir / "gcw.lock"
        if previous_lock_digest is not None:
            # §7: the caller (rollback) names the replaced lock explicitly.
            data.previous_lock_digest = previous_lock_digest or None
        else:
            data.previous_lock_digest = lock.file_lock_digest(lock_path)
        data.previous_release = previous_release  # F3: release pointers arrive with the channel
        # The current lock's records, for stamp preservation (unchanged
        # content keeps its original installed_at/consumed_at).
        try:
            current = lock.load(lock_path)
        except (lock.LockParseError, OSError):
            current = None
        cur_comps = current.component_map() if current else {}
        cur_plugins = current.plugin_map() if current else {}
        cur_consumed = {
            (c.kind, c.id): c for c in current.consumed_foreign
        } if current else {}

        comp_steps = [s for s in plan if not s.is_plugin]
        by_key = {s.comp_key: s for s in comp_steps}
        for step in comp_steps:
            comp = state_ctx.index.component(*step.comp_key)
            prev = cur_comps.get((comp.kind, comp.id))
            stamp_equal = (
                prev is not None
                and prev.digest == comp.digest
                and prev.version == comp.version
                and prev.source_path == comp.source_path
                and list(prev.deps) == list(comp.deps)
                and prev.installed_via == step.installed_via
            )
            data.components.append(
                LockComponent(
                    id=comp.id,
                    kind=comp.kind,
                    version=comp.version,
                    digest=comp.digest,
                    source_path=comp.source_path,
                    deps=list(comp.deps),
                    installed_at=prev.installed_at if stamp_equal else _utc_now(),
                    installed_via=step.installed_via,
                )
            )
        # Г-2: includes_resolved must match components[] of THIS lock by digest.
        for step in plan:
            if not step.is_plugin:
                continue
            plugin = state_ctx.index.plugins[step.plugin_name]
            resolved: list[str] = []
            for kind, ids in plugin.members.items():
                for comp_id in ids:
                    ref = (kind, comp_id)
                    if ref not in by_key:
                        raise InstallerError(
                            DIGEST_MISMATCH,
                            f"Г-2: plugin {plugin.name} member {kind}:{comp_id} "
                            "missing from the same lock's components[]",
                        )
                    resolved.append(f"{kind}:{comp_id}")
            resolved = sorted(resolved)
            prev = cur_plugins.get(plugin.name)
            stamp_equal = (
                prev is not None
                and prev.digest == plugin.digest
                and prev.version == plugin.version
                and prev.includes_resolved == resolved
            )
            data.plugins.append(
                LockPlugin(
                    id=plugin.name,
                    version=plugin.version,
                    digest=plugin.digest,
                    includes_resolved=resolved,
                    installed_at=prev.installed_at if stamp_equal else _utc_now(),
                )
            )
        # E/Г-4 consumed-foreign manifest: what this profile consumes from
        # the shared shelf without owning (bookkeeping for uninstall
        # semantics, reports, and the Г-6 digest verification slice).
        # Cutover finding B (2026-11-24): the record pins the OBSERVED
        # shelf bytes — digest_of_path of the actual file at consumption
        # time — never the ownership registry's recorded digest. A stale
        # registry (e.g. the 18.11 legacy pi redeploy rewrote shelf bytes
        # outside the engine while the registry kept the 17.11 digests)
        # must not bake into the Г-6 pin; the divergence is reported as a
        # loud SHELF-STALE warning instead (post-SY-98 wording: retired-
        # surface residue, auto-pruned by the next zcode-profile install —
        # running an install is no longer a shelf resync).
        # Г-1 semantics untouched: pi still writes nothing to the shared
        # shelf — this only changes WHICH digest the consumption pins.
        consumed = _consumed_in_plan(state_ctx.state.get("consumed_foreign") or {}, plan)
        for comp_key in sorted(consumed):
            rec = consumed[comp_key]
            observed = _observed_shelf_digest(rec)
            if observed != rec.digest:
                outcome.warnings.append(
                    f"{SHELF_STALE}: shared-shelf {comp_key[0]}:{comp_key[1]} "
                    f"observed {observed} but the ownership registry pins {rec.digest} "
                    f"({rec.path}) — the registry record is stale (off-engine shelf "
                    "write, or retired-surface residue: since SY-98 the zcode profile "
                    "no longer deploys the mirror); consumption pinned the OBSERVED "
                    "bytes; the stale record is pruned automatically by the next "
                    "zcode-profile install (records only — running an install is no "
                    "longer a shelf resync)"
                )
            prev = cur_consumed.get(comp_key)
            stamp_equal = (
                prev is not None
                and prev.digest == observed
                and prev.owner == rec.profile
                and prev.owner_surface == rec.surface
            )
            data.consumed_foreign.append(
                LockConsumedForeign(
                    id=comp_key[1],
                    kind=comp_key[0],
                    digest=observed,
                    owner=rec.profile,
                    owner_surface=rec.surface,
                    consumed_at=prev.consumed_at if stamp_equal else _utc_now(),
                )
            )
        return data

    def _lock_content_matches(self, lock_path: Path, data: LockData) -> bool:
        """True when `data` describes the SAME state the current lock file
        already records (no-op doctrine): profile, channel/epoch/source,
        and every component/plugin/consumed record by content. The
        rollback pointer (previous_lock_digest) and generated_at are
        deliberately NOT compared — they are bookkeeping that rotates on
        a real re-record, never a state change by itself."""
        try:
            current = lock.load(lock_path)
        except (lock.LockParseError, OSError):
            return False

        def comps(d: LockData) -> dict:
            return {
                (c.kind, c.id): (
                    c.version, c.digest, c.source_path, tuple(c.deps), c.installed_via,
                )
                for c in d.components
            }

        def plugs(d: LockData) -> dict:
            return {
                p.id: (p.version, p.digest, tuple(sorted(p.includes_resolved)))
                for p in d.plugins
            }

        def cons(d: LockData) -> set:
            return {
                (c.kind, c.id, c.digest, c.owner, c.owner_surface)
                for c in d.consumed_foreign
            }

        return (
            data.profile,
            data.channel,
            data.release,
            data.repo_sha,
            data.previous_release,
            comps(data),
            plugs(data),
            cons(data),
        ) == (
            current.profile,
            current.channel,
            current.release,
            current.repo_sha,
            current.previous_release,
            comps(current),
            plugs(current),
            cons(current),
        )

    def _write_lock(self, lock_path: Path, data: LockData) -> None:
        """Commit stage, leg 2 (F-02 record order: registry FIRST, lock
        LAST): archive the replaced lock (§7), then the atomic write."""
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        LockData.archive(data, lock_path.parent)  # §7: archive the previous lock first
        atomic.write_file_atomic(lock_path, data.render().encode("utf-8"))

    def _repo_sha(self) -> str:
        import subprocess

        try:
            proc = subprocess.run(
                ["git", "-C", str(self.source_root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return proc.stdout.strip() if proc.returncode == 0 else ""

    def _snapshot_registry(self, registry_path: Path) -> bytes | None:
        """Pre-run registry bytes for the rollback journal (P2 commit-stage)."""
        try:
            return registry_path.read_bytes()
        except FileNotFoundError:
            return None

    def _restore_registry(self, registry_path: Path, snapshot: bytes | None) -> None:
        """Undo every registry save the failed run made."""
        if snapshot is None:
            registry_path.unlink(missing_ok=True)
        else:
            atomic.write_file_atomic(registry_path, snapshot)
        try:
            atomic.fsync_dir(registry_path.parent)
        except OSError:
            pass

    def _restore_markers(self, journal: list[tuple[Path, bytes | None]]) -> None:
        """Undo journaled marker writes, reverse order (§4.2 commit stage)."""
        for path, prior in reversed(journal):
            if prior is None:
                atomic.remove_path(path)
            else:
                write_marked_block_bytes(path, prior)
            try:
                atomic.fsync_dir(path.parent)
            except OSError:
                pass

    def _rollback(self, done: list, outcome: InstallOutcome) -> None:
        """Batch semantics: already-swapped deployments return to their
        PREVIOUS state, reverse order. A backup restores it; a None backup
        means first-generation install (previous state = absent) -> the
        deployed entry is removed. Committed shortcut entries are skipped:
        their `final` predates this run (or is the crashed run's finished
        swap) — the bytes stay, and the registry snapshot restore returns
        ownership to the pre-run state for the next run's arbitration."""
        for deployment, backup, _digest, committed in reversed(done):
            if committed:
                continue
            if backup is not None:
                atomic.restore_backup(backup, deployment.final, deployment.target_dir)
            else:
                atomic.remove_path(deployment.final)
                atomic.fsync_dir(deployment.target_dir)
            outcome.rolled_back.append(str(deployment.final))


def _capture_modes(final: Path, is_dir: bool) -> dict[str, int]:
    """F-14: the previous tree's modes, keyed by rel-under-final."""
    modes: dict[str, int] = {}
    if is_dir:
        if final.is_dir() and not final.is_symlink():
            modes[""] = final.stat().st_mode & 0o7777
            for p in final.rglob("*"):
                try:
                    modes[p.relative_to(final).as_posix()] = p.stat().st_mode & 0o7777
                except OSError:
                    continue  # raced deletion: the entry is going away anyway
    elif final.exists() and not final.is_dir():
        modes[""] = final.stat().st_mode & 0o7777
    return modes


def _apply_modes(deployment: Deployment, old_modes: dict[str, int]) -> None:
    """F-14 after the swap: preserved modes win, new entries 0644/0755."""
    if deployment.is_dir:
        for p in sorted(deployment.final.rglob("*")):
            rel = p.relative_to(deployment.final).as_posix()
            default = atomic.DIR_MODE if p.is_dir() else atomic.FILE_MODE
            p.chmod(old_modes.get(rel, default))
        deployment.final.chmod(old_modes.get("", atomic.DIR_MODE))
    else:
        deployment.final.chmod(old_modes.get("", atomic.FILE_MODE))


def _utc_now() -> str:
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _dep_partition(dep: str) -> tuple[str, str]:
    kind, _, dep_id = dep.partition(":")
    return kind, dep_id


def _consumed_in_plan(consumed: dict, plan: list[PlanStep]) -> dict:
    """Intersect the profile's consumed-foreign state (name -> ownership
    record) with the plan steps (E/Г-4): only plan names this run
    deliberately did NOT write are consumed-foreign entries."""
    out: dict = {}
    for step in plan:
        if step.is_plugin:
            continue
        rec = consumed.get(step.node[1])
        if rec is not None and step.node[0] == "skill":
            out[step.comp_key] = rec
    return out


def _consumed_entry(step: PlanStep, rec) -> str:
    return (
        f"skill:{step.node[1]} <- {rec.path} "
        f"(owned by {rec.profile}, surface {rec.surface}; "
        "skip-with-consumption, archcom 24.11 verdict E / Г-4)"
    )


def _observed_shelf_digest(rec) -> str:
    """The digest of the shelf bytes AS THEY ARE at consumption time
    (cutover finding B, 2026-11-24): the Г-6 pin is a promise about the
    bytes actually consumed, so it is computed from the deployed path,
    not quoted from the (possibly stale) ownership-registry record.

    A vanished consumption source refuses the run fail-closed
    (SHELF-SOURCE): silently skipping would leave the machine without
    the skill at all — the name is excluded from this profile's
    write-set, so nothing else would deploy it."""
    path = Path(rec.path)
    if not path.exists():
        raise InstallerError(
            SHELF_SOURCE,
            f"consumed-foreign {rec.kind}:{rec.id} source vanished from the shelf "
            f"({path}) — the ownership registry still lists it, but there are no "
            "bytes to consume; refusing to guess (Г-4, fail-closed). Post-SY-98 "
            "this is retired-surface residue: the stale record is pruned by the "
            "next zcode-profile install (records only), after which pi no longer "
            "excludes the name and deploys its own form (self-heal) — an install "
            "is no longer a shelf resync",
        )
    return atomic.digest_of_path(path)
