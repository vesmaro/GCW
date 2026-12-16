"""vscode-plugin engine profile: build → publish → consume (S2a-v1).

Delivers the VS Code marketplace surface (the plugin-first VS Code
distribution, owner directive 2026-12-04) as an engine profile — the
marketplace remote is published from the canon and the consumer home is
registered against it, both in one idempotent command:

    python3 -m installer install all --profile vscode-plugin --home <HOME-ROOT>
    python3 -m installer update     --profile vscode-plugin --home <HOME-ROOT>
    python3 -m installer verify     --profile vscode-plugin --home <HOME-ROOT>
    python3 -m installer remove     --profile vscode-plugin --home <HOME-ROOT>

This profile deliberately does NOT ride the component Engine pipeline
(plan -> Deployment): the surface has no per-component deployments — the
consumer receives the plugin through a marketplace CLONE, never as
engine-staged files. Instead the profile follows the engine's operating
discipline directly:

- Г-1: the engine owns the consumer. The marketplace clone, the
  settings.json marketplace key and the installed.json entry are recorded
  in the SHARED ownership registry (``installer/ownership.json``) under
  ``profile="vscode-plugin"``, ``surface="vscode-plugin"`` — a foreign
  record on the same unit arbitrates through the usual Ownership.check,
  and remove() only ever tears down units the registry (or an origin-URL
  match) proves are ours. The two shared JSON files are recorded by the
  digest of OUR key/entry bytes, never by whole-file bytes: foreign keys
  churn legitimately (VS Code itself rewrites settings.json), and such
  churn must not flip the ownership record.
- §4.3: every mutating run holds the profile mutex
  (``<state>/vscode-plugin/``);
- MUST-4 (no-op doctrine, e3014f0 / 2026-12-03): a second install with
  nothing changed must change ZERO bytes — no commit, no push, no clone
  write, no settings/installed rewrite, no registry stamp churn (refresh()
  keeps stamps), no state-file rewrite;
- fail-closed everywhere: a corrupt/unreadable settings.json or
  installed.json is REFUSED, never rewritten (the file may be jsonc — the
  comments would be lost by a rewrite); a clone with a different origin,
  local commits or a dirty tree is refused; a diverged registration entry
  is refused with both values named.

Surface layout (--home is the user-home root, resolved arg > env
GCW_PLUGIN_HOME > ~):

    <home>/.vscode/agent-plugins/github.com/<owner>/<repo>   the consumer clone
    <home>/.vscode/agent-plugins/installed.json              the consumer registry
    <home>/.config/Code/User/settings.json                   VS Code user settings
                                                             (GCW_PLUGIN_SETTINGS overrides)

Marketplace remote: GCW_PLUGIN_MARKETPLACE_REMOTE, default
https://github.com/Korrnals/vscode-plugins.git. Tests point it at a local
bare repo; nothing here ever pushes to the real remote except an explicit
user-run install/update.

Publish semantics: the freshly built dist is byte-compared against the
remote main tree (a scratch clone); byte-equal → no commit, no push.
Otherwise one commit ("GCW v<version> marketplace distribution", the
precedent message of the published marketplace) is pushed fast-forward.
Publish failures refuse BEFORE any consumer mutation, so a denied push
leaves the consumer untouched; a failure AFTER the push (consume stage)
leaves the remote advanced and the consumer stale — the next install
repairs it (idempotent self-heal), which is the documented batch boundary
of an externalized publish.

The never-pin rule (owner directive 2026-12-05): the engine drops every
agent `model:` key from every build, so a published dist never pins a
model — there is no private-build lane left to gate. The dist is also
validated with the moved validator (installer/vscode_plugin_build.validate)
before anything is pushed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from installer import atomic
from installer.errors import (
    InstallerError,
    VSP_BUILD,
    VSP_CONSUMER,
    VSP_PUBLISH,
    VSP_REGISTRY,
)
from installer.mutex import ProfileMutex
from installer.ownership import Ownership, SURFACE_VSCODE_PLUGIN, resolve_key
from installer.vscode_plugin_build import (
    DEFAULT_MARKETPLACE_REMOTE,
    BuildRefused,
    PromptSkillError,
    build_dist,
    validate,
)

PROFILE_NAME = "vscode-plugin"
SETTINGS_KEY = "chat.plugins.marketplaces"
INSTALLED_VERSION = 1
PLUGIN_DIR_IN_MARKET = "plugins/gcw"
MARKET_BRANCH = "main"
GIT_TIMEOUT = 90
_CREDENTIAL_RE = re.compile(r"(?<=//)[^/@\s]+@")  # user[:pass]@ in a remote URL


# ── remote / path derivation ────────────────────────────────────────────────


def normalize_remote(url: str) -> str:
    """Comparable form of a remote URL: no trailing slash, no .git suffix."""
    url = url.strip()
    if url.endswith("/"):
        url = url.rstrip("/")
    if url.endswith(".git"):
        url = url[: -len(".git")]
    return url


def slug_from_remote(url: str) -> str:
    """The "owner/repo" marketplace slug of a github remote; non-github
    remotes (test bare repos) degrade to the repo basename."""
    normalized = normalize_remote(url)
    m = re.search(r"github\.com[/:]([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)$", normalized)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    return Path(normalized).name


def marketplace_clone_dir(agent_plugins_dir: Path, slug: str) -> Path:
    """The consumer clone path (the reference hand-made consumer precedent:
    agent-plugins/github.com/Korrnals/vscode-plugins)."""
    return agent_plugins_dir / "github.com" / slug


@dataclass
class VSCodePluginTargets:
    """The consumer surface of one --home."""

    home: Path
    remote: str = DEFAULT_MARKETPLACE_REMOTE
    settings_file: Path | None = None  # explicit override (GCW_PLUGIN_SETTINGS)

    @property
    def slug(self) -> str:
        return slug_from_remote(self.remote)

    @property
    def vscode_dir(self) -> Path:
        return self.home / ".vscode"

    @property
    def agent_plugins_dir(self) -> Path:
        return self.vscode_dir / "agent-plugins"

    @property
    def clone_dir(self) -> Path:
        return marketplace_clone_dir(self.agent_plugins_dir, self.slug)

    @property
    def installed_json(self) -> Path:
        return self.agent_plugins_dir / "installed.json"

    @property
    def settings_path(self) -> Path:
        if self.settings_file is not None:
            return Path(self.settings_file)
        # The real VS Code user-settings location (the reference home ground
        # truth: the marketplace key lives there, not in .vscode/
        # settings.json — that spelling is workspace scope).
        return self.home / ".config" / "Code" / "User" / "settings.json"

    def expected_installed_entry(self) -> dict:
        clone_uri = self.clone_dir / PLUGIN_DIR_IN_MARKET
        return {
            "pluginUri": clone_uri.as_uri(),
            "relativePath": f"github.com/{self.slug}/{PLUGIN_DIR_IN_MARKET}",
            "marketplace": self.slug,
        }


def resolve_targets(home=None, remote=None, settings_file=None) -> VSCodePluginTargets:
    """arg > env > defaults, the engine's resolution order (design §1)."""
    home_path = Path(
        home
        or os.environ.get("GCW_PLUGIN_HOME")
        or Path.home()
    )
    remote_url = remote or os.environ.get("GCW_PLUGIN_MARKETPLACE_REMOTE") or DEFAULT_MARKETPLACE_REMOTE
    settings_override = settings_file or os.environ.get("GCW_PLUGIN_SETTINGS")
    return VSCodePluginTargets(
        home=home_path,
        remote=remote_url,
        settings_file=Path(settings_override) if settings_override else None,
    )


# ── small shared helpers ────────────────────────────────────────────────────


def _mask(text: str) -> str:
    """Mask credentials in remote URLs before anything reaches a report."""
    return _CREDENTIAL_RE.sub("***@", text)


def _git(args: list[str], *, cwd: Path | None = None, check: bool = True,
         code: str = VSP_PUBLISH) -> subprocess.CompletedProcess:
    """One git call, non-interactive by construction (GIT_TERMINAL_PROMPT=0:
    a credential prompt must fail, not hang the engine). `code` is the
    refusal class of a failure: marketplace-side operations (fetch/push of
    the remote) refuse with VSP-PUBLISH, consumer-clone operations with
    VSP-CONSUMER — the code names the surface the operator must look at
    (review P3-3)."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT,
        env=env,
    )
    if check and proc.returncode != 0:
        tail = "\n".join(_mask(proc.stderr.strip()).splitlines()[-3:]) or _mask(proc.stdout.strip())
        raise InstallerError(code, f"git {' '.join(args)} failed (exit {proc.returncode}): {tail}")
    return proc


def _worktree_files(root: Path) -> dict[str, bytes]:
    """{rel: bytes} of every regular file under root, .git excluded — the
    ownership digest form of the consumer clone."""
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def _git_tree_digest(files: dict[str, bytes]) -> str:
    """The git tree-object hash of a file dict: bytes → a temp index →
    write-tree. This is the form the marketplace remote HEAD carries, so
    dist-vs-remote comparisons are git-native (byte-exact, mode-aware)."""
    with tempfile.TemporaryDirectory(prefix="gcw-vsp-tree-") as tmp:
        repo = Path(tmp)
        _git(["init", "--quiet", str(repo)])
        for rel in sorted(files):
            path = repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[rel])
        _git(["add", "-A", "--", "."], cwd=repo)
        proc = _git(["write-tree"], cwd=repo)
        return proc.stdout.strip()


def _remote_main_sha(remote: str) -> str | None:
    """The remote's main HEAD sha, or None when the remote is reachable but
    has no main branch yet. Network/permission failures raise VSP-PUBLISH."""
    proc = _git(["ls-remote", remote, f"refs/heads/{MARKET_BRANCH}"])
    line = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else ""
    if not line:
        return None
    return line.split()[0]


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ── pure JSON merge/removal (the surgical-merge core) ───────────────────────


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """object_pairs_hook refusing duplicated JSON keys: a rewrite would
    silently collapse them (VS Code tolerates duplicates, our serializer
    does not reproduce them), so the file's meaning is ambiguous and the
    engine refuses instead of guessing (review P3-1)."""
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise InstallerError(
                VSP_REGISTRY,
                f"duplicate JSON key {key!r} — the file's meaning is ambiguous; "
                "merge the duplicate by hand (the engine refuses to rewrite an "
                "ambiguous file)",
            )
        result[key] = value
    return result


def _load_json(path: Path) -> tuple[object, bytes]:
    """Parse a shared JSON file fail-closed. A file that is not valid JSON
    (jsonc comments included) REFUSES — a rewrite would destroy content the
    parser cannot see; the engine never guesses. A UTF-8 BOM is tolerated
    (VS Code writes one); duplicate keys refuse (P3-1)."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, b""
    except OSError as e:
        raise InstallerError(VSP_REGISTRY, f"{path} is unreadable ({e}) — refusing to guess (fail-closed)") from e
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_reject_duplicate_keys), raw
    except (ValueError, UnicodeDecodeError) as e:
        raise InstallerError(
            VSP_REGISTRY,
            f"{path} is not valid JSON ({e}); if it carries comments (jsonc), merge the "
            "key by hand — the engine refuses to rewrite a file it cannot parse losslessly",
        ) from e


def _dump_json(data: object, raw: bytes) -> bytes:
    """Serialize with the file's own indent style: tabs when the original
    used them (VS Code's installed.json precedent on the reference home), 4 spaces
    otherwise (VS Code user settings). Key order is preserved by dict
    round-tripping; only our key/entry changes."""
    indent = "\t" if b"\n\t" in raw else 4
    return (json.dumps(data, indent=indent, ensure_ascii=False) + "\n").encode("utf-8")


def merge_settings(data: object, slug: str) -> tuple[object, bool]:
    """Ensure `chat.plugins.marketplaces` contains the slug. Returns
    (new_data, changed). Foreign keys, foreign entries and their order are
    never touched. An unexpected key shape refuses (fail-closed)."""
    if data is None:
        return {SETTINGS_KEY: [slug]}, True
    if not isinstance(data, dict):
        raise InstallerError(VSP_REGISTRY, f"{SETTINGS_KEY}: settings root is not a JSON object — refusing to merge")
    marketplaces = data.get(SETTINGS_KEY)
    if marketplaces is None:
        return {**data, SETTINGS_KEY: [slug]}, True
    if not isinstance(marketplaces, list):
        raise InstallerError(
            VSP_REGISTRY,
            f"{SETTINGS_KEY} is not a list ({type(marketplaces).__name__}) — refusing to merge; "
            "align the value with the VS Code marketplace UI form ([\"owner/repo\"]) first",
        )
    if slug in marketplaces:
        return data, False
    return {**data, SETTINGS_KEY: [*marketplaces, slug]}, True


def remove_from_settings(data: object, slug: str) -> tuple[object, bool]:
    """Remove the slug from the marketplaces list; a list left empty drops
    the whole key (the pre-install shape). Never touches foreign keys."""
    if not isinstance(data, dict):
        return data, False
    marketplaces = data.get(SETTINGS_KEY)
    if not isinstance(marketplaces, list) or slug not in marketplaces:
        return data, False
    rest = [entry for entry in marketplaces if entry != slug]
    if rest:
        return {**data, SETTINGS_KEY: rest}, True
    return {key: value for key, value in data.items() if key != SETTINGS_KEY}, True


def merge_installed(data: object, entry: dict, slug: str) -> tuple[object, bool]:
    """Ensure installed.json carries our entry. Our entry is identified by
    `marketplace == slug`; a present-but-diverged entry REFUSES with both
    values named (a foreign rewrite of the engine-owned registration —
    Г-1 spirit, fail-closed). Foreign entries and their order are kept."""
    if data is None:
        return {"version": INSTALLED_VERSION, "installed": [entry]}, True
    if not isinstance(data, dict):
        raise InstallerError(VSP_REGISTRY, "installed.json root is not a JSON object — refusing to merge")
    version = data.get("version", INSTALLED_VERSION)
    if version != INSTALLED_VERSION:
        raise InstallerError(VSP_REGISTRY, f"installed.json has unknown version {version!r} — refusing to merge")
    installed = data.get("installed")
    if not isinstance(installed, list):
        raise InstallerError(VSP_REGISTRY, "installed.json has no `installed` list — refusing to merge")
    for existing in installed:
        if isinstance(existing, dict) and existing.get("marketplace") == slug:
            for field_name in ("pluginUri", "relativePath"):
                if existing.get(field_name) != entry[field_name]:
                    raise InstallerError(
                        VSP_CONSUMER,
                        f"installed.json already registers {slug} with {field_name}="
                        f"{existing.get(field_name)!r}, the engine registers "
                        f"{entry[field_name]!r} — refusing to overwrite a diverged "
                        "registration; fix the entry (or remove it) by hand first",
                    )
            return data, False
    return {**data, "installed": [*installed, entry]}, True


def remove_from_installed(data: object, slug: str) -> tuple[object, bool]:
    """Remove our entry (marketplace == slug); foreign entries stay. An
    empty `installed` list keeps the file (foreign bookkeeping, e.g. the
    `version` key, is never deleted by the engine)."""
    if not isinstance(data, dict):
        return data, False
    installed = data.get("installed")
    if not isinstance(installed, list):
        return data, False
    rest = [e for e in installed if not (isinstance(e, dict) and e.get("marketplace") == slug)]
    if len(rest) == len(installed):
        return data, False
    return {**data, "installed": rest}, True


def _settings_record_digest(slug: str) -> str:
    from installer.index import file_digest

    payload = json.dumps({SETTINGS_KEY: [slug]}, sort_keys=True, ensure_ascii=False)
    return file_digest(payload.encode("utf-8"))


def _installed_record_digest(entry: dict) -> str:
    from installer.index import file_digest

    return file_digest(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def _tree_record_digest(files: dict[str, bytes]) -> str:
    from installer.index import tree_digest

    return tree_digest(files)


# ── the surface operations ──────────────────────────────────────────────────


@dataclass
class SurfaceOutcome:
    """Report lines of one profile run (the install/update report)."""

    lines: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    mutated: bool = False

    def line(self, text: str) -> None:
        self.lines.append(text)

    def render(self) -> list[str]:
        out = [f"  {line}" for line in self.lines]
        out.extend(f"  warning: {w}" for w in self.warnings)
        out.append(
            f"profile={PROFILE_NAME} changed={'yes' if self.mutated else 'no (no-op)'} "
            f"steps={len(self.lines)}"
        )
        return out


class MarketplaceSurface:
    """Build → publish → consume / verify / remove for one --home."""

    def __init__(
        self,
        targets: VSCodePluginTargets,
        *,
        source_root: Path,
        state_root: Path,
        int_dir: Path | None = None,
    ) -> None:
        self.targets = targets
        self.source_root = Path(source_root)
        self.state_root = Path(state_root)
        self.int_dir = (
            Path(int_dir)
            if int_dir is not None
            else Path(__file__).resolve().parents[2] / "integrations" / "vscode-plugin"
        )
        self.state_file = self.state_root / PROFILE_NAME / "state.json"

    # -- build ---------------------------------------------------------------

    def _build_validated(self) -> tuple[dict[str, bytes], object]:
        """The fresh dist tree + build stats, validated by the moved
        validator before anything leaves the machine."""
        try:
            result = build_dist(self.source_root, int_dir=self.int_dir)
        except (BuildRefused, PromptSkillError) as exc:
            raise InstallerError(VSP_BUILD, f"dist build refused: {exc}") from exc
        with tempfile.TemporaryDirectory(prefix="gcw-vsp-build-") as tmp:
            dist_dir = Path(tmp) / "dist"
            from installer.vscode_plugin_build import materialize

            materialize(result.files, dist_dir)
            rep = validate(dist_dir, canon=self.source_root)
        if rep.failures:
            listed = "\n".join(f"  - {f}" for f in rep.failures[:10])
            more = "" if len(rep.failures) <= 10 else f"\n  … and {len(rep.failures) - 10} more"
            raise InstallerError(
                VSP_BUILD,
                f"the freshly built dist fails validation ({len(rep.failures)} "
                f"finding(s)); nothing is published:\n{listed}{more}",
            )
        return result.files, result

    # -- publish -------------------------------------------------------------

    def _publish(self, files: dict[str, bytes], version: str, outcome: SurfaceOutcome, *, dry_run: bool) -> dict:
        """Publish the dist to the marketplace remote. Byte-equal → no-op.
        Returns {"commit": sha|None, "pushed": bool, "tree": tree-sha}."""
        remote = self.targets.remote
        dist_tree = _git_tree_digest(files)
        remote_sha = _remote_main_sha(remote)  # unreachable → VSP-PUBLISH here
        if remote_sha is None:
            # A reachable remote without main: fresh marketplace (tests, or
            # a brand-new repo). The scratch flow below creates the branch.
            pass
        with tempfile.TemporaryDirectory(prefix="gcw-vsp-publish-") as tmp:
            scratch = Path(tmp) / "scratch"
            _git(["init", "--quiet", "--initial-branch", MARKET_BRANCH, str(scratch)])
            _git(["remote", "add", "origin", remote], cwd=scratch)
            if remote_sha is not None:
                _git(["fetch", "--quiet", "origin", MARKET_BRANCH], cwd=scratch)
                _git(["checkout", "--quiet", "-B", MARKET_BRANCH, f"origin/{MARKET_BRANCH}"], cwd=scratch)
            # Sync the working tree to the dist: remove tracked files the
            # dist no longer carries (deletions must propagate), then copy
            # the dist over.
            if remote_sha is not None:
                tracked = _git(["ls-files"], cwd=scratch).stdout.splitlines()
                for rel in tracked:
                    if rel not in files:
                        (scratch / rel).unlink(missing_ok=True)
            for rel, data in files.items():
                path = scratch / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                # Mode-normalize: the dist tree digest is computed from the
                # in-memory file dict (write_bytes ⇒ 0o644), so a mode
                # inherited from the previous tree breaks tree equality
                # forever — an executable bit on a re-published path
                # survives write_bytes and no commit can ever converge back
                # to the fresh-dist tree (found publishing v0.49.0:
                # plugins/gcw/skills/report-forms/templates/render.sh was
                # 100755 in the hand-published baseline vs 100644 fresh,
                # byte-equal content, verify check B permanently red).
                path.chmod(0o644)
            _git(["add", "-A", "--", "."], cwd=scratch)
            dirty = _git(["status", "--porcelain"], cwd=scratch).stdout.strip()
            head_tree = (
                _git(["rev-parse", f"HEAD^{{tree}}"], cwd=scratch).stdout.strip()
                if remote_sha is not None
                else None
            )
            if not dirty or head_tree == dist_tree:
                # Byte-equal publish: no commit, no push (the no-op doctrine).
                commit = _git(["rev-parse", "HEAD"], cwd=scratch).stdout.strip() if remote_sha is not None else None
                outcome.line(
                    f"marketplace {remote}: tree already equals the fresh dist "
                    f"(v{version}) — no commit, no push"
                )
                return {"commit": commit, "pushed": False, "tree": dist_tree}
            if dry_run:
                outcome.line(
                    f"marketplace {remote}: fresh dist (v{version}) differs from the "
                    "remote tree — 1 commit + push WOULD happen (dry-run)"
                )
                return {"commit": None, "pushed": False, "tree": dist_tree, "would_publish": True}
            # The commit identity: explicit env first (tests, CI), then the
            # source repo's git config, then the global one.
            name = os.environ.get("GCW_PLUGIN_COMMIT_NAME") \
                or _git(["config", "--get", "user.name"], cwd=self.source_root, check=False).stdout.strip() \
                or _git(["config", "--get", "user.name"], check=False).stdout.strip()
            email = os.environ.get("GCW_PLUGIN_COMMIT_EMAIL") \
                or _git(["config", "--get", "user.email"], cwd=self.source_root, check=False).stdout.strip() \
                or _git(["config", "--get", "user.email"], check=False).stdout.strip()
            if not name or not email:
                raise InstallerError(
                    VSP_PUBLISH,
                    "no git commit identity (user.name / user.email) in the source repo "
                    "or globally — the marketplace commit cannot be authored; configure "
                    "git identity or GCW_PLUGIN_COMMIT_NAME/EMAIL",
                )
            _git(
                [
                    "-c", f"user.name={name}", "-c", f"user.email={email}",
                    "commit", "--quiet", "-m", f"GCW v{version} marketplace distribution",
                ],
                cwd=scratch,
            )
            commit = _git(["rev-parse", "HEAD"], cwd=scratch).stdout.strip()
            # The push is fast-forward by construction (the scratch HEAD is
            # origin/main + this commit); a concurrent upstream move fails
            # the push and refuses the run — the remote moved, re-run.
            push = _git(["push", "origin", MARKET_BRANCH], cwd=scratch, check=False)
            if push.returncode != 0:
                tail = "\n".join(_mask(push.stderr.strip()).splitlines()[-3:])
                raise InstallerError(
                    VSP_PUBLISH,
                    f"marketplace push denied or remote moved (exit {push.returncode}): {tail} "
                    "— the consumer was NOT touched; check the push rights and re-run",
                )
            outcome.line(
                f"marketplace {remote}: published v{version} (commit {commit[:12]}, tree {dist_tree[:12]})"
            )
            return {"commit": commit, "pushed": True, "tree": dist_tree}

    # -- consume -------------------------------------------------------------

    def _sync_clone(self, outcome: SurfaceOutcome, *, dry_run: bool) -> bool:
        """Clone or fast-forward the consumer clone. Returns True when the
        clone bytes changed."""
        targets = self.targets
        clone = targets.clone_dir
        if clone.exists():
            if not (clone / ".git").is_dir():
                raise InstallerError(
                    VSP_CONSUMER,
                    f"{clone} exists but is not a git clone — the engine owns this path "
                    "for the marketplace consumer (Г-1); move the foreign content away "
                    "or point --home at the right root",
                )
            origin = _git(["remote", "get-url", "origin"], cwd=clone, check=False)
            if origin.returncode != 0 or normalize_remote(origin.stdout.strip()) != normalize_remote(targets.remote):
                raise InstallerError(
                    VSP_CONSUMER,
                    f"{clone} is a clone of {origin.stdout.strip() or '(unknown)'!r}, not of "
                    f"{targets.remote} — refusing to manage a foreign clone (Г-1)",
                )
            if dry_run:
                outcome.line(f"consumer clone {clone}: present, origin matches (dry-run: no fetch)")
                return False
            _git(["fetch", "--quiet", "origin", MARKET_BRANCH], cwd=clone, code=VSP_CONSUMER)
            local = _git(["rev-parse", "HEAD"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            upstream = _git(["rev-parse", f"origin/{MARKET_BRANCH}"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            if local == upstream:
                outcome.line(f"consumer clone {clone}: up to date ({local[:12]}) — no-op")
                return False
            dirty = _git(["status", "--porcelain"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            ahead = _git(["rev-list", "--count", f"HEAD..origin/{MARKET_BRANCH}"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            behind = _git(["rev-list", "--count", f"origin/{MARKET_BRANCH}..HEAD"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            if dirty or behind != "0":
                raise InstallerError(
                    VSP_CONSUMER,
                    f"{clone} cannot fast-forward: local commits={behind}, dirty tree="
                    f"{bool(dirty)} — the marketplace consumer must stay a clean mirror of "
                    "the remote; discard the local changes by hand (git reset --hard "
                    "origin/main) and re-run",
                )
            if ahead == "0":
                outcome.line(f"consumer clone {clone}: already at the remote tip — no-op")
                return False
            _git(["merge", "--quiet", "--ff-only", f"origin/{MARKET_BRANCH}"], cwd=clone, code=VSP_CONSUMER)
            new_head = _git(["rev-parse", "HEAD"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
            outcome.line(f"consumer clone {clone}: fast-forwarded {local[:12]} -> {new_head[:12]}")
            return True
        if dry_run:
            outcome.line(f"consumer clone {clone}: ABSENT — a fresh clone WOULD happen (dry-run)")
            return False
        targets.agent_plugins_dir.mkdir(parents=True, exist_ok=True)
        try:
            _git(["clone", "--quiet", targets.remote, str(clone)])
        except InstallerError as exc:
            raise InstallerError(
                VSP_CONSUMER,
                f"cloning the marketplace consumer failed: {exc.message} — nothing was registered",
            ) from exc
        head = _git(["rev-parse", "HEAD"], cwd=clone, check=False).stdout.strip()
        outcome.line(
            f"consumer clone {clone}: cloned from {targets.remote}"
            + (f" (HEAD {head[:12]})" if head else " (empty remote — no commits yet)")
        )
        return True

    def _sync_registrations(self, outcome: SurfaceOutcome, *, dry_run: bool) -> tuple[bool, bool]:
        """Surgical JSON merge of the two shared files. BOTH targets are
        loaded and merged BEFORE the first write: a refused registration
        (divergent entry, corrupt file) leaves settings.json byte-untouched —
        the refusal contract is "nothing is half-registered" (review P2-2).
        Returns (settings_changed, installed_changed)."""
        targets = self.targets

        # -- load + merge both (fail-closed before anything is written) -------
        settings_path = targets.settings_path
        settings_data, settings_raw = _load_json(settings_path)
        new_settings, settings_changed = merge_settings(settings_data, targets.slug)
        installed_path = targets.installed_json
        entry = targets.expected_installed_entry()
        installed_data, installed_raw = _load_json(installed_path)
        new_installed, installed_changed = merge_installed(installed_data, entry, targets.slug)

        def _write(path: Path, payload: object, raw: bytes) -> None:
            trusted = atomic.TrustedRoot.resolve(path.parent)
            atomic.guard_final_path(path)
            atomic.gate_ancestor_chain(trusted, path)
            atomic.write_file_atomic(path, _dump_json(payload, raw))

        # -- write phase (both merges already validated) -----------------------
        if settings_changed and dry_run:
            outcome.line(f"settings {settings_path}: key {SETTINGS_KEY!r} WOULD gain {targets.slug!r} (dry-run)")
            settings_changed = False  # no bytes move in a dry run
        elif settings_changed:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            _write(settings_path, new_settings, settings_raw)
            outcome.line(f"settings {settings_path}: key {SETTINGS_KEY!r} now carries {targets.slug!r}")
        else:
            outcome.line(f"settings {settings_path}: {targets.slug!r} already registered — no-op")

        if installed_changed and dry_run:
            outcome.line(f"registry {installed_path}: entry for {targets.slug} WOULD be added (dry-run)")
            installed_changed = False
        elif installed_changed:
            installed_path.parent.mkdir(parents=True, exist_ok=True)
            _write(installed_path, new_installed, installed_raw)
            outcome.line(f"registry {installed_path}: entry for {targets.slug} registered")
        else:
            outcome.line(f"registry {installed_path}: entry for {targets.slug} already in place — no-op")
        return settings_changed, installed_changed

    def _upsert_record(
        self,
        ownership: Ownership,
        path: Path,
        *,
        kind: str,
        comp_id: str,
        digest: str,
        via: str,
    ) -> bool:
        """Adopt or refresh one ownership unit. True when the registry
        content actually moved (a NEW record — the adoption moment of a
        hand-installed consumer counts); refresh() of a matching record
        keeps its stamp and moves no bytes (MUST-4)."""
        key = resolve_key(path)
        existing = ownership.records.get(key)
        if existing is not None and existing.profile == PROFILE_NAME and existing.digest == digest:
            ownership.refresh(
                path,
                profile=PROFILE_NAME,
                surface=SURFACE_VSCODE_PLUGIN,
                kind=kind,
                comp_id=comp_id,
                digest=digest,
                installed_via=via,
            )
            return False
        ownership.adopt(
            path,
            profile=PROFILE_NAME,
            surface=SURFACE_VSCODE_PLUGIN,
            kind=kind,
            comp_id=comp_id,
            digest=digest,
            installed_via=via,
        )
        return existing is None  # adoption of foreign-turned-own content counts too

    def _record_ownership(
        self,
        ownership: Ownership,
        outcome: SurfaceOutcome,
        *,
        clone_changed: bool,
        settings_changed: bool,
        installed_changed: bool,
    ) -> None:
        """Adopt/refresh the three ownership units: the marketplace clone
        (whole-working-tree digest, .git excluded), the settings key and
        the installed.json entry (each by the digest of OUR bytes — foreign
        churn of the shared files never flips the record). A record born
        here for an ALREADY-correct surface is the adoption of a manual
        installation — reported as such."""
        targets = self.targets
        via = "standalone"
        if self._upsert_record(
            ownership,
            targets.clone_dir,
            kind="plugin-marketplace",
            comp_id=targets.slug,
            digest=_tree_record_digest(_worktree_files(targets.clone_dir)),
            via=via,
        ) and not clone_changed:
            outcome.line(f"ownership: existing marketplace clone adopted ({targets.slug})")
        for path, kind, comp_id, digest, changed in (
            (targets.settings_path, "settings-key", SETTINGS_KEY, _settings_record_digest(targets.slug), settings_changed),
            (targets.installed_json, "plugin-registration", targets.slug, _installed_record_digest(targets.expected_installed_entry()), installed_changed),
        ):
            if not path.exists() and not changed:
                continue
            adopted = self._upsert_record(
                ownership, path, kind=kind, comp_id=comp_id, digest=digest, via=via
            )
            if adopted and not changed:
                outcome.line(f"ownership: existing {kind} adopted ({path.name})")

    def _save_state(self, outcome: SurfaceOutcome, *, version: str, tree: str, commit: str | None) -> None:
        """The profile state file (state-root). No-op preserved: rewritten
        only when the content (minus the timestamp) actually changed."""
        record = {
            "version": 1,
            "marketplace": self.targets.slug,
            "remote": normalize_remote(self.targets.remote),
            "last_published_version": version,
            "last_dist_tree": tree,
            "last_publish_commit": commit,
        }
        try:
            current = json.loads(self.state_file.read_text(encoding="utf-8"))
            current.pop("updated_at", None)
        except (OSError, ValueError):
            current = None
        if current == record:
            return
        payload = {**record, "updated_at": _utc_now()}
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        atomic.write_file_atomic(
            self.state_file, (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        )
        outcome.line(f"state {self.state_file}: recorded v{version}")

    # -- public operations ---------------------------------------------------

    def install(self, *, dry_run: bool = False) -> SurfaceOutcome:
        """install/update (= publish + consume), idempotent."""
        outcome = SurfaceOutcome()
        files, result = self._build_validated()
        outcome.line(
            f"dist: fresh build OK — v{result.version}, agents={result.agents}, "
            f"skills={result.skills} (slash skills: {result.prompt_skills})"
        )
        if dry_run:
            # The dry-run adoption report degrades gracefully on an
            # unreachable remote (reads are best-effort, the local consumer
            # surfaces stay decisive); a mutating run hard-refuses instead.
            try:
                self._publish(files, result.version, outcome, dry_run=True)
            except InstallerError as exc:
                outcome.warnings.append(f"remote check skipped ({exc.code}): {_mask(exc.message.splitlines()[0])}")
            clone_changed = self._sync_clone(outcome, dry_run=True)
            settings_changed, installed_changed = self._sync_registrations(outcome, dry_run=True)
            self._adopt_dry_report(outcome, clone_changed=clone_changed)
            return outcome
        mutex = ProfileMutex(self.state_root / PROFILE_NAME)
        with mutex:
            outcome.warnings.extend(mutex.warnings)
            publish = self._publish(files, result.version, outcome, dry_run=False)
            clone_changed = self._sync_clone(outcome, dry_run=False)
            settings_changed, installed_changed = self._sync_registrations(outcome, dry_run=False)
            ownership = Ownership.load(self.state_root / "ownership.json")
            self._record_ownership(
                ownership,
                outcome,
                clone_changed=clone_changed,
                settings_changed=settings_changed,
                installed_changed=installed_changed,
            )
            ownership.save()
            self._save_state(outcome, version=result.version, tree=publish["tree"], commit=publish.get("commit"))
            outcome.mutated = publish["pushed"] or clone_changed or settings_changed or installed_changed
        return outcome

    def _adopt_dry_report(self, outcome: SurfaceOutcome, *, clone_changed: bool) -> None:
        """The adoption verdict lines of a dry run (read-only). A consumer
        already registered by hand with matching fields is reported as
        ADOPTED — the mutating run would be a byte-level no-op for it."""
        targets = self.targets
        clone = targets.clone_dir
        if not clone.exists():
            outcome.line(f"adoption: consumer clone absent — fresh install")
            return
        adoptable = True
        if (clone / ".git").is_dir():
            origin = _git(["remote", "get-url", "origin"], cwd=clone, check=False)
            if origin.returncode == 0 and normalize_remote(origin.stdout.strip()) == normalize_remote(targets.remote):
                outcome.line(f"adoption: consumer clone recognized (origin matches, {clone})")
            else:
                adoptable = False
                outcome.line(f"adoption: REFUSED — clone origin {origin.stdout.strip() or '(unknown)'} != {targets.remote}")
        else:
            adoptable = False
            outcome.line(f"adoption: REFUSED — {clone} is not a git clone")
        data, _raw = _load_json(targets.settings_path)
        if isinstance(data, dict) and isinstance(data.get(SETTINGS_KEY), list) and targets.slug in data[SETTINGS_KEY]:
            outcome.line(f"adoption: settings key {SETTINGS_KEY!r} already carries {targets.slug!r} — no-op")
        elif isinstance(data, dict) or data is None:
            outcome.line(f"adoption: settings key {SETTINGS_KEY!r} absent — would be added")
        installed_data, _raw = _load_json(targets.installed_json)
        entry = targets.expected_installed_entry()
        existing = None
        if isinstance(installed_data, dict) and isinstance(installed_data.get("installed"), list):
            existing = next(
                (e for e in installed_data["installed"] if isinstance(e, dict) and e.get("marketplace") == targets.slug),
                None,
            )
        if existing is None:
            outcome.line(f"adoption: installed.json entry for {targets.slug} absent — would be added")
        elif all(existing.get(k) == v for k, v in entry.items()):
            outcome.line("adoption: installed.json entry recognized (fields match) — no-op")
        else:
            adoptable = False
            outcome.line("adoption: REFUSED — installed.json entry diverges from the engine's registration")
        outcome.line(
            "adoption: existing manual installation ADOPTED (a real run would be a no-op)"
            if adoptable
            else "adoption: NOT adoptable as-is — see the REFUSED lines above"
        )

    # -- verify --------------------------------------------------------------

    def verify(self) -> int:
        """The four surface checks; rc 0 only when all pass. Read-only."""
        targets = self.targets
        failures = 0

        def check(ok: bool, label: str, detail: str) -> None:
            nonlocal failures
            mark = "PASS" if ok else "FAIL"
            if not ok:
                failures += 1
            print(f"  [{mark}] {label}: {detail}")

        # (a) dist fresh vs canon
        try:
            files, result = self._build_validated()
            check(True, "A dist fresh", f"v{result.version} builds and validates from the canon "
                  f"(agents={result.agents}, skills={result.skills})")
        except InstallerError as exc:
            check(False, "A dist fresh", f"{exc.code}: {exc.message.splitlines()[0]}")
            print(f"profile={PROFILE_NAME} verify: {failures} check(s) failed")
            return 1
        dist_tree = _git_tree_digest(files)

        # (b) marketplace remote HEAD tree == dist
        try:
            remote_sha = _remote_main_sha(targets.remote)
            if remote_sha is None:
                check(False, "B marketplace", f"{targets.remote} has no {MARKET_BRANCH} branch yet — nothing published")
            else:
                with tempfile.TemporaryDirectory(prefix="gcw-vsp-verify-") as tmp:
                    scratch = Path(tmp) / "r"
                    _git(["init", "--quiet", str(scratch)])
                    _git(["remote", "add", "origin", targets.remote], cwd=scratch)
                    _git(["fetch", "--quiet", "--depth", "1", "origin", MARKET_BRANCH], cwd=scratch)
                    remote_tree = _git(["rev-parse", f"FETCH_HEAD^{{tree}}"], cwd=scratch).stdout.strip()
                ok = remote_tree == dist_tree
                check(ok, "B marketplace", f"remote main tree {remote_tree[:12]} "
                      + ("== fresh dist" if ok else f"!= fresh dist {dist_tree[:12]} — publish is stale"))
        except InstallerError as exc:
            check(False, "B marketplace", f"{exc.code}: {_mask(exc.message.splitlines()[0])}")

        # (c) consumer clone == marketplace
        clone = targets.clone_dir
        if not clone.exists():
            check(False, "C consumer clone", f"{clone} absent — nothing consumed")
        elif not (clone / ".git").is_dir():
            check(False, "C consumer clone", f"{clone} is not a git clone")
        else:
            origin = _git(["remote", "get-url", "origin"], cwd=clone, check=False)
            if origin.returncode != 0 or normalize_remote(origin.stdout.strip()) != normalize_remote(targets.remote):
                check(False, "C consumer clone", f"origin {origin.stdout.strip() or '(unknown)'} != {targets.remote}")
            else:
                try:
                    _git(["fetch", "--quiet", "origin", MARKET_BRANCH], cwd=clone, code=VSP_CONSUMER)
                    local = _git(["rev-parse", "HEAD"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
                    upstream = _git(["rev-parse", f"origin/{MARKET_BRANCH}"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
                    dirty = _git(["status", "--porcelain"], cwd=clone, code=VSP_CONSUMER).stdout.strip()
                    ok = local == upstream and not dirty
                    check(ok, "C consumer clone", f"HEAD {local[:12]} vs origin {upstream[:12]}"
                          + (f", clean" if ok else (", DIRTY tree" if dirty else " — behind/ahead, run update")))
                except InstallerError as exc:
                    check(False, "C consumer clone", f"{exc.code}: {_mask(exc.message.splitlines()[0])}")

        # (d) registrations on place
        data, _ = _load_json(targets.settings_path)
        settings_ok = isinstance(data, dict) and isinstance(data.get(SETTINGS_KEY), list) and targets.slug in data[SETTINGS_KEY]
        check(settings_ok, "D settings", f"{targets.settings_path}: {SETTINGS_KEY!r} "
              + (f"carries {targets.slug!r}" if settings_ok else f"does not carry {targets.slug!r}"))
        data, _ = _load_json(targets.installed_json)
        entry = targets.expected_installed_entry()
        existing = None
        if isinstance(data, dict) and isinstance(data.get("installed"), list):
            existing = next((e for e in data["installed"] if isinstance(e, dict) and e.get("marketplace") == targets.slug), None)
        reg_ok = existing is not None and all(existing.get(k) == v for k, v in entry.items())
        check(reg_ok, "D installed.json", f"{targets.installed_json}: entry for {targets.slug} "
              + ("in place" if reg_ok else "missing or diverged"))

        print(f"profile={PROFILE_NAME} verify: {failures} check(s) failed" if failures
              else f"profile={PROFILE_NAME} verify: all checks passed")
        return 1 if failures else 0

    # -- remove --------------------------------------------------------------

    def remove(self, *, dry_run: bool = False) -> SurfaceOutcome:
        """Uninstall the CONSUMER registration only: our installed.json
        entry, our settings key, the consumer clone. The marketplace remote
        is NEVER touched here (unpublishing is a separate owner decision).

        Every load and ownership check runs BEFORE the first removal: a
        refusal (foreign clone, corrupt JSON) leaves the whole consumer
        surface untouched — nothing is half-removed (review P2-2). The
        mutated verdict ORs the three independent unit flags; the flags are
        never rebound (review P2-1 — a tuple unpack used to clobber the
        clone flag and report a partial removal as a no-op)."""
        outcome = SurfaceOutcome()
        targets = self.targets

        def foreign_clone() -> bool:
            if not targets.clone_dir.exists():
                return False
            if not (targets.clone_dir / ".git").is_dir():
                return True  # foreign content sitting in the engine's path
            origin = _git(["remote", "get-url", "origin"], cwd=targets.clone_dir, check=False)
            return origin.returncode != 0 or normalize_remote(origin.stdout.strip()) != normalize_remote(targets.remote)

        mutex = None
        if not dry_run:
            mutex = ProfileMutex(self.state_root / PROFILE_NAME)
            mutex.__enter__()
            outcome.warnings.extend(mutex.warnings)
        try:
            # -- load + validate everything BEFORE the first removal ----------
            if foreign_clone():
                raise InstallerError(
                    VSP_CONSUMER,
                    f"{targets.clone_dir} is not the engine's marketplace clone (origin "
                    "mismatch or foreign content) — remove() refuses to delete it (Г-1)",
                )
            settings_data, settings_raw = _load_json(targets.settings_path)
            new_settings, settings_removed = remove_from_settings(settings_data, targets.slug)
            installed_data, installed_raw = _load_json(targets.installed_json)
            new_installed, installed_removed = remove_from_installed(installed_data, targets.slug)

            # -- clone -------------------------------------------------------
            clone_removed = False
            if targets.clone_dir.exists():
                if dry_run:
                    outcome.line(f"consumer clone {targets.clone_dir}: WOULD be removed (dry-run)")
                else:
                    shutil.rmtree(targets.clone_dir)
                    outcome.line(f"consumer clone {targets.clone_dir}: removed")
                    clone_removed = True
            else:
                outcome.line(f"consumer clone {targets.clone_dir}: already absent")

            # -- settings ------------------------------------------------------
            if settings_removed:
                if dry_run:
                    outcome.line(f"settings {targets.settings_path}: {targets.slug!r} WOULD be removed (dry-run)")
                else:
                    trusted = atomic.TrustedRoot.resolve(targets.settings_path.parent)
                    atomic.guard_final_path(targets.settings_path)
                    atomic.gate_ancestor_chain(trusted, targets.settings_path)
                    atomic.write_file_atomic(targets.settings_path, _dump_json(new_settings, settings_raw))
                    outcome.line(f"settings {targets.settings_path}: {targets.slug!r} removed")
            else:
                outcome.line(f"settings {targets.settings_path}: {targets.slug!r} not registered — no-op")

            # -- installed.json --------------------------------------------------
            if installed_removed:
                if dry_run:
                    outcome.line(f"registry {targets.installed_json}: entry for {targets.slug} WOULD be removed (dry-run)")
                else:
                    trusted = atomic.TrustedRoot.resolve(targets.installed_json.parent)
                    atomic.guard_final_path(targets.installed_json)
                    atomic.gate_ancestor_chain(trusted, targets.installed_json)
                    atomic.write_file_atomic(targets.installed_json, _dump_json(new_installed, installed_raw))
                    outcome.line(f"registry {targets.installed_json}: entry for {targets.slug} removed")
            else:
                outcome.line(f"registry {targets.installed_json}: no entry for {targets.slug} — no-op")

            if dry_run:
                outcome.line(f"marketplace remote {targets.remote}: NOT touched (removal is consumer-side only)")
                return outcome

            # -- ownership + state -------------------------------------------------
            ownership = Ownership.load(self.state_root / "ownership.json")
            ownership.drop(targets.clone_dir)
            ownership.drop(targets.settings_path)
            ownership.drop(targets.installed_json)
            ownership.save()
            state_removed = False
            if self.state_file.exists():
                atomic.remove_path(self.state_file)
                outcome.line(f"state {self.state_file}: removed")
                state_removed = True
            outcome.line(f"marketplace remote {targets.remote}: NOT touched (removal is consumer-side only)")
            # One accumulator, assigned once (review P2-1): a partial removal
            # (some units absent, some removed) still reports as mutated.
            outcome.mutated = clone_removed or settings_removed or installed_removed or state_removed
            return outcome
        finally:
            if mutex is not None:
                mutex.__exit__(None, None, None)


def run_mode(mode: str, *, home=None, source_root: Path, state_root: Path,
             remote=None, settings_file=None, dry_run: bool = False) -> int:
    """The CLI entry for the profile (install/update/verify/remove)."""
    targets = resolve_targets(home=home, remote=remote, settings_file=settings_file)
    surface = MarketplaceSurface(
        targets,
        source_root=Path(source_root),
        state_root=Path(state_root),
    )
    print(f"vscode-plugin: home={targets.home} remote={_mask(targets.remote)} slug={targets.slug}")
    if mode == "verify":
        return surface.verify()
    if mode in ("install", "update"):
        outcome = surface.install(dry_run=dry_run)
    elif mode == "remove":
        outcome = surface.remove(dry_run=dry_run)
    else:
        raise InstallerError(VSP_CONSUMER, f"unknown mode {mode!r} for the {PROFILE_NAME} profile")
    for line in outcome.render():
        print(line)
    return 0
