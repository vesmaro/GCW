"""Drift board: versions of the distribution chain, read-only (sync S3).

The chain «release → hub marketplace → live plugin cache → sessions» drifts
when no leg owns its movement (design ``drafts/sync-automation-design-2026-12-15.md``
§1/§4). This module renders the v1 board (D-S3 ratified: v1 = NOTIFICATION,
no auto-pull): it READS the four surfaces, classifies each leg against the
SY-12 status table, and exits with the §4 verify semantics — exit 0
converged, 1 drift, 2 no-verdict (degraded), 3 internal crash (a crash must
never be readable as drift or green).

    python3 -m installer.drift_board [--state-root DIR] [--release-repo REPO]
                                     [--vscode-repo REPO] [--json]

Surfaces (chain legs of the zcode channel, plugin ``gcw``):

- REPO — the last PUBLISHED version: GitHub releases/latest of the release
  repo (CR-020: a local tag is not release evidence). Auth via
  ``GCW_RELEASE_TOKEN``/``GH_TOKEN`` when present, else anonymous. A
  best-effort ``/releases`` page adds the published-version set used to
  distinguish «pipeline fell» (hub sits at an older published release) from
  «manual drift» (hub version was never published).
- HUB — the ``marketplace.json`` entry of ``gcw`` in the vendor's local
  marketplace clone (``<state_root>/marketplaces/agent-plugins``) plus the
  clone freshness (``known_marketplaces.json.lastUpdated``, clone HEAD,
  shallow flag). v1 reads the clone as-is: the hub surface is "the hub as
  of the last refresh" and staleness is REPORTED, never auto-refreshed.
- CACHE — the active version (``installed_plugins.json`` record
  ``gcw@agent-plugins``) and every version directory under
  ``<state_root>/cache/agent-plugins/gcw``. Vendor layout per the bundle
  (``QMn``: ``cache/<marketplace>/<plugin>/<version>``).
- VSCODE — informational single line: the gcw dist version in the VS Code
  marketplace repo (private by default → honest UNKNOWN without a token).

Statuses (SY-12, formalized; Russian wording is owner-facing output):

- ``GREEN`` — the leg matches its baseline;
- ``ПАЙПЛАЙН УПАЛ НА НОГЕ ДИСТРИБУЦИИ`` — release published, hub behind
  (the SY-08 runbook semantics);
- ``РУЧНОЙ ДРЕЙФ`` — hub version matches no published release (or sits
  ahead of releases/latest with no published-set evidence);
- ``КЭШ ОТСТАЁТ`` — hub ahead of the cache: update pending, «подхватится
  с новой сессией» (N3 honesty);
- ``КЭШ ВПЕРЕДИ ХАБА`` — cache ahead of hub: hand movement or a hub
  downgrade; drift, not hygiene;
- ``СТАРЫЕ ВЕРСИИ КЭША`` — hygiene (N5): versions beyond active + N-1;
  informational, never affects the exit code;
- ``UNKNOWN`` — surface unreadable (no network, missing files):
  degradation, honest no-verdict;
- ``ERROR`` — surface present but dishonest to parse (broken JSON, a
  version that refuses SY-10 normalization).

Version handling: SY-10 — the ONLY bridge is
``installer.profiles.zcode_plugin.normalize_version`` (fail-closed); this
module never re-implements or improvises normalization. Version equality
says nothing about content (a docs hotfix may land into the same version —
observed live on 2026-12-15); content-level arbitration stays with the
release contour's byte verification (S2), not with this board.

Read-only contract: nothing here writes to the environment — no vendor
commands, no state-file writes, no clone refresh. The only subprocess-free
git facts (clone HEAD, shallow flag) are read from ``.git`` files directly.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from installer.errors import InstallerError
# F4 (review 2026-12-15): the numeric comparator is the S2 fix-slice F-1
# reuse (same package, private name — no new public surface), exactly like
# normalize_version above (SY-10).
from installer.profiles.zcode_plugin import (
    MARKETPLACE_ENTRY_NAME,
    _version_key,
    normalize_version,
)

# ── contract constants ───────────────────────────────────────────────────────

RELEASE_REPO_DEFAULT = "Korrnals/GCW"
VSCODE_REPO_DEFAULT = "Korrnals/vscode-plugins"
MARKETPLACE_ID = "agent-plugins"
PLUGIN_RECORD_ID = f"{MARKETPLACE_ENTRY_NAME}@{MARKETPLACE_ID}"
HTTP_TIMEOUT = 20

ST_GREEN = "GREEN"
ST_OK = "OK"  # informational surfaces (repo row itself, vscode row)
ST_PIPELINE_FELL = "ПАЙПЛАЙН УПАЛ НА НОГЕ ДИСТРИБУЦИИ"
ST_MANUAL_DRIFT = "РУЧНОЙ ДРЕЙФ"
ST_CACHE_BEHIND = "КЭШ ОТСТАЁТ"
ST_CACHE_AHEAD = "КЭШ ВПЕРЕДИ ХАБА"
ST_CACHE_OLD = "СТАРЫЕ ВЕРСИИ КЭША"
ST_UNKNOWN = "UNKNOWN"
ST_ERROR = "ERROR"

DRIFT_STATUSES = frozenset({ST_PIPELINE_FELL, ST_MANUAL_DRIFT, ST_CACHE_BEHIND, ST_CACHE_AHEAD})
DEGRADED_STATUSES = frozenset({ST_UNKNOWN, ST_ERROR})

EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_DEGRADED = 2
EXIT_CRASH = 3


# ── GitHub REST (network injectable for tests) ───────────────────────────────


def _github_token() -> str | None:
    """Token from the environment, or None for anonymous. Never echoed."""
    return os.environ.get("GCW_RELEASE_TOKEN") or os.environ.get("GH_TOKEN") or None


def fetch_json_urllib(url: str) -> object:
    """Default fetcher: one GET, JSON-decoded; any failure raises."""
    import urllib.error
    import urllib.request

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "gcw-drift-board"}
    token = _github_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def read_release_repo(
    release_repo: str, fetch_json: Callable[[str], object] = fetch_json_urllib
) -> dict:
    """REPO surface: releases/latest version + the published-version set.

    Returns ``{"version": str|None, "published": set|None, "status": ...,
    "detail": str}`` — failures degrade the row honestly (UNKNOWN on
    network/HTTP, ERROR on unparseable payloads), never crash the board.
    """
    latest_url = f"https://api.github.com/repos/{release_repo}/releases/latest"
    list_url = f"https://api.github.com/repos/{release_repo}/releases?per_page=100"
    try:
        payload = fetch_json(latest_url)
    except Exception as exc:  # noqa: BLE001 — any failure is a row, not a crash
        return {
            "version": None,
            "published": None,
            "status": ST_UNKNOWN,
            "detail": f"releases/latest недоступен ({type(exc).__name__}: {exc})",
        }
    if not isinstance(payload, dict) or not isinstance(payload.get("tag_name"), str):
        return {
            "version": None,
            "published": None,
            "status": ST_ERROR,
            "detail": "releases/latest вернул неожиданный payload (нет строкового tag_name)",
        }
    try:
        version = normalize_version(payload["tag_name"])
    except InstallerError as exc:
        return {"version": None, "published": None, "status": ST_ERROR, "detail": str(exc)}
    published: set[str] | None = None
    skipped = 0
    try:
        releases = fetch_json(list_url)
        if isinstance(releases, list):
            published = set()
            for item in releases:
                tag = item.get("tag_name") if isinstance(item, dict) else None
                if not isinstance(tag, str):
                    skipped += 1
                    continue
                try:
                    published.add(normalize_version(tag))
                except InstallerError:
                    skipped += 1
        else:
            published = None
    except Exception:  # noqa: BLE001 — the set is best-effort by contract
        published = None
    detail = f"{release_repo} releases/latest"
    if published is None:
        detail += "; список релизов недоступен — классификация по направлению версий"
    elif skipped:
        detail += f"; опубликованный набор: {len(published)} версий ({skipped} неразборчивых тегов пропущено)"
    else:
        detail += f"; опубликованный набор: {len(published)} версий"
    return {"version": version, "published": published, "status": ST_OK, "detail": detail}


def read_vscode_repo(
    vscode_repo: str, fetch_json: Callable[[str], object] = fetch_json_urllib
) -> dict:
    """VSCODE surface (informational): the gcw dist version published in the
    VS Code marketplace repo (``plugins/gcw/.zcode-plugin/plugin.json``)."""
    url = (
        f"https://api.github.com/repos/{vscode_repo}/contents/"
        f"plugins/{MARKETPLACE_ENTRY_NAME}/.zcode-plugin/plugin.json?ref=main"
    )
    try:
        payload = fetch_json(url)
    except Exception as exc:  # noqa: BLE001
        return {
            "version": None,
            "status": ST_UNKNOWN,
            "detail": (
                f"{vscode_repo} недоступен ({type(exc).__name__}); репо приватно? "
                "задай GCW_RELEASE_TOKEN/GH_TOKEN; строка информационная"
            ),
        }
    if not isinstance(payload, dict) or not isinstance(payload.get("content"), str):
        return {"version": None, "status": ST_ERROR, "detail": "contents API вернул неожиданный payload"}
    try:
        manifest = json.loads(base64.b64decode(payload["content"]).decode("utf-8"))
        raw_version = manifest.get("version")
    except (ValueError, AttributeError) as exc:
        return {"version": None, "status": ST_ERROR, "detail": f"манифест диска не разобран: {exc}"}
    if not isinstance(raw_version, str):
        return {"version": None, "status": ST_ERROR, "detail": "в манифесте диска нет строковой version"}
    try:
        version = normalize_version(raw_version)
    except InstallerError as exc:
        return {"version": None, "status": ST_ERROR, "detail": str(exc)}
    return {"version": version, "status": ST_OK, "detail": f"{vscode_repo} plugins/{MARKETPLACE_ENTRY_NAME} (дист)"}


# ── strict local JSON (ports of the S2 fail-closed pattern) ──────────────────


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """Port of ``zcode_plugin._reject_duplicate_keys``: duplicated JSON keys
    make the surface's meaning ambiguous — refuse, never guess."""
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r} — смысл поверхности неоднозначен")
        result[key] = value
    return result


def _load_strict(path: Path) -> tuple[dict, bytes]:
    """Strict JSON load of a state surface: UTF-8, no duplicate keys."""
    raw = path.read_bytes()
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys), raw


# ── hub + cache surfaces (local, read-only) ──────────────────────────────────


def _clone_head(clone: Path) -> tuple[str, bool]:
    """(short HEAD sha or "", is_shallow) read from the clone's .git files —
    no subprocess, no writes."""
    git_dir = clone / ".git"
    shallow = (git_dir / "shallow").exists()
    head = ""
    try:
        head_text = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if head_text.startswith("ref: "):
            ref = head_text[len("ref: "):]
            ref_file = git_dir / ref
            if ref_file.exists():
                head = ref_file.read_text(encoding="utf-8").strip()
            else:
                packed = (git_dir / "packed-refs").read_text(encoding="utf-8")
                for line in packed.splitlines():
                    if line.strip().endswith(ref):
                        head = line.split()[0]
                        break
        else:
            head = head_text
    except OSError:
        head = ""
    return head[:12], shallow


def _clone_freshness(state_root: Path) -> str:
    """Human freshness note for the hub surface from known_marketplaces.json."""
    known_path = state_root / "known_marketplaces.json"
    if not known_path.exists():
        return "known_marketplaces.json отсутствует — свежесть клона неизвестна"
    try:
        known, _ = _load_strict(known_path)
    except (OSError, ValueError) as exc:
        return f"known_marketplaces.json не разобран ({type(exc).__name__}) — свежесть неизвестна"
    records = known.get("marketplaces") if isinstance(known, dict) else None
    if not isinstance(records, list):
        return "known_marketplaces.json без списка marketplaces — свежесть неизвестна"
    record = next(
        (m for m in records if isinstance(m, dict) and m.get("id") == MARKETPLACE_ID),
        None,
    )
    if record is None:
        return f"запись {MARKETPLACE_ID} отсутствует в known_marketplaces.json"
    last_updated = record.get("lastUpdated")
    if not isinstance(last_updated, str):
        return "lastUpdated отсутствует в записи маркета — свежесть неизвестна"
    try:
        parsed = datetime.fromisoformat(last_updated.replace("Z", "+00:00"))
    except ValueError:
        return f"lastUpdated неразборчив ({last_updated!r}) — свежесть неизвестна"
    age = datetime.now(timezone.utc) - parsed
    hours = age.total_seconds() / 3600.0
    return f"клон обновлён {hours:.1f} ч назад (lastUpdated {last_updated})"


def read_hub(state_root: Path) -> dict:
    """HUB surface: the marketplace.json gcw entry from the vendor's local
    clone + freshness. Failures degrade honestly; nothing is refreshed."""
    clone = state_root / "marketplaces" / MARKETPLACE_ID
    marketplace_json = clone / "marketplace.json"
    if not marketplace_json.exists():
        return {
            "version": None,
            "status": ST_UNKNOWN,
            "detail": f"клон маркета не найден ({marketplace_json}) — поверхность хаба отсутствует",
        }
    try:
        data, _ = _load_strict(marketplace_json)
    except (OSError, ValueError) as exc:
        return {
            "version": None,
            "status": ST_ERROR,
            "detail": f"marketplace.json клона не разобран ({type(exc).__name__}: {exc})",
        }
    entries = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return {"version": None, "status": ST_ERROR, "detail": "marketplace.json: plugins не список"}
    entry = next(
        (p for p in entries if isinstance(p, dict) and p.get("name") == MARKETPLACE_ENTRY_NAME),
        None,
    )
    if entry is None:
        return {
            "version": None,
            "status": ST_ERROR,
            "detail": f"запись {MARKETPLACE_ENTRY_NAME!r} отсутствует в marketplace.json клона",
        }
    raw_version = entry.get("version")
    if not isinstance(raw_version, str):
        return {"version": None, "status": ST_ERROR, "detail": "в записи gcw нет строковой version"}
    try:
        version = normalize_version(raw_version)
    except InstallerError as exc:
        return {"version": None, "status": ST_ERROR, "detail": str(exc)}
    head, shallow = _clone_head(clone)
    detail = _clone_freshness(state_root)
    if head:
        detail += f", HEAD {head}"
    if shallow:
        detail += ", клон shallow (depth-1)"
    return {"version": version, "status": ST_OK, "detail": detail}


def read_cache(state_root: Path) -> dict:
    """CACHE surface: the active version (installed_plugins.json record) and
    every version directory of the vendor cache for gcw@agent-plugins."""
    installed_path = state_root / "installed_plugins.json"
    cache_dir = state_root / "cache" / MARKETPLACE_ID / MARKETPLACE_ENTRY_NAME
    if not installed_path.exists():
        return {
            "active": None,
            "versions": [],
            "status": ST_UNKNOWN,
            "detail": f"{installed_path} отсутствует — активная версия неизвестна",
        }
    try:
        installed, _ = _load_strict(installed_path)
    except (OSError, ValueError) as exc:
        return {
            "active": None,
            "versions": [],
            "status": ST_ERROR,
            "detail": f"installed_plugins.json не разобран ({type(exc).__name__}: {exc})",
        }
    records = installed.get("plugins") if isinstance(installed, dict) else None
    if not isinstance(records, list):
        return {"active": None, "versions": [], "status": ST_ERROR, "detail": "installed_plugins.json: plugins не список"}
    record = next(
        (p for p in records if isinstance(p, dict) and p.get("id") == PLUGIN_RECORD_ID),
        None,
    )
    if record is None:
        return {
            "active": None,
            "versions": [],
            "status": ST_ERROR,
            "detail": f"запись {PLUGIN_RECORD_ID!r} отсутствует в installed_plugins.json",
        }
    raw_version = record.get("version")
    if not isinstance(raw_version, str):
        return {"active": None, "versions": [], "status": ST_ERROR, "detail": "в записи gcw нет строковой version"}
    try:
        active = normalize_version(raw_version)
    except InstallerError as exc:
        return {"active": None, "versions": [], "status": ST_ERROR, "detail": str(exc)}
    detail_parts = []
    # F1 (review 2026-12-15): the vendor executes the CONTENT at installPath
    # (WMn → nja materializes there; the record's installPath wins over the
    # version-derived path). A record whose version field disagrees with its
    # install path cannot be verified honestly from the record — the row
    # degrades to UNKNOWN, never compares by the record version. The
    # basename goes through the SY-10 bridge: a non-normalizable basename
    # degrades to a note (tolerant, no crash), and a ``v``-prefixed basename
    # equal to the active version produces no false note.
    install_path = record.get("installPath")
    if isinstance(install_path, str):
        basename = Path(install_path).name
        try:
            install_path_version = normalize_version(basename)
        except InstallerError:
            detail_parts.append(
                f"installPath ({basename}) не нормализуется (SY-10) — сверка остаётся по записи version"
            )
        else:
            if install_path_version != active:
                return {
                    "active": None,
                    "versions": [],
                    "status": ST_UNKNOWN,
                    "detail": (
                        f"installPath ({basename} → {install_path_version}) расходится с записью "
                        f"version ({active}) — вендор исполняет контент installPath; "
                        "по записи верифицировать нельзя (F1)"
                    ),
                }
    else:
        detail_parts.append("в записи нет installPath — сверка по версии записи, контент-путь неизвестен")
    versions: list[str] = []
    unparseable: list[str] = []
    if cache_dir.is_dir():
        for child in sorted(cache_dir.iterdir()):
            if not child.is_dir():
                continue
            try:
                versions.append(normalize_version(child.name))
            except InstallerError:
                unparseable.append(child.name)
    else:
        detail_parts.append(f"каталог кэша отсутствует ({cache_dir})")
    if unparseable:
        detail_parts.append("каталоги с неразборчивыми именами версий: " + ", ".join(unparseable))
    detail = f"активная — запись installed_plugins.json ({PLUGIN_RECORD_ID})"
    if detail_parts:
        detail += "; " + "; ".join(detail_parts)
    return {"active": active, "versions": sorted(versions, key=_version_key), "status": ST_OK, "detail": detail}


# ── SY-12 classification (pure, testable) ────────────────────────────────────


@dataclass
class Row:
    """One board row: surface → version → status → human detail."""

    surface: str
    version: str
    status: str
    detail: str = ""
    informational: bool = False


def _aggregate(rows: list[Row]) -> int:
    """F7 (review 2026-12-15): the single exit-code aggregation — drift
    beats degradation beats green; informational rows never participate.
    Both classify() and build_board() route through this (the duplication
    used to live verbatim in each)."""
    statuses = {row.status for row in rows if not row.informational}
    if statuses & DRIFT_STATUSES:
        return EXIT_DRIFT
    if statuses & DEGRADED_STATUSES:
        return EXIT_DEGRADED
    return EXIT_OK


def _hygiene_extras(versions: list[str], active: str) -> list[str]:
    """Versions beyond the retain rule (active + N-1) — N5 hygiene.

    The retained set is the active version and the highest other version
    (the rollback slot); everything older is a cleanup candidate. With no
    comparable ordering (unparseable names never enter this list), semver
    ordering of normalized versions is total.
    """
    others = [v for v in versions if v != active]
    if not others:
        return []
    keep_other = max(others, key=_version_key)
    return sorted((v for v in others if v != keep_other), key=_version_key)


def classify(repo: dict, hub: dict, cache: dict) -> tuple[list[Row], int]:
    """SY-12 status table over the three chain legs + the exit code.

    Rows are (surface, version, status, detail); the exit code aggregates:
    1 if any drift status, 2 if no drift but any degraded row, else 0.
    Hygiene rows are informational and never affect the exit code.
    """
    rows: list[Row] = []
    release = repo.get("version")
    hub_version = hub.get("version")
    active = cache.get("active")
    cache_versions = cache.get("versions", [])

    # REPO row — the baseline surface itself.
    rows.append(
        Row(
            surface="REPO (релиз)",
            version=release or "—",
            status=repo.get("status", ST_UNKNOWN),
            detail=repo.get("detail", ""),
        )
    )

    # HUB row — the release→hub leg. Defensive: a surface dict that claims
    # OK without a version (test fixtures aside, read_hub never produces it)
    # degrades instead of crashing the classification.
    if hub.get("status") != ST_OK or hub_version is None:
        rows.append(
            Row(surface="HUB (marketplace.json gcw)", version="—", status=hub.get("status", ST_UNKNOWN), detail=hub.get("detail", ""))
        )
    elif release is None:
        rows.append(
            Row(
                surface="HUB (marketplace.json gcw)",
                version=hub_version or "—",
                status=ST_UNKNOWN,
                detail=(hub.get("detail", "") + "; релиз недоступен — ногу «релиз → хаб» верифицировать нельзя").strip("; "),
            )
        )
    elif hub_version == release:
        rows.append(Row(surface="HUB (marketplace.json gcw)", version=hub_version, status=ST_GREEN, detail=hub.get("detail", "")))
    else:
        published = repo.get("published")
        if published is not None:
            # F2 (review 2026-12-15): direction routes the runbook — a hub on
            # a PUBLISHED version NEWER than releases/latest (e.g. a
            # plain-semver prerelease tag) is manual drift against the
            # release train, never «pipeline fell on an older release».
            if hub_version in published and _version_key(hub_version) < _version_key(release):
                hub_status, why = ST_PIPELINE_FELL, "хаб стоит на более старом ОПУБЛИКОВАННОМ релизе — нога дистрибуции отстала"
            else:
                hub_status, why = ST_MANUAL_DRIFT, (
                    "хаб на опубликованной версии новее releases/latest — ручное движение против релиз-поезда"
                    if hub_version in published
                    else "версия хаба не соответствует ни одному опубликованному релизу"
                )
        elif _version_key(hub_version) < _version_key(release):
            hub_status, why = ST_PIPELINE_FELL, "хаб позади releases/latest (список релизов недоступен — классификация по направлению)"
        else:
            hub_status, why = ST_MANUAL_DRIFT, "хаб впереди releases/latest — такой релиз не опубликован"
        rows.append(
            Row(
                surface="HUB (marketplace.json gcw)",
                version=hub_version,
                status=hub_status,
                detail=f"{why}; {hub.get('detail', '')}".strip("; "),
            )
        )

    # CACHE row — the hub→cache leg.
    if cache.get("status") != ST_OK or active is None:
        rows.append(
            Row(
                surface="CACHE (gcw активная)",
                version="—",
                status=cache.get("status", ST_UNKNOWN),
                detail=cache.get("detail", ""),
            )
        )
    elif hub_version is not None:
        if active == hub_version:
            rows.append(
                Row(surface="CACHE (gcw активная)", version=active, status=ST_GREEN, detail=cache.get("detail", ""))
            )
        elif _version_key(active) < _version_key(hub_version):
            rows.append(
                Row(
                    surface="CACHE (gcw активная)",
                    version=active,
                    status=ST_CACHE_BEHIND,
                    detail="хаб впереди кэша — апдейт pending, «подхватится с новой сессией» (N3)",
                )
            )
        else:
            rows.append(
                Row(
                    surface="CACHE (gcw активная)",
                    version=active,
                    status=ST_CACHE_AHEAD,
                    detail="кэш впереди хаба — ручное движение или откат хаба; дрейф, не гигиена",
                )
            )
    elif release is not None:
        if active == release:
            rows.append(
                Row(
                    surface="CACHE (gcw активная)",
                    version=active,
                    status=ST_GREEN,
                    detail=(cache.get("detail", "") + "; хаб недоступен — сверено с релизом").strip("; "),
                )
            )
        else:
            rows.append(
                Row(
                    surface="CACHE (gcw активная)",
                    version=active,
                    status=ST_UNKNOWN,
                    detail="хаб недоступен, кэш != релизу — ногу расхождения атрибутировать нельзя",
                )
            )
    else:
        rows.append(
            Row(surface="CACHE (gcw активная)", version=active or "—", status=ST_UNKNOWN, detail="нет ни хаба, ни релиза для сверки")
        )

    # Hygiene row — N5, informational, never affects the exit code.
    extras = _hygiene_extras(cache_versions, active) if active and cache.get("status") == ST_OK else []
    if extras:
        rows.append(
            Row(
                surface="CACHE/гигиена (N5)",
                version=", ".join(extras),
                status=ST_CACHE_OLD,
                detail="версии сверх правила retain (активная + N-1) — кандидаты чистки S5; информационная строка",
                informational=True,
            )
        )

    return rows, _aggregate(rows)


# ── rendering + CLI ──────────────────────────────────────────────────────────

_VERDICTS = {
    EXIT_OK: "ЦЕПОЧКА СОШЛАСЬ (GREEN)",
    EXIT_DRIFT: "ДРЕЙФ ОБНАРУЖЕН",
    EXIT_DEGRADED: "ВЕРДИКТ НЕТ (деградация поверхностей)",
}


def render(rows: list[Row], exit_code: int) -> str:
    """Human board: surface | version | status | detail, then the verdict."""
    width_surface = max(len(row.surface) for row in rows) if rows else 7
    width_version = max([len(row.version) for row in rows] + [7])
    lines = [
        f"{'Поверхность':<{width_surface}} | {'Версия':<{width_version}} | Статус | Детали",
        f"{'-' * width_surface}-+-{'-' * width_version}-+-------+-------",
    ]
    for row in rows:
        suffix = " (информационный)" if row.informational else ""
        lines.append(
            f"{row.surface:<{width_surface}} | {row.version:<{width_version}} | {row.status}{suffix} | {row.detail}"
        )
    lines.append(f"Вердикт: {_VERDICTS.get(exit_code, '?')} (exit {exit_code})")
    return "\n".join(lines)


def build_board(
    state_root: Path,
    release_repo: str = RELEASE_REPO_DEFAULT,
    vscode_repo: str = VSCODE_REPO_DEFAULT,
    *,
    fetch_json: Callable[[str], object] | None = None,
) -> tuple[list[Row], int]:
    """All four surfaces + SY-12 classification. Read-only; network failures
    degrade rows (never crash). The VSCODE row is informational and is
    attached here without participating in the exit code. ``fetch_json``
    defaults to the module-level urllib fetcher (late-bound so tests can
    monkeypatch the network away)."""
    fetch = fetch_json_urllib if fetch_json is None else fetch_json
    repo = read_release_repo(release_repo, fetch)
    hub = read_hub(state_root)
    cache = read_cache(state_root)
    rows, exit_code = classify(repo, hub, cache)
    vscode = read_vscode_repo(vscode_repo, fetch)
    rows.append(
        Row(
            surface="VSCODE (Korrnals/vscode-plugins)",
            version=vscode.get("version") or "—",
            status=vscode.get("status", ST_UNKNOWN),
            detail=vscode.get("detail", ""),
            informational=True,
        )
    )
    # The informational row must not change the aggregated verdict.
    statuses = {row.status for row in rows if not row.informational}
    if statuses & DRIFT_STATUSES:
        exit_code = EXIT_DRIFT
    elif statuses & DEGRADED_STATUSES:
        exit_code = EXIT_DEGRADED
    else:
        exit_code = EXIT_OK
    return rows, exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="installer.drift_board",
        description="Drift board: версии цепочки «релиз → хаб → кэш» (sync S3, SY-12; только чтение)",
    )
    parser.add_argument(
        "--state-root",
        default=str(Path.home() / ".zcode/cli/plugins"),
        help="корень плагин-состояния вендора (по умолчанию ~/.zcode/cli/plugins)",
    )
    parser.add_argument("--release-repo", default=RELEASE_REPO_DEFAULT, help="GitHub-репо релизов (владелец версии)")
    parser.add_argument("--vscode-repo", default=VSCODE_REPO_DEFAULT, help="GitHub-репо vscode-маркета (информационная строка)")
    parser.add_argument("--json", action="store_true", help="machine-readable output (rows + exit_code)")
    args = parser.parse_args(argv)
    try:
        rows, exit_code = build_board(Path(args.state_root), args.release_repo, args.vscode_repo)
    except Exception:  # noqa: BLE001 — the crash net: a crash must never read as drift/green
        print("drift_board: внутренняя ошибка (не вердикт)", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return EXIT_CRASH
    try:
        # F3 (review 2026-12-15): the OUTPUT is under the same net — a
        # BrokenPipeError under `| head` used to escape uncaught and exit 1,
        # machine-readable DRIFT. An incomplete output is not a verdict.
        if args.json:
            print(
                json.dumps(
                    {
                        "rows": [
                            {
                                "surface": row.surface,
                                "version": row.version,
                                "status": row.status,
                                "detail": row.detail,
                                "informational": row.informational,
                            }
                            for row in rows
                        ],
                        "exit_code": exit_code,
                    },
                    ensure_ascii=False,
                    indent=1,
                )
            )
        else:
            print(render(rows, exit_code))
    except BrokenPipeError:
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass  # e.g. a capture-replaced stdout without a real fd
        print("drift_board: вывод оборван читателем (BrokenPipe) — не вердикт", file=sys.stderr)
        return EXIT_CRASH
    except Exception:  # noqa: BLE001
        print("drift_board: ошибка вывода (не вердикт)", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return EXIT_CRASH
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
