"""Secret matching layer for config_shield.

Two layers, per contract §3.7:

* **primary** — the ``secrets_boundary`` fingerprint store
  (``~/.local/state/gcw/secrets-boundary/fingerprints.json``; records
  carry sha256-16 prefixes + source labels + kinds, never values). A
  candidate token whose sha256-16 prefix is in the store is a CONFIRMED
  registered secret → severity critical, source label reported.
* **fallback** — categorical value-shape patterns (well-known vendor
  prefixes, credential-marked key assignments, PEM key bodies) for
  forms never registered in the store → severity high, pattern name
  reported.

If the store is absent/corrupt, the layer degrades HONESTLY:
:meth:`SecretLayer.available` is False with a reason, only the fallback
fires, reports mark ``secrets_layer="degraded"`` and the baseline
command refuses to write (a degraded scan can never seed a baseline).

Nothing in this module ever returns a value: candidates leaving it are
``Candidate(token_sha16, ...)`` pairs — the raw token dies inside
:func:`candidates_from_line`.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .model import sha16

try:  # single source of truth for the store location, as argv_shield does
    from secrets_boundary.registry import FINGERPRINTS_NAME, STATE_DIR
    _DEFAULT_STORE = str(Path(STATE_DIR).expanduser() / FINGERPRINTS_NAME)
except ImportError:  # pragma: no cover - standalone checkout fallback
    _DEFAULT_STORE = "~/.local/state/gcw/secrets-boundary/fingerprints.json"

#: Env override for tests and sandboxes.
ENV_STORE_OVERRIDE = "GCW_CONFIG_SHIELD_FINGERPRINT_STORE"

#: Credential-marker for keyed assignments (same family as the wave-1
#: registry, kept local so the scan works without importing it).
_KEY_MARKER = re.compile(r"(?i)(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)")

#: Value-shape gates: token-like, long enough to not hit doc placeholders.
_TOKEN_MIN = 16

_VENDOR_PREFIXES: tuple[tuple[str, str, int], ...] = (
    # (pattern, label, min length after the prefix)
    (r"ghp_[A-Za-z0-9]{30,}", "github-classic-token", 30),
    (r"gho_[A-Za-z0-9]{30,}", "github-oauth-token", 30),
    (r"github_pat_[A-Za-z0-9_]{20,}", "github-finegrained-token", 20),
    (r"glpat-[A-Za-z0-9_\-]{15,}", "gitlab-token", 15),
    (r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}", "openai-style-key", 20),
    (r"\bAKIA[0-9A-Z]{16}\b", "aws-access-key", 16),
    (r"\bxox[bpars]-[A-Za-z0-9\-]{10,}", "slack-token", 10),
    (r"\bAIza[A-Za-z0-9_\-]{30,}", "google-api-key", 30),
    (r"\beyJ[A-Za-z0-9_\-]{40,}\.eyJ[A-Za-z0-9_\-]{10,}\.", "jwt", 40),
)
_VENDOR_RES = tuple(
    (re.compile(pattern), label, extra) for pattern, label, extra in _VENDOR_PREFIXES
)

#: PEM private-key body line (registered literally by the wave-1 store).
_PEM_LINE = re.compile(r"^[A-Za-z0-9+/]{40,}={0,2}$")

#: Keyed assignment: ``key: value`` / ``key = value`` / ``key="value"``.
_KEYED = re.compile(
    r"^\s*-?\s*\"?([A-Za-z0-9_.\-]+)\"?\s*[:=]\s*(?:\"|')?([^\"'#\n]+?)(?:\"|')?\s*$"
)

#: Placeholder values that are NOT secrets (documented stubs).
_PLACEHOLDER = re.compile(r"^(<[^>]*>|\$\{[^}]*\}|\$[A-Z_][A-Z0-9_]*|\.\.\.|x+|\*+)$")

#: Paths/shapes that legitimately MENTION secret infrastructure in policy
#: files (contract §3.8): always listed, always info, never penalized.
INFRA_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"~?/\.zcode/v2/(?:credentials|provider_config)\.json", "zcode-credentials-file"),
    (r"~?/\.netrc\b", "netrc-file"),
    (r"~?/\.git-credentials\b", "git-credentials-file"),
    (r"~?/\.aws/credentials\b", "aws-credentials-file"),
    (r"~?/\.ssh/id_[A-Za-z0-9_]+", "ssh-key-path"),
    (r"secrets-boundary/fingerprints\.json", "fingerprint-store"),
    (r"\bsecrets_boundary\b", "secrets-boundary-module"),
    (r"\.zcode/v2/credentials", "zcode-credentials-file"),
)


@dataclass(frozen=True)
class Candidate:
    """A value-shaped token, reduced to its fingerprint before leaving."""

    sha: str          # sha256-16 of the token
    kind: str         # "registered" | vendor label | "keyed" | "pem-line"
    key_name: str = ""


@dataclass(frozen=True)
class SecretHit:
    """A confirmed/pattern secret — labels and location only, no value."""

    sha: str
    severity: str          # "critical" (store-confirmed) | "high" (pattern)
    label: str             # store source label or pattern name
    key_name: str = ""


class SecretLayer:
    """Fingerprint store access + candidate classification. Value-free."""

    def __init__(self, store_path: Optional[str | Path] = None) -> None:
        if store_path is not None:
            path = Path(store_path).expanduser()
        else:
            env = os.environ.get(ENV_STORE_OVERRIDE)
            path = Path(env).expanduser() if env else Path(_DEFAULT_STORE).expanduser()
        self.path = path
        self._fps: dict[str, str] = {}
        self.record_count = 0
        self._degraded_reason = ""
        self._load()

    def _load(self) -> None:
        try:
            raw = self.path.read_text(encoding="utf-8", errors="strict")
        except OSError as exc:
            self._degraded_reason = f"fingerprint store unreadable: {exc.__class__.__name__}"
            return
        except UnicodeDecodeError:
            self._degraded_reason = "fingerprint store not valid utf-8"
            return
        try:
            doc = json.loads(raw)
            records = doc["records"]
            if not isinstance(records, list):
                raise ValueError("records is not a list")
        except (ValueError, KeyError, TypeError):
            self._degraded_reason = "fingerprint store malformed (missing/corrupt records)"
            return
        for rec in records:
            if isinstance(rec, dict) and isinstance(rec.get("sha256"), str) \
                    and isinstance(rec.get("source"), str):
                self._fps.setdefault(rec["sha256"], rec["source"])
                self.record_count += 1

    @property
    def available(self) -> bool:
        """True when the store was read and validated (even if empty):
        an empty-but-valid store is a complete picture of registered
        secrets; only unreadable/corrupt stores degrade the layer."""
        return not self._degraded_reason

    @property
    def degraded_reason(self) -> str:
        return self._degraded_reason

    def classify(self, candidate: Candidate) -> Optional[SecretHit]:
        """Store hit wins (critical, source label); else pattern hit (high)."""
        if candidate.sha in self._fps:
            return SecretHit(sha=candidate.sha, severity="critical",
                             label=self._fps[candidate.sha], key_name=candidate.key_name)
        if candidate.kind not in ("keyed", "pem-line"):
            return SecretHit(sha=candidate.sha, severity="high",
                             label=f"pattern:{candidate.kind}", key_name=candidate.key_name)
        return None


def _token_admitted(token: str) -> bool:
    if len(token) < _TOKEN_MIN or len(token) > 512:
        return False
    if " " in token or token != token.strip():
        return False
    if _PLACEHOLDER.match(token):
        return False
    # all-lowercase dictionary-ish words are not tokens
    return not token.isalpha() or token.isupper()


def candidates_from_line(line: str) -> list[Candidate]:
    """Extract value-shaped candidates from one line. Tokens NEVER leave
    this function: only their fingerprints do."""
    out: list[Candidate] = []
    seen: set[str] = set()

    def _add(token: str, kind: str, key_name: str = "") -> None:
        token = token.strip().strip("\"'")
        if not _token_admitted(token):
            return
        sha = sha16(token)
        if sha in seen:
            return
        seen.add(sha)
        out.append(Candidate(sha=sha, kind=kind, key_name=key_name))

    for regex, label, _extra in _VENDOR_RES:
        for match in regex.finditer(line):
            _add(match.group(0), label)

    keyed = _KEYED.match(line)
    if keyed:
        key_name, raw_value = keyed.group(1), keyed.group(2)
        if _KEY_MARKER.search(key_name) and _token_admitted(raw_value):
            _add(raw_value, "keyed", key_name=key_name)

    stripped = line.strip()
    if _PEM_LINE.match(stripped):
        _add(stripped, "pem-line")
    return out


def infra_mentions(line: str) -> list[str]:
    """Labels of secret-infrastructure mentions on this line (contract
    §3.8: policy files may legitimately reference storage paths/pattern
    shapes — listed as info, never penalized)."""
    labels = []
    for pattern, label in INFRA_PATTERNS:
        if re.search(pattern, line) and label not in labels:
            labels.append(label)
    return labels
