"""GCW installer engine (hub-architecture epic, waves F1+F2).

The core pipeline is plan -> fetch -> stage -> swap -> record over a
profile-agnostic component index. Harness differences (copilot / zcode /
pi) live in `installer.profiles.*` as data + translation functions
inherited verbatim from the three legacy installers.

Ratified design: drafts/installer-engine-design.md rev 3 (2026-11-16).
Component spec: drafts/spec-component-v1.md rev 3.

F1 scope (landed): atomic §4.1 mechanics, mutex §4.3, marker blocks
§4.2, ownership surfaces §1.2 (Г-1).

F2 scope (this wave): resolver with exact-match pins + related opt-in
(installer.resolver), gcw.lock parse/check/Г-2/freshness + the
repo-committed dev lock and the VG-14 gate (installer.lock, CLI:
``python3 -m installer.lock --check``), versioned cache with the double
digest discipline (installer.cache, §5), update/rollback modes
(installer.maintenance, §6/§7), verify gates VG-01..14
(installer.verify, spec §7), CLI scaffold (``python3 -m installer``).
Release channel stays a REFUSED stub until F3.

Import discipline: the public names below are exposed LAZILY (PEP 562
``__getattr__``). Eager submodule imports here would put
``installer.lock`` / ``installer.verify`` into sys.modules BEFORE the
runpy machinery executes ``python3 -m installer.lock`` /
``python3 -m installer.verify``, which emits
``RuntimeWarning: '<module>' found in sys.modules ...`` on every CI
gate invocation (docking finding, lane B, 2026-11-17). ``installer.errors``
stays eager: it has no ``-m`` entry point and carries no submodule chain.
`from installer import X` and `installer.X` keep working unchanged.
"""

from installer.errors import (  # noqa: F401
    InstallerError,
    RefusedError,
    code_of,
)

_LAZY_EXPORTS = {
    "Component": "installer.index",
    "Plugin": "installer.index",
    "SourceIndex": "installer.index",
    "build_index": "installer.index",
    "Seed": "installer.plan",
    "build_plan": "installer.plan",
    "Engine": "installer.engine",
    "InstallOutcome": "installer.engine",
    "PlannedRemoval": "installer.engine",
    "ResolveResult": "installer.resolver",
    "resolve": "installer.resolver",
    "resolve_many": "installer.resolver",
    "LockComponent": "installer.lock",
    "LockData": "installer.lock",
    "LockPlugin": "installer.lock",
    "check_g2": "installer.lock",
    "check_repo_lock": "installer.lock",
    "freshness_findings": "installer.lock",
    "parse": "installer.lock",
    "render_repo_lock": "installer.lock",
    "Cache": "installer.cache",
    "cache_lock": "installer.cache",
    "update": "installer.maintenance",
    "rollback": "installer.maintenance",
    "Verdict": "installer.verify",
    "run_all": "installer.verify",
}

__all__ = [
    "InstallerError",
    "RefusedError",
    "code_of",
    *_LAZY_EXPORTS,
]


def __getattr__(name: str):
    module_path = _LAZY_EXPORTS.get(name)
    if module_path is None:
        raise AttributeError(f"module 'installer' has no attribute {name!r}")
    import importlib

    return getattr(importlib.import_module(module_path), name)


def __dir__() -> list[str]:
    return sorted(__all__)
