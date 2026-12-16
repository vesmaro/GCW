"""The rules file of gcw-cascade — the declared perimeter of a review.

TOML read with ``tomllib``; the Tech Lead writes it at ``init``
(design section 4.3). The file is declared content: every value in it is
outside data, and the ledger records the SHA-256 of its bytes. A file of the
reviewed repository is imported only by an explicit ``--rules``.

Tables:

    [[class]]      ordered; the FIRST class whose ``include`` glob matches a
                   file takes it — over the whole list, a file taken by one
                   class is never seen by the next.
                   ``group = "directory"`` — one zone per directory of the
                   matched files; ``group = "one"`` — one zone holding every
                   matched file; ``group = "excluded"`` — the files leave the
                   perimeter (``init`` prints each such class with its count).
                   Optional ``test`` glob splits a directory into a production
                   zone and a test zone; optional ``exclude`` globs and
                   ``title``; optional ``web_facing`` (default false).
                   A file no class takes is a refusal (UNCLASSIFIED).
    [[pack]]       ``name``, ``zones`` — every non-empty zone in exactly one pack;
                   optional ``web_facing`` (default false)
    [[analyzer]]   ``name``, ``argv``, ``version_argv``, ``report``
    [analyzers]    ``none_declared_reason`` when no analyzer is declared
    [[baseline]]   ``analyzer``, ``rule``, ``path``, ``line``, ``reason``
    [secrets]      the declared scanner (design section 4.8)
    [limits]       ``max_open``, ``brief_tokens`` (default 13000), ``cores``,
                   ``memory_gb``; ``[limits.<leg>] brief_tokens`` is the total
                   budget of that leg's brief, when it differs
    [prototype]    preamble and section headings of ``zones --format prototype``

Globs match the whole path from the tree root: ``*`` and ``?`` never cross a
``/``; ``**`` matches any number of path components, and a ``**/`` that ends a
component also matches none (``**/*.go`` takes ``main.go`` too).

The instrument carries no secret pattern. ``[secrets]`` names the scanner:
``argv`` and ``version_argv`` are argument lists run without a shell;
``{dir}`` and ``{report}`` in ``argv`` are the scanned directory and the JSON
report the instrument reads (``file``, ``line``, ``rule`` — never a value);
optional ``config`` is the scanner's own rule file, outside the reviewed tree.
``{config}`` in ``argv`` stands for that file and needs it declared: a rules
file whose ``argv`` uses the placeholder without ``config`` is refused.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gcw_cascade import CascadeError

GROUPS = ("directory", "one", "excluded")
REPORTS = ("json", "jsonl", "sarif", "text")
SCANNER_REPORT = "gitleaks-json"
#: The total budget of a brief (design section 4.7) when the rules file does not state it.
DEFAULT_BRIEF_TOKENS = 13000
#: The specialists of the cascade, in board-column order (CR-052 as amended
#: 2026-12-04: five legs; the canonical constant — ledger.py re-exports it).
LEGS = ("security", "quality", "design", "docs", "code")
DRAFT_MARK = "EDIT-ME"
_NAME = re.compile(r"[a-z0-9][a-z0-9._-]*")
_PLACEHOLDER = re.compile(r"\{([a-z]*)\}")


class RulesError(CascadeError):
    """The rules file is unreadable, malformed or inconsistent; see ``code``.

    RULES-MISSING, RULES-INVALID, RULES-DRAFT, LIMITS-MISSING,
    BASELINE-REASON, ANALYZER-FORMAT.
    """


@dataclass(frozen=True)
class Class:
    """One ordered class of files; ``test`` splits a directory group."""

    name: str
    include: tuple[str, ...]
    group: str  # "directory" | "one" | "excluded"
    test: str | None
    exclude: tuple[str, ...]
    title: str | None
    web_facing: bool = False  # the class is on the perimeter the network reaches


@dataclass(frozen=True)
class Pack:
    """A set of zones reviewed by one run."""

    name: str
    zones: tuple[str, ...]
    web_facing: bool = False  # a pack of web-facing zones


@dataclass(frozen=True)
class Analyzer:
    """A declared static analyzer; ``argv`` placeholders are the probe's contract."""

    name: str
    argv: tuple[str, ...]
    version_argv: tuple[str, ...]
    report: str  # json | jsonl | sarif | text


@dataclass(frozen=True)
class Baseline:
    """One labelled analyzer finding; ``reason`` is mandatory."""

    analyzer: str
    rule: str
    path: str
    line: int | None
    reason: str


@dataclass(frozen=True)
class Scanner:
    """The declared secret scanner; the report format of step 1 is gitleaks JSON."""

    argv: tuple[str, ...]
    version_argv: tuple[str, ...]
    report: str
    config: Path | None  # absolute path substituted for {config}
    config_sha256: str  # "sha256:<hex>", or "" without a config


@dataclass(frozen=True)
class Limits:
    """Resource budget of the review; ``max_open`` caps the open runs."""

    max_open: int
    brief_tokens: int  # the total budget of a brief; DEFAULT_BRIEF_TOKENS when not declared
    cores: int
    memory_gb: float
    brief_tokens_by_leg: dict[str, int] = field(default_factory=dict)  # leg -> its own total


def config_binding_drift(secrets: Scanner | None, recorded: str) -> str:
    """The drift detail of the scanner config binding, or ``""`` when bound.

    ``recorded`` is the ``sha256:<hex>`` the ledger recorded at init; the
    digest is re-computed over the config bytes as loaded now (SEC S-2:
    a rewritten config silently neuters the secret boundary). Empty
    strings on either side mean "nothing to bind" — no scanner, no config.
    """
    if secrets is None or secrets.config is None or not recorded:
        return ""
    current = "sha256:" + hashlib.sha256(secrets.config.read_bytes()).hexdigest() if secrets.config.is_file() else ""
    if current != recorded:
        return f"the scanner config {secrets.config} hashes to {current[:19]}…, the ledger recorded {recorded[:19]}…"
    return ""


def brief_budget(limits: Limits, leg: str) -> int:
    """The total budget of ``leg``'s brief: its own, else ``limits.brief_tokens``."""
    return limits.brief_tokens_by_leg.get(leg, limits.brief_tokens)


@dataclass(frozen=True)
class Prototype:
    """What ``zones --format prototype`` prints around the zones."""

    preamble: tuple[str, ...]
    section_packages: str
    section_other: str


@dataclass(frozen=True)
class Rules:
    """A loaded rules file. ``sha256`` is the digest of its bytes as loaded."""

    sha256: str
    origin: str  # "tl" (the state directory) | "repo" (imported by --rules)
    classes: tuple[Class, ...]
    packs: tuple[Pack, ...]
    analyzers: tuple[Analyzer, ...]
    baseline: tuple[Baseline, ...]
    secrets: Scanner | None
    limits: Limits
    path: Path = Path()
    prototype: Prototype = Prototype((), "", "")


# --- parsing helpers: every message names the file, the table and the key ---


def _bad(path: Path, where: str, message: str, code: str = "RULES-INVALID") -> None:
    raise RulesError(code, f"{path}: {where}: {message}")


def _table(path: Path, where: str, value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        _bad(path, where, "must be a table")
    return value  # type: ignore[no-any-return]


def _keys(
    path: Path,
    where: str,
    table: dict[str, Any],
    required: Sequence[str],
    optional: Sequence[str] = (),
    code: str = "RULES-INVALID",
) -> None:
    missing = [key for key in required if key not in table]
    if missing:
        _bad(path, where, f"lacks {', '.join(missing)}", code=code)
    unknown = [key for key in table if key not in required and key not in optional]
    if unknown:
        _bad(path, where, f"unknown key(s): {', '.join(sorted(unknown))}", code=code)


def _string(path: Path, where: str, key: str, value: Any, code: str = "RULES-INVALID") -> str:
    if not isinstance(value, str) or not value.strip():
        _bad(path, where, f"{key} must be a non-empty string", code=code)
    return value


def _strings(
    path: Path, where: str, key: str, value: Any, code: str = "RULES-INVALID"
) -> tuple[str, ...]:
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(item, str) or not item.strip() for item in value)
    ):
        _bad(path, where, f"{key} must be a non-empty list of non-empty strings", code=code)
    if len(set(value)) != len(value):
        _bad(path, where, f"{key} repeats a value", code=code)
    return tuple(value)


def _number(
    path: Path,
    where: str,
    key: str,
    value: Any,
    minimum: float,
    *,
    integer: bool = True,
    code: str = "RULES-INVALID",
) -> Any:
    kind = int if integer else (int, float)
    if isinstance(value, bool) or not isinstance(value, kind) or value < minimum:
        unit = "an integer" if integer else "a number"
        _bad(path, where, f"{key} must be {unit} >= {minimum:g}", code=code)
    return value


def _bool(path: Path, where: str, value: Any, key: str, code: str = "RULES-INVALID") -> bool:
    if not isinstance(value, bool):
        _bad(path, where, f"{key} must be true or false", code=code)
    return value  # type: ignore[no-any-return]


def _argv(path: Path, where: str, key: str, value: Any, code: str = "RULES-INVALID") -> tuple[str, ...]:
    argv = _strings(path, where, key, value, code=code)
    for argument in argv:
        if "\0" in argument:
            _bad(path, where, f"{key} holds a NUL byte", code=code)
    return argv


def _glob(value: str) -> re.Pattern[str]:
    """Compile one glob into an anchored regular expression."""
    out = ["^"]
    index = 0
    while index < len(value):
        char = value[index]
        if value.startswith("**", index):
            if value.startswith("**/", index):
                out.append("(?:.*/)?")
                index += 3
            else:
                out.append(".*")
                index += 2
            continue
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(char))
        index += 1
    return re.compile("".join(out) + "$")


class Matcher:
    """``match(path)``: the globs of a class, include minus exclude."""

    def __init__(self, klass: Class) -> None:
        self._include = [_glob(pattern) for pattern in klass.include]
        self._exclude = [_glob(pattern) for pattern in klass.exclude]
        self.test = _glob(klass.test) if klass.test else None

    def match(self, path: str) -> bool:
        return any(pattern.match(path) for pattern in self._include) and not any(
            pattern.match(path) for pattern in self._exclude
        )


def class_matchers(rules: Rules) -> list[tuple[Class, Matcher]]:
    """The classes of ``rules`` with their compiled globs, in declared order."""
    return [(klass, Matcher(klass)) for klass in rules.classes]


# --- loading ---


def _class(path: Path, index: int, value: Any) -> Class:
    where = f"[[class]] #{index + 1}"
    table = _table(path, where, value)
    _keys(path, where, table, ("name", "include", "group"), ("test", "exclude", "title", "web_facing"))
    name = _string(path, where, "name", table["name"])
    # SEC-W12-1: the WHOLE name must match — a prefix ``match`` lets a tail
    # ("a/../evil", "a b") ride a valid head into run ids and their paths.
    if not _NAME.fullmatch(name):
        _bad(path, where, f"name {name!r}: lowercase letters, digits, '.', '_' and '-' only")
    group = _string(path, where, "group", table["group"])
    if group not in GROUPS:
        _bad(path, where, f"group must be one of {', '.join(GROUPS)}")
    include = _strings(path, where, "include", table["include"])
    for pattern in include:
        if pattern.startswith("/"):
            _bad(path, where, f"include {pattern!r}: globs are relative to the tree root")
    exclude = _strings(path, where, "exclude", table["exclude"]) if "exclude" in table else ()
    title = None
    if "title" in table:
        title = _string(path, where, "title", table["title"])
    if group == "one" and title is None:
        _bad(path, where, "title is required when group is \"one\"")
    test = None
    if "test" in table:
        if group != "directory":
            _bad(path, where, "test splits only a directory group")
        test = _string(path, where, "test", table["test"])
    return Class(
        name,
        include,
        group,
        test,
        exclude,
        title,
        _bool(path, where, table.get("web_facing", False), "web_facing"),
    )


def _pack(path: Path, index: int, value: Any) -> Pack:
    where = f"[[pack]] #{index + 1}"
    table = _table(path, where, value)
    _keys(path, where, table, ("name", "zones"), ("web_facing",))
    name = _string(path, where, "name", table["name"])
    # The pack name becomes a component of run ids (and so of run dirs,
    # worktrees and brief paths): the same charset rule as a class or an
    # analyzer name keeps it from walking out of the state directory.
    # SEC-W12-1: the WHOLE name must match — a prefix ``match`` lets a tail
    # ("a/../evil", "a b") ride a valid head into run ids and their paths.
    if not _NAME.fullmatch(name):
        _bad(path, where, f"name {name!r}: lowercase letters, digits, '.', '_' and '-' only")
    return Pack(
        name,
        _strings(path, where, "zones", table["zones"]),
        _bool(path, where, table.get("web_facing", False), "web_facing"),
    )


def _analyzer(path: Path, index: int, value: Any) -> Analyzer:
    where, code = f"[[analyzer]] #{index + 1}", "ANALYZER-FORMAT"
    table = _table(path, where, value)
    _keys(path, where, table, ("name", "argv", "version_argv", "report"), (), code=code)
    analyzer = Analyzer(
        _string(path, where, "name", table["name"], code=code),
        _argv(path, where, "argv", table["argv"], code=code),
        _argv(path, where, "version_argv", table["version_argv"], code=code),
        _string(path, where, "report", table["report"], code=code),
    )
    if analyzer.report not in REPORTS:
        _bad(path, where, f"report must be one of {', '.join(REPORTS)}", code=code)
    if not _NAME.fullmatch(analyzer.name):
        _bad(
            path,
            where,
            f"name {analyzer.name!r}: lowercase letters, digits, '.', '_' and '-' only",
            code=code,
        )
    return analyzer


def _baseline(path: Path, index: int, value: Any, analyzers: Sequence[Analyzer]) -> Baseline:
    where = f"[[baseline]] #{index + 1}"
    table = _table(path, where, value)
    _keys(path, where, table, ("analyzer", "rule", "path", "reason"), ("line",), code="BASELINE-REASON")
    reason = table["reason"] if isinstance(table["reason"], str) else ""
    if not reason.strip():
        _bad(path, where, "reason is mandatory — why this finding is accepted", code="BASELINE-REASON")
    analyzer = _string(path, where, "analyzer", table["analyzer"], code="BASELINE-REASON")
    if analyzer not in {item.name for item in analyzers}:
        _bad(path, where, f"analyzer {analyzer!r} is not declared", code="BASELINE-REASON")
    line = _number(path, where, "line", table["line"], 1, code="BASELINE-REASON") if "line" in table else None
    return Baseline(
        analyzer,
        _string(path, where, "rule", table["rule"], code="BASELINE-REASON"),
        _string(path, where, "path", table["path"], code="BASELINE-REASON"),
        line,
        reason,
    )


def _scanner(path: Path, value: Any) -> Scanner:
    where = "[secrets]"
    table = _table(path, where, value)
    # The report format of step 1 is gitleaks JSON; `report` may state it, never another.
    _keys(path, where, table, ("argv", "version_argv"), ("config", "report"))
    argv = _argv(path, where, "argv", table["argv"])
    if table.get("report", SCANNER_REPORT) != SCANNER_REPORT:
        _bad(path, where, f"report must be {SCANNER_REPORT} (the report format of step 1)")
    seen: dict[str, int] = {}
    for argument in argv:
        for name in _PLACEHOLDER.findall(argument):
            seen[name] = seen.get(name, 0) + 1
    for name, count in sorted(seen.items()):
        if name not in ("dir", "report", "config"):
            _bad(path, where, f"argv holds an unknown placeholder {{{name}}}")
        if name in ("dir", "report") and count != 1:
            _bad(path, where, f"argv must hold {{{name}}} exactly once")
    if "dir" not in seen or "report" not in seen:
        _bad(path, where, "argv must hold {dir} and {report}")
    config: Path | None = None
    config_sha256 = ""
    if "config" in table:
        if "config" not in seen:
            _bad(path, where, "config is declared but argv never uses {config}")
        config = Path(_string(path, where, "config", table["config"]))
        if not config.is_absolute():
            config = path.parent / config
        config = config.resolve()
        try:
            config_sha256 = "sha256:" + hashlib.sha256(config.read_bytes()).hexdigest()
        except OSError as exc:
            _bad(path, where, f"config {config}: {exc.strerror}")
    elif "config" in seen:
        # Substituted undeclared, {config} reaches the scanner as an empty
        # argument: a scanner error at close, named too late to be useful.
        _bad(path, where, "argv uses {config} but no config is declared")
    return Scanner(argv, _argv(path, where, "version_argv", table["version_argv"]), SCANNER_REPORT, config, config_sha256)


def _limits(path: Path, value: Any) -> Limits:
    where = "[limits]"
    table = dict(_table(path, where, value))
    missing = [key for key in ("max_open", "cores", "memory_gb") if key not in table]
    if missing:
        _bad(path, where, f"lacks {', '.join(missing)}", code="LIMITS-MISSING")
    unknown = sorted(key for key in table if key not in ("max_open", "brief_tokens", "cores", "memory_gb", *LEGS))
    if unknown:
        _bad(path, where, f"unknown key(s): {', '.join(unknown)}", code="LIMITS-MISSING")
    # A leg's own total budget: [limits.<leg>] brief_tokens (additive, Tech Lead 2026-11-24).
    by_leg: dict[str, int] = {}
    for leg in LEGS:
        if leg not in table:
            continue
        spot = f"[limits.{leg}]"
        own = _table(path, spot, table[leg])
        _keys(path, spot, own, ("brief_tokens",), (), code="LIMITS-MISSING")
        by_leg[leg] = _number(path, spot, "brief_tokens", own["brief_tokens"], 1, code="LIMITS-MISSING")
    return Limits(
        _number(path, where, "max_open", table["max_open"], 1, code="LIMITS-MISSING"),
        _number(
            path,
            where,
            "brief_tokens",
            table.get("brief_tokens", DEFAULT_BRIEF_TOKENS),
            1,
            code="LIMITS-MISSING",
        ),
        _number(path, where, "cores", table["cores"], 1, code="LIMITS-MISSING"),
        _number(
            path, where, "memory_gb", table["memory_gb"], 1, integer=False, code="LIMITS-MISSING"
        ),
        by_leg,
    )


def _prototype(path: Path, value: Any) -> Prototype:
    where = "[prototype]"
    table = _table(path, where, value)
    _keys(path, where, table, (), ("preamble", "section_packages", "section_other"))
    preamble = table.get("preamble", [])
    if not isinstance(preamble, list) or any(
        not isinstance(line, str) or "\n" in line for line in preamble
    ):
        _bad(path, where, "preamble must be a list of lines")
    return Prototype(
        tuple(preamble),
        table.get("section_packages", ""),
        table.get("section_other", ""),
    )


def load_rules(path: Path, *, origin: str = "tl") -> Rules:
    """Read, validate and digest a rules file.

    ``origin`` is who authored it: ``tl`` (the state directory) or ``repo``
    (a repository file imported by ``--rules``); the caller knows which.
    """
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise RulesError("RULES-MISSING", f"{path}: {exc.strerror}") from None
    try:
        document = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise RulesError("RULES-INVALID", f"{path}: {exc}") from None
    if DRAFT_MARK in raw.decode("utf-8"):
        raise RulesError("RULES-DRAFT", f"{path} still carries {DRAFT_MARK} values — edit it and repeat")
    _keys(
        path,
        "file",
        document,
        ("class", "pack", "limits"),
        ("analyzer", "analyzers", "baseline", "secrets", "prototype"),
    )
    classes = tuple(_class(path, index, item) for index, item in enumerate(document["class"]))
    if not classes:
        _bad(path, "[[class]]", "at least one class is required")
    names = [klass.name for klass in classes]
    if len(set(names)) != len(names):
        _bad(path, "[[class]]", f"class name repeats: {sorted({n for n in names if names.count(n) > 1})[0]}")
    packs = tuple(_pack(path, index, item) for index, item in enumerate(document["pack"]))
    pack_names = [pack.name for pack in packs]
    if len(set(pack_names)) != len(pack_names):
        _bad(path, "[[pack]]", "pack name repeats")
    analyzers = tuple(
        _analyzer(path, index, item) for index, item in enumerate(document.get("analyzer", []))
    )
    analyzer_names = [analyzer.name for analyzer in analyzers]
    if len(set(analyzer_names)) != len(analyzer_names):
        _bad(path, "[[analyzer]]", "analyzer name repeats", code="ANALYZER-FORMAT")
    if analyzers:
        if "analyzers" in document:
            _bad(
                path,
                "[analyzers]",
                "none_declared_reason stands only when no [[analyzer]] is declared",
                code="ANALYZER-FORMAT",
            )
    else:
        reason = _table(path, "[analyzers]", document.get("analyzers", {}))
        _keys(path, "[analyzers]", reason, ("none_declared_reason",))
        if not str(_string(path, "[analyzers]", "none_declared_reason", reason["none_declared_reason"])).strip():
            _bad(path, "[analyzers]", "none_declared_reason must not be blank", code="ANALYZER-FORMAT")
    baseline = tuple(
        _baseline(path, index, item, analyzers)
        for index, item in enumerate(document.get("baseline", []))
    )
    secrets = _scanner(path, document["secrets"]) if "secrets" in document else None
    return Rules(
        sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
        origin=origin,
        classes=classes,
        packs=packs,
        analyzers=analyzers,
        baseline=baseline,
        secrets=secrets,
        limits=_limits(path, document["limits"]),
        path=path,
        prototype=_prototype(path, document["prototype"]) if "prototype" in document else Prototype((), "", ""),
    )


# --- the skeleton `init` writes when no --rules is given ---


def skeleton_bytes() -> bytes:
    """The rules skeleton: a valid TOML document whose values are all DRAFT_MARK."""
    return _SKELETON.encode("utf-8")


def write_skeleton(dest: Path) -> None:
    """Write the skeleton to ``dest``; an existing file is never overwritten."""
    dest = Path(dest)
    if dest.exists():
        raise RulesError("RULES-DRAFT", f"{dest} already exists — edit it and repeat init")
    dest.write_bytes(skeleton_bytes())


_SKELETON = """\
# gcw-cascade rules — DRAFT written by `gcw-cascade init`.
# Replace every EDIT-ME value, then repeat init with --rules <this file>.
# Format: references/rules-file.md of skill cascade-review.

# Ordered classes: the FIRST class whose `include` glob matches a file takes it.
#   group = "directory"  one zone per directory of the matched files
#   group = "one"        one zone holding every matched file
#   group = "excluded"   the matched files leave the perimeter (init prints them)
[[class]]
name = "EDIT-ME-code"
include = ["EDIT-ME/**/*.go"]
group = "directory"
test = "EDIT-ME/**/*_test.go"   # optional: splits a directory into production and test zones
# exclude = ["EDIT-ME/**/testdata/**"]
# web_facing = true             # optional: a class (or a pack) the network reaches; init lists such classes

[[class]]
name = "EDIT-ME-docs"
include = ["EDIT-ME-docs/**"]
group = "one"
title = "EDIT-ME documentation"

# Every non-empty zone in exactly one pack.
[[pack]]
name = "EDIT-ME"
zones = ["EDIT-ME"]

# Analyzers run as an argument list, without a shell, from the state directory.
[[analyzer]]
name = "EDIT-ME"
argv = ["EDIT-ME"]
version_argv = ["EDIT-ME", "--version"]
report = "json"                 # json | jsonl | sarif | text

# With no [[analyzer]]: delete the block above and open this one.
# [analyzers]
# none_declared_reason = "EDIT-ME why no static analyzer is declared"

# Baseline of an analyzer: every entry needs a reason.
# [[baseline]]
# analyzer = "EDIT-ME"
# rule = "EDIT-ME"
# path = "EDIT-ME"
# line = 1
# reason = "EDIT-ME why this finding is accepted"

# The secret scanner. The instrument carries no pattern of its own; without
# this table `close` refuses SECRET-SCANNER.
[secrets]
argv = ["gitleaks", "dir", "--config", "{config}", "--redact", "--report-format", "json", "--report-path", "{report}", "--no-banner", "{dir}"]
version_argv = ["gitleaks", "version"]
config = "EDIT-ME/path/to/gitleaks.toml"   # the scanner's rule file, outside the reviewed tree

[limits]
max_open = 4
brief_tokens = 13000            # the total budget of a brief; the default when the line is absent
cores = 2
memory_gb = 8
# [limits.security]             # optional: the total budget of one leg's brief, when it differs
# brief_tokens = 15000
"""
