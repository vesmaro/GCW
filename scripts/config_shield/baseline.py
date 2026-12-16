"""Baseline store with governance (contract §3.6).

Shape (in-repo JSON, commitable — contains NO values):

    {
      "version": 1,
      "created_at": "<ISO>",
      "commit": "<HEAD digest the baseline was taken at>",
      "commit_subject": "<first line of the HEAD subject>",
      "ack": "<the explicit TL act recorded by --ack>",
      "secrets_layer": "primary",
      "state_digest": "<sha256-16 over the sorted entry fingerprints>",
      "entries": [{"severity", "category", "fingerprint"} ...]
    }

Governance:

* writing requires an explicit ``--ack`` text (the TL act) — the CLI
  refuses without it; overwriting an existing baseline additionally
  requires ``--force``;
* a DEGRADED scan (fingerprint store unreadable/corrupt) can never
  seed a baseline — :func:`write` refuses;
* the baseline is tied to its commit digest; :func:`load` verifies the
  internal ``state_digest`` and refuses corrupt stores (fail-closed).

Comparison is delta-only: entries matched by fingerprint. New findings
(not in baseline) drive the exit contract; everything else collapses
into the ``unchanged``/``resolved`` counters.
"""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .model import ConfigShieldError, Finding, sha16

BASELINE_VERSION = 1


@dataclass
class Baseline:
    commit: Optional[str]
    ack: str
    created_at: str
    fingerprints: frozenset[str]
    by_fp: dict


def _commit_subject(root: Path, digest: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%s", digest],
            capture_output=True, text=True, timeout=10, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""


def write(root: Path, path: Path, findings: list[Finding], ack: str,
          secrets_available: bool, commit: Optional[str], *,
          force: bool = False) -> dict:
    """Create/overwrite the baseline. Refuses: missing ack, degraded
    secrets layer, unknown commit, existing file without --force."""
    if not ack or len(ack.strip()) < 8:
        raise ConfigShieldError(
            "baseline write refused: --ack must carry the explicit TL act "
            "(at least 8 characters describing the approval)")
    if not secrets_available:
        raise ConfigShieldError(
            "baseline write refused: secrets layer is DEGRADED (fingerprint "
            "store unreadable/corrupt) — run `python3 -m secrets_boundary "
            "build` first; a degraded scan can never seed a baseline")
    if not commit:
        raise ConfigShieldError(
            "baseline write refused: no git commit digest available — a "
            "baseline is always tied to a commit")
    if path.exists() and not force:
        raise ConfigShieldError(
            f"baseline write refused: {path} already exists — re-baselining "
            "is an explicit act: pass --force together with a new --ack")
    unique: dict[str, dict] = {}
    for f in findings:
        unique[f.fingerprint] = {"severity": f.severity,
                                 "category": f.category,
                                 "fingerprint": f.fingerprint}
    entries = sorted(unique.values(), key=lambda e: e["fingerprint"])
    state_digest = sha16(json.dumps([e["fingerprint"] for e in entries]))
    payload = {
        "version": BASELINE_VERSION,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit,
        "commit_subject": _commit_subject(root, commit),
        "ack": ack.strip(),
        "secrets_layer": "primary",
        "state_digest": state_digest,
        "entries": entries,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                               sort_keys=True), encoding="utf-8")
    return {"path": str(path), "entries": len(entries), "commit": commit}


def load(path: Path) -> Baseline:
    """Load + integrity-check a baseline. Corrupt store = error (exit 3
    at the CLI boundary), never a silently empty baseline."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigShieldError(f"baseline unreadable: {path} "
                                f"({exc.__class__.__name__})") from exc
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise ConfigShieldError(f"baseline corrupt JSON: {path}") from exc
    if not isinstance(doc, dict) or doc.get("version") != BASELINE_VERSION:
        raise ConfigShieldError(f"baseline unsupported version: {path}")
    entries = doc.get("entries")
    if not isinstance(entries, list):
        raise ConfigShieldError(f"baseline has no entries list: {path}")
    fps: list[str] = []
    by_fp: dict = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ConfigShieldError(f"baseline malformed entry: {path}")
        fp = entry.get("fingerprint")
        if not isinstance(fp, str) or not fp:
            raise ConfigShieldError(f"baseline entry without fingerprint: {path}")
        fps.append(fp)
        by_fp[fp] = {"severity": entry.get("severity"),
                     "category": entry.get("category")}
    digest = sha16(json.dumps(sorted(fps)))
    if doc.get("state_digest") != digest:
        raise ConfigShieldError(
            f"baseline integrity check failed (state_digest mismatch): "
            f"{path} — hand-edits are refused, re-baseline instead")
    return Baseline(commit=doc.get("commit"), ack=str(doc.get("ack", "")),
                    created_at=str(doc.get("created_at", "")),
                    fingerprints=frozenset(fps), by_fp=by_fp)


def compare(baseline: Baseline, findings: list[Finding]) -> dict:
    """Delta-only comparison: new findings + unchanged/resolved counters."""
    seen = set()
    new: list[Finding] = []
    for finding in findings:
        if finding.fingerprint not in baseline.fingerprints:
            new.append(finding)
        else:
            seen.add(finding.fingerprint)
    resolved = len(baseline.fingerprints - seen)
    return {
        "new": new,
        "unchanged": len(baseline.fingerprints & seen),
        "resolved": resolved,
        "commit_match": True,
    }
