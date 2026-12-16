"""The secret-check boundary: the instrument carries no pattern of its own.

Design section 4.8 and contract section 8, item 2. No file of the release
gate holds a pattern — the patterns are the rule set of the pinned gitleaks
binary — so nothing is ported here and nothing is duplicated. One owner of
patterns: the scanner declared in ``[secrets]`` of the rules file. This
module imports no regular expression and reads no value; a test pins both.

Contract of the scanner, that of ``gitleaks dir``:

    exit 0           scanned, nothing found
    exit 1           findings; the report is one JSON list (gitleaks JSON)
    any other code   scanner error

No scanner declared, a scanner that does not run or does not answer as
above: ``SECRET-SCANNER``, and the caller fails closed — a check that cannot
conclude is never a pass.

Raw and clean zones.  ``runs/<id>/`` and the worktree are raw. The ledger,
``probes/``, ``probe-reports/``, ``briefs/`` and ``exports/`` are clean: a
byte enters them only through ``scan`` and, on a hit, through ``mask_bytes``
— the hit line is replaced by a marker naming the rule and the coordinates.
Masking uses the report's coordinates alone; the ``Match`` and ``Secret``
fields of a finding are never read. ``write_masked`` copies a regular file
only: the open itself refuses a link, and the kind of the file is read from
the open descriptor, never from the path.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from gcw_cascade import CascadeError
from gcw_cascade.primitives import neutralize
from gcw_cascade.rules import Scanner

#: Seconds a scan may take; a longer one is a scanner that failed to run.
SCANNER_TIMEOUT_S = 600.0
#: Exit codes of ``gitleaks dir``: scanned clean, findings in the report.
CLEAN, FINDINGS = 0, 1
#: What stands in the place of a hit line: the rule and the coordinates, never a value.
MARK = "[[gcw-cascade: line masked — rule {rule}, {file}:{line}]]"

class SecretsError(CascadeError):
    """The check cannot conclude; ``code`` is SECRET-SCANNER and the caller fails closed."""


@dataclass(frozen=True)
class Hit:
    """Where the scanner found a secret: the coordinates and the rule — never a value.

    ``end_line`` is the last line of the finding when the scanner reports
    one (multi-line bodies: a PEM or SSH key block), ``0`` when it does not.
    """

    file: str
    line: int
    rule: str
    end_line: int = 0


def _refuse(scanner: str, detail: str) -> SecretsError:
    # The scanner's own output is never repeated: it may hold a value.
    return SecretsError("SECRET-SCANNER", f"{scanner}: {detail}")


def _name(secrets: Scanner) -> str:
    return Path(secrets.argv[0]).name


def scan(secrets: Scanner | None, directory: Path) -> list[Hit]:
    """Run the declared scanner over ``directory``; the hits, or [] when it is clean.

    The report is written to a private temporary directory and deleted with
    it: a report is outside data even under ``--redact``. The scanner runs
    from that directory, as an argument list without a shell, with nothing
    on its standard input.
    """
    if secrets is None:
        raise SecretsError(
            "SECRET-SCANNER", "no scanner is declared in [secrets] of the rules file"
        )
    directory = Path(directory)
    if not directory.is_dir():
        raise SecretsError("SECRET-SCANNER", f"{directory} is not a directory to scan")
    scanner = _name(secrets)
    with tempfile.TemporaryDirectory(prefix="gcw-cascade-scan-") as scratch:
        values = {
            "{dir}": str(directory),
            "{report}": str(Path(scratch) / "report.json"),
            "{config}": str(secrets.config or ""),
        }
        report = Path(values["{report}"])
        argv = [
            argument.replace("{dir}", values["{dir}"]).replace("{report}", values["{report}"]).replace("{config}", values["{config}"])
            for argument in secrets.argv
        ]
        try:
            done = subprocess.run(
                argv,
                cwd=scratch,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=SCANNER_TIMEOUT_S,
                check=False,
                shell=False,
                env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
            )
        except FileNotFoundError:
            raise _refuse(scanner, "the scanner is not on PATH") from None
        except subprocess.TimeoutExpired:
            raise _refuse(scanner, f"the scan did not finish in {SCANNER_TIMEOUT_S:g}s") from None
        except OSError as exc:
            raise _refuse(scanner, f"the scanner did not run ({type(exc).__name__})") from None
        done_returncode = done.returncode
        del done  # the scanner's output is not kept: it may hold a value
        if done_returncode not in (CLEAN, FINDINGS):
            raise _refuse(
                scanner,
                f"exited {done_returncode}: a code other than 0 and 1 is a scanner error "
                "(its output is not repeated here, it may hold a value)",
            )
        if not report.exists():
            if done_returncode == FINDINGS:
                raise _refuse(scanner, "exited 1 (findings) and wrote no report")
            return []
        hits = _read(report, scanner)
        if done_returncode == FINDINGS and not hits:
            raise _refuse(scanner, "exited 1 (findings) and its report holds none")
        return hits


def _text(value: object, scanner: str, index: int, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _refuse(scanner, f"finding {index} of the report has no {field}")
    return value


def _read(report: Path, scanner: str) -> list[Hit]:
    """The coordinates and the rule of every finding; no other field is looked at."""
    try:
        document = json.loads(report.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise _refuse(scanner, "the report is not one JSON document (gitleaks JSON expected)") from None
    if not isinstance(document, list):
        raise _refuse(scanner, "the report is not a JSON list (gitleaks JSON expected)")
    hits: list[Hit] = []
    for index, finding in enumerate(document):
        if not isinstance(finding, dict) or not isinstance(finding.get("StartLine"), int):
            raise _refuse(scanner, f"finding {index} of the report has no StartLine")
        end = finding.get("EndLine")
        end_line = end if isinstance(end, int) and end >= finding["StartLine"] else 0
        hits.append(
            Hit(
                file=_text(finding.get("File"), scanner, index, "File"),
                line=finding["StartLine"],
                rule=_text(finding.get("RuleID"), scanner, index, "RuleID"),
                end_line=end_line,
            )
        )
    return hits


def version(secrets: Scanner | None) -> str:
    """The first line of the scanner's answer to ``version_argv`` (at most 120 characters).

    For the perimeter ``init`` prints; the line rides into the ledger's
    perimeter record (``diff._scanner``) and the rendered documents. The
    declared scanner is cross-boundary data — a hostile scanner binary
    answers with escape sequences (the OBS-SEC-W17-1 family), so the line
    goes through the hostile-safe ``neutralize`` before it leaves this
    module (OBS wave B). ``""`` when no scanner is declared and
    SECRET-SCANNER when the declared one does not answer.
    """
    if secrets is None:
        return ""
    scanner = _name(secrets)
    try:
        done = subprocess.run(
            list(secrets.version_argv),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=60,
            check=False,
            shell=False,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
        )
    except (OSError, subprocess.TimeoutExpired):
        raise _refuse(scanner, "the scanner does not answer its version_argv") from None
    if done.returncode != 0 or not done.stdout.strip():
        raise _refuse(scanner, f"version_argv exited {done.returncode}")
    return neutralize(done.stdout.decode("utf-8", "replace").strip().splitlines()[0])[:120]


# --- masking: a byte enters a clean zone only through here ---


def _range_of(hit: Hit) -> tuple[int, int]:
    """The lines one hit masks: ``StartLine``..``EndLine`` when reported;
    without an ``EndLine`` a small window around the start line — the
    scanner flagged it, the rest of a multi-line value may sit beside it."""
    if hit.end_line and hit.end_line >= hit.line:
        return hit.line, hit.end_line
    return max(1, hit.line - 1), hit.line + 2


def mask_bytes(data: bytes, hits: Sequence[Hit]) -> bytes:
    """``data`` with every line of every hit's RANGE replaced by the marker.

    The marker carries rule, file and line — the flagged value itself is
    never copied anywhere. Lines the scanner did not flag and that no hit's
    range covers pass through untouched.
    """
    by_line: dict[int, Hit] = {}
    for hit in hits:
        lo, hi = _range_of(hit)
        for number in range(lo, hi + 1):
            by_line.setdefault(number, hit)
    return b"\n".join(
        MARK.format(rule=by_line[number].rule, file=by_line[number].file, line=number).encode("utf-8")
        if number in by_line
        else line
        for number, line in enumerate(data.split(b"\n"), start=1)
    )


def write_masked(source: Path, target: Path, hits: Sequence[Hit]) -> bool:
    """Copy the regular file ``source`` to ``target`` with the lines of ``hits`` masked.

    The directory of ``target`` is created when it does not exist. False —
    nothing written — for anything but a regular file: a symlink is never
    followed, a FIFO or a socket is never opened.

    The kind of the source is read from the open descriptor, never from the
    path: the scanner scanned the file that stood there, and between a look
    at the path and a read of it a leg with a shell could put a symlink in
    its place — the masked copy of the target of that symlink would then
    enter a clean zone unchecked. ``O_NOFOLLOW`` makes the open itself
    refuse the link; ``O_NONBLOCK`` keeps a FIFO from waiting for a writer.
    The destination lands through ``atomic_write`` (torn masked copies are
    impossible); the rules skeleton writer and the probe scan staging are
    the two deliberate exceptions — a skeleton is disposable scaffolding
    and the staging lives in a private temp directory.
    """
    source, target = Path(source), Path(target)
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:  # a symlink, a missing path, a path that cannot be opened
        return False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):  # a directory, a FIFO, a socket, a device
            return False
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read()
    finally:
        os.close(fd)
    from gcw_cascade.ledger import atomic_write  # local: secrets stays import-light

    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(target, mask_bytes(data, hits))
    return True
