"""G1 — root-collision preflight (D-MH1 Phase 1, archcom contract
2026-12-16-dmh1-multi-harness-coexistence-contract.md §3).

One home, N harnesses, one root per profile. The G1 gate is the
fail-closed preflight running BEFORE any mutation of an install/update:
two stages —

- Stage 1 (declared): the write-set the profile declares up front —
  roots and unit dirs from ``resolve_targets`` (env overrides and CLI
  ``--home`` applied), the marker paths (``agents_md`` / ``canon_target``),
  plus the STATIC root matrix of ALL known profiles as DATA (the
  design-time claims table of drafts/multi-harness-home-coexistence.md §4,
  including the vscode roots ``~/.vscode/agent-plugins`` and
  ``~/.config/Code/User``). The matrix is data, not scattered logic.
- Stage 2 (emitted): the actual finals this run's plan renders, via
  ``Engine._render_expected_finals`` (reused, not duplicated) — computed
  after ``begin_run`` and before ``_sweep_stages`` / Phase 0 / Phase 0.5.

Ownership ladder for the observed directories — order matters, and
payload-equality (the deterministic render comparison) runs BEFORE any
GCW-like heuristic:

  (в) env-resolved default roots of all OTHER claim profiles intersecting
      ours → ROOT-COLLISION (evaluated first as the cheapest deterministic
      refutation, CR-079 — it is path math, not a GCW-like heuristic);
  samefile — bind aliases: ``Path.samefile`` over the root pairs (ours ×
      the matrix roots, spatial, t0) → ROOT-COLLISION (the temporal inode
      canary ``(st_dev, st_ino)`` in the record is TRAIN 2, deliberately
      not here);
  (а) foreign-profile registry records → ROOT-COLLISION; payload-equality
      first: a foreign record whose digest equals THIS run's planned bytes
      is the Г-1 foreign-equal no-op, not a collision; the verdict-E
      shared shelf is a named allow-list, not a hole;
  (б) foreign GCW artifacts (a marker block of another writer at a
      non-our-marker path, ``.gcw-backup`` outside our deploy dirs)
      → ROOT-COLLISION;
  (б') this profile's GCW signatures + ZERO ownership records
      → UNCLAIMED-ROOT (fail-closed; unlock = the named ``--adopt-root``
      pass over Ownership.adopt — records only, files never touched, I5);
  (г) harness-native content of its own root → pass; non-empty non-GCW
      non-native content → UNCLAIMED-ROOT; an empty directory → clean.

TOCTOU: no exclusive lock (per-profile mutexes are the documented
policy); the t0-knowledge window is covered by a post-merge assert in
the commit stage — ``make_save_validator`` returns the check the engine
installs on ``Ownership.save_validator``; ``Ownership.save`` runs it
AFTER ``_merge_from_disk`` and BEFORE any write, and a violation aborts
the batch fail-closed (assert → abort-or-proceed → write files → save;
the SSE/Security dissent «warning» is recorded in the protocol).

CLI: ``--dry-run`` runs the SAME gate read-only through
``engine.install(dry_run=True)``; ``ROOT-COLLISION`` / ``UNCLAIMED-ROOT``
verdicts are non-zero exits.

SCOPE: vscode-plugin is OUT of G1 train 1 (contract §3, explicit line)
— it does not pass through ``Engine.install`` at all; it writes its
records into the shared registry via merge-at-save and G2 covers it
retroactively. The gate reaches the Engine pipeline profiles only
(zcode, copilot, pi).

DEFENSE FRAME: this gate protects against BUGS and INJECTIONS
(OWASP LLM01 class — a mispointed override, a resurrected foreign
channel, a poisoned registry record), NOT against root compromise
(CWE-345) — an attacker with root rewrites the gate's inputs, not
around them.
"""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path

from installer import atomic
from installer.errors import (
    G1_ROOT_HINT,
    G1_UNCLAIMED_HINT,
    ROOT_COLLISION,
    UNCLAIMED_ROOT,
    InstallerError,
)
from installer.ownership import (
    SURFACE_COPILOT,
    SURFACE_PI,
    SURFACE_ZCODE,
    Ownership,
    resolve_key,
)
from installer.translations import MARKER_BEGIN

# ── design-time claims table (DATA — drafts/multi-harness-home-
#    coexistence.md §4 geometry; NOT scattered logic) ──────────────────────


@dataclass(frozen=True)
class ProfileClaim:
    """One harness channel's claimed roots: the home-relative defaults
    plus the per-root env override names (same order, §8.2 namespace
    ``<PROFILE>_...``)."""

    default_roots: tuple[str, ...]
    env_overrides: tuple[str, ...] = ()


CLAIMS: dict[str, ProfileClaim] = {
    "zcode": ProfileClaim(
        default_roots=("~/.zcode",), env_overrides=("ZCODE_HOME",)
    ),
    "pi": ProfileClaim(
        default_roots=("~/.agents", "~/.pi/agent"),
        env_overrides=("PI_AGENTS_DIR", "PI_AGENT_DIR"),
    ),
    "copilot": ProfileClaim(
        default_roots=("~/.copilot",), env_overrides=("COPILOT_HOME",)
    ),
    # vscode = the vscode-plugin channel surface (S2a-v1 geometry); the
    # profile is out of G1 train 1, but its roots still participate as
    # FOREIGN claims in every other profile's intersection checks.
    "vscode": ProfileClaim(
        default_roots=("~/.vscode/agent-plugins", "~/.config/Code/User")
    ),
    # hermes: observed geometry only — no profile module exists yet
    # (§4 «проверить при создании профиля»; env name §9.3 pending).
    "hermes": ProfileClaim(default_roots=("~/.hermes",)),
}

# Named allow-list (design doc §6 G1 item 4): the verdict-E shared shelf —
# «pi consumes, zcode owns» on the mirror surface, carried by the P3-1
# name-level verify check. A named exception, not a hole.
E_SHELF_ALLOWLIST = frozenset({("pi", "zcode", "mirror")})

# Primary ownership surface for the --adopt-root pass (I5: records only).
_ADOPT_SURFACE = {
    "zcode": SURFACE_ZCODE,
    "pi": SURFACE_PI,
    "copilot": SURFACE_COPILOT,
}

_BACKUP_DIR = ".gcw-backup"
_STAGE_PREFIX = ".gcw-stage-"

_ROOT_ROLES = ("zhome", "shelf", "canon", "chome")


@dataclass(frozen=True)
class DirClass:
    """Classification DATA for one observed-dir role: which direct entry
    names are harness-native non-GCW content, which name patterns mark
    THIS profile's GCW signatures (б'), and whether root-level *.md
    entries are marker-scanned for foreign GCW blocks (б). Depth-1 by
    design: registry records carry the precise truth below the first
    level (the (а) pass scans whole-root prefixes)."""

    native: tuple[str, ...] = ()
    unit_entry: tuple[str, ...] = ()
    unit_child: tuple[str, ...] = ()
    check_markers: bool = False


DIR_CLASSES: dict[tuple[str, str], DirClass] = {
    # zcode: <zhome>/{skills,agents,gcw/instructions,commands}, AGENTS.md marker
    ("zcode", "zhome"): DirClass(
        native=("skills", "agents", "gcw", "commands", "cli"), check_markers=True
    ),
    ("zcode", "skills"): DirClass(unit_child=("SKILL.md",)),
    ("zcode", "agents"): DirClass(unit_entry=("gcw-*.md",)),
    ("zcode", "instructions"): DirClass(unit_entry=("*.md",)),
    ("zcode", "commands"): DirClass(unit_entry=("*.md",)),
    # pi: agents shelf (~/.agents: skills/ subdir + top-level agent .md),
    # canon core (PI_AGENT_DIR holding the AGENTS.md marker)
    ("pi", "shelf"): DirClass(
        native=("skills",), unit_entry=("*.md",), check_markers=True
    ),
    ("pi", "skills"): DirClass(unit_child=("SKILL.md",)),
    ("pi", "canon"): DirClass(check_markers=True),
    # copilot: verbatim global-scope customizations, no markers
    ("copilot", "chome"): DirClass(
        native=(
            "skills", "agents", "instructions", "prompts", "installed-plugins",
        ),
        check_markers=True,
    ),
    ("copilot", "skills"): DirClass(unit_child=("SKILL.md",)),
    ("copilot", "agents"): DirClass(unit_entry=("*.agent.md",)),
    ("copilot", "instructions"): DirClass(unit_entry=("*.instructions.md",)),
    ("copilot", "prompts"): DirClass(unit_entry=("*.prompt.md",)),
    ("copilot", "plugins"): DirClass(unit_child=("plugin.json",)),
}

# Observed-dir roles per profile: (targets-attribute, role) pairs — the
# structural glue between the profile Targets dataclasses and DIR_CLASSES.
_OBSERVED_SPECS: dict[str, tuple[tuple[str, str], ...]] = {
    "zcode": (
        ("zhome", "zhome"),
        ("skills_dir", "skills"),
        ("agents_dir", "agents"),
        ("instructions_dir", "instructions"),
        ("commands_dir", "commands"),
    ),
    "pi": (
        ("agents_dir", "shelf"),
        ("agent_dir", "canon"),
        ("skills_dir", "skills"),
    ),
    "copilot": (
        ("home", "chome"),
        ("skills_dir", "skills"),
        ("agents_dir", "agents"),
        ("instructions_dir", "instructions"),
        ("prompts_dir", "prompts"),
        ("plugins_registry", "plugins"),
    ),
}


def _resolve_claim_roots(claim_key: str) -> list[Path]:
    """The claim's roots resolved against the CURRENT environment (the
    §8.2 per-profile override namespaces)."""
    claim = CLAIMS[claim_key]
    out: list[Path] = []
    for i, default in enumerate(claim.default_roots):
        env = claim.env_overrides[i] if i < len(claim.env_overrides) else None
        raw = os.environ.get(env) if env else None
        out.append(Path(raw or default).expanduser().resolve())
    return out


def _overlaps(a: str, b: str) -> bool:
    """Root-level overlap: equality or containment — one claim living
    inside the other's tree is the incident-10:16 shape, not coexistence."""
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def _is_engine_internal(name: str) -> bool:
    return name == _BACKUP_DIR or name.startswith(_STAGE_PREFIX)


# ── observed-dir assembly (structural glue to the Targets dataclasses) ────


def _observed_dirs(profile_name: str, targets: object) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for attr, role in _OBSERVED_SPECS.get(profile_name, ()):
        p = getattr(targets, attr, None)
        if p is None:
            continue
        key = resolve_key(p)
        if key in seen:
            continue
        seen.add(key)
        out.append((Path(key), role))
    return out


def _marker_keys(targets: object) -> set[str]:
    keys: set[str] = set()
    for attr in ("agents_md", "canon_target"):
        p = getattr(targets, attr, None)
        if p is not None:
            keys.add(resolve_key(p))
    return keys


def _entry_is_signature(dclass: DirClass, entry: Path) -> bool:
    """True when the entry carries THIS profile's GCW signature: its name
    matches a unit_entry pattern, or (for dirs) a child name matches a
    unit_child pattern (the SKILL.md / plugin.json conventions)."""
    if any(fnmatch.fnmatch(entry.name, pat) for pat in dclass.unit_entry):
        return True
    if entry.is_dir() and dclass.unit_child:
        try:
            children = [c.name for c in entry.iterdir()]
        except OSError:
            return False  # raced vanish: not provably a signature
        return any(
            fnmatch.fnmatch(child, pat)
            for child in children
            for pat in dclass.unit_child
        )
    return False


def _records_under(ownership: Ownership, root: Path):
    prefix = resolve_key(root)
    for rec in sorted(ownership.records.values(), key=lambda r: r.path):
        if rec.path == prefix or rec.path.startswith(prefix + "/"):
            yield rec


def _e_shelf_exempt(
    profile_name: str, rec, skills_key: str | None
) -> bool:
    if (profile_name, rec.profile, rec.surface) not in E_SHELF_ALLOWLIST:
        return False
    return skills_key is not None and (
        rec.path == skills_key or rec.path.startswith(skills_key + "/")
    )


# ── the gate ───────────────────────────────────────────────────────────────


@dataclass
class GateReport:
    adopted: list[str] = field(default_factory=list)  # --adopt-root adoptions
    checks: list[str] = field(default_factory=list)   # human-readable pass lines


def run_preflight(
    *,
    profile_name: str,
    targets: object,
    target_dirs: list[Path],
    ownership: Ownership,
    finals: dict[str, str],
    adopt_root: bool = False,
) -> GateReport:
    """The G1 two-stage preflight. Raises InstallerError (ROOT-COLLISION /
    UNCLAIMED-ROOT) on any violation, BEFORE any mutation; returns the
    report (with the adopted entries when ``adopt_root`` blessed an
    UNCLAIMED root). Read-only on the filesystem — the only writes it can
    cause are ownership RECORDS from the named adopt pass (I5)."""
    report = GateReport()
    observed = _observed_dirs(profile_name, targets)
    markers = _marker_keys(targets)
    our_roots = [d for d, role in observed if role in _ROOT_ROLES]
    deploy_dirs = {resolve_key(d) for d in target_dirs}

    _check_matrix(profile_name, our_roots)          # (в) + samefile
    _pass_records(profile_name, observed, ownership, finals, report)          # (а)
    _pass_foreign_evidence(profile_name, observed, markers, deploy_dirs, report)  # (б)
    report.adopted.extend(
        _pass_unclaimed(
            profile_name, observed, ownership, markers, adopt_root, report
        )
    )                                                                          # (б')
    _pass_foreign_content(profile_name, observed, ownership, markers, report)  # (г)
    return report


def _check_matrix(profile_name: str, our_roots: list[Path]) -> None:
    """(в) + bind aliases. (в): the env-resolved default roots of every
    OTHER claim intersecting ours — two profiles resolved into one root
    refuse before anything is touched. Samefile: Path.samefile over the
    existing root pairs (spatial, t0) — one physical directory behind two
    spellings is the same collision (resolve() cannot unify bind mounts)."""
    if profile_name not in CLAIMS or not our_roots:
        return
    for other_key in CLAIMS:
        if other_key == profile_name:
            continue
        for other_root in _resolve_claim_roots(other_key):
            other_key_path = resolve_key(other_root)
            for our_root in our_roots:
                our_key = resolve_key(our_root)
                if _overlaps(our_key, other_key_path):
                    raise InstallerError(
                        ROOT_COLLISION,
                        f"[G1-ROOT-COLLISION] profile={profile_name} "
                        f"root={our_root} conflicts: env-resolved default "
                        f"root of profile {other_key!r} at {other_root} "
                        "(two profiles' roots overlap); " + G1_ROOT_HINT,
                    )
                try:
                    if our_root.exists() and other_root.exists() and our_root.samefile(
                        other_root
                    ):
                        raise InstallerError(
                            ROOT_COLLISION,
                            f"[G1-ROOT-COLLISION] profile={profile_name} "
                            f"root={our_root} is the SAME FILE as {other_root} "
                            f"(bind-mount/symlink alias of profile "
                            f"{other_key!r}'s root; Path.samefile); "
                            + G1_ROOT_HINT,
                        )
                except OSError:
                    continue  # raced vanish: nothing comparable


def _pass_records(
    profile_name: str,
    observed: list[tuple[Path, str]],
    ownership: Ownership,
    finals: dict[str, str],
    report: GateReport,
) -> None:
    """(а) foreign registry records inside our write-set. Payload-equality
    BEFORE any heuristic (contract ordering): a foreign record whose bytes
    equal THIS run's planned render is the Г-1 foreign-equal no-op — the
    deploy stage will skip it, so no writer collision exists."""
    skills_key: str | None = None
    for d, role in observed:
        if profile_name == "pi" and role == "skills":
            skills_key = resolve_key(d)
    for d, role in observed:
        if role not in _ROOT_ROLES:
            continue
        for rec in _records_under(ownership, d):
            if rec.profile == profile_name:
                continue
            if _e_shelf_exempt(profile_name, rec, skills_key):
                continue
            if rec.path in finals and finals[rec.path] == rec.digest:
                continue
            raise InstallerError(
                ROOT_COLLISION,
                f"[G1-ROOT-COLLISION] profile={profile_name} root={d} "
                f"conflicts: registry owner={rec.profile!r} (record "
                f"{rec.kind}:{rec.id}, surface {rec.surface!r}) at "
                f"{rec.path}; " + G1_ROOT_HINT,
            )
    report.checks.append("(а) registry records: clean")


def _pass_foreign_evidence(
    profile_name: str,
    observed: list[tuple[Path, str]],
    markers: set[str],
    deploy_dirs: set[str],
    report: GateReport,
) -> None:
    """(б) foreign GCW artifacts WITHOUT records attributing them: a GCW
    marker block at a path that is not this profile's marker path, or a
    ``.gcw-backup`` in an observed root dir outside our deploy dirs.
    Attribution bounds (documented): the marker scan is depth-1 and the
    backup attribution is geometric — the registry remains the precise
    truth; below depth-1 the (а) prefix scan carries the verdict."""
    for d, role in observed:
        dclass = DIR_CLASSES.get((profile_name, role))
        if dclass is None or not dclass.check_markers or not d.is_dir():
            continue
        for entry in sorted(d.iterdir()):
            name = entry.name
            if entry.is_file() and name.endswith(".md"):
                if resolve_key(entry) in markers:
                    continue  # our own marker block
                try:
                    text = entry.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if MARKER_BEGIN in text:
                    raise InstallerError(
                        ROOT_COLLISION,
                        f"[G1-ROOT-COLLISION] profile={profile_name} dir={d} "
                        f"conflicts: foreign GCW marker block in {entry} "
                        "(another writer's managed block in our root); "
                        + G1_ROOT_HINT,
                    )
            if name == _BACKUP_DIR and resolve_key(d) not in deploy_dirs:
                raise InstallerError(
                    ROOT_COLLISION,
                    f"[G1-ROOT-COLLISION] profile={profile_name} dir={d} "
                    f"conflicts: a .gcw-backup directory at {entry} outside "
                    "our deploy dirs — another profile's engine ran here; "
                    + G1_ROOT_HINT,
                )
    report.checks.append("(б) foreign GCW artifacts: clean")


def _pass_unclaimed(
    profile_name: str,
    observed: list[tuple[Path, str]],
    ownership: Ownership,
    markers: set[str],
    adopt_root: bool,
    report: GateReport,
) -> list[str]:
    """(б') this profile's GCW signatures + ZERO of its ownership records
    — the unclaimed root (registry lost/recreated; scenario D). Fail-
    closed; unlock = the named --adopt-root pass over Ownership.adopt
    (records only, files untouched — I5)."""
    unclaimed: list[tuple[Path, list[str]]] = []
    for d, role in observed:
        if profile_name == "pi" and role == "skills":
            # The verdict-E shelf is the NAMED co-ownership surface: an
            # unrecorded slot there is as likely the DESIGNED dormant
            # zcode-mirror residue (post-SY-98 the records-only prune
            # keeps the bytes on purpose) as pi's own lost-record
            # artifact — the generic SKILL.md shape cannot attribute
            # them. The deploy stage keeps the slot handover honest
            # (Г-1 + backup + swap); recorded foreign slots are already
            # exempt through the (а) allow-list. Firing (б') here would
            # also make the --adopt-root pass steal dormant foreign
            # slots wholesale — exactly what I1 forbids.
            continue
        dclass = DIR_CLASSES.get((profile_name, role))
        if dclass is None or not d.is_dir():
            continue
        # «Ноль записей» is ENTRY-level: an entry ANY profile's registry
        # records is a CLAIMED slot — ours (Г-1 arbitrates) or foreign
        # (verdict E / the (а) verdicts). The shared shelf makes this
        # load-bearing: a zcode-owned mirror slot inside pi's skills dir
        # is the allow-listed «pi consumes, zcode owns» form, never pi's
        # unclaimed signature.
        claimed_entries = {rec.path for rec in _records_under(ownership, d)}
        sigs = [
            entry.name
            for entry in sorted(d.iterdir())
            if not _is_engine_internal(entry.name)
            and resolve_key(entry) not in markers
            and resolve_key(entry) not in claimed_entries
            and _entry_is_signature(dclass, entry)
        ]
        if sigs:
            unclaimed.append((d, sigs))
    if not unclaimed:
        report.checks.append("(б') unclaimed GCW signatures: none")
        return []
    label = (
        f"[G1-UNCLAIMED-ROOT] profile={profile_name} carries this profile's "
        "GCW signatures with zero ownership records: "
        + "; ".join(f"dir={d} entries={sigs}" for d, sigs in unclaimed)
    )
    if not adopt_root:
        raise InstallerError(
            UNCLAIMED_ROOT,
            f"{label} — refusing to guess ownership (fail-closed); "
            + G1_UNCLAIMED_HINT,
        )
    adopted: list[str] = []
    surface = _ADOPT_SURFACE.get(profile_name, profile_name)
    for d, sigs in unclaimed:
        for name in sigs:
            entry = d / name
            digest = atomic.digest_of_path(entry)
            ownership.adopt(
                entry,
                profile=profile_name,
                surface=surface,
                kind="adopted",
                comp_id=name,
                digest=digest,
                installed_via="adopt-root",
            )
            adopted.append(f"{entry} (digest {digest[:12]}…, record only)")
    report.checks.append(f"(б') adopted {len(adopted)} unclaimed entr(ies)")
    return adopted


def _pass_foreign_content(
    profile_name: str,
    observed: list[tuple[Path, str]],
    ownership: Ownership,
    markers: set[str],
    report: GateReport,
) -> None:
    """(г) non-GCW non-native content in an observed dir of ours. Records
    (ours — foreign ones already refused in (а)), engine-internal entries,
    our marker files and this profile's GCW signatures are exempt; the
    harness-native sets are matrix DATA; anything else refuses (an empty
    directory is a clean slate)."""
    for d, role in observed:
        dclass = DIR_CLASSES.get((profile_name, role))
        if dclass is None or not d.is_dir():
            continue
        prefix = resolve_key(d)
        recorded: set[str] = set()
        for rec in _records_under(ownership, d):
            rel = rec.path[len(prefix) + 1:]
            if rel:
                recorded.add(rel.split("/", 1)[0])
        unknown = [
            entry.name
            for entry in sorted(d.iterdir())
            if not _is_engine_internal(entry.name)
            and resolve_key(entry) not in markers
            and entry.name not in dclass.native
            and entry.name not in recorded
            and not _entry_is_signature(dclass, entry)
        ]
        if unknown:
            raise InstallerError(
                UNCLAIMED_ROOT,
                f"[G1-UNCLAIMED-ROOT] profile={profile_name} dir={d} holds "
                f"non-GCW non-native content ({unknown}) — refusing to "
                "deploy over unknown territory; " + G1_UNCLAIMED_HINT,
            )
    report.checks.append("(г) native/foreign content: clean")


# ── TOCTOU post-merge assert (commit stage) ───────────────────────────────


def make_save_validator(
    *,
    profile_name: str,
    targets: object,
    finals: dict[str, str],
):
    """The TOCTOU assert for ``Ownership.save_validator``: re-checks the
    (а) class against the POST-MERGE records inside the registry flock,
    after merge-at-save adopted whatever a parallel run wrote since the
    preflight (t0). A violation raises ROOT-COLLISION before any write;
    the engine's batch rollback then restores every swap (fail-closed
    abort). Scope: the registry delta — the thing merge-at-save knows —
    not a filesystem re-walk (documented bound)."""
    observed = _observed_dirs(profile_name, targets)
    root_dirs = [d for d, role in observed if role in _ROOT_ROLES]
    skills_key: str | None = None
    for d, role in observed:
        if profile_name == "pi" and role == "skills":
            skills_key = resolve_key(d)

    def validate(ownership: Ownership) -> None:
        for d in root_dirs:
            for rec in _records_under(ownership, d):
                if rec.profile == profile_name:
                    continue
                if _e_shelf_exempt(profile_name, rec, skills_key):
                    continue
                if rec.path in finals and finals[rec.path] == rec.digest:
                    continue
                raise InstallerError(
                    ROOT_COLLISION,
                    "[G1-ROOT-COLLISION] post-merge assert (TOCTOU): "
                    f"profile={profile_name} root={d} gained registry "
                    f"owner={rec.profile!r} (record {rec.kind}:{rec.id}, "
                    f"surface {rec.surface!r}) at {rec.path} since the "
                    "preflight — aborting the batch before the write "
                    "(fail-closed); " + G1_ROOT_HINT,
                )

    return validate
