"""GCW argv shield — keep registered secret values out of process argv
(wave-2 of the secrets boundary; closes the incident #103 class: argv of
a process is readable via /proc/<pid>/cmdline by any same-UID process for
the whole process lifetime).

Public, pinned interface:

    from argv_shield import check_argv, load_index, sweep_proc
    from argv_shield import plan_rewrite, apply_rewrite   # v3 rewrite

    load = load_index()                              # TTL metadata cache
    hits = check_argv(["podman", "run", "-e", "K=v", "img"])   # pre-spawn
    report = sweep_proc(load.index)                  # live /proc sweep

v3 adds the credential-env rewrite behind ``argv_shield exec`` (the PATH
shim that guards spawn paths no shell function can reach, e.g.
``distrobox-enter`` -> ``podman exec --env=K=v`` full-env passthrough).

Hits carry positions, source labels and match kinds (``literal`` for a
whole token, ``key-value`` for a ``NAME=value`` composition; opt-in
``base64``/``hex`` and composed kinds for encoded forms) — a value is
structurally absent from every output, because matching works on wave-1
sha256 16-hex fingerprints only. Sweep hits additionally carry the
exposure ``surface`` (``argv`` / ``environ``).
"""
from __future__ import annotations

from typing import Optional

from .matcher import (
    ArgHit,
    KIND_BASE64,
    KIND_HEX,
    KIND_LITERAL,
    MATCH_BASE64,
    MATCH_HEX,
    MATCH_KV_BASE64,
    MATCH_KV_BASE64_NESTED,
    MATCH_KV_HEX,
    MATCH_KV_HEX_NESTED,
    MATCH_KV_NESTED,
    MATCH_KEY_VALUE,
    MATCH_LITERAL,
    ShieldError,
    ShieldIndex,
)
from .registry_cache import (
    DEFAULT_DERIVED,
    DEFAULT_TTL_S,
    DERIVED_ENV,
    IndexLoad,
    cache_path,
    load_index,
    resolve_derived,
    resolve_ttl,
    source_path,
)
from .rewrite import (
    EnvFlag,
    MovedEntry,
    RewritePlan,
    apply_rewrite,
    env_file_text,
    parse_env_flags,
    plan_rewrite,
    write_env_file,
)
from .scanner import (
    ProcHit,
    SURFACE_ARGV,
    SURFACE_ENVIRON,
    SweepReport,
    sweep_proc,
)


def check_argv(argv_list: list, index: Optional[ShieldIndex] = None) -> list[ArgHit]:
    """Pre-spawn check for wrappers: match argv tokens against the
    registered values. Returns a list of :class:`ArgHit` — empty means
    clean. Without an explicit ``index`` the TTL-cached registry is used
    (raises :class:`ShieldError` when no usable store exists); derived
    forms follow ``GCW_ARGV_SHIELD_DERIVED`` / :data:`DEFAULT_DERIVED`."""
    shield_index = load_index().index if index is None else index
    return shield_index.match_argv(argv_list)


__all__ = [
    "ArgHit",
    "DEFAULT_DERIVED",
    "DEFAULT_TTL_S",
    "DERIVED_ENV",
    "EnvFlag",
    "IndexLoad",
    "KIND_BASE64",
    "KIND_HEX",
    "KIND_LITERAL",
    "MATCH_BASE64",
    "MATCH_HEX",
    "MATCH_KV_BASE64",
    "MATCH_KV_BASE64_NESTED",
    "MATCH_KV_HEX",
    "MATCH_KV_HEX_NESTED",
    "MATCH_KV_NESTED",
    "MATCH_KEY_VALUE",
    "MATCH_LITERAL",
    "MovedEntry",
    "ProcHit",
    "RewritePlan",
    "SURFACE_ARGV",
    "SURFACE_ENVIRON",
    "ShieldError",
    "ShieldIndex",
    "SweepReport",
    "apply_rewrite",
    "cache_path",
    "check_argv",
    "env_file_text",
    "load_index",
    "parse_env_flags",
    "plan_rewrite",
    "resolve_derived",
    "resolve_ttl",
    "source_path",
    "sweep_proc",
    "write_env_file",
]

__version__ = "0.3.0"
