"""Dual-run + engine test support (hub-architecture F1, lane A).

Technique: the repo's own precedent (tests/test_pi_install_phases.py) —
build a synthetic mini-repo holding COPIES of the real legacy installers
plus the fixture sourcetree, git-init it for the canon dirty gate, run
the REAL installers via subprocess with sandboxed env, and compare the
deployed trees byte-for-byte against the engine's deployment on the same
fixture sourcetree in a separate temp domain.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent
SOURCETREE = FIXTURES / "sourcetree"
AGENTS_MD_FIXTURE = FIXTURES / "agents_md" / "AGENTS.md"

# Stable provenance pin for both legs (legacy env GCW_REPO_CANONICAL /
# engine repo_canonical) so deployed provenance strings compare equal
# regardless of where each leg's source tree physically lives.
REPO_CANONICAL = "/gcw-hub-f1-fixture"

PI_EXCLUSIONS: tuple[str, ...] = ("legacy-skill",)

# Engine-internal or legacy-metadata files that MUST NOT participate in
# the byte compare — the sanctioned difference list lives in
# tests/test_hub_f1_dual_run.py (metadata formats are deliberately new).
METADATA_BASENAMES = {".gcw-manifest.json", "manifest.json"}
METADATA_REL_SUFFIX = "gcw/manifest.json"  # legacy zcode ownership manifest


def is_metadata(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    if name in (".gcw-manifest.json", "_meta.json", ".gitkeep"):
        return True
    if rel.endswith(METADATA_REL_SUFFIX):
        return True
    if any(part.startswith(".gcw-stage-") for part in parts):
        return True
    if ".gcw-backup" in parts:
        return True
    return False


# ---------------------------------------------------------------------------
# mini repo (real legacy installers + fixture sourcetree)
# ---------------------------------------------------------------------------

def build_mini_repo(tmp: Path) -> Path:
    mini = tmp / "mini-repo"
    (mini / "scripts").mkdir(parents=True)
    (mini / "integrations" / "zcode").mkdir(parents=True)
    (mini / "integrations" / "pi").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "scripts" / "manage_customizations.py", mini / "scripts" / "manage_customizations.py")
    shutil.copy2(REPO_ROOT / "integrations" / "zcode" / "install_zcode.py", mini / "integrations" / "zcode" / "install_zcode.py")
    shutil.copy2(REPO_ROOT / "integrations" / "pi" / "install.sh", mini / "integrations" / "pi" / "install.sh")
    shutil.copy2(REPO_ROOT / "integrations" / "pi" / "build-bridge.py", mini / "integrations" / "pi" / "build-bridge.py")
    shutil.copy2(REPO_ROOT / "integrations" / "pi" / "canon_core.py", mini / "integrations" / "pi" / "canon_core.py")
    shutil.copy2(SOURCETREE / "exclusions.txt", mini / "integrations" / "pi" / "exclusions.txt")
    # fixture source corpus
    shutil.copytree(SOURCETREE / "plugins", mini / "plugins")
    shutil.copytree(SOURCETREE / "skills-canonical", mini / "skills-canonical")
    shutil.copytree(SOURCETREE / ".github", mini / ".github")
    shutil.copytree(SOURCETREE / "canon", mini / "canon")
    shutil.copy2(SOURCETREE / "models.yaml", mini / "models.yaml")
    shutil.copy2(SOURCETREE / "tool-profiles.yaml", mini / "tool-profiles.yaml")
    # The canon dirty gate needs a real git state; commit the registry.
    subprocess.run(["git", "init", "-q", str(mini)], check=True)
    subprocess.run(["git", "-C", str(mini), "add", "canon/registry.md"], check=True)
    subprocess.run(
        ["git", "-C", str(mini), "-c", "user.email=fixture@example.com",
         "-c", "user.name=fixture", "commit", "-qm", "fixture registry"],
        check=True,
    )
    return mini


def _sub_env(home: Path | None = None, **extra: str) -> dict:
    env = dict(os.environ)
    # Deterministic PATH: the machine's first `python3` is a host shim
    # (~/.local/bin/python3 -> distrobox re-exec) that DROPS foreign env
    # vars (the same shim class the Makefile documents for `make`:
    # "prefix environment does not survive the container hop") — it
    # silently ate GCW_REPO_CANONICAL in install.sh's canon phase.
    # /usr/bin:/bin keeps git+bash+python3 real binaries.
    env["PATH"] = "/usr/bin:/bin"
    env.pop("ZCODE_HOME", None)
    env.pop("PI_AGENTS_DIR", None)
    env.pop("PI_AGENT_DIR", None)
    if home is not None:
        env["HOME"] = str(home)
    env["GCW_REPO_CANONICAL"] = REPO_CANONICAL
    env.update(extra)
    return env


def run_legacy_copilot(mini: Path, home: Path) -> None:
    """install-plugin gcw-alpha -> install-all -> install-plugin gcw-beta.

    Order matters for legacy semantics: a bare install-plugin refuses to
    replace existing copies (FileExistsError without --overwrite), so it
    runs against the empty home first; install-all then deploys the full
    set (overwrite=True by design); the bundle cascades last, converting
    the include to bundle ownership (manage_customizations.py:1100-1167).
    """
    for args in (
        ["install-plugin", "gcw-alpha"],
        ["install-all"],
        ["install-plugin", "gcw-beta"],
    ):
        proc = subprocess.run(
            [sys.executable, str(mini / "scripts" / "manage_customizations.py"), *args],
            env=_sub_env(home=home),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            raise AssertionError(f"legacy copilot {args} failed:\n{proc.stdout}\n{proc.stderr}")


def run_legacy_zcode(mini: Path, zhome: Path) -> None:
    zhome.mkdir(parents=True, exist_ok=True)  # resolve_zcode_home requires existence
    proc = subprocess.run(
        [
            sys.executable, str(mini / "integrations" / "zcode" / "install_zcode.py"),
            "--zcode-home", str(zhome), "install-all",
        ],
        env=_sub_env(),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise AssertionError(f"legacy zcode install-all failed:\n{proc.stdout}\n{proc.stderr}")


def run_legacy_pi(mini: Path, agents_dir: Path, agent_dir: Path) -> None:
    gen = subprocess.run(
        [sys.executable, str(mini / "integrations" / "pi" / "build-bridge.py")],
        env=_sub_env(),
        capture_output=True,
        text=True,
        timeout=300,
        cwd=str(mini),
    )
    if gen.returncode != 0:
        raise AssertionError(f"legacy pi build-bridge failed:\n{gen.stdout}\n{gen.stderr}")
    inst = subprocess.run(
        ["bash", str(mini / "integrations" / "pi" / "install.sh")],
        env=_sub_env(PI_AGENTS_DIR=str(agents_dir), PI_AGENT_DIR=str(agent_dir)),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if inst.returncode != 0:
        raise AssertionError(f"legacy pi install.sh failed:\n{inst.stdout}\n{inst.stderr}")


# ---------------------------------------------------------------------------
# engine construction
# ---------------------------------------------------------------------------

def make_engine(profile_name: str, source_root: Path, targets, state_root: Path):
    sys.path.insert(0, str(REPO_ROOT))
    from installer.engine import Engine
    from installer.profiles import get_profile

    return Engine(
        profile=get_profile(profile_name)(),
        source_root=Path(source_root),
        state_root=Path(state_root),
        targets=targets,
        repo_canonical=REPO_CANONICAL,
    )


def run_engine(profile_name: str, source_root: Path, targets, state_root: Path, seed):
    engine = make_engine(profile_name, source_root, targets, state_root)
    outcome = engine.install(seed)
    return engine, outcome


# ---------------------------------------------------------------------------
# deployed-tree comparison
# ---------------------------------------------------------------------------

def tree_map(root: Path) -> dict[str, str]:
    """{rel_path: sha256} of every compared file under root."""
    out: dict[str, str] = {}
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(root).as_posix()
        if is_metadata(rel):
            continue
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def normalize(data: bytes, root: Path) -> bytes:
    """Root-path-parametrized bytes (deployed artifacts embedding their own
    deploy root) normalize onto a shared placeholder."""
    return data.replace(str(root).encode("utf-8"), b"<DEPLOY_ROOT>")


def compare_trees(left: Path, right: Path) -> list[str]:
    """Byte-compare two deployed trees; returns a sorted diff report."""
    left_map: dict[str, bytes] = {}
    for p in sorted(Path(left).rglob("*")):
        if p.is_file() and not p.is_symlink() and not is_metadata(p.relative_to(left).as_posix()):
            left_map[p.relative_to(left).as_posix()] = p.read_bytes()
    right_map: dict[str, bytes] = {}
    for p in sorted(Path(right).rglob("*")):
        if p.is_file() and not p.is_symlink() and not is_metadata(p.relative_to(right).as_posix()):
            right_map[p.relative_to(right).as_posix()] = p.read_bytes()
    diffs: list[str] = []
    for rel in sorted(set(left_map) | set(right_map)):
        if rel not in left_map:
            diffs.append(f"MISSING in legacy: {rel}")
        elif rel not in right_map:
            diffs.append(f"MISSING in engine: {rel}")
        elif normalize(left_map[rel], left) != normalize(right_map[rel], right):
            diffs.append(f"BYTES DIFFER: {rel}")
    return diffs


def read_exclusions(path: Path) -> tuple[str, ...]:
    names: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return tuple(names)


def canon_registry_digest(source_root: Path) -> str:
    data = (Path(source_root) / "canon" / "registry.md").read_bytes()
    return "sha256:" + hashlib.sha256(data).hexdigest()

