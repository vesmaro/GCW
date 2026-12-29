"""Fingerprint matching for the argv shield (GCW secrets boundary, wave-2).

The shield never holds secret VALUES as state: it carries only the wave-1
fingerprint records (sha256 16-hex prefix + source label + value length,
see ``secrets_boundary.registry``) and matches candidate argv tokens by
hashing them with the same algorithm:

    sha256(token.encode("utf-8", errors="replace")).hexdigest()[:16]

A match kind is ``literal`` — a whole argv token equal to a registered
value — or ``key-value``: a ``NAME=value`` / ``--opt=value`` composed
token whose part after the first ``=`` equals a registered value (the
``podman run -e KEY=value`` form of incident #103). Both work without
holding values: the candidate text is hashed and the hash is looked up.
As of v3 a third position exists — ``key-value-nested``: tokens with a
second ``=`` (the ``podman exec --env=KEY=value`` double composition)
are also tried against the part after every deeper ``=`` boundary,
closing the blind spot where wave-2 reported 0 hits on argvs that
carried registered secrets.

Two more match kinds — ``base64`` / ``hex`` (and the composed
``key-value-base64`` / ``key-value-hex``) — fire when the token equals a
STANDARD-ALPHABET base64 or hex encoding of a registered value. The
shield still holds no values: wave-1's registry build computes the
fingerprints of those encoded forms (sidecar records labelled with
``kind``), and this module only stores and looks them up. Derived kinds
are ON by default as of v2 (measured false-positive rate 0 on the clean
corpus — see ``registry_cache.DEFAULT_DERIVED``) and controllable:
``GCW_ARGV_SHIELD_DERIVED=0`` or the CLI ``--no-derived`` flags turn
them off, ``=1`` / ``--derived`` force them on — the base64/hex form of
a short value CAN coincide with an ordinary token, which would be a
false WARN, never a value reveal. Fragments, prefixes and split forms
remain NOT matched: a 64-bit fingerprint cannot confirm a fragment
without holding the value, which the shield refuses to do.
"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable, NamedTuple

#: Wave-1 fingerprint width: first 16 hex chars of sha256.
FP16_RE = re.compile(r"^[0-9a-f]{16}$")

#: Record ``kind`` vocabulary of the sidecar (parallel contract with
#: ``secrets_boundary.registry`` — that package owns the values and
#: writes the derived fingerprints at build time; this package never
#: imports it, mirroring the duplicated ``_sha16`` contract).
KIND_LITERAL = "literal"
KIND_BASE64 = "base64"
KIND_HEX = "hex"
_RECORD_KINDS = frozenset({KIND_LITERAL, KIND_BASE64, KIND_HEX})

#: Whole argv token equals a registered value.
MATCH_LITERAL = "literal"
#: ``NAME=value`` composition whose value part equals a registered value.
MATCH_KEY_VALUE = "key-value"
#: Whole argv token equals the base64/hex encoding of a registered value.
MATCH_BASE64 = "base64"
MATCH_HEX = "hex"
#: Composition whose value part equals an encoded form (``-e KEY=<b64>``).
MATCH_KV_BASE64 = "key-value-base64"
MATCH_KV_HEX = "key-value-hex"
#: Nested composition (v3): the token carries a second ``=`` and the
#: part after it equals a registered value — the ``--env=KEY=value``
#: form of the distrobox-enter full-env passthrough (incident 17.12 /
#: 29.12 class: VS Code attach argv). Wave-2 matched only the part
#: after the FIRST ``=``, which for this shape is ``KEY=value`` — a
#: structural blind spot: the sweeper reported 0 hits on argvs carrying
#: a measured 10 registered secrets.
MATCH_KV_NESTED = "key-value-nested"
MATCH_KV_BASE64_NESTED = "key-value-base64-nested"
MATCH_KV_HEX_NESTED = "key-value-hex-nested"

#: Match positions inside a token: whole, part after the first ``=``,
#: part after any deeper ``=`` (nested composition).
_POS_WHOLE = 0
_POS_KEY_VALUE = 1
_POS_NESTED = 2

#: (record kind, position) -> reported match kind.
_MATCH_BY_POSITION = {
    (KIND_LITERAL, _POS_WHOLE): MATCH_LITERAL,
    (KIND_LITERAL, _POS_KEY_VALUE): MATCH_KEY_VALUE,
    (KIND_LITERAL, _POS_NESTED): MATCH_KV_NESTED,
    (KIND_BASE64, _POS_WHOLE): MATCH_BASE64,
    (KIND_BASE64, _POS_KEY_VALUE): MATCH_KV_BASE64,
    (KIND_BASE64, _POS_NESTED): MATCH_KV_BASE64_NESTED,
    (KIND_HEX, _POS_WHOLE): MATCH_HEX,
    (KIND_HEX, _POS_KEY_VALUE): MATCH_KV_HEX,
    (KIND_HEX, _POS_NESTED): MATCH_KV_HEX_NESTED,
}


class ShieldError(RuntimeError):
    """Typed failure of a shield operation (missing/corrupt store, ...).

    Messages carry paths and counts only — never token contents.
    """


class ArgHit(NamedTuple):
    """One pre-spawn match: argv position + attribution. Never the value."""

    index: int
    label: str
    match: str


def _sha16_text(text: str) -> str:
    """Wave-1 fingerprint of a str (same encode contract as
    ``secrets_boundary.registry._sha16``)."""
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


def _sha16_bytes(token: bytes) -> str:
    """Fingerprint of a raw cmdline token: decode with the standard
    replacement handler first, so invalid bytes canonicalize the same way
    wave-1 ``str`` values do (valid UTF-8 round-trips unchanged)."""
    return _sha16_text(token.decode("utf-8", errors="replace"))


class ShieldIndex:
    """Immutable lookup of fingerprints -> [(source label, length, kind)].

    Built from wave-1 sidecar records (or the shield cache mirror).
    Malformed records are skipped and counted in ``skipped_records`` —
    one broken line never disables the whole shield. Records with
    ``kind`` base64/hex (fingerprints of encoded forms, computed by the
    wave-1 build) participate only when ``derived`` is True.
    """

    def __init__(self, entries: dict[str, list[tuple[str, int, str]]] | None = None,
                 skipped_records: int = 0, derived: bool = False) -> None:
        self._entries: dict[str, tuple[tuple[str, int, str], ...]] = {
            fp: tuple(triples) for fp, triples in (entries or {}).items()
        }
        self.skipped_records = skipped_records
        self.derived = derived
        lengths = [length for triples in self._entries.values()
                   for _label, length, _kind in triples]
        # Tokens shorter than the shortest admitted value cannot match;
        # 0 keeps an empty index fully permissive (it matches nothing anyway).
        self.min_length: int = min(lengths) if lengths else 0

    @classmethod
    def from_records(cls, records: Iterable[object],
                     derived: bool = False) -> "ShieldIndex":
        """Build from raw sidecar/cache records (dicts with sha256/source/
        length and an optional ``kind``; a missing kind means ``literal``)."""
        entries: dict[str, list[tuple[str, int, str]]] = {}
        skipped = 0
        for rec in records:
            if not isinstance(rec, dict):
                skipped += 1
                continue
            fp = rec.get("sha256")
            label = rec.get("source")
            length = rec.get("length")
            kind = rec.get("kind", KIND_LITERAL)
            if (not isinstance(fp, str) or not FP16_RE.match(fp)
                    or not isinstance(label, str) or not label
                    or not isinstance(length, int) or isinstance(length, bool)
                    or length < 0
                    or not isinstance(kind, str) or kind not in _RECORD_KINDS):
                skipped += 1
                continue
            entries.setdefault(fp, []).append((label, length, kind))
        return cls(entries, skipped, derived)

    @property
    def value_count(self) -> int:
        """Distinct fingerprints in the index (includes derived forms;
        reports that want the registered-VALUE count should use
        :attr:`literal_value_count`)."""
        return len(self._entries)

    @property
    def literal_value_count(self) -> int:
        """Distinct literal fingerprints — the closest index-level proxy
        for "how many distinct values are registered" (values themselves
        are never held)."""
        return sum(1 for triples in self._entries.values()
                   if any(kind == KIND_LITERAL for _label, _length, kind in triples))

    @property
    def record_count(self) -> int:
        """Admitted records (a value with two source labels counts twice)."""
        return sum(len(triples) for triples in self._entries.values())

    @property
    def derived_record_count(self) -> int:
        """Admitted records whose kind is base64/hex (encoded forms)."""
        return sum(1 for triples in self._entries.values()
                   for _label, _length, kind in triples if kind != KIND_LITERAL)

    def match_str(self, token: str) -> tuple[tuple[str, str], ...]:
        """(label, match kind) pairs for a str token, store order."""
        return self._match_text(token)

    def match_bytes(self, token: bytes) -> tuple[tuple[str, str], ...]:
        """Same as :meth:`match_str` for a raw /proc cmdline token."""
        return self._match_text(token.decode("utf-8", errors="replace"))

    def _match_text(self, text: str) -> tuple[tuple[str, str], ...]:
        """Hash-based lookup: whole token + the part after EVERY ``=``
        boundary. The part after the first ``=`` is the wave-2
        key-value composition; deeper parts (v3) cover the nested
        ``--env=KEY=value`` shape — and, because every suffix after an
        ``=`` is hashed, a registered value that itself contains ``=``
        is still found (the correct env-value decomposition of
        ``--env=KEY=A=B`` is the suffix after the KEY boundary).
        Matching is hash equality against a 64-bit sha256 prefix —
        negligible false-positive rate; a collision would produce a
        false hit that still never reveals the value. Records whose
        kind is not ``literal`` (fingerprints of encoded forms)
        participate only when ``derived`` is on."""
        if not self._entries or len(text) < self.min_length:
            return ()
        found: list[tuple[str, str]] = []
        for label, _length, kind in self._entries.get(_sha16_text(text), ()):
            if kind != KIND_LITERAL and not self.derived:
                continue
            found.append((label, _MATCH_BY_POSITION[(kind, _POS_WHOLE)]))
        start = 0
        position = _POS_KEY_VALUE
        while True:
            eq = text.find("=", start)
            if eq == -1:
                break
            value_part = text[eq + 1:]
            if len(value_part) >= self.min_length:
                for label, _length, kind in self._entries.get(_sha16_text(value_part), ()):
                    if kind != KIND_LITERAL and not self.derived:
                        continue
                    found.append((label, _MATCH_BY_POSITION[(kind, position)]))
            start = eq + 1
            position = _POS_NESTED
        return tuple(found)

    def match_argv(self, argv: Iterable[object]) -> list[ArgHit]:
        """Match every argv element; one ArgHit per (position, label, kind).

        Non-string elements are rejected without embedding their contents
        into the error message (type name only).
        """
        hits: list[ArgHit] = []
        for position, token in enumerate(argv):
            if not isinstance(token, str):
                raise TypeError(
                    f"argv[{position}] must be str, got {type(token).__name__}"
                )
            for label, kind in self.match_str(token):
                hits.append(ArgHit(index=position, label=label, match=kind))
        return hits
