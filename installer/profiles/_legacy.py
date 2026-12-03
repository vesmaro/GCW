"""Compatibility facade over the ported translations (Ф4-S1, issue #113).

Pre-S1 this module imported the LEGACY installers at module level
(``scripts/manage_customizations.py``, ``integrations/zcode/install_zcode.py``,
``integrations/pi/build-bridge.py`` + ``canon_core.py``). Those paths are
NOT in the ratified release composition (scripts/release/release-content.txt),
so an unpacked release zip died with ModuleNotFoundError on
``import installer.profiles.copilot`` — resolve/verify stayed green while
install was unusable (#113).

Since S1 the translators live IN the engine package
(``installer.translations`` — copilot catalog + zcode conversion/canon/
provenance, ``installer.pi_bridge`` — pi transformations + the render
oracle); this module only re-exports them under the historical names so
existing imports keep resolving:

- ``mc`` / ``zc`` — the installer.translations module (the two legacy
  modules merged: their attribute sets are disjoint, so one namespace
  carries both without collision);
- ``bb`` — the installer.pi_bridge module (pi transformation primitives);
- ``bridge_render`` — the Ф3 fresh-render oracle (runtime-loads the
  legacy builder from the tree under test; payload trees fail closed);
- ``patch_sources`` — the per-run source-root patch (translations-side).

ZERO imports of ``scripts/`` or ``integrations/`` at module level — that
is the slice's hard gate (payload installability). The legacy modules
themselves remain in the dev tree untouched (their CLI paths and the
dual-run legacy legs still use them); they are deleted in S4, and with
them this facade.
"""

from __future__ import annotations

from installer import pi_bridge, translations

bb = pi_bridge
zc = translations
mc = translations  # the copilot catalog merged into the same module

bridge_render = pi_bridge.bridge_render
patch_sources = translations.patch_sources

__all__ = ["mc", "zc", "bb", "bridge_render", "patch_sources"]
