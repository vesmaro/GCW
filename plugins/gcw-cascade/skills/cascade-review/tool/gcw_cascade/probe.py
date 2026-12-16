"""``probe`` — the declared analyzers over the pinned tree, one at a time.

Design §4.3 and contract §3.2: step 1 reports EVERY probe — any origin —
and step 2 (the verdict) decides. ``green`` is the instrument's arithmetic:
the version was obtained, the exit code is sane (0 clean, 1 findings), the
report parsed per the declared format, every hit is accounted for by a
baseline entry, and the statistics WITNESS that the analyzer actually
scanned something — every parser states which statistics carry that
witness, and the probe refuses on their absence: a parser that reads
nothing is indistinguishable from clean output, and gosec's ``Stats.files
== 0`` is red whatever the exit code said. A red or versionless analyzer
refuses ``PROBE-RED`` — after its ``probe_result`` is stored, because the
record is evidence whatever the outcome.

Analyzers run as an ARGUMENT LIST, never through a shell, with the working
directory inside the state directory (the rules file's contract). The
optional ``{dir}`` placeholder in ``argv`` takes the reviewed repository's
root and ``{pin}`` takes the pinned commit id — the analyzer that wants
them names them; one that carries its own target configuration runs as
declared. Reports land under ``probe-reports/<wave>/<analyzer>.json``.

With no analyzer declared at all and ``[analyzers] none_declared_reason``
set, the condition C6 of the verdict holds trivially: the command prints
the reason, records nothing and exits 0 — the reason itself is declared
content, recorded in the ledger through the rules hash.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path

from gcw_cascade import CascadeError, Refused, emit
from gcw_cascade.rules import config_binding_drift
from gcw_cascade.ledger import Context, Rules, atomic_write, v

#: The time limit of one analyzer run. ``[limits]`` carries cores and
#: memory, not seconds (docking note: a ``limits.probe_timeout`` would be an
#: additive rules key); the value matches gitutil.GIT_TIMEOUT_S.
PROBE_TIMEOUT_S = 600
_EXIT_CLEAN, _EXIT_FINDINGS = 0, 1


def _hit_keys(entry: dict) -> tuple[str, str, int | None]:
    """(rule, path, line) of one report entry, leniently across dialects.

    Known shapes: gitleaks/gosec entries (``RuleID``, ``File``,
    ``StartLine``), snake_case and camelCase dialects (``rule_id``/``ruleId``,
    ``file``/``path``), staticcheck's ``-f json`` lines (``code`` with a
    nested ``location`` holding ``file`` and ``line``), and SARIF results.
    An entry whose rule or path cannot be read parses to empty strings —
    the baseline can never name it, so the probe goes red on it.
    """
    rule = entry.get("RuleID") or entry.get("rule_id") or entry.get("ruleId") or entry.get("code") or entry.get("rule") or ""
    location = entry.get("location") or {}
    location = location if isinstance(location, dict) else {}
    physical = location.get("physicalLocation", {}) if isinstance(location, dict) else {}
    physical = physical if isinstance(physical, dict) else {}
    artifact = physical.get("artifactLocation", {}) if isinstance(physical, dict) else {}
    region = physical.get("region", {}) if isinstance(physical, dict) else {}
    path = (
        entry.get("File")
        or entry.get("file")
        or entry.get("path")
        or location.get("file", "")
        or artifact.get("uri", "")
    )
    line = (
        entry.get("StartLine")
        or entry.get("line")
        or entry.get("startLine")
        or location.get("line")
        or region.get("startLine")
    )
    try:
        line_number = int(line) if line is not None else None
    except (TypeError, ValueError):
        line_number = None
    return str(rule), str(path), line_number


def _container(document: dict) -> list | None:
    """The list of findings inside a JSON report object, key matched
    case-insensitively — gosec's container is ``Issues``, others spell it
    ``issues``, ``findings`` or ``results``."""
    lowered = {str(key).lower(): value for key, value in document.items()}
    for key in ("issues", "findings", "results"):
        value = lowered.get(key)
        if isinstance(value, list):
            return value
    return None


def _parse_hits(report: str, fmt: str) -> tuple[list[tuple[str, str, int | None]], bool]:
    """Hits of one analyzer report and whether the text parsed at all."""
    if fmt == "json":
        try:
            document = json.loads(report)
        except ValueError:
            return [], False
        if isinstance(document, dict):
            contained = _container(document)
            document = contained if contained is not None else []
        if not isinstance(document, list):
            return [], False
        return [_hit_keys(entry) for entry in document if isinstance(entry, dict)], True
    if fmt == "jsonl":
        hits: list[tuple[str, str, int | None]] = []
        for line in report.splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                return [], False
            if isinstance(entry, dict):
                hits.append(_hit_keys(entry))
        return hits, True
    if fmt == "sarif":
        try:
            document = json.loads(report)
        except ValueError:
            return [], False
        hits = []
        runs = document.get("runs", []) if isinstance(document, dict) else []
        if not isinstance(runs, list):
            return [], False
        for run in runs:
            if not isinstance(run, dict):
                continue
            results = run.get("results") or []
            if not isinstance(results, list):
                continue
            for result in results:
                if not isinstance(result, dict):
                    continue
                rule = str(result.get("ruleId", ""))
                locations = result.get("locations")
                for location in locations if isinstance(locations, list) else [{}]:
                    if not isinstance(location, dict):
                        continue
                    physical = location.get("physicalLocation")
                    physical = physical if isinstance(physical, dict) else {}
                    artifact = physical.get("artifactLocation")
                    artifact = artifact if isinstance(artifact, dict) else {}
                    region = physical.get("region")
                    region = region if isinstance(region, dict) else {}
                    path = artifact.get("uri", "")
                    line = region.get("startLine")
                    try:
                        line_number = int(line) if line is not None else None
                    except (TypeError, ValueError):
                        line_number = None  # the same leniency _hit_keys applies
                    hits.append((rule, str(path), line_number))
        return hits, True
    # text: every non-empty line is one hit the baseline cannot name.
    return [("", line.strip(), None) for line in report.splitlines() if line.strip()], True


def _scanned_files(report: str, fmt: str) -> int | None:
    """The statistics witness of one report: how many files the analyzer
    says it scanned, or ``None`` when the format carries no such number.

    json reports may carry a ``Stats``/``stats`` object (gosec); ``files``
    is its witness. jsonl, sarif and text carry none — the probe result
    records ``None`` and the witness question stays with the exit code.
    """
    if fmt != "json":
        return None
    try:
        document = json.loads(report)
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    lowered = {str(key).lower(): value for key, value in document.items()}
    stats = lowered.get("stats")
    if not isinstance(stats, dict):
        return None
    files = {str(key).lower(): value for key, value in stats.items()}.get("files")
    return files if isinstance(files, int) and not isinstance(files, bool) else None


def _baselined(rules: Rules, analyzer: str, hits: Sequence[tuple[str, str, int | None]]) -> tuple[int, int]:
    """``(baselined, new)``: which hits carry a baseline entry, which not."""
    entries = [item for item in rules.baseline if item.analyzer == analyzer]
    baselined = 0
    new = 0
    for rule, path, line in hits:
        for item in entries:
            if item.rule != rule or item.path != path:
                continue
            if item.line is not None and line is not None and item.line != line:
                continue
            baselined += 1
            break
        else:
            new += 1
    return baselined, new


def _version(argv: Sequence[str]) -> str:
    try:
        done = subprocess.run(
            list(argv),
            capture_output=True,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
            cwd=None,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    stdout = done.stdout.decode("utf-8", "replace")
    return stdout.strip().splitlines()[0] if done.returncode == 0 and stdout.strip() else ""


def probe(session, ns) -> int:  # noqa: ANN001 — the frozen Handler shape
    """The handler of ``probe``; returns the exit code."""
    ctx, rules = session.ctx, session.rules
    assert isinstance(ctx.rules, Rules)
    state = session.state

    if not rules.analyzers:
        try:
            document = tomllib.loads(rules.path.read_text(encoding="utf-8"))
            reason = str(document.get("analyzers", {}).get("none_declared_reason", ""))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            reason = ""
        emit(
            session.json,
            {"probe": "none declared", "reason": reason},
            f"no analyzer is declared: {reason}" if reason else "no analyzer is declared",
        )
        return 0

    wanted = getattr(ns, "analyzer", None)
    if wanted is not None and wanted not in {item.name for item in rules.analyzers}:
        raise Refused("UNKNOWN-ANALYZER", f"no analyzer {wanted!r} is declared")
    wave = getattr(ns, "wave", None)
    if wave is None:
        raise Refused("USAGE", "probe needs --wave N")
    if wave < 0:
        raise Refused("USAGE", f"--wave must be a non-negative integer, got {wave}")
    # The wave-order refusal (design D-3) lives behind the no-analyzer
    # early return (QW-5): a probe with nothing to run is a no-op — it
    # cannot skip a wave, so the refusal would fire on a harmless call.
    if wave > ctx.wave + 1:
        raise Refused(
            "WAVE-SKIP",
            f"wave {wave} is above wave {ctx.wave} + 1 — the convergence walk visits the waves in order",
        )
    drift = config_binding_drift(rules.secrets, ctx.scanner_config_sha256)
    if drift:
        raise Refused("SECRET-SCANNER", f"{drift} — the config binding moved; re-run init")

    reports_dir = state / "probe-reports" / str(wave)
    reports_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    for analyzer in rules.analyzers:
        if wanted is not None and analyzer.name != wanted:
            continue
        argv = [
            argument.replace("{dir}", str(session.toplevel)).replace("{pin}", ctx.pin)
            for argument in analyzer.argv
        ]
        # The version line names the instrument that answered, so it
        # resolves the same placeholders the argv list does — a raw
        # ``{dir}`` in version_argv would answer with a file that is
        # not there and red the probe without a reason the rules show.
        version_argv = [
            argument.replace("{dir}", str(session.toplevel)).replace("{pin}", ctx.pin)
            for argument in analyzer.version_argv
        ]
        try:
            done = subprocess.run(
                argv,
                capture_output=True,
                env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
                cwd=str(state),
                check=False,
                timeout=PROBE_TIMEOUT_S,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _refuse_red(session, ctx, wave, analyzer.name, "", f"the analyzer did not run: {exc}")
        report_text = done.stdout.decode("utf-8", "replace")
        # D-6: a byte enters the clean state directory only through scan
        # and, on a hit, through mask_bytes (the secrets doctrine). The
        # analyzer's report is scanned from a private staging copy before
        # it lands in probe-reports/: a hit lands the MASKED bytes, an
        # inconclusive scan refuses like the close path does.
        if rules.secrets is None:
            raise Refused(
                "SECRET-SCANNER",
                "the rules file declares no secret scanner — probe refuses, fail closed",
            )
        from gcw_cascade import secrets as secrets_module  # frozen signature only

        payload = report_text.encode("utf-8")
        with tempfile.TemporaryDirectory(prefix="gcw-cascade-probe-scan-") as scratch:
            draft = Path(scratch) / "report"
            draft.write_bytes(payload)
            hits_found = list(secrets_module.scan(rules.secrets, Path(scratch)))
        if hits_found:
            payload = secrets_module.mask_bytes(payload, hits_found)
        atomic_write(reports_dir / f"{analyzer.name}.json", payload)
        obtained = _version(version_argv)
        version = obtained or "unavailable"
        hits, parsed = _parse_hits(report_text, analyzer.report)
        baselined, new = _baselined(rules, analyzer.name, hits)
        scanned = _scanned_files(report_text, analyzer.report)
        sane = done.returncode in (_EXIT_CLEAN, _EXIT_FINDINGS)
        # The statistics witness: a json report whose Stats says zero files
        # was scanned is red even when the parsed hit list is empty — an
        # analyzer that scanned nothing cannot be green.
        scanned_nothing = scanned == 0
        green = bool(obtained) and sane and parsed and new == 0 and not scanned_nothing
        results.append(
            {
                "wave": v("reported", wave),
                "analyzer": v("instrument", analyzer.name),
                "version": v("instrument", version),
                "commit": v("instrument", ctx.pin),
                "exit_code": v("instrument", done.returncode),
                "stats": v(
                    "instrument",
                    {
                        "found": len(hits),
                        "baselined": baselined,
                        "new": new,
                        "report_parsed": parsed,
                        "scanned_files": scanned,
                    },
                ),
                # QW-3/Q4-8: the digest is taken over the STORED payload
                # bytes directly — no decode round-trip can shift it
                "report_sha256": v("instrument", digest_of_bytes(payload)),
                "green": v("instrument", green),
            }
        )

    with session.ledger.transaction("tech-lead") as tx:
        # Under the lock: the uniform triple re-check (design D4-1).
        if tx.ctx.pin != ctx.pin:
            raise Refused(
                "PIN-MOVED",
                f"the pin moved while the probe ran ({ctx.pin[:12]} → {tx.ctx.pin[:12]})",
            )
        if tx.ctx.rules is None or ctx.rules is None or tx.ctx.rules.sha256 != ctx.rules.sha256:
            raise Refused("RULES-CHANGED", tx.ctx.rules_problem or "the rules file changed while the probe ran")
        still_open = tx.ctx.open_runs()
        if still_open:
            raise Refused("RUNS-OPEN", "close or abort these runs first: " + ", ".join(run.id for run in still_open))
        for data in results:
            tx.append("probe_result", data)
    red = [data for data in results if not data["green"]["value"]]
    if red:
        names = ", ".join(str(data["analyzer"]["value"]) for data in red)
        raise Refused(
            "PROBE-RED",
            f"{names}: a red or versionless analyzer blocks the verdict "
            "(the probe_result records stand)",
        )
    lines = [
        f"probe {data['analyzer']['value']} version {data['version']['value'] or 'none'}: "
        f"{data['stats']['value']['found']} found, {data['stats']['value']['new']} new"
        for data in results
    ]
    emit(
        session.json,
        {
            "probe": [data["analyzer"]["value"] for data in results],
            "green": [data["green"]["value"] for data in results],
        },
        *lines,
    )
    return 0


def _refuse_red(session, ctx: Context, wave: int, analyzer: str, version: str, detail: str) -> int:  # noqa: ANN001
    """Record the failed probe under the REQUESTED wave, then refuse PROBE-RED.

    The wave the Tech Lead named on the command line is the evidence's
    wave — not the ledger's current wave (design F-4)."""
    with session.ledger.transaction("tech-lead") as tx:
        tx.append(
            "probe_result",
            {
                "wave": v("reported", wave),
                "analyzer": v("instrument", analyzer),
                "version": v("instrument", version or "unavailable"),
                "commit": v("instrument", ctx.pin),
                "exit_code": v("instrument", -1),
                "stats": v("instrument", {"error": detail}),
                "report_sha256": v("instrument", digest_of("")),
                "green": v("instrument", False),
            },
        )
    raise Refused("PROBE-RED", detail)


def digest_of(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_of_bytes(payload: bytes) -> str:
    """``digest_of`` over raw bytes: the stored-file digest (Q4-8)."""
    return "sha256:" + hashlib.sha256(payload).hexdigest()
