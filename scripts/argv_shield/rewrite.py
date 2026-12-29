"""Env-flag to env-file rewrite plan (GCW argv shield, wave-3).

The distrobox-enter ``generate_enter_command`` (1.8.2.x, lines 440-443)
appends EVERY host environment variable to the ``podman exec`` argv as a
``--env=NAME=value`` token (its env-filter denylists only HOME/PATH/HOST/
SHELL/XDG_*-style names, never credential names). Launched outside an
interactive shell — the VS Code-in-box attach path via a desktop
launcher — the wave-2 shell functions are bypassed by construction and
the whole same-UID environment sits world-readable in
``/proc/<pid>/cmdline`` for the container's lifetime (incidents 17.12,
29.12: 10 registered values measured live in one such argv).

This module closes the exposure at the last choke point the caller still
controls: the ``podman``/``docker`` argv itself. A :func:`plan_rewrite`
walks the argv, finds every credential-env flag whose VALUE is a
registered fingerprint, and moves exactly those entries into a private
``--env-file`` (mode 0600) that ``podman exec``/``run``/``create`` read
natively — podman applies ``--env-file`` entries before ``--env`` flags
and later assignments of the same key win, so semantics are preserved:

* unmoved flags keep their positions and still override the file —
  identical to their old later-in-argv precedence;
* a moved key that collides with a KEPT env flag (any position) is left
  in place instead of moved — ordering-sensitive rewrites are not
  attempted; the collision stays WARNed about by the caller;
* pass-through forms without a value (``--env=KEY``, ``-e KEY``) carry
  no secret in argv and are never touched;
* non-secret env flags stay on the command line untouched — the plan is
  minimal-diff against the unguarded behaviour.

Values flow only from argv into the env-file content the caller writes
with :func:`write_env_file` (0600, atomically-unlinked afterwards);
nothing in this module's report carries a value — moved entries are
described by (position, span, key, label, match kind).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Sequence

from .matcher import ShieldIndex


class EnvFlag(NamedTuple):
    """One parsed ``--env``/``-e`` occurrence in argv."""

    flag_index: int   #: index of the flag token
    span: int         #: 1 for ``--env=K=v`` composed, 2 for ``--env K=v``
    key: str          #: variable name (never the value)
    value: str        #: the value part (kept in memory only, never reported)

    @property
    def end_index(self) -> int:
        return self.flag_index + self.span - 1


#: ``--env=K=v`` / ``-e=K=v`` composed forms.
_COMPOSED_PREFIXES = ("--env=", "-e=")
#: ``--env K=v`` / ``-e K=v`` separate-value forms (flag token, then value).
_SEPARATE_FLAGS = frozenset({"--env", "-e"})
#: Options that take a separate value but must not be mistaken for the
#: positional CONTAINER boundary (their value is not ours to move).
_OTHER_VALUE_FLAGS = frozenset({"--env-file"})


def parse_env_flags(argv: Sequence[str]) -> list[EnvFlag]:
    """Extract every ``--env``/``-e`` assignment from a podman-style argv.

    ``argv[0]`` (the binary) is skipped and the first bare token after it
    is treated as the podman SUBCOMMAND (``exec``/``run``/…); the NEXT
    bare token is the CONTAINER boundary and scanning stops there. Only
    the pre-CONTAINER prefix is considered: everything after the
    container argument belongs to the in-container command — a
    ``--env`` there is the *inner* program's business, not podman's, and
    rewriting it would change semantics. A separate-valued option that
    is not on the known list (``--user alice`` in space form) makes the
    value look like the boundary: scanning stops early, the plan is a
    no-op and the sweep stays the net — fail-open by construction,
    never a wrong move.
    """
    flags: list[EnvFlag] = []
    i = 1  # argv[0] is the binary itself
    n = len(argv)
    subcommand_seen = False
    while i < n:
        tok = argv[i]
        if not tok.startswith("-") or tok == "-":
            if not subcommand_seen:
                subcommand_seen = True
                i += 1
                continue
            break  # CONTAINER — podman's own options end here
        if tok.startswith("--"):
            # long option: ``--`` ends podman's own options
            if tok == "--":
                break
            if tok in _SEPARATE_FLAGS:
                if i + 1 < n and "=" in argv[i + 1]:
                    key, _, value = argv[i + 1].partition("=")
                    flags.append(EnvFlag(i, 2, key, value))
                    i += 2
                    continue
                flags.append(EnvFlag(i, 1, tok, ""))  # bare --env (invalid, keep)
                i += 1
                continue
            if tok in _OTHER_VALUE_FLAGS:
                i += 2  # --env-file <path>: consume the path, keep the file
                continue
            prefix = next((p for p in _COMPOSED_PREFIXES if tok.startswith(p)), None)
            if prefix is not None and prefix == "--env=":
                rest = tok[len(prefix):]
                key, sep, value = rest.partition("=")
                if sep:
                    flags.append(EnvFlag(i, 1, key, value))
                # ``--env=KEY`` (no '='): pass-through, no value in argv.
            i += 1
            continue
        if tok.startswith("-") and len(tok) > 1:
            if tok in _SEPARATE_FLAGS:
                if i + 1 < n and "=" in argv[i + 1]:
                    key, _, value = argv[i + 1].partition("=")
                    flags.append(EnvFlag(i, 2, key, value))
                    i += 2
                    continue
                flags.append(EnvFlag(i, 1, tok, ""))
                i += 1
                continue
            if tok.startswith("-e="):
                rest = tok[len("-e="):]
                key, sep, value = rest.partition("=")
                if sep:
                    flags.append(EnvFlag(i, 1, key, value))
            elif tok.startswith("-e") and len(tok) > 2 and tok[2] != "=":
                # merged short form ``-eKEY=value`` (GNU-style glued value)
                rest = tok[2:]
                key, sep, value = rest.partition("=")
                if sep:
                    flags.append(EnvFlag(i, 1, key, value))
            i += 1
            continue
    return flags


@dataclass(frozen=True)
class MovedEntry:
    """A moved env assignment WITHOUT the value: position, span and key
    only — reports never carry secret text."""

    flag_index: int
    span: int
    key: str
    label: str
    match: str


@dataclass(frozen=True)
class RewritePlan:
    """Outcome of :func:`plan_rewrite`.

    ``moved``     — entries to remove from argv and place in the file.
    ``kept_hits`` — matched entries NOT moved (key collision with a kept
                    env flag); the caller must still WARN about them.
    ``values``    — (key, value) pairs for the env-file, in original
                    argv order. Value text lives only here, in memory.
    ``insert_at`` — argv index where ``--env-file=<path>`` goes (the
                    position of the first moved flag), or None.
    """

    moved: tuple[MovedEntry, ...]
    kept_hits: tuple[MovedEntry, ...]
    values: tuple[tuple[str, str], ...]
    insert_at: int | None

    @property
    def empty(self) -> bool:
        return not self.moved


def plan_rewrite(index: ShieldIndex, argv: Sequence[str]) -> RewritePlan:
    """Match every credential-env flag's value against the fingerprint
    store and decide what moves into the env-file. See the module
    docstring for the precedence rules; the transform is a no-op for
    argvs that carry no registered value."""
    hits: list[tuple[EnvFlag, tuple[str, str]]] = []
    for flag in parse_env_flags(argv):
        if not flag.value:
            continue
        found = index.match_str(flag.value)
        if found:
            hits.append((flag, found[0]))
    if not hits:
        return RewritePlan((), (), (), None)

    all_flags = parse_env_flags(argv)
    matched_keys = {flag.key for flag, _ in hits}
    # A key is safe to move only when no KEPT flag of the same key
    # exists whose position could then win/lose against the file:
    # conservatively, a key colliding with any non-matched flag stays.
    collided = {
        flag.key for flag in all_flags
        if flag.key in matched_keys and flag.value
        and flag not in [f for f, _ in hits]
    }
    moved: list[MovedEntry] = []
    kept_hits: list[MovedEntry] = []
    values: list[tuple[str, str]] = []
    for flag, (label, kind) in hits:
        entry = MovedEntry(flag.flag_index, flag.span, flag.key, label, kind)
        if flag.key in collided:
            kept_hits.append(entry)
            continue
        moved.append(entry)
        values.append((flag.key, flag.value))
    insert_at = moved[0].flag_index if moved else None
    return RewritePlan(tuple(moved), tuple(kept_hits), tuple(values), insert_at)


def apply_rewrite(argv: Sequence[str], plan: RewritePlan, env_file_path: Path) -> list[str]:
    """Build the new argv: ``--env-file=<path>`` replaces the first moved
    flag, the remaining moved flags are dropped. Keys and order of
    everything else are preserved byte-for-byte."""
    if plan.empty:
        return list(argv)
    drop: set[int] = set()
    for entry in plan.moved:
        drop.update(range(entry.flag_index, entry.flag_index + entry.span))
    out: list[str] = []
    for i, tok in enumerate(argv):
        if i in drop:
            if i == plan.insert_at:
                out.append(f"--env-file={env_file_path}")
            continue
        out.append(tok)
    return out


def env_file_text(values: Sequence[tuple[str, str]]) -> str:
    """Serialize the moved assignments in podman env-file format
    (``KEY=VALUE`` lines). Values with embedded newlines cannot occur in
    argv tokens; values with leading/trailing spaces round-trip as-is
    (podman reads lines verbatim, no shell quoting)."""
    return "".join(f"{key}={value}\n" for key, value in values)


def write_env_file(values: Sequence[tuple[str, str]], dir_path: Path) -> Path:
    """Write the env-file with mode 0600 inside a 0700 directory. The
    caller owns the returned path and must unlink it when the guarded
    process exits (the shield's ``exec`` command does, with a
    stale-file reaper as the crash fallback)."""
    import os
    import tempfile

    dir_path.mkdir(parents=True, exist_ok=True)
    os.chmod(dir_path, 0o700)
    fd, name = tempfile.mkstemp(dir=str(dir_path), prefix="env-", suffix=".env")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(env_file_text(values))
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        os.unlink(name)
        raise
    return Path(name)
