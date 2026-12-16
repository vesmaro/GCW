"""Leak-form detector (GCW issue #105 — DETECTION class, never masks).

Second independent signal for the compliance ring: given the registry of
literal values, find spans where a value appears in a DERIVED form:

  * ``literal``          — the value verbatim;
  * ``whitespace-split`` — the value broken by line breaks / whitespace
                           (non-whitespace chars in order);
  * ``json-escape``      — JSON-escaped text (``\\n``, ``\\t``, ``\\"``,
                           ``\\uXXXX``) that decodes to the value, with or
                           without the escapes themselves being whitespace;
  * ``concat-split``     — chunks glued with quotes / ``+`` (shell or
                           string-concatenation style);
  * ``base64``           — standard or urlsafe base64 of the value,
                           padded or not, also when whitespace-wrapped;
  * ``hex``              — hex of the value (lower/upper, ``\\xNN`` escapes);
  * ``vendor-prefixed``  — a configured vendor prefix glued to the value
                           (optional ``config.json`` in the state dir).

Detection is read-only: spans refer into the ORIGINAL text, the input is
never modified and nothing is ever written or masked here. Cost scales
linearly with (values x variants); the runner decides how often to invoke
this (masking stays the cheap first line of defence).
"""
from __future__ import annotations

import base64
import re
from typing import TYPE_CHECKING, Callable, List, Tuple

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .registry import Registry

FormSpan = Tuple[str, int, int]

FORM_LITERAL = "literal"
FORM_WHITESPACE_SPLIT = "whitespace-split"
FORM_JSON_ESCAPE = "json-escape"
FORM_CONCAT_SPLIT = "concat-split"
FORM_BASE64 = "base64"
FORM_HEX = "hex"
FORM_VENDOR_PREFIXED = "vendor-prefixed"

_CONCAT_DROP_CHARS = "'\"+"
_JSON_SIMPLE_ESCAPES = {
    '"': '"', "\\": "\\", "/": "/",
    "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
}
#: Transformed needles shorter than this are skipped: after normalization a
#: shorter needle could match blanket spans (pure noise, no signal value).
_MIN_NEEDLE = 4

# Candidate runs for the compress scans (regex = fast run locator; the exact
# drop decision stays with drop()). The explicit extras cover every
# str.isspace() char the \s class may miss. Missing a candidate would lose
# matches; extra candidates are trimmed harmlessly.
_WS_CAND = re.compile(r"[\s\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+")
_CONCAT_CAND = re.compile(
    r"[\s\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000'\"+]+"
)


def _is_ws(ch: str) -> bool:
    return ch.isspace()


def _is_concat_drop(ch: str) -> bool:
    return ch.isspace() or ch in _CONCAT_DROP_CHARS


def _identity(value: str) -> str:
    return value


def _compress(text: str, drop: Callable[[str], bool],
              candidates: "re.Pattern") -> Tuple[str, List[int]]:
    """Drop chars; return (compressed text, view-pos -> original-pos map).

    Regex finds candidate runs (C speed); only run edges are verified with
    ``drop`` per char, so the Python-level work is proportional to the
    number of runs, not the text length.
    """
    out: List[str] = []
    idx: List[int] = []
    pos = 0
    for m in candidates.finditer(text):
        s, e = m.span()
        while s < e and not drop(text[s]):
            s += 1
        while e > s and not drop(text[e - 1]):
            e -= 1
        if s >= e:
            continue  # candidate run was a false positive — keep everything
        if s > pos:
            out.append(text[pos:s])
            idx.extend(range(pos, s))
        pos = e
    if pos < len(text):
        out.append(text[pos:])
        idx.extend(range(pos, len(text)))
    return "".join(out), idx


def _json_unescape(text: str) -> Tuple[str, List[int]]:
    """Decode JSON escape sequences to their characters; unknown escapes are
    kept verbatim. Returns (decoded text, view-pos -> original-pos map).
    Scans with str.find: Python-level work only around backslashes."""
    out: List[str] = []
    idx: List[int] = []
    i, n = 0, len(text)
    while i < n:
        j = text.find("\\", i)
        if j < 0:
            out.append(text[i:])
            idx.extend(range(i, n))
            break
        if j > i:
            out.append(text[i:j])
            idx.extend(range(i, j))
        nxt = text[j + 1] if j + 1 < n else ""
        simple = _JSON_SIMPLE_ESCAPES.get(nxt)
        if simple is not None:
            out.append(simple)
            idx.append(j)
            i = j + 2
            continue
        if nxt == "u" and j + 6 <= n:
            try:
                out.append(chr(int(text[j + 2:j + 6], 16)))
                idx.append(j)
                i = j + 6
                continue
            except ValueError:
                pass
        out.append("\\")
        idx.append(j)
        i = j + 1
    return "".join(out), idx


class _View:
    """One normalized rendering of the text plus the matching value transform."""

    __slots__ = ("kind", "text", "index_map", "transform")

    def __init__(self, kind: str, text: str, index_map: List[int],
                 transform: Callable[[str], str]) -> None:
        self.kind = kind
        self.text = text
        self.index_map = index_map
        self.transform = transform


def _build_views(text: str) -> List[_View]:
    views = [
        _View(FORM_WHITESPACE_SPLIT, *_compress(text, _is_ws, _WS_CAND),
              lambda v: _compress(v, _is_ws, _WS_CAND)[0]),
        _View(FORM_CONCAT_SPLIT, *_compress(text, _is_concat_drop, _CONCAT_CAND),
              lambda v: _compress(v, _is_concat_drop, _CONCAT_CAND)[0]),
    ]
    # JSON-escape views are meaningful only when the text contains at least
    # one backslash; without one they degenerate into the views above.
    if "\\" in text:
        unesc_text, unesc_map = _json_unescape(text)
        views.append(_View(FORM_JSON_ESCAPE, unesc_text, unesc_map, _identity))
        # JSON-escaped text where the escapes decode to whitespace: the value
        # reads contiguously once both are removed.
        unesc_ws_text, unesc_ws_map = _compress(unesc_text, _is_ws, _WS_CAND)
        unesc_ws_orig = [unesc_map[j] for j in unesc_ws_map]
        views.append(_View(FORM_JSON_ESCAPE, unesc_ws_text, unesc_ws_orig,
                           lambda v: _compress(v, _is_ws, _WS_CAND)[0]))
    return views


def _base64_variants(value: str) -> List[str]:
    raw = value.encode("utf-8", errors="replace")
    std = base64.b64encode(raw).decode("ascii")
    url = base64.urlsafe_b64encode(raw).decode("ascii")
    ordered = [std, std.rstrip("="), url, url.rstrip("=")]
    seen: List[str] = []
    for v in ordered:
        if v and v not in seen:
            seen.append(v)
    return seen


def _hex_variants(value: str) -> List[str]:
    raw = value.encode("utf-8", errors="replace")
    lower = raw.hex()
    return [lower, lower.upper(), "".join(f"\\x{b:02x}" for b in raw)]


def _find_in(needle: str, haystack: str, index_map: List[int] | None,
             kind: str, spans: set) -> None:
    """All non-overlapping-from-each-start occurrences; spans map back to
    original coordinates when the haystack is a view."""
    if len(needle) < _MIN_NEEDLE:
        return
    find = haystack.find
    start = 0
    while True:
        i = find(needle, start)
        if i < 0:
            return
        if index_map is None:
            spans.add((kind, i, i + len(needle)))
        else:
            spans.add((kind, index_map[i], index_map[i + len(needle) - 1] + 1))
        start = i + 1


def detect_forms(text: str, registry: "Registry") -> List[FormSpan]:
    """Detect derived leak forms of registered values in ``text``.

    Returns a list of (kind, start, end) spans into the ORIGINAL text,
    sorted by position. Pure detection: the text is never modified, nothing
    is masked, nothing is written.
    """
    if not isinstance(text, str) or not text or registry is None:
        return []
    values = registry.values()
    if not values:
        return []

    spans: set = set()

    # 1) Raw-text searches: literal, encoded, vendor-prefixed variants.
    raw_variants: List[Tuple[str, str]] = []
    prefixes = tuple(getattr(registry, "vendor_prefixes", ()) or ())
    for value in values:
        raw_variants.append((value, FORM_LITERAL))
        for variant in _base64_variants(value):
            raw_variants.append((variant, FORM_BASE64))
        for variant in _hex_variants(value):
            raw_variants.append((variant, FORM_HEX))
        for prefix in prefixes:
            raw_variants.append((prefix + value, FORM_VENDOR_PREFIXED))
    for variant, kind in raw_variants:
        _find_in(variant, text, None, kind, spans)

    # 2) Normalized views: whitespace split, concat glue, JSON escapes.
    #    base64 variants are re-searched whitespace-wrapped (wrapped key
    #    bodies are a realistic transcript form); hex is not (negligible).
    views = _build_views(text)
    ws_view = views[0]
    for value in values:
        for view in views:
            _find_in(view.transform(value), view.text, view.index_map,
                     view.kind, spans)
        for variant in _base64_variants(value):
            _find_in(_compress(variant, _is_ws, _WS_CAND)[0], ws_view.text,
                     ws_view.index_map, FORM_BASE64, spans)

    return sorted(spans, key=lambda s: (s[1], s[2], s[0]))
