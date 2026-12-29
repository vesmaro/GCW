"""Upstream watch: hub-vs-upstream release parity (sync S4, design §3/N4).

The zcode-channel hub carries converted copies of three upstream projects
(bathys, jira-tempo-mcp, vesma). When an upstream publishes a new release
while the hub entry stays behind, the NEXT upstream bump would silently
overwrite the hub's channel conversions (decision ``c14c35b0``). This
module is the v1 DETECTOR (TL ratification: v1 = notification, mirroring
D-S3 — the card FILE itself belongs to the automation layer, not here):

    python3 -m installer.upstream_watch [--state-root DIR] [--jtm-repo DIR]
                                        [--emit-card PATH] [--json]

Surfaces per upstream:

- UPSTREAM — the last PUBLISHED release of the upstream repo:
  ``GET api.github.com/repos/<owner>/<repo>/releases/latest`` (CR-020
  spirit: a published release object, never a local tag; note the GitHub
  endpoint excludes drafts AND prereleases). Auth via
  ``GCW_RELEASE_TOKEN``/``GH_TOKEN`` in the Authorization HEADER only
  (never the URL, never the output). Anonymous works for public repos; a
  private/unreachable repo is an honest UNKNOWN with the token hint.
- HUB — the ``marketplace.json`` entries of the vendor's local marketplace
  clone (``<state_root>/marketplaces/agent-plugins``). v1 reads the clone
  as-is: "the hub as of the last refresh" — the clone-metadata facts
  (freshness, HEAD, shallow flag) ride a separate informational row.

Upstream repos come from the PINNED ``UPSTREAM_REGISTRY``; each entry
carries its provenance. vesma is pinned directly (``vesmaro/vesma`` — the
zcode pack canon, installations/AGENTS.md). jira-tempo-mcp and bathys are
resolved by PREFLIGHT RESOLVERS at board-build time and CACHED into the
built registry (the provenance line of the resolution rides the output):
jtm from the local dev repo's ``git config remote.origin.url``; bathys
from the repo links in the zcode instance of the market clone (hub
self-references excluded). An UNRESOLVED upstream stays ``repo=None`` →
the UNKNOWN row (honest degradation) — never a guessed owner/repo.

Statuses (ratified N4 wording; Russian is owner-facing output):

- ``СОШЛОСЬ`` — hub == upstream latest;
- ``АПСТРИМ ВПЕРЕДИ ХАБА`` — upstream > hub: DRIFT, the next upstream bump
  would overwrite the hub's channel conversions — a tracker card is due;
- ``ХАБ ВПЕРЕДИ АПСТРИМА`` — hub > upstream: hub hotfixes are legitimate,
  NOT drift; informational line, exit-neutral (like board hygiene);
- ``UNKNOWN`` — network/privacy/unresolved repo: degradation;
- ``ERROR`` — surface present but dishonest to use (broken JSON, an
  SY-10 normalization refusal): fail-closed degradation.

Exit semantics mirror the S3 drift board: 0 = every comparable leg
converged; 1 = drift («апстрим впереди»); 2 = no verdict (≥1
UNKNOWN/ERROR, drift not established; argparse usage errors land here
natively); 3 = internal crash (a crash must never read as drift or
green). Priority: drift > degradation > green.

Card draft: on drift the module PRINTS a «Карточка трекера (черновик)»
section to stdout (title + tags + content, ready for ``vesma_add``:
versions/repo header + the channel-conversion checklist per decision
``c14c35b0`` + the jtm inventory-reconciliation mark per card
``c939b6d2``). ``--emit-card PATH`` writes the same text to a file for
the automation layer. The module never files anything into the memory
store itself.

``--emit-card`` write contract (v1, review-ratified W3-F6): the PATH is
operator-supplied and arbitrary (a ``-o``-style contract — no untrusted
input flows into it, single-user tool); an EXISTING file is overwritten
SILENTLY; the write follows a symlink at PATH; the parent directory is
not created (a write failure lands in the crash net → exit 3 AFTER the
verdict was fully printed — the automation channel then knows the card
file never appeared). On «дрейфа нет» no card is emitted and no file is
created; a STALE card file from an earlier run is never cleaned here —
stale-card hygiene belongs to the automation layer.

Reused, not duplicated (same-package reuse — the established wave
pattern, pinned by tests): the SY-10 bridge
``installer.profiles.zcode_plugin.normalize_version`` + the F-1 numeric
comparator ``_version_key``; from ``installer.drift_board`` — the strict
JSON loader ``_load_strict``, the GitHub fetcher ``fetch_json_urllib``
(token in header), ``Row``, clone facts (``_clone_head``,
``_clone_freshness``) and the exit-code constants. NOT reused (divergence
documented in the S4 report): ``read_hub`` (pinned to the single gcw
entry), ``_aggregate``/``render`` (they bind the board's own status
sets/verdict texts).

Honest limitation (carried from the board): version parity says nothing
about content parity — a docs hotfix can land inside the same version;
content-level arbitration stays with the release contour, not this watch.

Read-only contract: nothing here writes to the environment — no vendor
commands, no state-file writes, no clone refresh, no memory-store writes.
The only subprocess is the read-only ``git config --get`` for the jtm
resolver (a foreign checkout's config is read, never modified).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from installer.drift_board import (
    EXIT_CRASH,
    EXIT_DEGRADED,
    EXIT_DRIFT,
    EXIT_OK,
    MARKETPLACE_ID,
    ST_ERROR,
    ST_OK,
    ST_UNKNOWN,
    Row,
    _clone_freshness,
    _clone_head,
    _github_token,
    _load_strict,
    fetch_json_urllib,
)
from installer.errors import InstallerError
from installer.profiles.zcode_plugin import (
    GIT_TIMEOUT,
    _mask,
    _version_key,
    normalize_version,
)

# ── contract constants ───────────────────────────────────────────────────────

HUB_ENTRY_NAMES = ("bathys", "jira-tempo-mcp", "vesma")
UPSTREAM_VESMA_REPO = "vesmaro/vesma"
VESMA_PROVENANCE = "канон пакета zcode (установки/AGENTS.md): vesmaro/vesma, релизы публикуются"
# Machine-neutral default (CR-090 distribution wave): the old host pin leaked a
# class-(a) needle through the published allowlist copy. The jtm dev repo now
# resolves ONLY from $GCW_JTM_DEV_REPO or --jtm-repo; unset degrades the jtm
# rows honestly through resolve_jtm_repo(None) — never a guessed repo.
JTM_DEV_REPO_DEFAULT: "Path | None" = (
    Path(os.environ["GCW_JTM_DEV_REPO"]) if os.environ.get("GCW_JTM_DEV_REPO") else None
)

ST_CONVERGED = "СОШЛОСЬ"
ST_UPSTREAM_AHEAD = "АПСТРИМ ВПЕРЕДИ ХАБА"
ST_HUB_AHEAD = "ХАБ ВПЕРЕДИ АПСТРИМА"

DRIFT_STATUSES = frozenset({ST_UPSTREAM_AHEAD})
DEGRADED_STATUSES = frozenset({ST_UNKNOWN, ST_ERROR})

# Decision/card references canonized in the memory store (ids only —
# never secrets; the checklist wording is the ratified decision text).
CARD_DECISION_CONVERSIONS = "c14c35b0"
CARD_JTM_INVENTORY = "c939b6d2"

# ── pinned upstream registry (provenance per entry) ──────────────────────────


@dataclass(frozen=True)
class UpstreamPin:
    """One pinned registry entry: the upstream key, its repo when pinned
    directly (``None`` = resolver-decided), the provenance of the pin or
    of the resolver contract, and the resolver kind."""

    key: str
    repo: str | None
    provenance: str
    resolver: str  # "pinned" | "git-config" | "market-clone-readme"


UPSTREAM_REGISTRY: tuple[UpstreamPin, ...] = (
    UpstreamPin(
        key="bathys",
        repo=None,
        provenance="README/plugin.json zcode-инстанса клона маркета (plugins/bathys/zcode)",
        resolver="market-clone-readme",
    ),
    UpstreamPin(
        key="jira-tempo-mcp",
        repo=None,
        provenance="git config remote.origin.url локального dev-репо jira-tempo-mcp",
        resolver="git-config",
    ),
    UpstreamPin(
        key="vesma",
        repo=UPSTREAM_VESMA_REPO,
        provenance=VESMA_PROVENANCE,
        resolver="pinned",
    ),
)


@dataclass(frozen=True)
class ResolvedUpstream:
    """A registry entry after preflight resolution: the resolved repo
    (``None`` = honestly unresolved → UNKNOWN downstream) and the
    provenance line of THIS resolution (pin text or resolver output)."""

    key: str
    repo: str | None
    provenance: str


# ── preflight resolvers (read-only; no guessing) ─────────────────────────────

# https://github.com/<owner>/<repo>[.git] or git@github.com:<owner>/<repo>.git
_GITHUB_REPO_RE = re.compile(r"github\.com[/:]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def _github_repo_from_url(url: str) -> str | None:
    """owner/repo from a GitHub remote URL, or None when the URL does not
    name one unambiguously (non-GitHub hosts → UNKNOWN, never a guess)."""
    match = _GITHUB_REPO_RE.search(url.strip())
    return match.group(1) if match else None


def _clone_origin(clone: Path) -> str | None:
    """The hub clone's origin owner/repo from its .git/config (read-only) —
    used to EXCLUDE hub self-references from the bathys link scan."""
    try:
        config_text = (clone / ".git" / "config").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"url\s*=\s*(\S+)", config_text)
    return _github_repo_from_url(match.group(1)) if match else None


def resolve_jtm_repo(dev_repo: "Path | None") -> tuple[str | None, str]:
    """jtm upstream repo from the dev repo's git config (read-only: the
    foreign checkout is never modified). Any failure degrades to
    ``(None, provenance)`` — UNKNOWN downstream, never a guessed repo.
    ``None`` (GCW_JTM_DEV_REPO unset and no --jtm-repo) is the machine-neutral
    default and degrades with the setup hint, never a crash."""
    if dev_repo is None:
        return None, ("dev-репо jira-tempo не задан — укажи $GCW_JTM_DEV_REPO "
                      "или --jtm-repo (строки jtm деградируют в UNKNOWN)")
    provenance = f"git config remote.origin.url dev-репо {dev_repo}"
    if not dev_repo.exists():
        return None, f"{provenance} — путь отсутствует"
    try:
        proc = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            cwd=str(dev_repo),
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"{provenance} — git недоступен ({type(exc).__name__})"
    if proc.returncode != 0:
        return None, f"{provenance} — remote.origin.url не задан"
    url = proc.stdout.strip()
    repo = _github_repo_from_url(url)
    if repo is None:
        # _mask: a remote URL can embed credentials — mask before echo.
        return None, f"{provenance} — remote не даёт однозначного owner/repo ({_mask(url)!r})"
    return repo, f"{provenance} → {repo}"


# github.com/<owner>/<repo> mentions inside README/manifest text
_GH_LINK_RE = re.compile(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")


def resolve_bathys_repo(instance_dir: Path, hub_repo: str | None = None) -> tuple[str | None, str]:
    """bathys upstream repo from the zcode instance of the market clone:
    the GitHub links in README.md / .zcode-plugin/plugin.json, hub
    self-references excluded. A single distinct candidate resolves; zero
    or several → UNKNOWN (honest degradation), never a guess."""
    provenance = "README/plugin.json zcode-инстанса клона маркета (plugins/bathys/zcode)"
    if not instance_dir.is_dir():
        return None, f"{provenance} — каталог инстанса отсутствует"
    texts: list[str] = []
    readme = instance_dir / "README.md"
    if readme.exists():
        try:
            texts.append(readme.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            # exists() passed, the read failed (rights/race): honest
            # UNKNOWN degradation, never a crash through resolve_registry
            # (W3-F3; the sibling resolvers' contract).
            return None, f"{provenance} — README.md нечитаем ({type(exc).__name__})"
    manifest = instance_dir / ".zcode-plugin" / "plugin.json"
    if manifest.exists():
        try:
            texts.append(manifest.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            return None, f"{provenance} — plugin.json нечитаем ({type(exc).__name__})"
    candidates: set[str] = set()
    for text in texts:
        for raw in _GH_LINK_RE.findall(text):
            repo = raw[:-4] if raw.endswith(".git") else raw
            repo = repo.rstrip(".")
            if repo == hub_repo or "agent-plugins" in repo:
                continue  # the hub is not an upstream — self-reference
            candidates.add(repo)
    if len(candidates) == 1:
        repo = next(iter(candidates))
        return repo, f"{provenance} → {repo}"
    if not candidates:
        return None, f"{provenance} — однозначных ссылок на апстрим-репо нет"
    return None, f"{provenance} — неоднозначно, кандидаты: {', '.join(sorted(candidates))}"


def resolve_registry(
    state_root: Path, jtm_dev_repo: "Path | None" = JTM_DEV_REPO_DEFAULT
) -> list[ResolvedUpstream]:
    """Preflight resolution of the pinned registry, cached into the built
    list (each entry carries the provenance of its own resolution)."""
    clone = state_root / "marketplaces" / MARKETPLACE_ID
    hub_repo = _clone_origin(clone)
    resolved: list[ResolvedUpstream] = []
    for pin in UPSTREAM_REGISTRY:
        if pin.resolver == "pinned":
            resolved.append(ResolvedUpstream(pin.key, pin.repo, pin.provenance))
        elif pin.resolver == "git-config":
            repo, provenance = resolve_jtm_repo(jtm_dev_repo)
            resolved.append(ResolvedUpstream(pin.key, repo, provenance))
        elif pin.resolver == "market-clone-readme":
            repo, provenance = resolve_bathys_repo(
                clone / "plugins" / pin.key / "zcode", hub_repo
            )
            resolved.append(ResolvedUpstream(pin.key, repo, provenance))
        else:  # defensive: an unknown resolver kind degrades honestly
            resolved.append(
                ResolvedUpstream(pin.key, None, f"{pin.provenance} — неизвестный резолвер {pin.resolver!r}")
            )
    return resolved


# ── UPSTREAM surface (one GitHub releases/latest per repo) ───────────────────


def read_upstream(repo: str, fetch_json: Callable[[str], object] = fetch_json_urllib) -> dict:
    """UPSTREAM surface for one repo: the latest PUBLISHED release
    (CR-020 spirit). Network/HTTP failure → UNKNOWN (with the token hint —
    the secret's CHANNEL is named, the secret itself never appears);
    unexpected payload / an SY-10 refusal → ERROR (fail-closed)."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        payload = fetch_json(url)
    except Exception as exc:  # noqa: BLE001 — any failure is a row, not a crash
        return {
            "version": None,
            "status": ST_UNKNOWN,
            "detail": (
                f"{repo} releases/latest недоступен ({type(exc).__name__}); "
                "репо приватно/нет сети? задай GCW_RELEASE_TOKEN/GH_TOKEN"
            ),
        }
    if not isinstance(payload, dict) or not isinstance(payload.get("tag_name"), str):
        return {
            "version": None,
            "status": ST_ERROR,
            "detail": f"{repo}: releases/latest вернул неожиданный payload (нет строкового tag_name)",
        }
    try:
        version = normalize_version(payload["tag_name"])
    except InstallerError as exc:
        return {"version": None, "status": ST_ERROR, "detail": f"{repo}: {exc}"}
    return {"version": version, "status": ST_OK, "detail": f"{repo} releases/latest"}


# ── HUB surface (three marketplace.json entries of the clone) ────────────────


def read_hub_versions(clone: Path) -> dict[str, dict]:
    """HUB surface: versions of the three registry entries in the clone's
    marketplace.json. Own reader (drift_board.read_hub is pinned to the
    single gcw entry); the strict-JSON reading pattern is reused via
    ``_load_strict``. A surface-level failure marks ALL entries honestly."""
    marketplace_json = clone / "marketplace.json"

    def surface_fail(status: str, detail: str) -> dict[str, dict]:
        return {name: {"version": None, "status": status, "detail": detail} for name in HUB_ENTRY_NAMES}

    if not marketplace_json.exists():
        return surface_fail(ST_UNKNOWN, f"клон маркета не найден ({marketplace_json})")
    try:
        data, _ = _load_strict(marketplace_json)
    except (OSError, ValueError) as exc:
        return surface_fail(ST_ERROR, f"marketplace.json клона не разобран ({type(exc).__name__}: {exc})")
    entries = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return surface_fail(ST_ERROR, "marketplace.json: plugins не список")
    out: dict[str, dict] = {}
    for name in HUB_ENTRY_NAMES:
        entry = next(
            (p for p in entries if isinstance(p, dict) and p.get("name") == name),
            None,
        )
        if entry is None:
            out[name] = {
                "version": None,
                "status": ST_ERROR,
                "detail": f"запись {name!r} отсутствует в marketplace.json клона",
            }
            continue
        raw_version = entry.get("version")
        if not isinstance(raw_version, str):
            out[name] = {
                "version": None,
                "status": ST_ERROR,
                "detail": f"в записи {name!r} нет строковой version",
            }
            continue
        try:
            out[name] = {
                "version": normalize_version(raw_version),
                "status": ST_OK,
                "detail": f"запись marketplace.json ({name})",
            }
        except InstallerError as exc:
            out[name] = {"version": None, "status": ST_ERROR, "detail": f"{name}: {exc}"}
    return out


# ── N4 classification (pure, testable) ───────────────────────────────────────


def _compare_leg(entry: ResolvedUpstream, upstream: dict, hub: dict) -> tuple[Row, dict | None]:
    """One N4 leg. Returns (row, drift) — drift is a card-draft payload
    when the АПСТРИМ ВПЕРЕДИ ХАБА status fired, else None."""
    surface = f"UPSTREAM/HUB ({entry.key})"
    hub_version = hub.get("version")
    upstream_version = upstream.get("version")
    if entry.repo is None:
        return (
            Row(
                surface,
                "—",
                ST_UNKNOWN,
                f"{entry.provenance} — repo не резолвлен; сравнение невозможно (честная деградация)",
            ),
            None,
        )
    if upstream.get("status") != ST_OK or upstream_version is None:
        return Row(surface, "—", upstream.get("status", ST_UNKNOWN), upstream.get("detail", "")), None
    if hub.get("status") != ST_OK or hub_version is None:
        return (
            Row(
                surface,
                upstream_version,
                hub.get("status", ST_UNKNOWN),
                f"{upstream.get('detail', '')}; {hub.get('detail', '')}".strip("; "),
            ),
            None,
        )
    if upstream_version == hub_version:
        return (
            Row(
                surface,
                upstream_version,
                ST_CONVERGED,
                f"{upstream.get('detail', '')}; {hub.get('detail', '')}".strip("; "),
            ),
            None,
        )
    if _version_key(upstream_version) > _version_key(hub_version):
        return (
            Row(
                surface,
                f"{upstream_version} > {hub_version}",
                ST_UPSTREAM_AHEAD,
                f"апстрим {entry.repo} впереди хаба — следующий бамп апстрима затрёт "
                "канальные конверсии хаба; карточка трекера нужна",
            ),
            {
                "key": entry.key,
                "repo": entry.repo,
                "provenance": entry.provenance,
                "upstream": upstream_version,
                "hub": hub_version,
            },
        )
    # hub ahead: legitimate hotfix movement — informational, exit-neutral.
    return (
        Row(
            surface,
            f"{hub_version} > {upstream_version}",
            ST_HUB_AHEAD,
            "хаб-хотфиксы легитимны, НЕ дрейф; информационная строка, exit-нейтрально",
            informational=True,
        ),
        None,
    )


def _aggregate(rows: list[Row]) -> int:
    """Exit aggregation mirroring the board's priority (drift > degradation
    > green; informational rows never participate). A LOCAL form:
    drift_board._aggregate binds the board's own DRIFT_STATUSES set, which
    does not match the N4 statuses (divergence documented in the S4
    report) — the shape, not the code, is reused."""
    statuses = {row.status for row in rows if not row.informational}
    if statuses & DRIFT_STATUSES:
        return EXIT_DRIFT
    if statuses & DEGRADED_STATUSES:
        return EXIT_DEGRADED
    return EXIT_OK


def classify(
    registry: list[ResolvedUpstream],
    upstreams: dict[str, dict],
    hub_map: dict[str, dict],
    state_root: Path,
) -> tuple[list[Row], int, list[dict]]:
    """N4 status table over the three legs + the exit code + the drift
    payloads for the card drafts. A clone-metadata informational row
    carries the freshness/HEAD/shallow facts (split from the per-entry
    rows — the S4 adaptation of the board's single-hub-row detail)."""
    rows: list[Row] = []
    clone = state_root / "marketplaces" / MARKETPLACE_ID
    head, shallow = _clone_head(clone)
    detail = _clone_freshness(state_root)
    if head:
        detail += f", HEAD {head}"
    if shallow:
        detail += ", клон shallow (depth-1)"
    rows.append(Row("HUB-клон (агент-маркет)", "—", ST_OK, detail, informational=True))
    drifts: list[dict] = []
    for entry in registry:
        row, drift = _compare_leg(entry, upstreams.get(entry.key, {}), hub_map.get(entry.key, {}))
        rows.append(row)
        if drift is not None:
            drifts.append(drift)
    return rows, _aggregate(rows), drifts


# ── tracker-card drafts (v1 = notification; filing is OUT of this module) ────


def build_card(drift: dict) -> str:
    """The tracker-card draft for one drifting upstream — title + tags +
    content in one block, ready for ``vesma_add``. The module never files
    the card: filing belongs to the automation layer (D-S3 mirror)."""
    lines = [
        "### Карточка трекера (черновик; filing — вне модуля, слой автоматизации)",
        (
            f"title: upstream-drift: {drift['key']} — апстрим {drift['upstream']} "
            f"впереди хаба {drift['hub']} ({drift['repo']})"
        ),
        "tags: vesma:checkpoint, sync-automation, upstream-drift",
        "content:",
        (
            f"Апстрим {drift['key']} (repo {drift['repo']}; provenance: {drift['provenance']}) "
            f"опубликовал релиз {drift['upstream']}; хаб (marketplace.json клона {MARKETPLACE_ID}) "
            f"стоит на {drift['hub']}. Следующий бамп апстрима затрёт канальные конверсии хаба."
        ),
        "Чеклист канальных конверсий:",
        (
            f"- [ ] перенести zcode-конверсии в апстрим, либо принять хаб-вариант как канон канала "
            f"(решение {CARD_DECISION_CONVERSIONS})"
        ),
    ]
    if drift["key"] == "jira-tempo-mcp":
        lines.append(f"- [ ] инвентарь-сверка конверсий — по карточке {CARD_JTM_INVENTORY} (jtm)")
    lines.append("")
    return "\n".join(lines)


def build_cards(drifts: list[dict]) -> str:
    """All card drafts joined (one section per drifting upstream), or the
    empty string when there is no drift (no card, no file)."""
    if not drifts:
        return ""
    header = "Карточки трекера (черновики) — дрейф «апстрим впереди хаба»:"
    return header + "\n\n" + "\n".join(build_card(drift) for drift in drifts)


# ── board assembly + rendering + CLI ─────────────────────────────────────────

_VERDICTS = {
    EXIT_OK: "ПАРИТЕТ СОШЁЛСЯ (все сравнимые ноги)",
    EXIT_DRIFT: "ДРЕЙФ: АПСТРИМ ВПЕРЕДИ ХАБА",
    EXIT_DEGRADED: "ВЕРДИКТ НЕТ (деградация поверхностей)",
}


def render(rows: list[Row], exit_code: int) -> str:
    """Human board: surface | version | status | detail, then the verdict
    (the table layout mirrors the S3 board; the verdict texts are N4's)."""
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
    jtm_dev_repo: "Path | None" = JTM_DEV_REPO_DEFAULT,
    *,
    fetch_json: Callable[[str], object] | None = None,
) -> tuple[list[Row], int, str]:
    """All N4 surfaces + classification + the joined card drafts.
    Read-only; network failures degrade rows (never crash). Returns
    ``(rows, exit_code, cards)``. ``fetch_json`` defaults to the shared
    urllib fetcher (late-bound so tests can monkeypatch the network away)."""
    fetch = fetch_json_urllib if fetch_json is None else fetch_json
    clone = state_root / "marketplaces" / MARKETPLACE_ID
    registry = resolve_registry(state_root, jtm_dev_repo)
    upstreams: dict[str, dict] = {}
    for entry in registry:
        if entry.repo is None:
            upstreams[entry.key] = {"version": None, "status": ST_UNKNOWN, "detail": entry.provenance}
        else:
            upstreams[entry.key] = read_upstream(entry.repo, fetch)
    hub_map = read_hub_versions(clone)
    rows, exit_code, drifts = classify(registry, upstreams, hub_map, state_root)
    return rows, exit_code, build_cards(drifts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="installer.upstream_watch",
        description="Upstream watch: паритет «релизы апстримов → хаб» (sync S4, N4; только чтение)",
    )
    parser.add_argument(
        "--state-root",
        default=str(Path.home() / ".zcode/cli/plugins"),
        help="корень плагин-состояния вендора (по умолчанию ~/.zcode/cli/plugins — "
        "корень движка ~/.gcw не используется и не утекает сюда)",
    )
    parser.add_argument(
        "--jtm-repo",
        default=None,
        metavar="DIR",
        help="локальное dev-репо jira-tempo-mcp для резолва upstream-репо "
        "(по умолчанию: $GCW_JTM_DEV_REPO; без него строки jtm деградируют в UNKNOWN)",
    )
    parser.add_argument(
        "--emit-card",
        default=None,
        metavar="PATH",
        help="записать текст карточки(ек) трекера в файл для слоя автоматизации "
        "(без дрейфа карточка не эмится и файл не создаётся; существующий файл "
        "перезаписывается молча, запись следует через symlink, parent не создаётся — "
        "ошибка записи → exit 3 после вердикта; устаревший card-файл не чистится)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output (rows + exit_code + cards)")
    args = parser.parse_args(argv)
    state_root = Path(args.state_root)
    jtm_repo = Path(args.jtm_repo) if args.jtm_repo else JTM_DEV_REPO_DEFAULT
    try:
        rows, exit_code, cards = build_board(state_root, jtm_repo)
    except Exception:  # noqa: BLE001 — the crash net: a crash must never read as drift/green
        print("upstream_watch: внутренняя ошибка (не вердикт)", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return EXIT_CRASH
    try:
        # F3 lesson (S3 review): the OUTPUT is under the same net — an
        # incomplete output is not a verdict.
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
                        "cards": cards,
                    },
                    ensure_ascii=False,
                    indent=1,
                )
            )
        else:
            print(render(rows, exit_code))
            if cards:
                print()
                print(cards)
        if args.emit_card:
            if cards:
                Path(args.emit_card).write_text(cards, encoding="utf-8")
            elif not args.json:
                # W3-F4: suppressed under --json — stdout must stay pure
                # JSON (json.loads-able); the payload's ``cards: ""``
                # already states the no-card fact to a machine consumer.
                print("upstream_watch: дрейфа нет — карточка не эмится, файл не создан")
    except BrokenPipeError:
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass  # e.g. a capture-replaced stdout without a real fd
        print("upstream_watch: вывод оборван читателем (BrokenPipe) — не вердикт", file=sys.stderr)
        return EXIT_CRASH
    except Exception:  # noqa: BLE001
        print("upstream_watch: ошибка вывода (не вердикт)", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return EXIT_CRASH
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
