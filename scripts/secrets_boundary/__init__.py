"""GCW secrets boundary — literal masking core (wave-1).

Public, pinned interface (compliance-ring runner + vesma integration):

    from secrets_boundary import build_registry

    registry = build_registry()          # env + credential files, best-effort
    registry.add_value(canary, "ring:canary")   # ring canary injection
    result = registry.mask(text)         # -> MaskResult(text, replacements, hits)
    forms = detect_forms(text, registry) # -> [(kind, start, end)] (never masks)

Values live in memory only; the disk sidecar holds sha256 16-hex prefixes
plus source labels, lengths, record kinds and first_seen/last_seen ISO
dates (0600, atomic writes). ``purge_fingerprints`` is the explicit
rotation hygiene: merge-only builds never delete; purge cuts on
``last_seen``, which every build refreshes for still-current values —
so a live value of any age survives it, a rotated one ages out.
"""
from __future__ import annotations

from .detect_forms import detect_forms
from .registry import (
    DEFAULT_PURGE_DAYS,
    MASK_TOKEN,
    MIN_VALUE_LENGTH,
    Hit,
    MaskResult,
    Registry,
    build_registry,
    purge_fingerprints,
)

__all__ = [
    "build_registry",
    "purge_fingerprints",
    "Registry",
    "MaskResult",
    "Hit",
    "detect_forms",
    "MASK_TOKEN",
    "MIN_VALUE_LENGTH",
    "DEFAULT_PURGE_DAYS",
]

__version__ = "0.1.0"
