"""Source index: hub sections first, then legacy carriers (spec §6.2).

Resolve order for the canonical home of a name (transition period,
spec drafts/spec-component-v1.md §6.2):

    hub section (skills/, agents/, instructions/ — F1+)
      -> skills-canonical/ (flat, skills only)
      -> plugins/* in the canonical installer order

All carriers of one name must be byte-identical (parity doctrine);
divergent bytes = NAME-DUP hard error (VG-04), identical carriers are a
legal legacy copy inventoried as such. Works with hub sections empty
(dual-run against legacy installers) and full (post-F4 shape).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from installer.errors import (
    APPLIES_INVALID,
    DEP_FORMAT,
    DEP_PLUGIN,
    DEP_SELF,
    NAME_DUP,
    PIN_HASH,
    PIN_RANGE,
    PLUGIN_OVERLAP,
    PLUGIN_REF,
    SPEC_FIELD,
    SPEC_VERSION,
    InstallerError,
)
from installer.frontmatter import (
    LEGACY_VERSION,
    RULE_ID_RE,
    SEMVER_RE,
    SLUG_RE,
    Passport,
    read_fm_list,
    read_passport,
    split_frontmatter,
)

COMPONENT_KINDS = ("skill", "instruction", "agent", "rule", "prompt")
DEP_KINDS = ("skill", "instruction", "agent", "rule")  # plugin: forbidden in deps (OV-3)

# Canonical picker order for GCW-shipped plugins — copied verbatim from
# scripts/manage_customizations.py (GCW_PLUGIN_ORDER). A parity
# unit test asserts equality with the legacy tuple so the two cannot
# drift apart silently.
DEFAULT_PLUGIN_ORDER = (
    "gcw-executor",
    "gcw-research",
    "gcw-code-review",
    "gcw-troubleshoot",
    "gcw-docs",
    "gcw-vesma",
    "gcw-session",
)

CANON_REGISTRY_REL = "canon/registry.md"
CANON_MANIFEST_REL = "canon/manifest.json"


def plugin_sort_key(name: str) -> tuple[int, int, str]:
    """GCW plugins first in canonical order, then everyone else A->Z.

    Verbatim port of manage_customizations.py:374-379 (_plugin_sort_key).
    """
    try:
        return (0, DEFAULT_PLUGIN_ORDER.index(name), name)
    except ValueError:
        return (1, 0, name)


def file_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def tree_digest(files: dict[str, bytes]) -> str:
    """sha256-tree-v1 catalog digest (schemas/digest-manifest-v1.md §2).

    File level = sha256(bytes); directory level = sha256 over the line
    list ``<file-sha256-hex>  <relpath>\\n`` sorted lexicographically by
    the UTF-8 bytes of relpath (two spaces = the sha256sum output form).
    Rendered in the engine lock-digest space: ``sha256:<hex>`` — the
    exact string gcw.lock pins and release manifests compare byte-equal.

    Ф3 (2026-11): the pre-F3 ``rel\\0bytes\\0`` concatenation is replaced
    by the ratified sha256-tree-v1 formula; every previously rendered
    digest changes, hence the committed dev-channel lock was regenerated
    in the same commit (the §5 cache self-heals by digest mismatch).
    """
    h = hashlib.sha256()
    for rel in sorted(files, key=lambda r: r.encode("utf-8")):
        h.update(hashlib.sha256(files[rel]).hexdigest().encode("ascii"))
        h.update(b"  ")
        h.update(rel.encode("utf-8"))
        h.update(b"\n")
    return "sha256:" + h.hexdigest()


@dataclass
class Component:
    """One indexed component; the canonical home is `carriers[0]`."""

    kind: str
    id: str
    version: str | None  # None for rule (К-3: registry-level versioning)
    source_path: str  # repo-relative; dir for skill, file otherwise (F-06/R-01)
    digest: str  # sha256:... — spec §7 `sha256` == gcw.lock `digest`
    deps: list[str] = field(default_factory=list)
    applies_to: list[str] = field(default_factory=list)
    has_passport: bool = False
    carriers: list[str] = field(default_factory=list)  # canonical first
    files: dict[str, bytes] = field(default_factory=dict)  # rel-under-carrier -> bytes
    display_name: str | None = None  # harness `name` — display only (F-01)
    # `related:` frontmatter listing (design §6 mode table / в.6): display
    # and opt-in --with-related ONLY — never part of the deps graph and
    # never in the lock (spec §4.5: cross-links stay prose; the explicit
    # list form is a convenience the engine may act on only by flag).
    related: list[str] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str]:
        return (self.kind, self.id)

    @property
    def ref(self) -> str:
        return f"{self.kind}:{self.id}"


@dataclass
class Plugin:
    """plugin.json manifest — aggregator, not a kind (К-2/в.7)."""

    name: str
    version: str
    dir_rel: str
    manifest: dict = field(default_factory=dict)
    digest: str = ""
    includes: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    # Exact-match version pins per spec §5.4(6): `{name, version}` forms
    # are validated at index time (PIN-RANGE on non-X.Y.Z) and enforced
    # at resolve time (resolver.py) against the target plugin's version.
    dependency_pins: dict[str, str] = field(default_factory=dict)
    # Operational (soft) edges [ORG-v2]/S4.5: manifest recommends[], the K1
    # class of the R2 degradation report — advisory forever (rule R2, ADR
    # 0040 "Operational edges → hard dependencies — Rejected"): they never
    # enter the dependency graph, and a dangling target is degradation
    # bookkeeping (stale), never an index-time failure.
    recommends: list[str] = field(default_factory=list)
    members: dict[str, list[str]] = field(default_factory=dict)  # kind -> ids
    prompts: list[str] = field(default_factory=list)

    @property
    def ref(self) -> str:
        return f"plugin:{self.name}"


@dataclass
class SourceIndex:
    root: Path
    components: dict[tuple[str, str], Component] = field(default_factory=dict)
    plugins: dict[str, Plugin] = field(default_factory=dict)
    plugin_order: list[str] = field(default_factory=list)
    registry_text: str | None = None
    registry_digest: str | None = None
    warnings: list[str] = field(default_factory=list)
    # Ф3 release channel: provenance of the byte source this index was
    # built over ("" = dev tree; "release:<tag>" = an unpacked,
    # digest-verified release staging tree). The resolver refuses a
    # release channel over any other provenance — a plan must never be
    # annotated release@ while its bytes come from a different epoch.
    source_epoch: str = ""

    def component(self, kind: str, comp_id: str) -> Component | None:
        return self.components.get((kind, comp_id))

    def skill(self, name: str) -> Component | None:
        return self.components.get(("skill", name))

    def agent(self, stem: str) -> Component | None:
        return self.components.get(("agent", stem))


def _slug_or_fail(kind: str, comp_id: str, where: str) -> None:
    """F-12 id re-validation at the index boundary (design §2.3)."""
    if kind == "rule":
        if not RULE_ID_RE.match(comp_id):
            raise InstallerError(SPEC_FIELD, f"{where}: bad rule id {comp_id!r} (want CR-NNN)")
        return
    if not SLUG_RE.match(comp_id) or len(comp_id) > 64:
        raise InstallerError(
            SPEC_FIELD, f"{where}: bad {kind} id {comp_id!r} (slug pattern/64 limit)"
        )


def _version_or_fail(version: str, where: str) -> None:
    if not SEMVER_RE.match(version):
        raise InstallerError(
            SPEC_VERSION, f"{where}: version {version!r} is not strict semver X.Y.Z"
        )


def _validate_deps(passport: Passport, where: str) -> list[str]:
    deps: list[str] = []
    for dep in passport.deps:
        if ":" not in dep:
            raise InstallerError(DEP_FORMAT, f"{where}: dep {dep!r} is not kind:id")
        kind, _, dep_id = dep.partition(":")
        if kind not in DEP_KINDS:
            if kind == "plugin":
                raise InstallerError(
                    DEP_PLUGIN, f"{where}: component deps cannot target a plugin ({dep})"
                )
            raise InstallerError(DEP_FORMAT, f"{where}: dep {dep!r} has unknown kind")
        if dep_id == passport.id and kind == passport.kind:
            raise InstallerError(DEP_SELF, f"{where}: component depends on itself")
        deps.append(dep)
    return deps


def _read_component_files(path: Path, *, is_dir: bool) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if is_dir:
        for f in sorted(path.rglob("*")):
            if f.is_file() and not f.is_symlink():
                files[f.relative_to(path).as_posix()] = f.read_bytes()
    else:
        files[path.name] = path.read_bytes()
    return files


def _register(
    index: SourceIndex,
    *,
    kind: str,
    comp_id: str,
    carrier: Path,
    files: dict[str, bytes],
    passport: Passport,
    deps: list[str],
    display_name: str | None,
    related: list[str] | None = None,
) -> None:
    """Register one carrier under its (kind, id), enforcing NAME-DUP (VG-04)."""
    digest = tree_digest(files)
    key = (kind, comp_id)
    rel = carrier.relative_to(index.root).as_posix()
    existing = index.components.get(key)
    if existing is None:
        index.components[key] = Component(
            kind=kind,
            id=comp_id,
            version=None if kind == "rule" else passport.version,
            source_path=rel,
            digest=digest,
            deps=deps,
            applies_to=passport.applies_to,
            has_passport=passport.has_passport,
            carriers=[rel],
            files=files,
            display_name=display_name,
            related=list(related or []),
        )
        return
    if existing.digest != digest:
        # Two DIFFERENT components of one kind sharing an id (VG-04);
        # byte-identical carriers are a legal legacy copy (spec §6.2).
        raise InstallerError(
            NAME_DUP,
            f"two different components of kind {kind} share id {comp_id!r}: "
            f"{existing.carriers[0]} vs {rel}",
        )
    existing.carriers.append(rel)


def _scan_skill_dir_carrier(index: SourceIndex, d: Path) -> None:
    if not (d.is_dir() and (d / "SKILL.md").is_file()):
        return
    comp_id = d.name
    _slug_or_fail("skill", comp_id, str(d))
    files = _read_component_files(d, is_dir=True)
    text = files.get("SKILL.md", b"").decode("utf-8", errors="replace")
    passport = read_passport(kind="skill", comp_id=comp_id, text=text)
    _version_or_fail(passport.version, str(d))
    deps = _validate_deps(passport, str(d))
    if passport.applies_to:
        raise InstallerError(APPLIES_INVALID, f"{d}: applies-to is only valid on instructions")
    scalars, fm_lines, _ = split_frontmatter(text)
    _register(
        index,
        kind="skill",
        comp_id=comp_id,
        carrier=d,
        files=files,
        passport=passport,
        deps=deps,
        display_name=scalars.get("name"),
        related=read_fm_list(fm_lines, "related"),
    )


def _scan_skill_trees(index: SourceIndex, base: Path) -> None:
    if not base.is_dir():
        return
    for d in sorted(base.iterdir()):
        _scan_skill_dir_carrier(index, d)


def _scan_flat_canonical(index: SourceIndex, base: Path) -> None:
    if not base.is_dir():
        return
    for f in sorted(base.glob("*.SKILL.md")):
        comp_id = f.name[: -len(".SKILL.md")]
        _slug_or_fail("skill", comp_id, str(f))
        text = f.read_bytes().decode("utf-8", errors="replace")
        passport = read_passport(kind="skill", comp_id=comp_id, text=text)
        _version_or_fail(passport.version, str(f))
        deps = _validate_deps(passport, str(f))
        if passport.applies_to:
            raise InstallerError(APPLIES_INVALID, f"{f}: applies-to is only valid on instructions")
        scalars, fm_lines, _ = split_frontmatter(text)
        # Flat form: the component tree is the single file named SKILL.md.
        _register(
            index,
            kind="skill",
            comp_id=comp_id,
            carrier=f,
            files={"SKILL.md": text.encode("utf-8")},
            passport=passport,
            deps=deps,
            display_name=scalars.get("name"),
            related=read_fm_list(fm_lines, "related"),
        )


def _scan_agents(index: SourceIndex, base: Path) -> None:
    if not base.is_dir():
        return
    for f in sorted(base.glob("*.agent.md")):
        stem = f.name[: -len(".agent.md")]
        _slug_or_fail("agent", stem, str(f))
        text = f.read_bytes().decode("utf-8", errors="replace")
        passport = read_passport(kind="agent", comp_id=stem, text=text)
        _version_or_fail(passport.version, str(f))
        deps = _validate_deps(passport, str(f))
        if passport.applies_to:
            raise InstallerError(APPLIES_INVALID, f"{f}: applies-to is only valid on instructions")
        scalars, fm_lines, _ = split_frontmatter(text)
        _register(
            index,
            kind="agent",
            comp_id=stem,
            carrier=f,
            files={f.name: f.read_bytes()},
            passport=passport,
            deps=deps,
            display_name=scalars.get("name"),
            related=read_fm_list(fm_lines, "related"),
        )


def _scan_instructions(index: SourceIndex, base: Path) -> None:
    if not base.is_dir():
        return
    for f in sorted(base.glob("*.instructions.md")):
        stem = f.name[: -len(".instructions.md")]
        _slug_or_fail("instruction", stem, str(f))
        text = f.read_bytes().decode("utf-8", errors="replace")
        passport = read_passport(kind="instruction", comp_id=stem, text=text)
        _version_or_fail(passport.version, str(f))
        deps = _validate_deps(passport, str(f))
        if not passport.applies_to:
            raise InstallerError(APPLIES_INVALID, f"{f}: instruction has no applies-to/applyTo")
        _, fm_lines, _ = split_frontmatter(text)
        _register(
            index,
            kind="instruction",
            comp_id=stem,
            carrier=f,
            files={f.name: f.read_bytes()},
            passport=passport,
            deps=deps,
            display_name=None,
            related=read_fm_list(fm_lines, "related"),
        )


def _scan_prompts(index: SourceIndex, base: Path) -> None:
    if not base.is_dir():
        return
    for f in sorted(base.glob("*.prompt.md")):
        stem = f.name[: -len(".prompt.md")]
        _slug_or_fail("prompt", stem, str(f))
        key = ("prompt", stem)
        data = f.read_bytes()
        # Uniform digest convention (F2): every kind's lock digest is the
        # order-stable tree digest of its files dict — prompts included
        # (the raw file sha256 split the digest space and broke the §5
        # cache/rollback verify, which is kind-agnostic).
        digest = tree_digest({f.name: data})
        rel = f.relative_to(index.root).as_posix()
        existing = index.components.get(key)
        if existing is not None:
            # Same NAME-DUP contract as every other kind (VG-04): byte-
            # identical carriers are a legal legacy copy, divergent bytes
            # are a hard error — no silent "carrier wins" (review P2-5).
            if existing.digest != digest:
                raise InstallerError(
                    NAME_DUP,
                    f"two different prompt carriers share id {stem!r}: "
                    f"{existing.carriers[0]} vs {rel}",
                )
            existing.carriers.append(rel)
            continue
        index.components[key] = Component(
            kind="prompt",
            id=stem,
            version=LEGACY_VERSION,
            source_path=rel,
            digest=digest,
            files={f.name: data},
            carriers=[rel],
        )


def _scan_rules(index: SourceIndex) -> None:
    reg = index.root / CANON_REGISTRY_REL
    if not reg.is_file():
        return
    data = reg.read_bytes()
    index.registry_text = data.decode("utf-8", errors="replace")
    index.registry_digest = file_digest(data)
    reg_rel = reg.relative_to(index.root).as_posix()
    for m in re.finditer(r"^### (CR-\d+)\s*$", index.registry_text, re.M):
        cr_id = m.group(1)
        index.components[("rule", cr_id)] = Component(
            kind="rule",
            id=cr_id,
            version=None,  # К-3: rules are registry-level
            source_path=reg_rel,
            digest=index.registry_digest,  # provenance of the install (Г-3)
            deps=[],
            has_passport=True,  # the registry is canonical by construction (spec §8.1)
            carriers=[reg_rel],
            files={},
        )
    # Canon sha256 pin (VG-10): dev-channel runtime surface = loud warning,
    # release channel refuses (F3) — design §2.4/в.9.
    man = index.root / CANON_MANIFEST_REL
    if man.is_file():
        try:
            expected = str(json.loads(man.read_text(encoding="utf-8")).get("sha256") or "")
        except (ValueError, OSError):
            expected = ""
        actual = hashlib.sha256(data).hexdigest()
        if expected and actual != expected:
            index.warnings.append(
                "canon sha256 mismatch: canon/manifest.json pin "
                f"{expected} != actual {actual} — registry unverified (VG-10 runtime warning)"
            )


def _load_plugin_manifest(index: SourceIndex, d: Path) -> Plugin:
    mpath = d / "plugin.json"
    raw = mpath.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError as e:
        raise InstallerError(SPEC_FIELD, f"{mpath}: manifest is not valid JSON ({e})") from e
    name = str(data.get("name", d.name))
    _slug_or_fail("prompt", name, str(mpath))  # plugin names share the slug shape (schema)
    version = str(data.get("version", LEGACY_VERSION))
    _version_or_fail(version, str(mpath))
    includes = [str(x) for x in data.get("includes", []) or []]
    dependencies: list[str] = []
    dependency_pins: dict[str, str] = {}
    for dep in data.get("dependencies", []) or []:
        if isinstance(dep, dict):
            dep_name = str(dep.get("name", ""))
            dep_ver = str(dep.get("version", ""))
            if dep_ver and not SEMVER_RE.match(dep_ver):
                raise InstallerError(
                    PIN_RANGE,
                    f"{mpath}: dependency {dep_name!r} pins range {dep_ver!r} — exact X.Y.Z only",
                )
            if dep_ver:
                dependency_pins[dep_name] = dep_ver
            dependencies.append(dep_name)
        else:
            dependencies.append(str(dep))
    if "sha256" in data:
        raise InstallerError(
            PIN_HASH, f"{mpath}: sha256 pins are forbidden in handwritten manifests"
        )
    if name in index.plugins:
        raise InstallerError(NAME_DUP, f"plugin name {name!r} declared twice")
    for ref in includes + dependencies:
        if ref == name:
            raise InstallerError(PLUGIN_REF, f"{mpath}: plugin {name!r} references itself")
    overlap = sorted(set(includes) & set(dependencies))
    if overlap:
        raise InstallerError(
            PLUGIN_OVERLAP,
            f"{mpath}: includes ∩ dependencies ≠ ∅ ({', '.join(overlap)})",
        )
    return Plugin(
        name=name,
        version=version,
        dir_rel=d.relative_to(index.root).as_posix(),
        manifest=data,
        digest=file_digest(raw),
        includes=includes,
        dependencies=dependencies,
        dependency_pins=dependency_pins,
        recommends=[str(x) for x in data.get("recommends", []) or []],
        members={
            "skill": [str(x) for x in data.get("skills", []) or []],
            "agent": [str(x) for x in data.get("agents", []) or []],
            "instruction": [str(x) for x in data.get("instructions", []) or []],
        },
        prompts=[str(x) for x in data.get("prompts", []) or []],
    )


def _check_plugin_refs(index: SourceIndex) -> None:
    """PLUGIN-REF: includes/dependencies/members must resolve (design §2.4).

    Legacy installers warned-and-skipped missing members
    (manage_customizations.py:1002-1030, 1128-1133); the engine is
    fail-closed — nothing installs.
    """
    for plugin in index.plugins.values():
        for ref in plugin.includes + plugin.dependencies:
            if ref not in index.plugins:
                raise InstallerError(
                    PLUGIN_REF,
                    f"plugins/{plugin.name}/plugin.json: references unknown plugin {ref!r}",
                )
        for kind, ids in plugin.members.items():
            for comp_id in ids:
                if (kind, comp_id) not in index.components:
                    raise InstallerError(
                        PLUGIN_REF,
                        f"plugins/{plugin.name}/plugin.json: member {kind}:{comp_id} not found "
                        "in source tree",
                    )
        for stem in plugin.prompts:
            if ("prompt", stem) not in index.components:
                raise InstallerError(
                    PLUGIN_REF,
                    f"plugins/{plugin.name}/plugin.json: prompt {stem!r} not found in source tree",
                )


def build_index(
    root: Path,
    *,
    plugin_order: tuple[str, ...] = DEFAULT_PLUGIN_ORDER,
) -> SourceIndex:
    """Index the source tree; hub sections first, legacy carriers after.

    Raises InstallerError (fail-closed) on any spec violation; identical
    byte carriers are accepted as legacy copies.
    """
    root = Path(root)
    index = SourceIndex(root=root)
    # --- hub sections (F1+, canonical home) -------------------------------
    _scan_skill_trees(index, root / "skills")
    _scan_agents(index, root / "agents")
    _scan_instructions(index, root / "instructions")
    # --- legacy carriers (spec §8.2) ---------------------------------------
    _scan_flat_canonical(index, root / "skills-canonical")
    plugins_base = root / "plugins"
    ordered: list[Path] = []
    if plugins_base.is_dir():
        ordered = sorted(plugins_base.iterdir(), key=lambda p: plugin_sort_key(p.name))
    for d in ordered:
        _scan_skill_trees(index, d / "skills")
    for d in ordered:
        _scan_agents(index, d / "agents")
    _scan_instructions(index, root / ".github" / "instructions")
    for d in ordered:
        _scan_instructions(index, d / "instructions")
    for d in ordered:
        _scan_prompts(index, d / "prompts")
    _scan_rules(index)
    for d in ordered:
        if (d / "plugin.json").is_file():
            plugin = _load_plugin_manifest(index, d)
            index.plugins[plugin.name] = plugin
    _check_plugin_refs(index)
    index.plugin_order = [p.name for p in index.plugins.values()]
    return index
