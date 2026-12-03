"""Component passport frontmatter (spec drafts/spec-component-v1.md §4).

Minimal, dependency-free parsing of the additive passport fields
(`kind`, `version`, `deps`, `applies-to` / legacy alias `applyTo`) on top
of existing harness frontmatter. Harness fields stay unparsed — they are
owned by their own contracts (spec §1, §4.7).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from installer.errors import DEP_FORMAT, InstallerError

_FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)
_SCALAR_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$")
_LIST_ITEM_RE = re.compile(r"^\s+-\s+(.+?)\s*$")
_KEY_LINE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):")

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # spec §4.2
RULE_ID_RE = re.compile(r"^CR-[0-9]{3}$")  # spec §3.1
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")  # spec §4.4 — strict X.Y.Z
LEGACY_VERSION = "0.0.0"  # spec §8.3

@dataclass
class Passport:
    """The seven-field machine interface of a component (spec §7)."""

    kind: str
    id: str
    version: str
    deps: list[str] = field(default_factory=list)
    applies_to: list[str] = field(default_factory=list)
    has_passport: bool = False  # False => legacy component (spec §8.1)

    @property
    def is_legacy(self) -> bool:
        return not self.has_passport


def split_frontmatter(text: str) -> tuple[dict[str, str], list[str], str]:
    """Split markdown into (scalar map, raw fm lines, body).

    Scalar `key: value` lines are captured; block lists are collected
    separately by `_fm_list`. Mirrors the parser shape of
    integrations/zcode/install_zcode.py:370-400 (kept local so the engine
    core has no legacy dependency).
    """
    m = _FM_RE.match(text)
    if not m:
        return {}, [], text
    fm_raw, body = m.group(1), text[m.end():]
    scalars: dict[str, str] = {}
    for line in fm_raw.splitlines():
        km = _SCALAR_RE.match(line)
        if km:
            v = km.group(2).strip()
            if v and not v.startswith(("[", "-")):
                scalars[km.group(1)] = _unquote(v)
    return scalars, fm_raw.splitlines(), body


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def _fm_list(fm_lines: list[str], *keys: str) -> list[str]:
    """Collect `- item` entries under any of `keys` in raw fm lines."""
    out: list[str] = []
    in_key = False
    active = set()
    for line in fm_lines:
        km = _KEY_LINE_RE.match(line)
        if km:
            in_key = km.group(1) in keys
            active = {km.group(1)}
            continue
        if in_key:
            m = _LIST_ITEM_RE.match(line)
            if m:
                out.append(_unquote(m.group(1)))
    return out


# Public alias for engine-side readers of NON-passport list fields (the
# `related:` listing of design §6/в.6 — never part of the deps graph).
read_fm_list = _fm_list


def read_passport(*, kind: str, comp_id: str, text: str) -> Passport:
    """Extract the passport from one component's source text.

    Kind comes from location (spec §8.2), id from the file identity
    (stem for instruction/agent; catalog name for skill — spec §4.2/F-01).
    Missing explicit fields mean legacy: version 0.0.0, deps [] (§8.3).
    """
    scalars, fm_lines, _ = split_frontmatter(text)
    _refuse_inline_lists(fm_lines)
    # Legacy = no part of the passport present at all (spec §8.1); any one
    # of kind/version/deps marks the component as passport-carrying.
    list_keys = _list_keys(fm_lines)
    has_passport = (
        "kind" in scalars
        or "version" in scalars
        or "deps" in scalars
        or "deps" in list_keys
    )

    version = scalars.get("version", LEGACY_VERSION)
    deps = _fm_list(fm_lines, "deps")
    applies_raw = _fm_list(fm_lines, "applies-to", "applyTo")
    applies_scalar = scalars.get("applies-to") or scalars.get("applyTo")
    if applies_scalar:
        applies_raw = [applies_scalar] + applies_raw

    return Passport(
        kind=kind,
        id=comp_id,
        version=version,
        deps=deps,
        applies_to=applies_raw,
        has_passport=has_passport,
    )


_INLINE_LIST_RE = re.compile(r"^(deps|applies-to|applyTo):\s*(\[|-).*$")


def _refuse_inline_lists(fm_lines: list[str]) -> None:
    """DEP-FORMAT: a passport list field written as an inline value.

    `deps: [skill:x]` or `applies-to: - all` on one line would be silently
    dropped by the block-list parser (the scalar branch skips `[`/`-`
    values), producing an invisible dependency-less component. Fail-closed
    instead: the block-list form is the only accepted spelling.
    """
    for line in fm_lines:
        if _INLINE_LIST_RE.match(line):
            key = line.split(":", 1)[0].strip()
            raise InstallerError(
                DEP_FORMAT,
                f"passport field {key!r} uses an inline list value "
                f"({line.strip()!r}) — write it as a block list:\n{key}:\n  - item",
            )


def _list_keys(fm_lines: list[str]) -> set[str]:
    keys: set[str] = set()
    for line in fm_lines:
        km = _KEY_LINE_RE.match(line)
        if km and (line.rstrip().endswith(":") or _LIST_ITEM_RE.match(line)):
            keys.add(km.group(1))
    return keys
