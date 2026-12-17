"""Orphan convergence for the zcode channel (F2-tail, 2026-12-15 incident).

The legacy installer (integrations/zcode/install_zcode.py) finalizes every
mutation with save_manifest -> remove_orphans + prune_manifest: files the
installer itself wrote, whose entity left the current install set, are
removed in the same run — convergence without a manual uninstall in
between. The engine port carried the deploys but not the removal half: a
run whose install set no longer includes previously-deployed flats left
the stale files behind forever (the 2026-12-15 duplication incident: a
zcode-channel run resurrected 54 agent flats + 9 commands + 127 skills on
top of the gcw@agent-plugins plugin channel).

This module is the engine-side port of that removal half. The ownership
registry (<state_root>/ownership.json) IS the emitted-files manifest:
only paths carrying a record of THIS profile on a SCOPED surface are ever
considered (ownership doctrine, Г-1). A file without a record (vesma-setup
agent flats, hand-placed skills) is never touched; plugin-managed trees
(~/.zcode/cli/plugins/cache/**) live outside the scoped dirs; the
.gcw-backup convention is reused for the bytes, never deleted.

Semantics per mutating run (design §6, engine._cleanup_orphans):
- orphan  = recorded + on disk + on-disk digest == the record's digest +
            final path not in this run's rendered deployment set ->
            renamed into the scope dir's .gcw-backup, dropped from the
            registry (tombstoned), deleted after the commit point,
            restored by the batch rollback on failure (the exact
            PlannedRemoval discipline of §7);
- phantom = recorded + absent on disk + not in this run's set -> the
            stale record is pruned (registry hygiene; legacy
            prune_manifest parity — the record reports exactly one pass);
- drifted = recorded + on disk + digest DIVERGES from the record -> NOT
            removed (the bytes may carry hand edits; removal would be
            silent data loss) — a warning, the record stays;
- exempt  = scope.exempt_ids (HANDOFF_SKILLS) are never removed while
            present (legacy doctrine: the canon moved to the Vesma pack,
            the file has not "left the set"); a vanished handoff record
            prunes as an ordinary phantom.

Symlink discipline (CWE-367, conservative): an entry whose live path is a
leaf symlink is never removed. A leaf symlink planted AFTER the install
re-spells the record at Ownership.load time (P2-1 resolve() normalization
follows leaf symlinks) — the cleanup detects that by comparing the raw
on-disk registry spelling against the normalized key and refuses the
removal with a warning. Residual limitation inherited from the registry
itself: once a run re-persists the re-spelled record, raw and normalized
agree again; the entry then carries the target path's bytes and is treated
as a normal orphan. Ownership.load/save spelling semantics are
cross-cutting (Г-1 arbitration, Г-4 exclusions) and out of scope here.


The expected set is the union of final paths THIS run's plan renders —
the same set the new lock will describe (the lock is built from the plan).
A full `install all` therefore re-deploys its flats by definition; the
cleanup converges exactly what the run's install set no longer covers.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from installer.ownership import Ownership, Record, resolve_key


@dataclass(frozen=True)
class OrphanScope:
    """What this profile's orphan convergence may consider.

    dirs    — (scope dir, surface) pairs: a record qualifies when its
              resolved path sits under one of these dirs AND its surface
              matches that dir's surface. The zcode profile scopes ONLY
              the zcode-domain flats (skills/agents/instructions/commands
              under <zhome>); the mirror surface (~/.agents/skills) and
              the AGENTS.md marker file are intentionally out of scope
              (owner directive 2026-12-15: ~/.agents/** belongs to the Pi
              channel and is never converged by the zcode channel).
    exempt  — component ids never removed while their file is present
              (zcode: HANDOFF_SKILLS).
    """

    dirs: tuple[tuple[Path, str], ...]
    exempt: frozenset[str]


@dataclass
class OrphanSelection:
    """The pure selection result (no mutation happened yet)."""

    orphans: list[Record]  # remove (file + record)
    phantoms: list[Record]  # record-only prune
    drift: list[str]  # warnings: recorded files whose bytes diverged


def raw_path_map(registry_path: Path) -> dict[str, str]:
    """{normalized key: raw on-disk path spelling} from the registry file.

    Ownership.load() re-keys records through resolve() (P2-1); the raw
    JSON keeps the spelling the last save persisted. A divergence between
    the two for one record means the key moved through a live symlink
    since that save — the cleanup's do-not-touch signal.
    """
    import json

    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, str] = {}
    for raw in data.get("records", []):
        raw_path = raw.get("path", "")
        if raw_path:
            out[resolve_key(raw_path)] = raw_path
    return out


def _scope_matches(key: str, scope: OrphanScope) -> str | None:
    """The surface of the first scope dir containing `key`, else None.

    Comparison runs over RESOLVED spellings on both sides (P2-1 doctrine):
    a scope dir reached through a symlinked home must still match records
    written under the physical spelling. Bind-mount aliases resolve()
    cannot unify stay unmatched — those records are simply never selected
    (conservative: never removed on a spelling the run cannot prove).
    """
    for raw_dir, surface in scope.dirs:
        prefix = resolve_key(raw_dir)
        if key == prefix or key.startswith(prefix + os.sep):
            return surface
    return None


def select_orphans(
    ownership: Ownership,
    *,
    profile: str,
    scope: OrphanScope,
    expected_keys: set[str],
    raw_paths: dict[str, str] | None = None,
) -> OrphanSelection:
    """Pure selection over the loaded registry (fail-closed read upstream).

    expected_keys — resolved final paths this run's plan renders (the
    future lock's coverage). A record inside the set rides the normal
    deploy path; only records outside it can converge away.
    raw_paths — the raw-spelling map from raw_path_map(); a record whose
    raw spelling differs from its normalized key was re-spelled through
    a live symlink since the last save and is never removed.
    """
    from installer.atomic import digest_of_path

    sel = OrphanSelection(orphans=[], phantoms=[], drift=[])
    for rec in sorted(ownership.records.values(), key=lambda r: r.path):
        if rec.profile != profile:
            continue
        surface = _scope_matches(rec.path, scope)
        if surface is None or rec.surface != surface:
            continue
        if rec.path in expected_keys:
            continue  # this run deploys it: deploy path owns the record
        final = Path(rec.path)
        present = final.exists() or final.is_symlink()
        if rec.kind == "skill" and rec.id in scope.exempt and present:
            continue  # handoff skill: the Vesma pack owns deployment now
        if not present:
            sel.phantoms.append(rec)
            continue
        if final.is_symlink():
            sel.drift.append(
                f"{rec.kind}:{rec.id} at {rec.path} is a symlink — orphan "
                "cleanup never removes through a symlink (CWE-367); inspect by hand"
            )
            continue
        if raw_paths is not None:
            raw = raw_paths.get(rec.path)
            if raw is not None and raw != rec.path and Path(raw).is_symlink():
                # The raw spelling is a live symlink: load()'s resolve()
                # re-spelled this record onto the symlink's target — the
                # path no longer names what was installed. Refuse (a
                # raw-vs-normalized spelling diff WITHOUT a live symlink
                # is a pre-P2-1 legacy alias — harmless, proceed).
                sel.drift.append(
                    f"{rec.kind}:{rec.id}: registry spelling {raw!r} is a live "
                    "symlink re-spelled onto "
                    f"{rec.path!r} at registry load — orphan cleanup left it "
                    "in place; inspect by hand"
                )
                continue
        try:
            live = digest_of_path(final)
        except OSError as e:
            sel.drift.append(
                f"{rec.kind}:{rec.id} at {rec.path} is unreadable ({e}) — "
                "orphan cleanup left it in place (fail-closed)"
            )
            continue
        if live != rec.digest:
            sel.drift.append(
                f"{rec.kind}:{rec.id} at {rec.path} drifted from the installed "
                f"digest ({rec.digest[:23]}…) — orphan cleanup left it in place; "
                "remove it by hand if it is stale"
            )
            continue
        sel.orphans.append(rec)
    return sel
