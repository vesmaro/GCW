"""Maintenance modes (design §6): update (delta + А-4) and rollback (§7).

UPDATE — base = the current profile lock (§6 mode table):
    re-resolve the INSTALLED set (plugins first, then standalone
    components; resolver.resolve_many), delta = components/plugins whose
    digest differs from the lock; the install itself runs over the full
    merged plan with the engine's own-bytes no-churn skip — unchanged
    components are reported, never rewritten. The report renders the
    NAMES of changed CR-ids (А-4: diff of canon/registry.md); bare
    hashes only with --verbose.

ROLLBACK — design §7 (Ф3 byte sources):
    target = the lock named by the current lock's rollback pointer
    (--previous), an explicit archive selector (--to: gcw.lock.<ts>
    name or sha256 prefix from <state>/<profile>/locks/), or a release
    epoch (--to release@<tag>, Ф3). Per component, every byte leg is
    digest-verified against the target lock's pins (fetch-side
    discipline §5) and tried in availability order:

    1. cache (restore-side digest; poisoned entries purge and fall
       through — self-heal);
    2. the release zip of the target epoch (Ф3; locks of the manifest
       era carry `release: <tag>`): the cached release slot, else the
       release object fetched + zip-digest-verified against the digest
       manifest (schemas/digest-manifest-v1.md §7); per-component bytes
       flow into the cache with provenance `release:<tag>`;
    3. the current working tree when its bytes hash to the pinned
       digest (a2 — equal digest, identical bytes);
    4. the repo history at the target's pinned repo_sha — the Ф2
       interim, now the documented FALLBACK for pre-Ф3 epochs (the
       manifest epoch starts with the first asset release; §7 of the
       digest-manifest spec).

    `rollback --to release@<tag>` (Ф3) takes the WHOLE snapshot from the
    release zip: fetch + verify + unpack + canon gate (Г-3 REFUSED) +
    §1.3 match against the digest manifest, a synthetic target lock from
    manifest.components[] + canon, then the STANDARD rollback pipeline
    (all gates, atomic swaps, removals along ownership records, marker
    regeneration). The new lock points back at the just-replaced lock
    (rollback is rollbackable) and names its own release epoch.

Rules caveat (С-мех): a snapshot registry carries ALL CR-ids of its
epoch, so a rolled-back lock lists every rule of the target registry —
matching the marker block, which is whole-registry by construction.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from installer.cache import Cache
from installer.engine import Engine, PlannedRemoval
from installer.errors import (
    DIGEST_MISMATCH,
    RELEASE_CHANNEL,
    InstallerError,
    RefusedError,
)
from installer.index import SourceIndex, build_index, tree_digest
from installer.lock import (
    LockComponent,
    LockData,
    LockParseError,
    file_lock_digest,
    load as load_lock,
)
from installer.plan import Seed, build_plan
from installer.resolver import resolve_many

_CR_SECTION_RE = re.compile(r"^### (CR-\d+)\s*$", re.M)


# ---------------------------------------------------------------------------
# А-4 helpers
# ---------------------------------------------------------------------------

def _cr_sections(text: str) -> dict[str, str]:
    marks = [(m.start(), m.group(1)) for m in _CR_SECTION_RE.finditer(text)]
    spans: dict[str, str] = {}
    for i, (start, cr) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        spans[cr] = text[start:end]
    return spans


def changed_cr_ids(prev_text: str, cur_text: str) -> list[str]:
    """А-4: the NAMES of changed CR-ids (added/removed/text-changed)."""
    prev, cur = _cr_sections(prev_text), _cr_sections(cur_text)
    changed = [cr for cr in sorted(set(prev) | set(cur)) if prev.get(cr) != cur.get(cr)]
    return changed


def _git_text(source_root: Path, sha: str, rel: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(source_root), "show", f"{sha}:{rel}"],
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _git_bytes(source_root: Path, sha: str, rel: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(source_root), "show", f"{sha}:{rel}"],
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise InstallerError(
            DIGEST_MISMATCH,
            f"git history fetch failed for {sha}:{rel} — "
            "the rollback byte source is unavailable (F2 interim; "
            "release assets arrive in F3)",
        )
    return proc.stdout


def _git_has_commit(source_root: Path, sha: str) -> bool:
    try:
        proc = subprocess.run(
            ["git", "-C", str(source_root), "cat-file", "-e", f"{sha}^{{commit}}"],
            capture_output=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def _git_tree_files(source_root: Path, sha: str, path: str) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(source_root), "ls-tree", "-r", "--name-only", sha, "--", path],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# reports
# ---------------------------------------------------------------------------

@dataclass
class UpdateReport:
    profile: str
    changed: list[str] = field(default_factory=list)  # "kind:id" names
    added: list[str] = field(default_factory=list)
    plugins_changed: list[str] = field(default_factory=list)
    cr_changed: list[str] = field(default_factory=list)  # А-4 names, always
    cr_changed_note: str = ""
    outcome: object = None
    verbose: bool = False

    def render(self) -> list[str]:
        lines = [f"update profile={self.profile}"]
        if not (self.changed or self.added or self.plugins_changed or self.cr_changed):
            lines.append("  no changes: the installed set matches the re-resolved sources")
            return lines
        if self.changed:
            lines.append(f"  changed ({len(self.changed)}): " + ", ".join(self.changed))
        if self.added:
            lines.append(f"  added ({len(self.added)}): " + ", ".join(self.added))
        if self.plugins_changed:
            lines.append(f"  plugins changed ({len(self.plugins_changed)}): " + ", ".join(self.plugins_changed))
        if self.cr_changed:
            lines.append(f"  rules changed (А-4, {len(self.cr_changed)}): " + ", ".join(self.cr_changed))
            if self.cr_changed_note:
                lines.append(f"    ({self.cr_changed_note})")
            if self.verbose:
                reg = getattr(self.outcome, "warnings", [])
                lines.append(f"    verbose warnings: {len(reg)}")
        if self.outcome is not None:
            lines.append(f"  {self.outcome.summary()}")
            if self.verbose and self.outcome is not None:
                for line in self.outcome.installed:
                    lines.append(f"    installed: {line}")
                for line in self.outcome.skipped_no_churn:
                    lines.append(f"    no-churn: {line}")
        return lines


@dataclass
class RollbackReport:
    profile: str
    target: str
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    from_cache: list[str] = field(default_factory=list)
    from_tree: list[str] = field(default_factory=list)
    from_git: list[str] = field(default_factory=list)
    from_release: list[str] = field(default_factory=list)  # Ф3: bytes from the release zip
    zip_leg_note: str = ""  # Ф3: why the release-zip leg was unavailable (if it was)
    self_healed: list[str] = field(default_factory=list)  # poisoned cache entries purged on the way
    outcome: object = None
    target_lock_digest: str = ""
    verbose: bool = False

    def render(self) -> list[str]:
        lines = [f"rollback profile={self.profile} target={self.target}"]
        lines.append(
            f"  delta: {len(self.changed)} changed, {len(self.removed)} removed "
            f"({len(self.from_cache)} from cache, {len(self.from_release)} from release zip, "
            f"{len(self.from_tree)} from worktree, {len(self.from_git)} from git history)"
        )
        if self.zip_leg_note:
            lines.append(f"  release-zip leg unavailable: {self.zip_leg_note}")
        if self.self_healed:
            lines.append(
                "  cache self-heal (poisoned, purged, re-sourced): "
                + ", ".join(self.self_healed)
            )
        if self.changed:
            lines.append("  changed: " + ", ".join(self.changed))
        if self.removed:
            lines.append("  removed (own, absent from target): " + ", ".join(self.removed))
        if self.outcome is not None:
            lines.append(f"  {self.outcome.summary()}")
        lines.append(f"  target lock digest: {self.target_lock_digest}")
        return lines


# ---------------------------------------------------------------------------
# update (§6)
# ---------------------------------------------------------------------------

def update(engine: Engine, *, verbose: bool = False) -> UpdateReport:
    state_dir = engine.state_root / engine.profile.name
    lock_path = state_dir / "gcw.lock"
    if not lock_path.is_file():
        raise RefusedError(
            RELEASE_CHANNEL.replace("RELEASE-CHANNEL", "LOCK-ABSENT"),
            f"no profile lock at {lock_path} — nothing installed through the engine yet, "
            "nothing to update (install first)",
        )
    prev = load_lock(lock_path)
    index = engine.index()

    # Seeds: the installed set (plugins first so member provenance wins).
    seeds: list[Seed] = [Seed.plugin(name) for name in sorted(prev.plugin_map())]
    covered: set[tuple[str, str]] = set()
    for name in prev.plugin_map():
        plugin = index.plugins.get(name)
        if plugin is None:
            continue  # surfaced by resolve_many as DEP-UNKNOWN (fail-closed)
        for kind, ids in plugin.members.items():
            covered.update((kind, i) for i in ids)
    for comp in prev.components:
        key = (comp.kind, comp.id)
        if key not in covered:
            seeds.append(Seed.component(*key))
    if not seeds:
        raise RefusedError(
            "LOCK-EMPTY",
            f"the profile lock at {lock_path} carries no components — nothing to update",
        )

    result = resolve_many(index, seeds, source_root=engine.source_root)
    prev_comps = prev.component_map()

    report = UpdateReport(profile=engine.profile.name, verbose=verbose)
    via: dict[str, str] = {}
    for step in result.plan:
        ref = f"plugin:{step.plugin_name}" if step.is_plugin else f"{step.node[0]}:{step.node[1]}"
        if step.is_plugin:
            lc = prev.plugin_map().get(step.plugin_name)
            if lc is not None:
                plugin = index.plugins[step.plugin_name]
                members = sorted(
                    f"{k}:{c}" for k, ids in plugin.members.items() for c in ids
                )
                if lc.digest != plugin.digest or sorted(lc.includes_resolved) != members:
                    report.plugins_changed.append(f"plugin:{step.plugin_name}")
            else:
                report.added.append(f"plugin:{step.plugin_name}")
        else:
            comp = index.component(*step.comp_key)
            lc = prev_comps.get(step.comp_key)
            if lc is None:
                report.added.append(comp.ref)
                via[ref] = "update"  # first install through the update op (F-10 enum)
            elif lc.digest != comp.digest:
                report.changed.append(comp.ref)
                # TODO(Ф3): installed_via is preserved verbatim here; when a
                # component's plugin membership changes (plugin:X member ->
                # standalone, or -> plugin:Y), provenance must be RECOMPUTED
                # from the new plan context, not carried over. Latent until
                # Ф3+ (membership churn is not exercised by Ф2 scenarios).
                via[ref] = lc.installed_via  # preserve provenance (F-10)
            else:
                via[ref] = lc.installed_via
    for pname, plugin in sorted(index.plugins.items()):
        ref = f"plugin:{pname}"
        if ref not in via:
            via[ref] = "standalone"
    # preserve plugin provenance from the ownership registry (not in the
    # lock): the structural attributions — bundle:<name> ([ORG-v2]/S4 enum)
    # and its legacy plugin:<name> spelling — survive maintenance.update
    # verbatim (tamper-evident installed_via, contract §3.2 rule R3).
    from installer.ownership import Ownership

    own = Ownership.load(engine.state_root / "ownership.json")
    for rec in own.records.values():
        if rec.profile == engine.profile.name and rec.kind == "plugin":
            ref = f"plugin:{rec.id}"
            if (
                rec.installed_via.startswith("plugin:")
                or rec.installed_via.startswith("bundle:")
            ) and via.get(ref) == "standalone":
                via[ref] = rec.installed_via

    # А-4: names of changed CR-ids (registry diff by pinned sha; fallback = id set)
    cur_registry = index.registry_text or ""
    prev_registry: str | None = None
    if prev.repo_sha and _git_has_commit(engine.source_root, prev.repo_sha):
        prev_registry = _git_text(engine.source_root, prev.repo_sha, "canon/registry.md")
    if prev_registry is not None:
        report.cr_changed = changed_cr_ids(prev_registry, cur_registry)
        report.cr_changed_note = f"registry diff {prev.repo_sha[:12]}..worktree"
    else:
        prev_rule_ids = {c.id for c in prev.components if c.kind == "rule"}
        cur_rule_ids = {
            cr
            for cr in _cr_sections(cur_registry)
            if _rule_active(cur_registry, cr)
        }
        report.cr_changed = sorted(prev_rule_ids.symmetric_difference(cur_rule_ids))
        report.cr_changed_note = "git history unavailable — id-set diff only"

    outcome = engine.install(
        plan=result.plan,
        seed_label="update",
        via_override=via,
    )
    report.outcome = outcome
    return report


def _rule_active(registry_text: str, cr_id: str) -> bool:
    from installer.lock import _rule_status

    status = _rule_status(registry_text, cr_id)
    return status is not None and "superseded" not in status.lower()


# ---------------------------------------------------------------------------
# rollback (§7)
# ---------------------------------------------------------------------------

_SELECTOR_RE = re.compile(r"^(sha256:[A-Fa-f0-9]{1,64}|[A-Za-z0-9._-]{1,200})$")


def find_archive(state_dir: Path, selector: str) -> Path:
    """Locate a lock archive by gcw.lock.<ts> name or sha256 (prefix).

    The selector is a NAME, never a path (review Ф2a P3): the whitelist
    admits only the archive-name alphabet or a sha256:hex form — no
    separators, so ``--to ../…`` and absolute paths are refused with a
    typed error instead of reading an arbitrary relative file."""
    if not _SELECTOR_RE.match(selector):
        raise InstallerError(
            "LOCK-SELECTOR",
            f"selector {selector!r} must be an archive name or a sha256 (prefix) — "
            "paths are not accepted (^[A-Za-z0-9._-]+$ or sha256:<hex>)",
        )
    locks_dir = state_dir / "locks"
    if not locks_dir.is_dir():
        raise RefusedError("LOCK-ABSENT", f"no lock archive at {locks_dir} — nothing to roll back to")
    named = locks_dir / selector
    if named.is_file():
        return named
    matches: list[Path] = []
    for p in sorted(locks_dir.glob("gcw.lock.*")):
        d = file_lock_digest(p) or ""
        hex_part = d.split(":", 1)[1] if ":" in d else d
        if d == selector or d.startswith("sha256:" + selector) or hex_part.startswith(selector):
            matches.append(p)
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise InstallerError(
            "LOCK-AMBIGUOUS", f"selector {selector!r} matches several archives; use the full digest"
        )
    raise RefusedError(
        "LOCK-ABSENT",
        f"no archive matches {selector!r} in {locks_dir} — "
        f"available: {len(sorted(locks_dir.glob('gcw.lock.*')))}",
    )


def _load_lock_typed(path: Path, *, what: str) -> LockData:
    """load_lock with a typed failure at the CLI boundary (review Ф2a
    P3): an unparseable lock surfaces InstallerError(LOCK-UNPARSEABLE),
    never a raw LockParseError traceback."""
    try:
        return load_lock(path)
    except LockParseError as e:
        raise InstallerError("LOCK-UNPARSEABLE", f"{what} is not a parseable gcw.lock: {e}") from e


def rollback(
    engine: Engine,
    *,
    previous: bool = False,
    to: str | None = None,
    verbose: bool = False,
    transport=None,
) -> RollbackReport:
    """`transport` (Ф3 tests / air-gap): an explicit ReleaseTransport for
    the release-zip legs; None = the default from the environment
    (installer.release.make_default_transport)."""
    state_dir = engine.state_root / engine.profile.name
    lock_path = state_dir / "gcw.lock"
    if not lock_path.is_file():
        raise RefusedError(
            "LOCK-ABSENT", f"no profile lock at {lock_path} — nothing to roll back"
        )
    cur = _load_lock_typed(lock_path, what=f"profile lock {lock_path}")
    cur_digest = file_lock_digest(lock_path) or ""

    if to:
        if to.startswith("release@"):
            tag = to[len("release@"):]
            if not tag:
                raise InstallerError("ROLLBACK-TARGET", "empty release tag (want release@<tag>)")
            return _rollback_to_release(
                engine, cur, cur_digest, tag, verbose=verbose, transport=transport
            )
        archive = find_archive(state_dir, to)
    else:
        if not previous:
            raise InstallerError("ROLLBACK-TARGET", "choose --previous or --to <archive>")
        pointer = cur.previous_lock_digest
        if not pointer:
            raise RefusedError(
                "LOCK-ABSENT",
                "the current lock carries no rollback pointer (first generation install) — "
                "nothing to roll back to",
            )
        archive = find_archive(state_dir, pointer)
    target = _load_lock_typed(archive, what=f"lock archive {archive.name}")
    report = RollbackReport(
        profile=engine.profile.name,
        target=archive.name,
        target_lock_digest=file_lock_digest(archive) or "",
        verbose=verbose,
    )

    target_comps = target.component_map()
    cur_comps = cur.component_map()
    report.changed = sorted(
        f"{k[0]}:{k[1]}"
        for k in set(target_comps) | set(cur_comps)
        if (k not in cur_comps or k not in target_comps)
        or target_comps[k].digest != cur_comps[k].digest
    )
    if not report.changed:
        # State already matches the target; nothing mutates. The rollback
        # pointer stays as-is (the chain is intact, the target is one
        # --previous step away in the archive).
        return report

    with tempfile.TemporaryDirectory(prefix="gcw-rollback-") as tmp_raw:
        tmp = Path(tmp_raw)
        snap = tmp / "snap"
        snap.mkdir(parents=True)
        # Ф3: locks of the manifest epoch carry `release: <tag>` — the
        # release zip of that epoch joins the byte walk (after the cache,
        # before the worktree). Unavailable zip = recorded note + the
        # digest-verified fallback legs; never a silent byte substitution.
        zip_root: Path | None = None
        if target.release:
            zip_root, zip_note = _release_epoch_zip(engine, target.release, tmp, transport)
            report.zip_leg_note = zip_note
        from_cache, from_tree, from_git, from_release, self_healed = _materialize_snapshot(
            engine, target, snap, zip_root=zip_root
        )
        report.from_cache = from_cache
        report.from_tree = from_tree
        report.from_git = from_git
        report.from_release = from_release
        report.self_healed = self_healed
        _finish_rollback(engine, cur, cur_digest, target, report, snap)
    return report


def _release_epoch_zip(
    engine: Engine, tag: str, tmp: Path, transport=None
) -> tuple[Path | None, str]:
    """The release zip of the target epoch, unpacked under `tmp` — the Ф3
    zip leg of the §7 byte walk (schemas/digest-manifest-v1.md §7).

    Byte sources, in order: the §5 release reuse slot (zip verified by
    the caller's per-component digest checks), else the release object
    (manifest-first fetch + zip byte gate). Availability failures are a
    returned NOTE, not an error: the remaining legs (worktree, git) are
    equally digest-verified against the same lock pins, so the walk
    degrades honestly instead of failing an offline rollback that could
    still be served."""
    from installer.release import unpack_zip
    from installer.cache import Cache

    slot = Cache(engine.state_root).releases_dir / f"{tag}.zip"
    if slot.is_file():
        staging = tmp / "release-staging-cached"
        staging.mkdir()
        try:
            unpack_zip(slot.read_bytes(), staging)
            return staging, ""
        except InstallerError as e:
            # A corrupt/poisoned slot must not poison the walk: drop it,
            # try the fetch below, note what happened.
            shutil.rmtree(staging, ignore_errors=True)
            note = f"cached {slot.name} failed verification ({e.code}), re-fetching"
            return _release_epoch_zip_fetch(engine, tag, tmp, note, transport)
    return _release_epoch_zip_fetch(engine, tag, tmp, "", transport)


def _release_epoch_zip_fetch(
    engine: Engine, tag: str, tmp: Path, note: str, transport=None
) -> tuple[Path | None, str]:
    """Fetch + verify + unpack the release zip for the zip leg."""
    from installer.release import prepare_release
    from installer.cache import Cache

    try:
        prepared = prepare_release(
            tag, cache=Cache(engine.state_root), staging_root=tmp, transport=transport
        )
    except InstallerError as e:
        prefix = f"{note}; " if note else ""
        return None, f"{prefix}release {tag} unavailable ({e.code}) — fell back to the digest-verified worktree/git legs"
    if note:
        return prepared.staging, note
    return prepared.staging, ""


def _rollback_to_release(
    engine: Engine,
    cur: LockData,
    cur_digest: str,
    tag: str,
    *,
    verbose: bool = False,
    transport=None,
) -> RollbackReport:
    """`rollback --to release@<tag>` (Ф3, spec §7): the whole target
    epoch comes from the release zip — fetch + zip byte gate + unpack +
    canon gate (Г-3 REFUSED) + §1.3 match, a synthetic target lock from
    manifest.components[] (+ the epoch's plugin manifests from the
    unpacked tree), then the standard rollback pipeline. The new lock
    names channel: release / release: <tag> (the deployed state IS the
    release epoch after this rollback)."""
    from installer.cache import Cache
    from installer.lock import LockPlugin
    from installer.manifest import (
        lock_components_from_manifest,
        match_manifest,
    )
    from installer.plan import Seed, build_plan
    from installer.release import canon_gate_release, prepare_release

    report = RollbackReport(
        profile=engine.profile.name,
        target=f"release@{tag}",
        verbose=verbose,
    )
    with tempfile.TemporaryDirectory(prefix=f"gcw-rollback-release-{tag}-") as tmp_raw:
        tmp = Path(tmp_raw)
        prepared = prepare_release(
            tag, cache=Cache(engine.state_root), staging_root=tmp, transport=transport
        )
        staging = prepared.staging
        canon_gate_release(staging, prepared.manifest)
        from installer.index import build_index as _build_index

        epoch_index = _build_index(staging)
        epoch_index.source_epoch = f"release:{tag}"
        epoch_plan = build_plan(epoch_index, Seed.all())
        match_manifest(prepared.manifest, epoch_index, epoch_plan, tag=tag)

        # Synthetic target lock: the manifest IS the epoch inventory; the
        # plugin records come from the unpacked tree's manifests (the
        # frozen schema carries no plugins[] — the zip is authoritative).
        target = LockData(
            profile=cur.profile,
            channel="release",
            release=tag,
            repo_sha=prepared.manifest.repo_commit,
        )
        target.components = lock_components_from_manifest(prepared.manifest)
        for name in sorted(epoch_index.plugins):
            plugin = epoch_index.plugins[name]
            members = sorted(
                f"{k}:{c}" for k, ids in plugin.members.items() for c in ids
            )
            target.plugins.append(
                LockPlugin(
                    id=plugin.name,
                    version=plugin.version,
                    digest=plugin.digest,
                    includes_resolved=members,
                    installed_at=prepared.manifest.created_at,
                )
            )
        report.target_lock_digest = (
            f"release:{tag} (manifest {prepared.zip_sha256[:12]}…)"
        )

        target_comps = target.component_map()
        cur_comps = cur.component_map()
        report.changed = sorted(
            f"{k[0]}:{k[1]}"
            for k in set(target_comps) | set(cur_comps)
            if (k not in cur_comps or k not in target_comps)
            or target_comps[k].digest != cur_comps[k].digest
        )
        if not report.changed:
            return report

        # §7: zip bytes -> cache (per component, digest-verified by the
        # match above) so LATER archive rollbacks find these bytes
        # offline; every non-rule epoch component is stored.
        cache = Cache(engine.state_root)
        from_release: list[str] = []
        for mc in prepared.manifest.components:
            comp = epoch_index.component(mc.kind, mc.id)
            if comp is None or mc.kind == "rule":  # match_manifest guarantees existence
                continue
            cache.store(
                kind=mc.kind,
                comp_id=mc.id,
                version=comp.version or "0.0.0",
                digest=comp.digest,
                files=comp.files,
                fetched_from=f"release:{tag}",
            )
            from_release.append(f"{mc.kind}:{mc.id}")
        report.from_release = sorted(from_release)

        _finish_rollback(
            engine, cur, cur_digest, target, report, staging,
            snap_plan=epoch_plan, release_tag=tag, seed_label=f"rollback:release@{tag}",
        )
    return report


def _finish_rollback(
    engine: Engine,
    cur: LockData,
    cur_digest: str,
    target: LockData,
    report: RollbackReport,
    snap: Path,
    *,
    snap_plan=None,
    release_tag: str | None = None,
    seed_label: str | None = None,
) -> None:
    """The shared rollback tail (archive and release@ paths): snapshot
    index + plan, removals of OWN entries absent from the target (§7
    boundary (а)), provenance map, then the standard engine install over
    the snapshot with the new lock pointing back at `cur`."""
    from installer.ownership import Ownership
    from installer.plan import Seed, build_plan

    target_comps = target.component_map()
    cur_comps = cur.component_map()

    # profile data (translation inputs), not components: copied from the
    # CURRENT tree — their rollback is not in §7 scope. (The release@
    # path skips the copies that are already present: the zip carries its
    # own epoch-consistent translation inputs.)
    for rel in ("models.yaml", "tool-profiles.yaml"):
        src = engine.source_root / rel
        dst = snap / rel
        if src.is_file() and not dst.is_file():
            dst.write_bytes(src.read_bytes())

    snap_index: SourceIndex = build_index(snap)
    if snap_plan is None:
        snap_plan = build_plan(snap_index, Seed.all())

    # removals: OWN entries present now but absent from the target (§7 (а))
    removals: list[PlannedRemoval] = []
    own = Ownership.load(engine.state_root / "ownership.json")
    for rec in own.records.values():
        if rec.profile != engine.profile.name:
            continue
        if rec.kind == "plugin":
            if rec.id not in target.plugin_map() and rec.id in cur.plugin_map():
                removals.append(
                    PlannedRemoval(
                        final=Path(rec.path),
                        target_dir=Path(rec.path).parent,
                        is_dir=not Path(rec.path).is_file(),
                        label=f"plugin-{rec.id}",
                        kind="plugin",
                        comp_id=rec.id,
                    )
                )
            continue
        key = (rec.kind, rec.id)
        if key in target_comps or key not in cur_comps:
            continue
        p = Path(rec.path)
        removals.append(
            PlannedRemoval(
                final=p,
                target_dir=p.parent,
                is_dir=rec.kind == "skill",
                label=f"{rec.kind}-{rec.id}",
                kind=rec.kind,
                comp_id=rec.id,
            )
        )
    report.removed = sorted({f"{r.kind}:{r.comp_id}" for r in removals})

    via: dict[str, str] = {}
    for key, lc in target_comps.items():
        via[f"{key[0]}:{key[1]}"] = lc.installed_via
    # plugin provenance lives in the ownership registry (not in the lock)
    for rec in own.records.values():
        if rec.profile == engine.profile.name and rec.kind == "plugin":
            via[f"plugin:{rec.id}"] = rec.installed_via

    rollback_engine = Engine(
        profile=engine.profile,
        source_root=snap,
        state_root=engine.state_root,
        targets=engine.targets,
        repo_canonical=engine.repo_canonical,
        stale_lock_seconds=engine.stale_lock_seconds,
    )
    outcome = rollback_engine.install(
        plan=snap_plan,
        seed_label=seed_label or f"rollback:{report.target}",
        via_override=via,
        removals=removals,
        previous_lock_digest=cur_digest,
        previous_release=cur.release or None,
        repo_sha=target.repo_sha,
        release_tag=release_tag,
    )
    report.outcome = outcome


def _materialize_snapshot(
    engine: Engine, target: LockData, snap: Path, *, zip_root: Path | None = None
) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """Write the TARGET lock's byte set into a snapshot source tree.

    Byte sources, every one digest-verified against the target pin
    (fetch-side discipline §5): (1) the cache (restore-side digest; a
    poisoned entry is purged and the walk falls through to the next
    leg), (2) the Ф3 release zip of the target epoch (`zip_root`, only
    for locks of the manifest era carrying `release: <tag>`; bytes flow
    into the cache with provenance `release:<tag>`), (3) the current
    working tree when its bytes hash to the pinned digest (a2 — equal
    digest, identical bytes), (4) the repo history at the target's
    pinned repo_sha — the documented fallback for pre-Ф3 epochs (the
    manifest epoch starts with the first asset release).
    Returns (from_cache, from_tree, from_git, from_release, self_healed)
    name lists.
    """
    cache = Cache(engine.state_root)
    from_cache: list[str] = []
    from_git: list[str] = []
    from_tree: list[str] = []
    from_release: list[str] = []
    self_healed: list[str] = []
    sha = target.repo_sha
    if not sha or not _git_has_commit(engine.source_root, sha):
        # Without a fetchable pinned commit, EVERYTHING must come from the
        # cache, the release zip, or the digest-verified working tree.
        sha = ""

    def _read_from_root(base: Path, lc: LockComponent) -> dict[str, bytes] | None:
        """Digest-verified {rel: bytes} for one component under `base`
        (a2: equal digest == identical bytes, the same guarantee as the
        cache); None when the bytes are absent or diverge."""
        root = base / lc.source_path
        try:
            if Path(lc.source_path).suffix in (".md", ".json"):
                key = "SKILL.md" if lc.kind == "skill" else Path(lc.source_path).name
                files = {key: root.read_bytes()}
            else:
                files = {
                    f.relative_to(root).as_posix(): f.read_bytes()
                    for f in sorted(root.rglob("*"))
                    if f.is_file() and not f.is_symlink()
                }
        except OSError:
            return None
        return files if tree_digest(files) == lc.digest else None

    for lc in target.components:
        if lc.kind == "rule":
            continue  # registry materialized once below
        dst_root = snap / lc.source_path
        files: dict[str, bytes] | None = None
        version = lc.version or "0.0.0"
        if cache.has(kind=lc.kind, comp_id=lc.id, version=version, digest=lc.digest):
            try:
                files = cache.restore(kind=lc.kind, comp_id=lc.id, version=version, digest=lc.digest)
                from_cache.append(f"{lc.kind}:{lc.id}")
            except InstallerError as e:
                if e.code != DIGEST_MISMATCH:
                    raise
                # P2-b (review Ф2a), mirrored from the install path's
                # _cache_gate (§5 restore digest arbitration): one poisoned
                # cache entry must not sink the whole rollback — purge it
                # and fall through to the release-zip/worktree/git legs.
                cache.purge(kind=lc.kind, comp_id=lc.id, version=version, digest=lc.digest)
                self_healed.append(f"{lc.kind}:{lc.id}")
        if files is None and zip_root is not None:
            # Ф3 zip leg: bytes of the manifest epoch, digest-checked
            # against the same lock pins, then cached so the NEXT
            # rollback finds them offline (spec §7).
            files = _read_from_root(zip_root, lc)
            if files is not None:
                cache.store(
                    kind=lc.kind,
                    comp_id=lc.id,
                    version=lc.version or "0.0.0",
                    digest=lc.digest,
                    files=files,
                    fetched_from=f"release:{target.release}",
                )
                from_release.append(f"{lc.kind}:{lc.id}")
        if files is None:
            files = _read_from_root(engine.source_root, lc)
            if files is not None:
                from_tree.append(f"{lc.kind}:{lc.id}")
        if files is None:
            if not sha:
                raise RefusedError(
                    "LOCK-ABSENT",
                    f"rollback bytes for {lc.kind}:{lc.id} are neither in the cache "
                    f"nor fetchable (no pinned commit {target.repo_sha[:12]}, "
                    f"release epoch: {target.release or 'none'}) — every leg needs "
                    "a digest-verifiable source (§7, fail-closed)",
                )
            if Path(lc.source_path).suffix in (".md", ".json"):
                # File carrier. Key follows the INDEX registration
                # convention: flat canonical skills register their payload
                # as "SKILL.md" regardless of the disk name; other file
                # carriers (instruction/agent/prompt) use the real name.
                payload = _git_bytes(engine.source_root, sha, lc.source_path)
                key = "SKILL.md" if lc.kind == "skill" else Path(lc.source_path).name
                files = {key: payload}
            else:
                files = {}
                for rel in _git_tree_files(engine.source_root, sha, lc.source_path):
                    files[rel[len(lc.source_path) + 1:]] = _git_bytes(engine.source_root, sha, rel)
            actual = tree_digest(files)
            if actual != lc.digest:
                raise InstallerError(
                    DIGEST_MISMATCH,
                    f"git-history fetch digest mismatch for {lc.kind}:{lc.id}: "
                    f"lock pins {lc.digest}, history carries {actual}",
                )
            cache.store(
                kind=lc.kind,
                comp_id=lc.id,
                version=lc.version or "0.0.0",
                digest=lc.digest,
                files=files,
                fetched_from=f"git:{target.repo_sha}",
            )
            from_git.append(f"{lc.kind}:{lc.id}")
        dst_root.parent.mkdir(parents=True, exist_ok=True)
        if Path(lc.source_path).suffix in (".md", ".json"):
            # File carrier (F-06/R-01 granularity): instruction/agent/prompt/
            # flat-skill/template — exactly one payload file written AT the
            # source_path (the flat skill's payload is keyed "SKILL.md" but
            # its source_path is <id>.SKILL.md — bytes go to the path).
            dst_root.write_bytes(next(iter(files.values())))
        else:
            dst_root.mkdir(parents=True, exist_ok=True)
            for rel, data in files.items():
                p = dst_root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)

    # canon (registry + manifest pin) from the target epoch; the working
    # tree is a valid source when its registry hashes to a rule pin, and
    # the Ф3 zip leg carries the epoch's own canon (digest-checked).
    rule_pins = {c.digest for c in target.components if c.kind == "rule"}
    registry_lc = next((c for c in target.components if c.kind == "rule"), None)
    canon_dir = snap / "canon"
    canon_dir.mkdir(parents=True, exist_ok=True)
    registry_bytes: bytes | None = None
    live_registry = engine.source_root / "canon" / "registry.md"
    if live_registry.is_file():
        candidate = live_registry.read_bytes()
        if "sha256:" + hashlib.sha256(candidate).hexdigest() in rule_pins:
            registry_bytes = candidate
    if registry_bytes is None and zip_root is not None:
        candidate = zip_root / "canon" / "registry.md"
        if candidate.is_file():
            data = candidate.read_bytes()
            if "sha256:" + hashlib.sha256(data).hexdigest() in rule_pins:
                registry_bytes = data
    if registry_bytes is None and sha:
        registry_bytes = _git_bytes(engine.source_root, sha, "canon/registry.md")
    if registry_bytes is None and registry_lc is not None:
        raise RefusedError(
            "LOCK-ABSENT",
            "the target lock pins rules but neither the working tree nor the pinned "
            "commit carries the target registry — cannot rebuild the target canon "
            "(rollback refused)",
        )
    if registry_bytes is not None:
        (canon_dir / "registry.md").write_bytes(registry_bytes)
        reg_digest = "sha256:" + hashlib.sha256(registry_bytes).hexdigest()
        if rule_pins and reg_digest not in rule_pins:
            raise InstallerError(
                DIGEST_MISMATCH,
                f"snapshot registry digest {reg_digest} does not match the lock's rule pins "
                f"({', '.join(sorted(rule_pins))}) — Г-3 rollback consistency failed",
            )
        live_man = engine.source_root / "canon" / "manifest.json"
        if live_man.is_file():
            (canon_dir / "manifest.json").write_bytes(live_man.read_bytes())
        elif sha:
            (canon_dir / "manifest.json").write_bytes(
                _git_bytes(engine.source_root, sha, "canon/manifest.json")
            )

    # plugins: manifest bytes from the target epoch, digest-checked
    for lp in target.plugins:
        rel = f"plugins/{lp.id}/plugin.json"
        raw: bytes | None = None
        live_manifest = engine.source_root / rel
        if live_manifest.is_file():
            candidate = live_manifest.read_bytes()
            if "sha256:" + hashlib.sha256(candidate).hexdigest() == lp.digest:
                raw = candidate
        if raw is None and zip_root is not None:
            candidate = zip_root / rel
            if candidate.is_file():
                data = candidate.read_bytes()
                if "sha256:" + hashlib.sha256(data).hexdigest() == lp.digest:
                    raw = data
        if raw is None and sha:
            raw = _git_bytes(engine.source_root, sha, rel)
            actual = "sha256:" + hashlib.sha256(raw).hexdigest()
            if actual != lp.digest:
                raise InstallerError(
                    DIGEST_MISMATCH,
                    f"plugin manifest fetch digest mismatch for {lp.id}: "
                    f"lock pins {lp.digest}, history carries {actual}",
                )
        if raw is None:
            raise RefusedError(
                "LOCK-ABSENT",
                f"plugin {lp.id} needs its target-epoch manifest but neither the working "
                "tree nor the pinned commit carries it (rollback refused, fail-closed)",
            )
        dst = snap / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)

    # keep legacy-bridge helper files the profiles' translations may read
    for rel in ("exclusions.txt",):
        src = engine.source_root / rel
        if src.is_file():
            shutil.copy2(src, snap / rel)

    # Legacy-carrier mirroring (live-gate finding #3, 2026-11-16): some
    # translation surfaces still read the LEGACY carrier locations of
    # spec §8.2 — e.g. the zcode AGENTS.md instruction index scans
    # mc.INSTRUCTIONS_SRC (= .github/instructions), which does not exist
    # in a snapshot built from the lock's hub-shaped source_paths, so the
    # rendered block silently lost its index rows. Mirror a legacy twin
    # into the snapshot ONLY when it is byte-identical to the snapshot's
    # own carrier (parity doctrine — divergent twins are NAME-DUP at
    # index time and must never leak in).
    instr_by_name = {
        Path(c.source_path).name: c
        for c in target.components
        if c.kind == "instruction"
    }
    legacy_instr_bases = [
        engine.source_root / ".github" / "instructions",
    ]
    for base in legacy_instr_bases:
        if not base.is_dir():
            continue
        for src in sorted(base.glob("*.instructions.md")):
            comp = instr_by_name.get(src.name)
            if comp is None:
                continue
            own = snap / comp.source_path
            if own.is_file() and own.read_bytes() == src.read_bytes():
                dst = snap / ".github" / "instructions" / src.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    return from_cache, from_tree, from_git, from_release, self_healed
