"""gcw.lock render/parse/check (design §3) — byte-deterministic, dependency-free.

TWO locks, one format (design §2.2, в.8):

- the repo-committed DEV-channel lock at the repo root (``gcw.lock``):
  rendered by ``python3 -m installer lock --write`` from resolve(all)
  over the source tree, ``channel: git`` + ``repo_sha``; the CI
  freshness gate (VG-14, ``python3 -m installer.lock --check``)
  compares it against a re-resolve of the current tree. Its ``profile``
  field carries the literal ``repo`` — the dev lock describes the
  channel, not an install (profiles appear on install-channel locks).
  Bootstrap semantics (docked with lane B, 2026-11-17): the committed
  lock's ``repo_sha`` is GENERATION PROVENANCE — the source tree at
  render time, excluding the lock file itself (build_index never scans
  it, so sources are idempotent under the lock). HEAD legitimately moves
  around a committed lock (every commit does — including the commit that
  lands the lock), so for the dev lock ``repo_sha`` is NOT a freshness
  criterion: freshness is the source re-resolve (component digests,
  source_paths, versions, deps, plugin digests, semantic rule status),
  which fully pins the tree. Install-channel locks keep the strict
  ``repo_sha``-vs-HEAD comparison;
- the INSTALL-channel lock at ``<state>/<profile>/gcw.lock``: engine
  state written after every mutating run (engine._record_lock).

Byte determinism: sorted keys/components, UTC ISO timestamps; the only
run-varying bytes are the timestamps (documented F1 deviation — the
freshness gate re-resolves against SOURCES, never against timestamps).
The lock-digest chaining previous->current is sha256 over the rendered
lock bytes (design §2.2; §7 rollback pointer).

The `installed_via` field is F-10 provenance; the `plugins:` section
carries includes_resolved with the Г-2 rule: its members must exist in
`components[]` of the same lock with the matching digest — enforced at
record time (engine), structurally at parse/check time, against source
digests by the freshness gate.

Rule records (С-мех, К-3): `version: null`, digest = sha256 of
canon/registry.md at install time (install provenance + rollback
material). Freshness of a rule is SEMANTIC (VG-14 оговорка): CR-id
present in the registry and Status != superseded — a registry text edit
does not stale the lock; a supersede does (re-resolve).

The `consumed_foreign:` section (archcom 24.11, вариант E) lists shared
shelf names the profile CONSUMES but does not own (pi reads zcode-owned
bytes from ~/.agents/skills after excluding them from its write-set,
Г-4). Bookkeeping, not ownership: uninstall flows never remove these
paths; the digest pins the consumed bytes for the Г-6 verification slice.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

GENERATOR = "gcw-installer/1.0.0"
FORMAT_VERSION = 1
REPO_LOCK_PROFILE = "repo"  # dev-channel lock marker (see module docstring)

_RULE_SECTION_RE = re.compile(r"^### (CR-\d+)\s*$", re.M)
# Registry record lines are markdown bullets: `- **Status:** active`
_STATUS_RE = re.compile(r"^\s*[-*]?\s*\*{0,2}\s*(?:Status|Статус)\s*\*{0,2}\s*[:=]\s*(.+)$", re.M | re.I)


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def digest_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_lock_digest(path: Path) -> str | None:
    """sha256 of a rendered lock file — the §7 chain/pointer value."""
    try:
        return digest_bytes(Path(path).read_bytes())
    except (FileNotFoundError, IsADirectoryError):
        return None


@dataclass
class LockComponent:
    id: str
    kind: str
    version: str | None  # None for rule (К-3)
    digest: str
    source_path: str
    deps: list[str] = field(default_factory=list)
    installed_at: str = ""
    installed_via: str = "standalone"

    def render(self) -> str:
        out = [
            "  - id: " + self.id,
            "    kind: " + self.kind,
            "    version: " + ("null" if self.version is None else f'"{self.version}"'),
            f'    digest: "{self.digest}"',
            f"    source_path: {self.source_path}",
        ]
        if self.deps:
            out.append("    deps:")
            out.extend(f'      - "{d}"' for d in self.deps)
        else:
            out.append("    deps: []")
        out.append(f'    installed_at: "{self.installed_at}"')
        out.append(f"    installed_via: {self.installed_via}")
        return "\n".join(out)


@dataclass
class LockPlugin:
    id: str
    version: str
    digest: str
    includes_resolved: list[str] = field(default_factory=list)  # "kind:id"
    installed_at: str = ""

    def render(self) -> str:
        out = [
            "  - id: " + self.id,
            f'    version: "{self.version}"',
            "    includes_resolved:",
        ]
        if self.includes_resolved:
            out.extend(f"      - {ref}" for ref in self.includes_resolved)
        else:
            out.append("      []")
        out.append(f'    digest: "{self.digest}"')
        out.append(f'    installed_at: "{self.installed_at}"')
        return "\n".join(out)


@dataclass
class LockConsumedForeign:
    """A shared-shelf name pi CONSUMES but does not own (archcom 24.11,
    вариант E): zcode owns the bytes on ~/.agents/skills; pi excluded the
    name from its write-set before render (Г-4) and reads the deployed
    bytes from the shelf. The record is bookkeeping, not ownership — it
    drives uninstall semantics (pi uninstall never removes these paths:
    they are foreign-owned) and the consumption reports; its digest pins
    the consumed bytes for the Г-6 verification slice (backlog Ф3+).
    """

    id: str
    kind: str = "skill"
    # The OBSERVED shelf-bytes digest at consumption time (cutover finding
    # B, 2026-11-24): digest_of_path of the actual deployed file, never
    # quoted from the ownership-registry record — a stale registry record
    # must not bake into the Г-6 pin (the divergence surfaces as a
    # SHELF-STALE warning at consumption and a SHELF-STALE verdict in
    # VG-09'; post-SY-98 the zcode profile auto-prunes the stale record on
    # its next install — an install is no longer a shelf resync).
    digest: str = ""
    owner: str = ""  # owning profile (zcode)
    owner_surface: str = ""  # owning surface (mirror)
    consumed_at: str = ""

    def render(self) -> str:
        return "\n".join(
            [
                "  - id: " + self.id,
                "    kind: " + self.kind,
                f'    digest: "{self.digest}"',
                "    owner: " + self.owner,
                "    owner_surface: " + self.owner_surface,
                f'    consumed_at: "{self.consumed_at}"',
            ]
        )


@dataclass
class LockData:
    profile: str
    channel: str = "git"  # release | git (Ф2 dev channel = git)
    release: str = ""
    repo_sha: str = ""
    # Parsed-in value (freshness compares it against GENERATOR); render()
    # always emits the ENGINE's own generator string, never this field.
    generator: str = GENERATOR
    components: list[LockComponent] = field(default_factory=list)
    plugins: list[LockPlugin] = field(default_factory=list)
    consumed_foreign: list[LockConsumedForeign] = field(default_factory=list)
    previous_lock_digest: str | None = None
    previous_release: str | None = None
    generated_at: str = field(default_factory=_utc_now)

    # -- render --------------------------------------------------------------

    def render(self) -> str:
        lines = [
            f"# gcw.lock — generated by {GENERATOR}; DO NOT EDIT (regenerate: gcw lock)",
            f"format: {FORMAT_VERSION}",
            f"generator: {GENERATOR}",
            f'generated_at: "{self.generated_at}"',
            f"channel: {self.channel}",
            "source:",
            f'  release: "{self.release}"',
            f'  repo_sha: "{self.repo_sha}"',
            f"profile: {self.profile}",
            "components:",
        ]
        if self.components:
            lines.append("\n".join(c.render() for c in self.components))
        else:
            lines.append("  []")
        lines.append("plugins:")
        if self.plugins:
            lines.append("\n".join(p.render() for p in self.plugins))
        else:
            lines.append("  []")
        lines.append("consumed_foreign:")
        if self.consumed_foreign:
            lines.append("\n".join(c.render() for c in self.consumed_foreign))
        else:
            lines.append("  []")
        lines.append("rollback:")
        prev_digest = self.previous_lock_digest if self.previous_lock_digest else "null"
        prev_release = f'"{self.previous_release}"' if self.previous_release else "null"
        lines.append(f"  previous_lock_digest: {prev_digest}")
        lines.append(f"  previous_release: {prev_release}")
        return "\n".join(lines) + "\n"

    # -- accessors -----------------------------------------------------------

    def component_map(self) -> dict[tuple[str, str], LockComponent]:
        return {(c.kind, c.id): c for c in self.components}

    def plugin_map(self) -> dict[str, LockPlugin]:
        return {p.id: p for p in self.plugins}

    def digest_of_render(self) -> str:
        return digest_bytes(self.render().encode("utf-8"))

    def archive(self, state_dir: Path, keep: int = 10) -> Path | None:
        """Atomically archive the current lock before it is replaced (§7).

        Archive names embed a monotonic nanosecond stamp: two updates
        within one second must not clobber each other's chain entries,
        and the keep-trim (sorted by name = chronological order) must
        always drop the OLDEST."""
        path = Path(state_dir) / "gcw.lock"
        if not path.exists():
            return None
        locks_dir = Path(state_dir) / "locks"
        locks_dir.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        stamp = f"{time.time_ns():019d}"
        dst = locks_dir / f"gcw.lock.{ts}.{stamp}"
        dst.write_bytes(path.read_bytes())
        history = sorted(locks_dir.glob("gcw.lock.*"), key=lambda p: p.name)
        for old in history[:-keep] if keep else []:
            old.unlink(missing_ok=True)
        return dst


# ---------------------------------------------------------------------------
# parse (strict, shape-exact — the renderer above is the only producer)
# ---------------------------------------------------------------------------

_KV_RE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*):\s*(.*?)\s*$")
_LIST_ITEM_RE2 = re.compile(r"^\s+-\s+(.*?)\s*$")
_RECORD_START_RE = re.compile(r"^(\s*)-\s+id:\s*(.*?)\s*$")


def _unquote(v: str) -> str:
    v = v.strip()
    if v in ("null", "[]", '""'):
        return ""
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


class LockParseError(Exception):
    """The lock file does not match the renderer's byte shape."""


def parse(text: str) -> LockData:
    """Parse a rendered gcw.lock back into LockData (strict).

    Raises LockParseError on any shape deviation — a hand-edited or
    foreign lock is not a trusted input (the engine re-validates ids and
    digests downstream, F-12/Г-2).
    """
    data = LockData(profile="")
    section: str = ""
    comp: LockComponent | None = None
    plug: LockPlugin | None = None
    cons: LockConsumedForeign | None = None
    list_key: str | None = None  # "deps" | "includes_resolved" | None

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        m_start = _RECORD_START_RE.match(line)
        if m_start and m_start.group(1) == "  ":
            ident = _unquote(m_start.group(2))
            if section == "components":
                comp = LockComponent(id=ident, kind="", version=None, digest="", source_path="")
                data.components.append(comp)
                list_key = None
                continue
            if section == "plugins":
                plug = LockPlugin(id=ident, version="", digest="")
                data.plugins.append(plug)
                list_key = None
                continue
            if section == "consumed_foreign":
                cons = LockConsumedForeign(id=ident)
                data.consumed_foreign.append(cons)
                list_key = None
                continue
            raise LockParseError(f"line {lineno}: record start outside components/plugins")
        if line.strip() == "[]":
            # empty-collection marker the renderer emits for components:/
            # plugins:/includes_resolved: (never a record field value)
            list_key = None
            continue
        if list_key is not None and _LIST_ITEM_RE2.match(line):
            item = _unquote(_LIST_ITEM_RE2.match(line).group(1))
            if list_key == "deps" and comp is not None:
                comp.deps.append(item)
            elif list_key == "includes_resolved" and plug is not None:
                plug.includes_resolved.append(item)
            continue
        m = _KV_RE.match(line)
        if not m:
            raise LockParseError(f"line {lineno}: unexpected shape: {line!r}")
        indent, key, value = m.group(1), m.group(2), m.group(3)
        depth = len(indent)
        if depth == 0:
            if key == "source":
                section = "source"
                continue
            if key == "components":
                section = "components"
                continue
            if key == "plugins":
                section = "plugins"
                continue
            if key == "consumed_foreign":
                section = "consumed_foreign"
                continue
            if key == "rollback":
                section = "rollback"
                continue
            if key in ("format", "generator", "generated_at", "channel", "profile"):
                if key == "format":
                    if value != str(FORMAT_VERSION):
                        raise LockParseError(f"unsupported lock format {value!r}")
                elif key == "generator":
                    if not str(value).startswith("gcw-installer/"):
                        raise LockParseError(f"foreign generator {value!r}")
                    data.generator = str(value)
                elif key == "generated_at":
                    data.generated_at = _unquote(value)
                elif key == "channel":
                    data.channel = _unquote(value) or "git"
                elif key == "profile":
                    data.profile = _unquote(value)
                continue
            raise LockParseError(f"line {lineno}: unknown top-level key {key!r}")
        if section == "source":
            if key == "release":
                data.release = _unquote(value)
            elif key == "repo_sha":
                data.repo_sha = _unquote(value)
            else:
                raise LockParseError(f"line {lineno}: unknown source key {key!r}")
            continue
        if section == "rollback":
            if key == "previous_lock_digest":
                data.previous_lock_digest = _unquote(value) or None
            elif key == "previous_release":
                data.previous_release = _unquote(value) or None
            else:
                raise LockParseError(f"line {lineno}: unknown rollback key {key!r}")
            continue
        if section == "components":
            if comp is None:
                raise LockParseError(f"line {lineno}: component field before - id")
            if key == "kind":
                comp.kind = _unquote(value)
            elif key == "version":
                comp.version = _unquote(value) or None
            elif key == "digest":
                comp.digest = _unquote(value)
            elif key == "source_path":
                comp.source_path = value.strip()
            elif key == "installed_at":
                comp.installed_at = _unquote(value)
            elif key == "installed_via":
                comp.installed_via = _unquote(value) or "standalone"
            elif key == "deps":
                if _unquote(value) == "" and value.strip() == "[]":
                    comp.deps = []
                    list_key = None
                else:
                    list_key = "deps"
            else:
                raise LockParseError(f"line {lineno}: unknown component key {key!r}")
            continue
        if section == "plugins":
            if plug is None:
                raise LockParseError(f"line {lineno}: plugin field before - id")
            if key == "version":
                plug.version = _unquote(value)
            elif key == "digest":
                plug.digest = _unquote(value)
            elif key == "installed_at":
                plug.installed_at = _unquote(value)
            elif key == "includes_resolved":
                if value.strip() == "[]":
                    plug.includes_resolved = []
                    list_key = None
                else:
                    list_key = "includes_resolved"
            else:
                raise LockParseError(f"line {lineno}: unknown plugin key {key!r}")
            continue
        if section == "consumed_foreign":
            if cons is None:
                raise LockParseError(f"line {lineno}: consumed_foreign field before - id")
            if key == "kind":
                cons.kind = _unquote(value)
            elif key == "digest":
                cons.digest = _unquote(value)
            elif key == "owner":
                cons.owner = _unquote(value)
            elif key == "owner_surface":
                cons.owner_surface = _unquote(value)
            elif key == "consumed_at":
                cons.consumed_at = _unquote(value)
            else:
                raise LockParseError(f"line {lineno}: unknown consumed_foreign key {key!r}")
            continue
        raise LockParseError(f"line {lineno}: field {key!r} outside any section")

    for c in data.components:
        if not c.id or not c.kind or not c.digest or not c.source_path:
            raise LockParseError(f"component record missing required fields: {c!r}")
    for p in data.plugins:
        if not p.id or not p.version or not p.digest:
            raise LockParseError(f"plugin record missing required fields: {p!r}")
    for c in data.consumed_foreign:
        if not c.id or not c.kind or not c.digest:
            raise LockParseError(f"consumed_foreign record missing required fields: {c!r}")
    return data


def load(path: Path) -> LockData:
    raw = Path(path).read_bytes()
    try:
        return parse(raw.decode("utf-8"))
    except LockParseError as e:
        raise LockParseError(f"{path}: {e}") from e


# ---------------------------------------------------------------------------
# Г-2 + freshness checks
# ---------------------------------------------------------------------------

def check_g2(data: LockData, index=None) -> list[str]:
    """Г-2: plugins[].includes_resolved vs components[] of the SAME lock.

    Structural form (index=None): every referenced (kind, id) must exist
    in components[]. With a SourceIndex, the referenced component must
    also carry the SAME digest in the lock (per-id digest agreement).
    Returns a list of findings; empty = gate holds.
    """
    findings: list[str] = []
    comps = data.component_map()
    for plugin in data.plugins:
        for ref in plugin.includes_resolved:
            kind, _, rid = ref.partition(":")
            comp = comps.get((kind, rid))
            if comp is None:
                findings.append(
                    f"Г-2: plugin {plugin.id} includes_resolved references "
                    f"{ref} missing from this lock's components[]"
                )
            elif index is not None:
                src = index.component(kind, rid)
                if src is None:
                    findings.append(f"Г-2: {ref} (plugin {plugin.id}) not in the source tree")
                elif src.digest != comp.digest:
                    findings.append(
                        f"Г-2: digest mismatch for {ref} (plugin {plugin.id}): "
                        f"lock {comp.digest} vs source {src.digest}"
                    )
    return findings


def _rule_status(registry_text: str, cr_id: str) -> str | None:
    """Status line of one CR section, or None when absent."""
    sections = _RULE_SECTION_RE.finditer(registry_text)
    spans: dict[str, str] = {}
    marks = [(m.start(), m.group(1)) for m in sections]
    for i, (start, cr) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(registry_text)
        spans[cr] = registry_text[start:end]
    body = spans.get(cr_id)
    if body is None:
        return None
    m = _STATUS_RE.search(body)
    return m.group(1).strip() if m else ""


def freshness_findings(
    data: LockData,
    index,
    *,
    head_sha: str | None = None,
) -> list[str]:
    """VG-14 findings: re-resolve (the caller's fresh index over the same
    tree) vs the committed lock. Empty list = the lock is fresh.

    Component freshness is exact (kind, id, version, digest, source_path,
    deps). Rule freshness is SEMANTIC (С-мех/VG-14 оговорка): CR-id
    present in the registry, Status not superseded — the digest is
    install provenance, not a freshness criterion. Extra source
    components/plugins absent from the lock make it stale (it no longer
    covers the tree). Ф3: release-channel locks are verified against the
    release's digest manifest (fetch contour, installer.release); the
    OFFLINE freshness gate does not fetch and reports them as
    unverifiable — fail-closed, documented.
    """
    findings: list[str] = []
    if data.channel == "release":
        findings.append(
            "channel release: offline freshness gate cannot verify a release "
            "lock — re-verify against the release assets (installer.release; "
            "the manifest match runs in the fetch contour)"
        )
        return findings
    if data.generator != GENERATOR:
        findings.append(f"generator drifted: lock={data.generator} engine={GENERATOR}")
    if (
        data.repo_sha and head_sha and data.repo_sha != head_sha
        and data.profile != REPO_LOCK_PROFILE
    ):
        # Dev-channel repo lock: repo_sha is generation provenance (see
        # module docstring) — the bootstrap-commit loop must not stale it.
        # Install-channel locks: strict provenance enforcement stays.
        findings.append(
            f"repo_sha drifted: lock pinned {data.repo_sha[:12]}, current HEAD {head_sha[:12]}"
        )

    lock_comps = data.component_map()
    src_kinds_covered = ("skill", "instruction", "agent", "rule", "prompt")
    for key, lc in sorted(lock_comps.items()):
        kind, comp_id = key
        if kind == "rule":
            status = _rule_status(index.registry_text or "", comp_id)
            if status is None:
                findings.append(f"rule {comp_id}: absent from canon/registry.md — supersede or removal")
            elif "superseded" in status.lower():
                findings.append(f"rule {comp_id}: Status is superseded — re-resolve required (С-мех)")
            continue
        comp = index.component(kind, comp_id)
        if comp is None:
            findings.append(f"{kind}:{comp_id}: not in the current source tree")
            continue
        if lc.version != comp.version:
            findings.append(f"{kind}:{comp_id}: version {lc.version} -> {comp.version}")
        if lc.digest != comp.digest:
            findings.append(f"{kind}:{comp_id}: digest {lc.digest} -> {comp.digest}")
        if lc.source_path != comp.source_path:
            findings.append(f"{kind}:{comp_id}: source_path {lc.source_path} -> {comp.source_path}")
        if sorted(lc.deps) != sorted(comp.deps):
            findings.append(f"{kind}:{comp_id}: deps drifted")
    for (kind, comp_id), comp in sorted(index.components.items()):
        if kind not in src_kinds_covered:
            continue
        if (kind, comp_id) not in lock_comps:
            findings.append(f"{kind}:{comp_id}: in source tree, missing from lock")

    lock_plugins = data.plugin_map()
    for name, lp in sorted(lock_plugins.items()):
        plugin = index.plugins.get(name)
        if plugin is None:
            findings.append(f"plugin:{name}: not in the current source tree")
            continue
        if lp.version != plugin.version:
            findings.append(f"plugin:{name}: version {lp.version} -> {plugin.version}")
        if lp.digest != plugin.digest:
            findings.append(f"plugin:{name}: manifest digest {lp.digest} -> {plugin.digest}")
        members = sorted(
            f"{kind}:{comp_id}" for kind, ids in plugin.members.items() for comp_id in ids
        )
        if sorted(lp.includes_resolved) != members:
            findings.append(f"plugin:{name}: includes_resolved drifted")
    for name in sorted(index.plugins):
        if name not in lock_plugins:
            findings.append(f"plugin:{name}: in source tree, missing from lock")

    findings.extend(check_g2(data))
    return findings


# ---------------------------------------------------------------------------
# CLI: python3 -m installer.lock --check [--root R] [--lock P] | --write
# ---------------------------------------------------------------------------

def _git_head(root: Path) -> str:
    import subprocess

    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return proc.stdout.strip() if proc.returncode == 0 else ""


def check_repo_lock(root: Path, lock_path: Path | None = None) -> tuple[bool, list[str]]:
    """VG-14 machine entry: committed repo lock vs re-resolved sources.

    Returns (fresh, findings). Missing/unparseable lock = not fresh with
    a named finding; a broken source tree surfaces the index's spec code.
    """
    from installer.index import build_index
    from installer.plan import Seed
    from installer.resolver import resolve

    root = Path(root)
    lock_path = Path(lock_path) if lock_path else root / "gcw.lock"
    if not lock_path.is_file():
        return False, [f"no committed lock at {lock_path} — run `python3 -m installer lock --write`"]
    try:
        data = load(lock_path)
    except (LockParseError, UnicodeDecodeError) as e:
        return False, [f"lock unparseable: {e}"]
    index = build_index(root)
    head = _git_head(root)
    findings = freshness_findings(data, index, head_sha=head)
    return (not findings), findings


def render_repo_lock(root: Path) -> LockData:
    """Render the dev-channel repo lock from resolve(all) over `root`.

    installed_at carry-over (review Ф2a P3): an entry whose digest is
    unchanged since the previous lock keeps its previous stamp — a full
    fresh-stamp rewrite would make every render a whole-file diff. Only
    new/changed entries receive a fresh _utc_now() stamp."""
    from installer.index import build_index
    from installer.plan import Seed
    from installer.resolver import resolve

    prev_stamps: dict[tuple[str, str, str], str] = {}
    lock_path = Path(root) / "gcw.lock"
    if lock_path.is_file():
        try:
            prev = load(lock_path)
        except (LockParseError, UnicodeDecodeError, OSError):
            prev = None
        if prev is not None:
            for c in prev.components:
                prev_stamps[(c.kind, c.id, c.digest)] = c.installed_at
            for p in prev.plugins:
                prev_stamps[("plugin", p.id, p.digest)] = p.installed_at

    index = build_index(root)
    result = resolve(index, Seed.all(), source_root=root)
    data = LockData(
        profile=REPO_LOCK_PROFILE,
        channel="git",
        repo_sha=result.repo_sha,
    )
    for step in result.plan:
        if step.is_plugin:
            plugin = index.plugins[step.plugin_name]
            resolved = sorted(
                f"{kind}:{comp_id}"
                for kind, ids in plugin.members.items()
                for comp_id in ids
            )
            data.plugins.append(
                LockPlugin(
                    id=plugin.name,
                    version=plugin.version,
                    digest=plugin.digest,
                    includes_resolved=resolved,
                    installed_at=prev_stamps.get(("plugin", plugin.name, plugin.digest), "")
                    or _utc_now(),
                )
            )
            continue
        comp = index.component(*step.comp_key)
        data.components.append(
            LockComponent(
                id=comp.id,
                kind=comp.kind,
                version=comp.version,
                digest=comp.digest,
                source_path=comp.source_path,
                deps=list(comp.deps),
                installed_at=prev_stamps.get((comp.kind, comp.id, comp.digest), "")
                or _utc_now(),
                installed_via=step.installed_via,
            )
        )
    findings = check_g2(data, index)
    if findings:
        raise RuntimeError("; ".join(findings))
    return data


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    from installer.atomic import write_file_atomic

    ap = argparse.ArgumentParser(
        prog="python3 -m installer.lock",
        description="gcw.lock: CI freshness gate (--check) and dev-lock renderer (--write)",
    )
    ap.add_argument("--check", action="store_true", help="VG-14: re-resolve == committed lock")
    ap.add_argument("--write", action="store_true", help="regenerate the repo-root gcw.lock")
    ap.add_argument("--root", default=None,
                    help="repo root (default: the current working directory — the CI entry "
                         "runs with cwd at the tree under test)")
    ap.add_argument("--lock", default=None, help="lock path override (default <root>/gcw.lock)")
    ap.add_argument("--quiet", action="store_true", help="print nothing on success")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    if args.write:
        data = render_repo_lock(root)
        dst = Path(args.lock) if args.lock else root / "gcw.lock"
        write_file_atomic(dst, data.render().encode("utf-8"))
        if not args.quiet:
            print(
                f"wrote {dst} (components={len(data.components)} plugins={len(data.plugins)} "
                f"repo_sha={data.repo_sha[:12]})"
            )
        return 0
    if args.check:
        try:
            fresh, findings = check_repo_lock(root, Path(args.lock) if args.lock else None)
        except Exception as e:  # surface the spec code, exit 2
            print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr)
            return 2
        if fresh:
            if not args.quiet:
                print("FRESH: committed gcw.lock matches the re-resolved source tree (VG-14)")
            return 0
        print("STALE: committed gcw.lock does not match the re-resolved source tree (VG-14)")
        for f in findings:
            print(f"  - {f}")
        return 1
    ap.error("choose --check or --write")
    return 2


if __name__ == "__main__":
    import sys

    sys.exit(main())
