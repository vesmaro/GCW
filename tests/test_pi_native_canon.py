"""Pi-native canon core tests (pi-native-canon wave, 2026-10-31).

Pins the three new native mechanisms:

- `integrations/pi/canon_core.py` — writes the SAME marker-bounded
  "Always-on canon core" as the zcode installer into Pi's global AGENTS.md,
  idempotently, preserving foreign content; `--strip` removes only the block.
- `integrations/pi/connect_project.py` — one-step project bridge in
  `<project>/AGENTS.md`, idempotent, pointer-only (no vendored digest).
- bridge skill attachment — the session-lifecycle set + specialist-feedback
  are attached natively to the orchestrator agents (manifest is truth).
- `inheritGlobalContext: true` — generated subagents inherit the Pi global
  context so the canon core reaches children.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations" / "zcode"))
import install_zcode as zcore  # noqa: E402

PI = ROOT / "integrations" / "pi"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


canon_core = _load("pi_canon_core", PI / "canon_core.py")
connect_project = _load("pi_connect_project", PI / "connect_project.py")


@pytest.fixture(scope="session")
def pi_render(tmp_path_factory):
    """A FRESH legacy-bridge render — the Ф3 replacement for the committed
    integrations/pi artifacts (agents/, skills/, manifest.json are out of
    git since the decommit). Same technique as tests/test_pi_bridge.py:
    a fresh build-bridge module instance with its OUT_* redirected into a
    temp dir; the repo tree is never mutated."""
    out = tmp_path_factory.mktemp("pi-native-fresh-render")
    mod = _load("build_bridge_native_fresh", PI / "build-bridge.py")
    agents, skills = out / "agents", out / "skills"
    agents.mkdir()
    skills.mkdir()
    mod.OUT_AGENTS = str(agents)
    mod.OUT_SKILLS = str(skills)
    mod.MANIFEST = str(out / "manifest.json")
    buf = StringIO()
    with redirect_stdout(buf):
        rc = mod.main()
    assert rc == 0, f"fresh bridge render failed: {buf.getvalue()}"
    assert list(agents.glob("gcw-*.md")), "fresh render produced no agents"
    return out


# ---------------------------------------------------------------------------
# canon_core.render_block — same source, same markers as the zcode core
# ---------------------------------------------------------------------------

def test_render_block_uses_zcode_markers_and_digest():
    block = canon_core.render_block()
    assert zcore.MARKER_BEGIN in block and zcore.MARKER_END in block
    assert block.count(zcore.MARKER_BEGIN) == 1
    # The always-on digest is byte-identical to the zcode installer's.
    assert zcore.canon_digest() in block
    assert "## Always-on canon core" in block
    assert zcore.CANON_REGISTRY_REL in block


def test_render_block_carries_instruction_index_rows():
    block = canon_core.render_block()
    section = block.split("## Instruction canon index", 1)[1]
    section = section.split("\n\n## ", 1)[0]
    assert "| Read | When |" in section
    assert "/.github/instructions/" in section
    assert section.count("`/") >= 10  # one row per instruction file, minimum sanity


# ---------------------------------------------------------------------------
# canon_core.write_core / strip_core — idempotent, foreign content preserved
# ---------------------------------------------------------------------------

def test_write_core_creates_and_is_idempotent(tmp_path):
    target = tmp_path / "AGENTS.md"
    block = canon_core.render_block()
    assert canon_core.write_core(target, block, dry_run=False) is True
    first = target.read_text(encoding="utf-8")
    assert canon_core.write_core(target, block, dry_run=False) is False
    assert target.read_text(encoding="utf-8") == first


def test_write_core_preserves_foreign_content(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("# Owner rules\nDo releases via GWS.\n", encoding="utf-8")
    canon_core.write_core(target, canon_core.render_block(), dry_run=False)
    text = target.read_text(encoding="utf-8")
    assert "# Owner rules" in text and "Do releases via GWS." in text
    assert text.count(zcore.MARKER_BEGIN) == 1


def test_write_core_replaces_stale_block(tmp_path):
    target = tmp_path / "AGENTS.md"
    canon_core.write_core(target, canon_core.render_block(), dry_run=False)
    stale = target.read_text(encoding="utf-8").replace("CR-001", "CR-STALE")
    target.write_text(stale, encoding="utf-8")
    canon_core.write_core(target, canon_core.render_block(), dry_run=False)
    text = target.read_text(encoding="utf-8")
    assert "CR-STALE" not in text and "CR-001" in text


def test_strip_core_removes_only_block(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("# Owner rules\n", encoding="utf-8")
    canon_core.write_core(target, canon_core.render_block(), dry_run=False)
    assert canon_core.strip_core(target, dry_run=False) is True
    assert target.read_text(encoding="utf-8").strip() == "# Owner rules"
    # Stripping again is a no-op.
    assert canon_core.strip_core(target, dry_run=False) is False


def test_strip_core_removes_file_when_only_block(tmp_path):
    target = tmp_path / "AGENTS.md"
    canon_core.write_core(target, canon_core.render_block(), dry_run=False)
    canon_core.strip_core(target, dry_run=False)
    assert not target.exists()


# ---------------------------------------------------------------------------
# connect_project — one-step, idempotent, pointer-only bridge
# ---------------------------------------------------------------------------

def test_connect_project_writes_bridge(tmp_path):
    (tmp_path / "sub").mkdir()
    out = tmp_path / "sub" / "AGENTS.md"
    bridge = connect_project.BRIDGE_TEMPLATE.format(
        marker_begin=zcore.MARKER_BEGIN, marker_end=zcore.MARKER_END, repo="gcw/repo")
    assert connect_project.write_bridge(tmp_path / "sub", bridge, dry_run=False) is True
    text = out.read_text(encoding="utf-8")
    assert "canon/registry.md" in text
    assert "gcw-tech-lead" in text
    # Pointer, not vendored digest: the CR id range may be NAMED, but no
    # digest line (record + distillation) may be baked into the bridge.
    assert "CR-001** —" not in text
    assert zcore.canon_digest() not in text


def test_connect_project_idempotent_and_preserves_content(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("# My project\nOwn rules.\n", encoding="utf-8")
    bridge = connect_project.BRIDGE_TEMPLATE.format(
        marker_begin=zcore.MARKER_BEGIN, marker_end=zcore.MARKER_END, repo="gcw/repo")
    assert connect_project.write_bridge(tmp_path, bridge, dry_run=False) is True
    first = target.read_text(encoding="utf-8")
    assert connect_project.write_bridge(tmp_path, bridge, dry_run=False) is False
    assert target.read_text(encoding="utf-8") == first
    assert "# My project" in first and "Own rules." in first
    assert first.count(zcore.MARKER_BEGIN) == 1


def test_disconnect_removes_only_bridge(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("# My project\n", encoding="utf-8")
    bridge = connect_project.BRIDGE_TEMPLATE.format(
        marker_begin=zcore.MARKER_BEGIN, marker_end=zcore.MARKER_END, repo="gcw/repo")
    connect_project.write_bridge(tmp_path, bridge, dry_run=False)
    assert connect_project.strip_bridge(tmp_path, dry_run=False) is True
    assert target.read_text(encoding="utf-8").strip() == "# My project"


# ---------------------------------------------------------------------------
# Bridge native attachment — manifest is truth
# ---------------------------------------------------------------------------

EXTRA_SKILLS = {"session-bootstrap", "session-resume", "session-refresh", "checkpoint-format", "specialist-feedback"}
ORCHESTRATORS = {
    "gcw-tech-lead": EXTRA_SKILLS,
    "gcw-chief-of-staff": EXTRA_SKILLS,
    "gcw-task-manager": EXTRA_SKILLS - {"specialist-feedback"},
    "gcw-agent-architect": {"specialist-feedback"},
}


@pytest.mark.parametrize("slug", sorted(ORCHESTRATORS))
def test_manifest_attaches_session_and_feedback_skills(slug, pi_render):
    manifest = json.loads((pi_render / "manifest.json").read_text(encoding="utf-8"))
    agent = next(a for a in manifest["agents"] if a["pi_agent"] == slug)
    assert ORCHESTRATORS[slug] <= set(agent["skills"])


def test_generated_orchestrator_frontmatter_matches_manifest(pi_render):
    manifest = json.loads((pi_render / "manifest.json").read_text(encoding="utf-8"))
    agent = next(a for a in manifest["agents"] if a["pi_agent"] == "gcw-tech-lead")
    # pi_file is repo-relative ("integrations/pi/agents/<slug>.md"); in the
    # fresh render the same file lives under <render>/agents/.
    text = (pi_render / "agents" / Path(agent["pi_file"]).name).read_text(encoding="utf-8")
    fm = text.split("---")[1]
    assert "inheritGlobalContext: true" in fm
    skills_line = next(ln for ln in fm.splitlines() if ln.startswith("skills:"))
    for skill in ORCHESTRATORS["gcw-tech-lead"]:
        assert skill in skills_line


def test_all_generated_agents_inherit_global_context(pi_render):
    for f in (pi_render / "agents").glob("gcw-*.md"):
        assert "inheritGlobalContext: true" in f.read_text(encoding="utf-8"), f.name


# ---------------------------------------------------------------------------
# P3-3: shared marked-block mechanics — equivalence with the zcode writers
# ---------------------------------------------------------------------------

def test_write_marked_block_equivalent_to_update_agents_md(tmp_path):
    block = f"{zcore.MARKER_BEGIN}\ncontent\n{zcore.MARKER_END}"
    a, b = tmp_path / "a" / "AGENTS.md", tmp_path / "b" / "AGENTS.md"
    zcore.update_agents_md(tmp_path / "a", block, dry_run=False)
    zcore.write_marked_block(b, block, dry_run=False)
    assert a.read_text(encoding="utf-8") == b.read_text(encoding="utf-8")
    # Same for strip: both remove the whole block.
    assert zcore.strip_agents_md(tmp_path / "a", dry_run=False) is True
    assert zcore.strip_marked_block(b, dry_run=False) is True
    assert not a.exists() and not b.exists()


def test_write_marked_block_empty_existing_file_gets_no_leading_blank(tmp_path):
    # P3-5: an empty existing AGENTS.md must not grow a leading "\n\n".
    target = tmp_path / "AGENTS.md"
    target.write_text("", encoding="utf-8")
    assert zcore.write_marked_block(target, "BLOCK\n", dry_run=False) is True
    assert target.read_text(encoding="utf-8") == "BLOCK\n"


def test_write_marked_block_noop_and_dry_run(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("Owner rules.\n", encoding="utf-8")
    before = target.read_text(encoding="utf-8")
    block = f"{zcore.MARKER_BEGIN}\nBLOCK\n{zcore.MARKER_END}"
    assert zcore.write_marked_block(target, block, dry_run=True) is True
    assert target.read_text(encoding="utf-8") == before, "dry-run must not write"
    assert zcore.write_marked_block(target, block, dry_run=False) is True
    once = target.read_text(encoding="utf-8")
    assert zcore.write_marked_block(target, block, dry_run=False) is False
    assert target.read_text(encoding="utf-8") == once


# ---------------------------------------------------------------------------
# P2-1: connect_project path validation
# ---------------------------------------------------------------------------

def test_validate_refuses_system_dirs():
    for d in ("/", "/etc", "/usr", "/var"):
        reason = connect_project.validate_project_dir(Path(d))
        assert reason is not None and "system" in reason, d


def test_validate_refuses_home_and_its_ancestors():
    home = Path(os.path.expanduser("~")).resolve()
    for d in (home, home.parent, home.parent.parent):
        reason = connect_project.validate_project_dir(d)
        # The contract is an unconditional refusal; the wording follows the
        # path's classification ("home" on a dev desk, "system location"
        # when HOME=/root inside a container — cluster test runner, 14.12).
        assert reason is not None, d


def test_validate_requires_project_marker_without_yes(tmp_path):
    (tmp_path / "plain").mkdir()
    reason = connect_project.validate_project_dir(tmp_path / "plain")
    assert reason is not None and "--yes" in reason
    # Any accepted marker clears the requirement.
    for marker in connect_project.PROJECT_MARKERS:
        d = tmp_path / f"proj-{marker.strip('.')}"
        d.mkdir()
        (d / marker).touch()
        assert connect_project.validate_project_dir(d) is None, marker


def test_cli_refuses_unmarked_dir_and_connects_with_yes(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    r = subprocess.run(
        [sys.executable, str(PI / "connect_project.py"), str(proj)],
        capture_output=True, text=True)
    assert r.returncode == 2 and "--yes" in (r.stderr + r.stdout)
    assert not (proj / "AGENTS.md").exists()
    r2 = subprocess.run(
        [sys.executable, str(PI / "connect_project.py"), str(proj), "--yes"],
        capture_output=True, text=True)
    assert r2.returncode == 0 and (proj / "AGENTS.md").exists()


def test_cli_oserror_is_a_message_not_a_traceback(tmp_path):
    # P3-5: an unwritable AGENTS.md target must produce a clean error line.
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / ".git").mkdir()
    (proj / "AGENTS.md").mkdir()  # a DIR where the bridge file must go
    r = subprocess.run(
        [sys.executable, str(PI / "connect_project.py"), str(proj)],
        capture_output=True, text=True)
    assert r.returncode == 1
    assert r.stderr.startswith("error:") and "Traceback" not in r.stderr


# ---------------------------------------------------------------------------
# P3-4: build-time integrity of SKILL_EXTRA_CONSUMERS
# ---------------------------------------------------------------------------

def test_extra_consumers_integrity_asserts_fire():
    bb = _load("bb_asserts", PI / "build-bridge.py")
    with pytest.raises(SystemExit, match="unknown skills"):
        bb.assert_extra_consumers_valid({"unrelated-skill"})
    with pytest.raises(SystemExit, match="unknown agent slugs"):
        bb.assert_consumer_slugs_valid({"gcw-someone-else"})


def test_extra_consumers_integrity_passes_on_current_names(pi_render):
    bb = _load("bb_asserts_ok", PI / "build-bridge.py")
    available = bb._available_skill_names()
    bb.assert_extra_consumers_valid(available)
    manifest = json.loads((pi_render / "manifest.json").read_text(encoding="utf-8"))
    slugs = {a["pi_agent"] for a in manifest["agents"]}
    bb.assert_consumer_slugs_valid(slugs)
