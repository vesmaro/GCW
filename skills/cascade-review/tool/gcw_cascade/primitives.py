"""Host and hashing primitives — the leaf of the package.

A leaf imports nothing from its siblings: the handlers, the ledger and
the git plumbing sit ABOVE it, never the reverse (design F-6 — until
this module existed, ``gitutil`` imported the digest pair from the
ledger and ``diff`` imported the container probe from the CLI, an
inverted dependency both ways).

``digest_file`` and ``digest_tree`` are the hub's digest catalog formula
(``installer/index.py`` re-implemented); ``home_ambiguous`` is the
container-environment probe the default state directory depends on.
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from collections.abc import Mapping  # QW13-4: the abc Mapping, as brief.py and gitutil.py keep


def digest_file(data: bytes) -> str:
    """``file_digest`` of the hub's digest catalog."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest_tree(files: Mapping[str, bytes]) -> str:
    """``tree_digest`` of the hub's digest catalog (sha256-tree-v1).

    File level = sha256(bytes); directory level = sha256 over the line list
    ``<file-sha256-hex>  <relpath>\\n`` sorted by the UTF-8 bytes of relpath.
    """
    digest = hashlib.sha256()
    for rel in sorted(files, key=lambda name: name.encode("utf-8")):
        digest.update(hashlib.sha256(files[rel]).hexdigest().encode("ascii"))
        digest.update(b"  ")
        digest.update(rel.encode("utf-8"))
        digest.update(b"\n")
    return "sha256:" + digest.hexdigest()


def home_ambiguous() -> bool:
    """Inside a distrobox or toolbox the home is not the host home."""
    return os.path.exists("/run/.containerenv") or os.path.exists("/run/.toolboxenv")


# --- the hostile-safe rendering pair (OBS wave B) ---
# Two channels, two contracts (the split ``runs_close._safe_path`` states):
# free text keeps the removal-based ``neutralize``; a data value keeps the
# stdlib ``repr`` rendering. Both live on the leaf (design F-6): the CLI,
# the scanner boundary and the renderers sit above, never the reverse.

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9:;<=>?]*[ -/]*[@-~]|\x1b[\s\S]")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def neutralize(text: str) -> str:
    """One hostile-safe line of free text — the OBS-SEC-W17-1 discipline.

    Text that may carry a hostile repository's bytes (the channel
    ``gitutil._brief`` guards for git stderr, the declared scanner's
    ``version()`` answer for a hostile scanner binary) loses its ANSI
    escape sequences as whole units first, then every control character
    except TAB and LF, then every Unicode format character (category Cf —
    the category, not an enumeration, so no future format character can
    go stale); all passes run before the strip, the ``" | "`` join and
    the 300-cap, so no sequence can be cut in half.
    """
    text = _ANSI_ESCAPE.sub("", text)
    text = _CONTROL_CHARS.sub("", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return text.strip().replace("\n", " | ")[:300]


def sanitize_path(value: str) -> str:
    """A hostile-repo path rendered safe for a rendered table or a line.

    The zone file lists (``brief.zones_block``, ``status.zone_detail``)
    render ls-tree names — a hostile repository picks their names (the
    CWE-117/CWE-150 family: a raw newline forges lines, a carriage return
    rewrites the terminal line, an ANSI escape hides text or moves the
    cursor, a NUL truncates it, a quote breaks out of quoting, a
    bidi/format character visually reorders it). The data-value rendering
    is the contract ``runs_close._safe_path`` states: ``repr`` is the
    stdlib's injection-safe rendering for a data value — every
    non-printable code point (C0 beyond TAB, DEL, C1, the Cf and Zl/Zp
    categories) becomes a visible ``\\xNN``/``\\uNNNN`` escape and the
    value stays quoted and one line.

    This leaf form passes a demonstrably clean name through UNCHANGED —
    the byte-identity of clean-repo briefs and boards is load-bearing
    (the brief token budget, the zone parity) — and repr's only when the
    name carries anything the terminal could act on. A raw TAB counts as
    hostile for a data value (category Cc): columns must not shift.
    """
    if _ANSI_ESCAPE.search(value) or _CONTROL_CHARS.search(value):
        return repr(value)
    for ch in value:
        if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            return repr(value)
    return value
