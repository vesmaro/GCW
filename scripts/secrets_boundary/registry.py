"""Literal secret-value registry and masking for the GCW secrets boundary.

Sources of values:
  * process env — names matching the credential-marker regex plus a fixed
    list of well-known credential names (path-like suffixes are denied);
  * a fixed list of credential files under the user HOME, best-effort
    (JSON string leaves, netrc fields, git-credential passwords, keyed
    config lines, long bare tokens, PEM body lines of private ssh keys);
  * explicit injection via :meth:`Registry.add_value` — the compliance-ring
    canary hook.

Guarantees (owner directive 24.11, archcommittee contract 2026-12-04 §4):
  * values live in MEMORY only; the only disk artifact is a fingerprint
    sidecar — sha256 16-hex prefix + source label + value length + record
    kind + first_seen/last_seen ISO stamps — written atomically with
    mode 0600;
  * :meth:`Registry.mask` is a PURE function of its string argument:
    literal whole-value replacement with the single token ``[MASKED]``,
    no heuristics; attribution lives only in :class:`MaskResult.hits`;
  * values shorter than ``MIN_VALUE_LENGTH`` are never registered;
  * an unparseable credential file never aborts a build (it is recorded in
    ``registry.stats["parse_failures"]``).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple, Optional

logger = logging.getLogger("secrets_boundary")

#: Single replacement token; the source label is NEVER embedded in the text.
MASK_TOKEN = "[MASKED]"
#: Admission gate: values shorter than this are never registered.
MIN_VALUE_LENGTH = 8

#: Sidecar record ``kind`` values (parallel contract with
#: ``argv_shield.matcher``, which reads these records; this package never
#: imports that one). ``literal`` records fingerprint the raw value;
#: ``base64``/``hex`` records fingerprint its encoded forms so the argv
#: shield can match them opt-in without ever holding values.
KIND_LITERAL = "literal"
KIND_BASE64 = "base64"
KIND_HEX = "hex"

#: Sidecar stamp format (first_seen/last_seen): ISO date (UTC),
#: lexicographic == chronological.
FIRST_SEEN_FMT = "%Y-%m-%d"
#: Default age window for ``purge`` (rotation hygiene, card 50571973 v2).
DEFAULT_PURGE_DAYS = 30

#: Wave-3 additions: PASSPHRASE, and the anchored suffixes CRED / PAT.
#: The 17.12 / 29.12 cmdline incidents measured live registered-class
#: credentials whose names the wave-1 markers missed: GPG_PASSPHRASE
#: (no PASSWORD/PASSWD substring), JIRA_PAT and NEXUS_CRED (bare
#: suffixes). Anchoring CRED$/PAT$ keeps path-like names out
#: (PATTERN, CREDIT_…, *_CREDENTIALS stays handled by the existing
#: CREDENTIAL branch plus the suffix denylist).
ENV_NAME_MARKER = re.compile(
    r"(?i)(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PASSPHRASE|CRED$|PAT$)"
)
#: Marker-matched env names whose value is a location, not a secret.
ENV_NAME_SUFFIX_DENYLIST = (
    "_PATH", "_FILE", "_DIR", "_DIRECTORY", "_ENDPOINT",
    "_URL", "_URI", "_HOST", "_CREDENTIALS",
)
#: Fixed list of well-known credential variable names (supplements the
#: marker regex; most of these also match the marker — belt and braces).
WELL_KNOWN_ENV_NAMES = frozenset({
    "GITHUB_TOKEN", "GH_TOKEN", "GH_ENTERPRISE_TOKEN",
    "HUGGING_FACE_HUB_TOKEN", "HF_TOKEN",
    "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
    "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
    "GITLAB_TOKEN", "GL_TOKEN",
    "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY", "MISTRAL_API_KEY",
    "XAI_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY", "FIREWORKS_API_KEY",
    "MOONSHOT_API_KEY", "KIMI_API_KEY", "COHERE_API_KEY", "PERPLEXITY_API_KEY",
    "ZHIPUAI_API_KEY", "Z_AI_API_KEY", "ZAI_API_KEY",
    "NETLIFY_AUTH_TOKEN", "VERCEL_TOKEN", "SUPABASE_SERVICE_KEY",
    "DIGITALOCEAN_ACCESS_TOKEN", "DO_API_TOKEN", "HETZNER_API_TOKEN",
    "NPM_TOKEN", "PYPI_API_TOKEN", "TWINE_PASSWORD",
    "SENTRY_AUTH_TOKEN", "SLACK_BOT_TOKEN", "TELEGRAM_BOT_TOKEN",
    "JUPYTER_TOKEN", "POSTGRES_PASSWORD", "MYSQL_ROOT_PASSWORD",
    # wave-3: names measured in the 17.12 / 29.12 cmdline incidents —
    # the marker regex above covers them too; this is the belt.
    "JIRA_PAT", "NEXUS_CRED", "GPG_PASSPHRASE", "BB_TOKEN",
    "CONSUL_HTTP_TOKEN", "VAULT_TOKEN", "GITLAB_ACCESS_TOKEN",
    "COSIGN_PASSWORD", "COSIGN_KEY",
})

#: The owner's single-credential-per-file directory (host convention,
#: 2026-12-29): live values live HERE; copies in the user-session
#: environment are stale by design (measured: all 13 incident-leaked env
#: values matched no live file — 0/13 alive-duplicates). The build scans
#: this directory so the store fingerprints the CURRENT values: env-only
#: harvesting after a rotation would otherwise protect dead copies.
SECRETS_DIR = "~/.secrets"
#: Public material never admitted from the secrets directory.
SECRETS_DIR_SKIP_SUFFIXES = (".pub",)
#: Size cap for whole-content registration (single-token files and key
#: blobs); larger files are treated as structured only.
SECRETS_DIR_MAX_VALUE = 65536

#: Fixed credential-file paths (relative to HOME, expanduser'ed).
CREDENTIAL_FILES: tuple[str, ...] = (
    "~/.zcode/v2/credentials.json",
    "~/.zcode/v2/provider_config.json",
    "~/.netrc",
    "~/.git-credentials",
    "~/.config/gh/hosts.yml",
    "~/.aws/credentials",
    "~/.config/gcloud/application_default_credentials.json",
    "~/.azure/accessTokens.json",
    "~/.config/doctl/config.yaml",
    "~/.kube/config",
)
SSH_KEY_GLOB = ".ssh/id_*"

#: State directory for the fingerprint sidecar and the optional config.
STATE_DIR = "~/.local/state/gcw/secrets-boundary"
FINGERPRINTS_NAME = "fingerprints.json"
CONFIG_NAME = "config.json"

#: Bare-token fallback: keyed extraction misses these, so any whitespace-free
#: value of at least this length from a credential file is admitted.
LONG_TOKEN_MIN_LENGTH = 20


class Hit(NamedTuple):
    """One attribution entry of MaskResult.hits: (source_label, count)."""

    source_label: str
    count: int


@dataclass
class MaskResult:
    """Result of Registry.mask — pinned positional shape (text, replacements, hits)."""

    text: str
    replacements: int
    hits: list = field(default_factory=list)  # list[Hit] == list[(label, count)]


def _sha16(value: str) -> str:
    """First 16 hex chars of sha256 — enough to recognise, not enough to restore."""
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:16]


def _today_utc() -> str:
    """Today as an ISO date string (UTC) — the sidecar stamp format."""
    return time.strftime(FIRST_SEEN_FMT, time.gmtime())


def _valid_iso_date(value: object) -> Optional[str]:
    """The value when it is a well-formed ISO date stamp, else None."""
    if not isinstance(value, str):
        return None
    try:
        time.strptime(value, FIRST_SEEN_FMT)
    except ValueError:
        return None
    return value


def _derived_variants(value: str) -> Iterator[tuple[str, str]]:
    """(encoded form, kind) pairs of ``value`` for argv matching: standard
    and urlsafe base64 (raw + unpadded) and hex (lower + upper case) —
    the same alphabets as wave-1 ``detect_forms`` minus the ``\\x``-escaped
    form, which cannot appear as a single argv token. Variants equal to
    the value itself or shorter than the admission gate are dropped.
    The FORMS never leave this function's return value; only their
    fingerprints reach the sidecar."""
    raw = value.encode("utf-8", errors="replace")
    std = base64.b64encode(raw).decode("ascii")
    url = base64.urlsafe_b64encode(raw).decode("ascii")
    lower = raw.hex()
    variants = ((std, KIND_BASE64), (std.rstrip("="), KIND_BASE64),
                (url, KIND_BASE64), (url.rstrip("="), KIND_BASE64),
                (lower, KIND_HEX), (lower.upper(), KIND_HEX))
    seen: set[str] = set()
    for variant, kind in variants:
        if (variant and variant != value and variant not in seen
                and len(variant) >= MIN_VALUE_LENGTH):
            seen.add(variant)
            yield variant, kind


def _atomic_write_private(path: Path, data: str) -> None:
    """Atomically (re)write ``path`` with mode 0600: tmp file in the same
    dir, fsync, rename. Never leaves a world-readable partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass  # pre-existing dir with other tenants — do not break their modes
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".fp-", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


class Registry:
    """In-memory store of literal secret values.

    The registry is the ONLY place values exist; nothing here ever writes a
    value (or any reversible derivative) to disk. ``mask`` is pure.
    """

    def __init__(self) -> None:
        # value -> source labels (insertion-ordered; dedup by value)
        self._values: dict[str, list[str]] = {}
        self._pattern: Optional[re.Pattern] = None  # cached alternation
        self.vendor_prefixes: tuple[str, ...] = ()  # optional, from config.json
        self._fingerprint_path: Optional[Path] = None
        self._fp_records: list[dict] = []
        self.stats: dict = {
            "env_values": 0,
            "file_values": 0,
            "injected_values": 0,
            "skipped_short": 0,
            "files_scanned": 0,
            "parse_failures": [],  # list[{"path": ..., "reason": ...}]
        }

    # ── registration ─────────────────────────────────────────────────────
    def add_value(self, value: str, source_label: str) -> bool:
        """Register one literal value (ring canary hook).

        Admission gate: strings of at least MIN_VALUE_LENGTH chars, not
        whitespace-only. Re-registration of the same value merges labels.
        Returns True when the value is registered under ``source_label``.
        """
        return self._register(value, source_label, origin="injected")

    def _register(self, value: str, source_label: str, origin: str) -> bool:
        if not isinstance(value, str) or not isinstance(source_label, str):
            self.stats["skipped_short"] += 1
            return False
        if len(value) < MIN_VALUE_LENGTH or not value.strip():
            self.stats["skipped_short"] += 1
            return False
        labels = self._values.get(value)
        if labels is None:
            self._values[value] = [source_label]
            self._pattern = None  # invalidate cached alternation
        elif source_label in labels:
            return True  # already fully registered
        else:
            labels.append(source_label)
        self.stats[f"{origin}_values"] += 1
        stamp = _today_utc()
        self._fp_records.append(
            {"sha256": _sha16(value), "source": source_label, "length": len(value),
             "kind": KIND_LITERAL, "first_seen": stamp, "last_seen": stamp}
        )
        # Encoded-form fingerprints: kind-labelled, never the forms themselves.
        for variant, kind in _derived_variants(value):
            self._fp_records.append(
                {"sha256": _sha16(variant), "source": source_label,
                 "length": len(variant), "kind": kind,
                 "first_seen": stamp, "last_seen": stamp}
            )
        if self._fingerprint_path is not None:
            self._flush_fingerprints()
        return True

    # ── masking (pure) ───────────────────────────────────────────────────
    def mask(self, text: str) -> MaskResult:
        """Replace every occurrence of every registered value with [MASKED].

        Observably pure: deterministic, does not mutate the input, writes
        nothing. The value alternation is compiled lazily and memoized in
        ``self._pattern`` — the first call fills that cache, which is the
        only observable state change (registration, not masking, invalidates
        it). No heuristics. Longest values win when one value contains
        another. ``hits`` counts masked occurrences per source label (a
        value registered by two sources attributes the same occurrence to
        both labels).
        """
        if not isinstance(text, str) or not self._values:
            return MaskResult(text=text, replacements=0, hits=[])
        counts: dict[str, int] = {}
        values = self._values
        total = 0

        def _sub(match: "re.Match") -> str:
            nonlocal total
            total += 1
            for label in values.get(match.group(0), ()):
                counts[label] = counts.get(label, 0) + 1
            return MASK_TOKEN

        new_text = self._compiled_pattern().sub(_sub, text)
        hits = [Hit(label, n) for label, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
        return MaskResult(text=new_text, replacements=total, hits=hits)

    def _compiled_pattern(self) -> re.Pattern:
        if self._pattern is None:
            ordered = sorted(self._values, key=len, reverse=True)
            self._pattern = re.compile("|".join(re.escape(v) for v in ordered))
        return self._pattern

    # ── read accessors (used by detect_forms and the CLI) ───────────────
    def values(self) -> tuple:
        """All registered literal values (read-only copy)."""
        return tuple(self._values)

    def __len__(self) -> int:
        return len(self._values)

    # ── fingerprint store ────────────────────────────────────────────────
    def _enable_fingerprint_store(self, path: Path) -> None:
        self._fingerprint_path = path
        self._fp_records = _load_fingerprint_records(path)

    def _flush_fingerprints(self) -> None:
        """Merge new records into the sidecar and write it atomically.

        Records carry ONLY (sha256 16-hex prefix, source label, length,
        kind, first_seen/last_seen ISO dates) — never the value or any
        reversible derivative. Duplicate records are collapsed; existing
        unknown-but-valid records are preserved. ``first_seen`` keeps the
        EARLIEST date a record key was observed (informational).
        ``last_seen`` takes the LATEST stamp seen for the key: a build
        re-registers every still-current value with today's stamp, so
        the merge refreshes last_seen exactly for the values this build
        confirmed — the rotation-safety property ``purge`` relies on
        (a live value keeps a fresh last_seen; a rotated value's
        last_seen ages out). Records merely carried over from disk (not
        re-registered this build) keep their stored stamps; records that
        never had a valid stamp stay unstamped — an unknown age is
        honest, and ``purge`` reports and retains them.
        """
        if self._fingerprint_path is None:
            return
        merged: dict[tuple[str, str, int, str], dict] = {}
        for rec in self._fp_records:
            try:
                key = (str(rec["sha256"]), str(rec["source"]), int(rec["length"]),
                       str(rec.get("kind", KIND_LITERAL)))
            except (KeyError, TypeError, ValueError):
                continue
            first = _valid_iso_date(rec.get("first_seen"))
            last = _valid_iso_date(rec.get("last_seen"))
            entry = merged.get(key)
            if entry is None:
                merged[key] = {
                    "sha256": key[0], "source": key[1], "length": key[2],
                    "kind": key[3], "first_seen": first, "last_seen": last,
                }
                continue
            if first is not None and (entry["first_seen"] is None
                                      or first < entry["first_seen"]):
                entry["first_seen"] = first
            if last is not None and (entry["last_seen"] is None
                                     or last > entry["last_seen"]):
                entry["last_seen"] = last
        records = []
        for entry in merged.values():
            for field_name in ("first_seen", "last_seen"):
                if entry[field_name] is None:
                    entry.pop(field_name)  # None stamp (unknown age) = omitted
            records.append(entry)
        payload = {
            "version": 1,
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "records": sorted(records, key=lambda r: (r["source"], r["sha256"], r["kind"])),
        }
        _atomic_write_private(
            self._fingerprint_path, json.dumps(payload, indent=1, sort_keys=True)
        )


# ── extraction helpers (best-effort; never raise) ────────────────────────
def _iter_json_leaves(text: str) -> Iterator[tuple[str, str]]:
    """Yield (key, value) for every string leaf of a JSON document, or
    nothing when the document cannot be parsed — including deeply nested
    documents that exhaust the interpreter recursion limit (an unparseable
    credential file never aborts a build)."""
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        return

    def _walk(node: object, key: str) -> Iterator[tuple[str, str]]:
        if isinstance(node, dict):
            for k, v in node.items():
                yield from _walk(v, str(k))
        elif isinstance(node, list):
            for v in node:
                yield from _walk(v, key)
        elif isinstance(node, str):
            yield key, node

    try:
        yield from _walk(doc, "")
    except RecursionError:
        return


def _json_leaf_admitted(key: str, value: str) -> bool:
    if key and ENV_NAME_MARKER.search(key):
        return True
    # Long bare token fallback: not a sentence (no whitespace), not a URL.
    return len(value) >= LONG_TOKEN_MIN_LENGTH and not value.isspace() and "://" not in value


def _extract_netrc_fields(text: str) -> Iterator[tuple[str, str]]:
    """netrc keyword/value pairs for credential fields (machine names skipped:
    hostnames are identifiers, not secrets)."""
    tokens = text.split()
    for i, tok in enumerate(tokens[:-1]):
        if tok.lower() in ("login", "password", "account"):
            yield tok.lower(), tokens[i + 1]


def _extract_git_credentials(text: str) -> Iterator[tuple[str, str]]:
    """Password/token part of ``scheme://user:pass@host`` lines. Usernames are
    NOT registered (they legitimately appear in everyday git output)."""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        rest = line.split("://", 1)[1] if "://" in line else line
        if "@" not in rest:
            continue
        userinfo = rest.rsplit("@", 1)[0]
        if ":" in userinfo:
            password = userinfo.split(":", 1)[1]
        else:
            password = userinfo  # token stored as bare userinfo
        if password:
            yield "password", password


def _extract_keyed_lines(text: str) -> Iterator[tuple[str, str]]:
    """``key: value`` / ``key = value`` lines (yml/ini/conf-ish files).

    The separator is whichever of ``:`` / ``=`` occurs EARLIEST in the line,
    so a value may freely contain the other separator
    (``key = value:with:colons`` splits on ``=``, not on the first ``:``).
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        found = [(stripped.find(sep), sep) for sep in (":", "=")]
        found = [(i, sep) for i, sep in found if i >= 0]
        if not found:
            continue
        _pos, sep = min(found)
        key, _, value = stripped.partition(sep)
        key = key.strip().strip("\"'").strip()
        value = value.strip().strip("\"'").strip()
        if key and value and not value.startswith("#"):
            yield key, value


def _line_value_admitted(key: str, value: str) -> bool:
    if key and ENV_NAME_MARKER.search(key):
        return True
    return len(value) >= LONG_TOKEN_MIN_LENGTH and " " not in value and "://" not in value


def _extract_ssh_key_lines(text: str) -> Iterator[tuple[str, str]]:
    """Each base64 body line of a PEM/OpenSSH private key, registered
    literally: a transcript that quotes the wrapped key still matches
    line-by-line."""
    inside = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("-----BEGIN") and "PRIVATE KEY" in s:
            inside = True
            continue
        if s.startswith("-----END"):
            inside = False
            continue
        if inside and s and len(s) >= MIN_VALUE_LENGTH:
            yield "private_key_line", s


def _admit_pairs(registry: Registry, label: str, pairs: Iterable[tuple[str, str]],
                 predicate) -> int:
    admitted = 0
    for key, value in pairs:
        if predicate(key, value):
            if registry._register(value, label, origin="file"):
                admitted += 1
    return admitted


def _harvest_file(registry: Registry, path: Path) -> None:
    if not path.exists():
        return  # absent standard path — silence, not a parse failure
    registry.stats["files_scanned"] += 1
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError, RecursionError) as exc:
        registry.stats["parse_failures"].append(
            {"path": str(path), "reason": f"unreadable: {exc.__class__.__name__}"}
        )
        return
    label = f"file:{path}"
    if path.name == ".netrc":
        admitted = _admit_pairs(registry, label, _extract_netrc_fields(text),
                                lambda k, v: True)
    elif path.name == ".git-credentials":
        admitted = _admit_pairs(registry, label, _extract_git_credentials(text),
                                lambda k, v: True)
    else:
        # JSON first, line-format fallback (yml/ini/conf are not valid JSON).
        json_leaves = list(_iter_json_leaves(text))
        if json_leaves:
            admitted = _admit_pairs(registry, label, json_leaves, _json_leaf_admitted)
        else:
            admitted = _admit_pairs(registry, label, _extract_keyed_lines(text),
                                    _line_value_admitted)
        if not text.strip():
            admitted = 0  # empty file: nothing to admit, not a failure
    if admitted == 0 and text.strip():
        registry.stats["parse_failures"].append(
            {"path": str(path), "reason": "no recognizable credential format"}
        )


def _harvest_ssh_keys(registry: Registry) -> None:
    home = Path.home()
    for path in sorted(home.glob(SSH_KEY_GLOB)):
        if path.name.endswith((".pub", ".cert")) or not path.is_file():
            continue
        registry.stats["files_scanned"] += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            registry.stats["parse_failures"].append(
                {"path": str(path), "reason": f"unreadable: {exc.__class__.__name__}"}
            )
            continue
        if "PRIVATE KEY" not in text:
            continue  # not a private key stub — nothing to harvest
        pairs = list(_extract_ssh_key_lines(text))
        if not pairs:
            registry.stats["parse_failures"].append(
                {"path": str(path), "reason": "private key without body lines"}
            )
            continue
        _admit_pairs(registry, f"file:{path}", pairs, lambda k, v: True)


def _collect_env(registry: Registry) -> None:
    for name in sorted(os.environ):
        if name.endswith(ENV_NAME_SUFFIX_DENYLIST):
            continue
        if not (ENV_NAME_MARKER.search(name) or name in WELL_KNOWN_ENV_NAMES):
            continue
        registry._register(os.environ[name], f"env:{name}", origin="env")


def _collect_files(registry: Registry) -> None:
    for rel in CREDENTIAL_FILES:
        _harvest_file(registry, Path(rel).expanduser())
    _harvest_ssh_keys(registry)


def _collect_secrets_dir(registry: Registry) -> None:
    """Scan the single-credential-per-file directory (``SECRETS_DIR``).

    Convention (host, 2026-12-29): one live credential per file — the
    stripped file content IS the value. The whole content is always
    registered (a bot token like ``123:ABC`` must fingerprint WHOLE —
    splitting it on ``:`` would lose the exact value the env/argv can
    carry); files with several lines additionally go through the JSON /
    keyed-line harvesters, so ``.env``-style containers register each
    leaf too. ``.pub`` (public material), directories, empty files and
    blobs over ``SECRETS_DIR_MAX_VALUE`` are skipped — never secrets of
    this class. Absent directory: silence, not a failure.
    """
    base = Path(SECRETS_DIR).expanduser()
    if not base.is_dir():
        return
    for path in sorted(base.iterdir()):
        if not path.is_file() or path.name.endswith(SECRETS_DIR_SKIP_SUFFIXES):
            continue
        registry.stats["files_scanned"] += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            registry.stats["parse_failures"].append(
                {"path": str(path), "reason": f"unreadable: {exc.__class__.__name__}"}
            )
            continue
        value = text.strip()
        if not value or len(value) > SECRETS_DIR_MAX_VALUE:
            continue
        label = f"file:{path}"
        registry._register(value, label, origin="file")
        if "\n" in value:
            json_leaves = list(_iter_json_leaves(value))
            if json_leaves:
                _admit_pairs(registry, label, json_leaves, _json_leaf_admitted)
            else:
                _admit_pairs(registry, label, list(_extract_keyed_lines(value)),
                             _line_value_admitted)


def _load_vendor_prefixes() -> tuple[str, ...]:
    """Optional vendor prefixes from config.json (best-effort, absent = ())."""
    path = Path(STATE_DIR).expanduser() / CONFIG_NAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return ()
    prefixes = raw.get("vendor_prefixes") if isinstance(raw, dict) else None
    if not isinstance(prefixes, list):
        return ()
    return tuple(p for p in prefixes if isinstance(p, str) and p)


def _load_fingerprint_records(path: Path) -> list[dict]:
    """Existing sidecar records, best-effort; corrupt file = fresh store."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return []
    records = raw.get("records") if isinstance(raw, dict) else None
    if not isinstance(records, list):
        return []
    return [r for r in records if isinstance(r, dict)]


def purge_fingerprints(older_than_days: int = DEFAULT_PURGE_DAYS, *,
                       path: Optional[Path] = None,
                       today: Optional[str] = None) -> dict:
    """Explicit rotation hygiene: drop sidecar records LAST CONFIRMED by
    a build more than ``older_than_days`` days ago (incident #103 class:
    the store is merge-only, so fingerprints of rotated secrets would
    otherwise live forever and WARN after every rotation).

    Age semantics — rotation-safe by construction. Every build
    re-registers all still-current values and stamps their records
    ``last_seen = build date``; ``purge`` cuts on ``last_seen`` (never
    on the informational ``first_seen``). Hence:

    * a LIVE value of ANY age survives any purge — its last_seen is
      fresh from the last build that confirmed it;
    * a ROTATED value stops being re-registered and ages out of the
      window.

    The operational corollary: run ``build`` at least as often as the
    purge window (that is the natural cadence anyway — the store only
    knows values from the last build; anything a stale-store purge
    removes is restored by the next build with fresh stamps).

    Report fields: ``removed`` — records whose ``last_seen`` is older
    than the cutoff (treated as rotated); ``retained`` — records with a
    valid ``last_seen`` within the window; ``retained_unknown_age`` —
    records without a well-formed ``last_seen`` (pre-v2 stores,
    carried-over ghosts): RETAINED, an unknown age is never guessed;
    plus ``records_before``/``records_after``, ``cutoff`` (ISO date),
    ``older_than_days``, ``path``.

    Writes the file atomically, 0600, only when something was actually
    removed; fingerprints only — values were never in the file. The
    argv-shield cache refreshes from the sidecar within its normal TTL
    (<= 300 s by default), so a purge takes full effect on matching
    within that window.

    Raises ``FileNotFoundError``/``ValueError`` (from the caller's CLI
    boundary) when the store is missing or corrupt.
    """
    path = Path(path) if path is not None else (
        Path(STATE_DIR).expanduser() / FINGERPRINTS_NAME)
    if older_than_days < 0:
        raise ValueError("older_than_days must be >= 0")
    raw = path.read_text(encoding="utf-8", errors="replace")  # FileNotFoundError up
    doc = json.loads(raw)  # ValueError up on corrupt JSON
    records = doc.get("records") if isinstance(doc, dict) else None
    if not isinstance(records, list):
        raise ValueError(f"fingerprint store malformed: {path}")
    today_str = today if today is not None else _today_utc()
    today_date = time.strptime(today_str, FIRST_SEEN_FMT)
    cutoff = date(today_date.tm_year, today_date.tm_mon, today_date.tm_mday) \
        - timedelta(days=older_than_days)
    kept: list[dict] = []
    removed = 0
    unknown_age = 0
    for rec in records:
        if not isinstance(rec, dict):
            kept.append(rec)  # foreign record shapes pass through untouched
            continue
        stamp = _valid_iso_date(rec.get("last_seen"))
        if stamp is None:
            unknown_age += 1
            kept.append(rec)
            continue
        stamp_date = time.strptime(stamp, FIRST_SEEN_FMT)
        if date(stamp_date.tm_year, stamp_date.tm_mon, stamp_date.tm_mday) < cutoff:
            removed += 1
            continue
        kept.append(rec)
    report = {
        "path": str(path),
        "older_than_days": older_than_days,
        "cutoff": cutoff.isoformat(),
        "removed": removed,
        "retained": len(kept) - unknown_age,
        "retained_unknown_age": unknown_age,
        "records_before": len(records),
        "records_after": len(kept),
    }
    if removed:
        doc["records"] = kept
        doc["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        doc["purged_at"] = doc["updated_at"]
        _atomic_write_private(path, json.dumps(doc, indent=1, sort_keys=True))
    return report


def build_registry() -> Registry:
    """Build the registry from process env + known credential files + the
    single-credential-per-file directory (``~/.secrets``).

    Best-effort by contract: unreadable or unparseable sources are recorded
    in ``registry.stats["parse_failures"]`` and never abort the build.
    Writes the fingerprint sidecar (0600) under
    ``~/.local/state/gcw/secrets-boundary/``.
    """
    registry = Registry()
    registry._enable_fingerprint_store(Path(STATE_DIR).expanduser() / FINGERPRINTS_NAME)
    _collect_env(registry)
    _collect_files(registry)
    _collect_secrets_dir(registry)
    registry.vendor_prefixes = _load_vendor_prefixes()
    registry._flush_fingerprints()
    logger.info(
        "secrets_boundary: registry built: %d unique values (env=%d, file=%d, "
        "injected=%d, skipped_short=%d, files_scanned=%d, parse_failures=%d)",
        len(registry), registry.stats["env_values"], registry.stats["file_values"],
        registry.stats["injected_values"], registry.stats["skipped_short"],
        registry.stats["files_scanned"], len(registry.stats["parse_failures"]),
    )
    return registry
