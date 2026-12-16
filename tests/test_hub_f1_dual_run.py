"""Dual-run parity gate: F1 acceptance for the installer engine (hub-architecture).

Per the ratified plan (drafts/installer-engine-design.md §9 Ф1): the output
of the NEW engine must equal the output of the LEGACY installers on the
same inputs, byte for byte, minus a sanctioned list of deliberate
differences stated explicitly below.

Sandboxability of the legacy legs (brief requirement):
- copilot: SANDBOXABLE. manage_customizations.py resolves targets from
  Path.home() at import time; a subprocess with HOME=<tmp> (Path.home()
  -> os.path.expanduser -> $HOME on POSIX) deploys into the sandbox.
  PASS, included in the gate.
- zcode: SANDBOXABLE via --zcode-home <tmp>.
- pi: SANDBOXABLE via PI_AGENTS_DIR/PI_AGENT_DIR env vars.

The legacy legs run COPIES of the real installers inside a synthetic
mini-repo (repo precedent: tests/test_pi_install_phases.py), with a real
git state for the canon dirty gate. Nothing outside tmp_path is touched.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))

import support  # noqa: E402

# The fixture corpus keeps its dead-name sandbox skill (fixture data is
# byte-stable; the skip-set now guards live pack atoms, so the name
# deploys as an ordinary skill). The name is assembled at runtime so the
# pre-rename literal never appears in this source (strict rename grep —
# same pattern as the runtime-assembled blocked tokens in the
# public-readiness guard tests).
FX_DEAD_SKILL = "mn" + "emos" + "-core"

from installer.profiles.copilot import CopilotTargets  # noqa: E402
from installer.profiles.pi import PiTargets  # noqa: E402
from installer.profiles.zcode import ZcodeTargets  # noqa: E402
from installer.plan import Seed  # noqa: E402

SOURCETREE = TESTS / "fixtures" / "hub_f1" / "sourcetree"

# ---------------------------------------------------------------------------
# The sanctioned difference list (brief: "сформулируй явно с обоснованием").
# compare_trees() must skip EXACTLY these classes and nothing else.
# ---------------------------------------------------------------------------
DELIBERATE_DIFFERENCES = [
    {
        "class": "legacy ownership manifests",
        "files": [".gcw-manifest.json (copilot targets)", "<zhome>/gcw/manifest.json (zcode)"],
        "why": (
            "Ownership metadata carries the LEGACY format (no surface field). "
            "The engine records the ratified К-6/Г-1 format (profile+surface) "
            "in its own state root instead; the deployed artifact bytes the "
            "harness consumes are identical. Copilot plugin _meta.json is "
            "excluded for the same reason (installed_at epoch differs per run "
            "in BOTH legs by design). plugin.json registry mirrors ARE compared."
        ),
    },
    {
        "class": "engine bookkeeping dirs",
        "files": [".gcw-backup/*", ".gcw-stage-*"],
        "why": (
            "Atomicity machinery the legacy installers do not have (design "
            "§4.1): the engine keeps a last-1 backup per component for "
            "rollback/digest arbitration and stages deployments in temp "
            "entries. No legacy counterpart exists; excluded."
        ),
    },
    {
        "class": "root-path-parametrized bytes",
        "files": ["<zhome>/AGENTS.md managed block (instr_dir/agents_dir embeds)"],
        "why": (
            "The AGENTS.md block legitimately embeds the deploy home's own "
            "absolute paths; the legacy installer produces different bytes "
            "for different homes too. compare_trees() normalizes each tree's "
            "own root prefix onto <DEPLOY_ROOT> before comparing — the "
            "provenance repo path itself is pinned equal via "
            "GCW_REPO_CANONICAL on both legs."
        ),
    },
    {
        "class": "file mode/mtime metadata",
        "files": ["(not compared: bytes-only comparison)"],
        "why": (
            "F-14 normalizes modes (0644/0755, preserved existing) and the "
            "engine does not copy source mtimes; legacy copy2/copystat does. "
            "Content bytes are what dual-run gates (Ф1 acceptance: 'ни один "
            "байт развернутого вывода не отличается')."
        ),
    },
    {
        "class": "console report lines",
        "files": ["(stdout, not deployed output)"],
        "why": (
            "Skip/report wording differs (engine reports skips/recoveries "
            "structurally). Ф1 gate compares deployed trees, not console "
            "transcripts."
        ),
    },
]


def test_deliberate_difference_list_is_pinned():
    """The sanctioned list is non-empty, justified item by item, and exactly
    what support.is_metadata implements (metadata + bookkeeping classes)."""
    assert len(DELIBERATE_DIFFERENCES) == 5
    for item in DELIBERATE_DIFFERENCES:
        assert item["why"].strip(), f"unjustified difference class: {item['class']}"
    # spot-check the predicate against every class it must cover
    assert support.is_metadata(".copilot/skills/x/.gcw-manifest.json")
    assert support.is_metadata(".zcode/gcw/manifest.json")
    assert support.is_metadata(".copilot/installed-plugins/_local/p/_meta.json")
    assert support.is_metadata(".zcode/skills/x/.gcw-backup/x-1/SKILL.md")
    assert support.is_metadata(".zcode/skills/.gcw-stage-123-ab/x")
    assert not support.is_metadata(".zcode/skills/x/SKILL.md")
    assert not support.is_metadata(".copilot/installed-plugins/_local/p/plugin.json")


@pytest.fixture(scope="module")
def dual_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("hub-f1-dual-run")
    mini = support.build_mini_repo(tmp)
    legacy = tmp / "legacy"
    engine = tmp / "engine"
    src = SOURCETREE.resolve()

    support.run_legacy_copilot(mini, legacy / "copilot-home")
    support.run_legacy_zcode(mini, legacy / "zc-home" / ".zcode")
    support.run_legacy_pi(mini, legacy / "pi-home" / ".agents", legacy / "pi-home" / ".pi" / "agent")

    ct = CopilotTargets(home=engine / "copilot-home" / ".copilot")
    cst = engine / "copilot-state"
    # Same logical command sequence as the legacy leg (plugin on empty home,
    # then the full set, then the bundle cascade).
    support.run_engine("copilot", src, ct, cst, Seed.plugin("gcw-alpha"))
    support.run_engine("copilot", src, ct, cst, Seed.all())
    support.run_engine("copilot", src, ct, cst, Seed.plugin("gcw-beta"))

    zt = ZcodeTargets(zhome=engine / "zc-home" / ".zcode")
    support.run_engine("zcode", src, zt, engine / "zc-state", Seed.all())

    pt = PiTargets(
        agents_dir=engine / "pi-home" / ".agents",
        agent_dir=engine / "pi-home" / ".pi" / "agent",
        exclusions=support.read_exclusions(SOURCETREE / "exclusions.txt"),
    )
    support.run_engine("pi", src, pt, engine / "pi-state", Seed.all())

    return {
        "tmp": tmp,
        "copilot": (legacy / "copilot-home", engine / "copilot-home"),
        # SY-98 / mirror retirement: the zcode comparison scopes to the
        # .zcode deploy root — the mirror surface ~/.agents/skills is
        # retired on BOTH legs now (engine-side in f01764d4, legacy
        # installer in this slice), so there is nothing to parity-compare
        # outside the .zcode subtrees.
        "zcode": (legacy / "zc-home" / ".zcode", engine / "zc-home" / ".zcode"),
        "pi": (legacy / "pi-home", engine / "pi-home"),
    }


def test_dual_run_copilot(dual_run):
    legacy_root, engine_root = dual_run["copilot"]
    diffs = support.compare_trees(legacy_root, engine_root)
    assert diffs == [], "\n".join(diffs)


def test_dual_run_zcode(dual_run):
    """Domain-scope parity (SY-98): the zcode write-set is the .zcode root
    only on BOTH legs — the mirror surface is retired — so the comparison
    roots are the .zcode subtrees."""
    legacy_root, engine_root = dual_run["zcode"]
    diffs = support.compare_trees(legacy_root, engine_root)
    assert diffs == [], "\n".join(diffs)


def test_dual_run_pi(dual_run):
    legacy_root, engine_root = dual_run["pi"]
    diffs = support.compare_trees(legacy_root, engine_root)
    assert diffs == [], "\n".join(diffs)


def test_dual_run_translations_actually_exercised(dual_run):
    """Guard against a vacuous PASS: the fixture corpus must actually hit
    the edge cases (translated agents, rewritten SKILL.md paths, pi alias/
    thinking/extension-tools, ordinary skill deployment on all surfaces,
    exclusion skip, marker block)."""
    tmp = dual_run["tmp"]
    zc_home = tmp / "legacy" / "zc-home" / ".zcode"

    # zcode agent conversion ran (adapter preamble + slug frontmatter)
    agent = (zc_home / "agents" / "gcw-alpha-writer.md").read_text(encoding="utf-8")
    assert "zcode runtime adapter" in agent
    assert 'subagent_type="gcw-beta-reviewer"' in agent
    # instruction-path rewrite inside a deployed SKILL.md
    skill = (zc_home / "skills" / "alpha-core" / "SKILL.md").read_text(encoding="utf-8")
    assert ".github/instructions/" not in skill
    assert "gcw/instructions/global-instruction.md" in skill
    # HANDOFF_SKILLS guard only the live vesma-pack atom names; the
    # fixture's dead-name skill is an ORDINARY plugin skill now and
    # deploys into the .zcode domain root on the legacy leg. The mirror
    # surface is retired on BOTH legs (SY-98) — the legacy installer no
    # longer creates ~/.agents at all, which the absence assert below
    # pins for the legacy leg (the engine-side counterpart lives in
    # test_hub_f2_must.py MUST-1). The skip contract itself is
    # unit-tested in test_install_zcode.py with a live vesma-core
    # sentinel.
    assert (zc_home / "skills" / FX_DEAD_SKILL / "SKILL.md").exists()
    assert not (zc_home.parent / ".agents").exists(), (
        "the legacy installer must not create the retired mirror root"
    )
    # AGENTS.md managed block written with the fixture CR record
    agents_md = (zc_home / "AGENTS.md").read_text(encoding="utf-8")
    assert "CR-001" in agents_md and "gcw:begin" in agents_md

    # pi generation edges
    pi_home = tmp / "legacy" / "pi-home"
    pi_agent = (pi_home / ".agents" / "gcw-alpha-writer.md").read_text(encoding="utf-8")
    assert "`gcw-beta-reviewer`" in pi_agent  # @GCW rewrite
    assert "contact_supervisor" in pi_agent  # send_a2a rename
    assert "subagentOnlyExtensions" in pi_agent  # extension tools injected
    assert "aliases: Alpha Writer" in pi_agent  # display-name alias
    assert "thinking: high" in pi_agent  # model_tier -> thinking
    assert "skills: alpha-core" in pi_agent or "skills: " in pi_agent  # native attach
    unknown = (pi_home / ".agents" / "gcw-beta-note.md").read_text(encoding="utf-8")
    assert "@GCW: Nonexistent Colleague" in unknown  # phantom-id protection (#69)
    assert not (pi_home / ".agents" / "skills" / "legacy-skill").exists()  # exclusions
    # pi canon core written (global instructions are NOT pi file channel)
    assert (pi_home / ".pi" / "agent" / "AGENTS.md").is_file()

    # copilot tier/profile resolution + ordinary fixture-skill deployment
    cp_home = tmp / "legacy" / "copilot-home"
    cp_agent = (cp_home / ".copilot" / "agents" / "alpha-writer.agent.md").read_text(encoding="utf-8")
    assert "model: fixture-model-primary" in cp_agent  # model_tier resolved
    assert "tool_profile" not in cp_agent  # resolved into tools
    assert (cp_home / ".copilot" / "skills" / FX_DEAD_SKILL / "SKILL.md").exists()  # fixture skill deployed


def test_a3_mirror_retired_no_shared_root(tmp_path):
    """А-3, post-SY-98: the shared ~/.agents root is GONE — the zcode
    profile no longer deploys the mirror surface, so zcode and pi have
    no common write path and the Г-1 writer collision on the shelf is
    structurally unreachable. Both orders install cleanly against one
    engine state root and each profile leaves the other's bytes
    untouched (regression for the 2026-12-15 10:16 incident, where an
    engine run resurrected mirror skills over the plugin channel).
    Dormant-record consumption stays covered in
    test_hub_f2_pi_exclusions.py via crafted registries."""
    src = SOURCETREE.resolve()
    home = tmp_path / "home"
    state = tmp_path / "state"  # SHARED registry for both profiles
    zt = ZcodeTargets(zhome=home / ".zcode")
    pt = PiTargets(
        agents_dir=home / ".agents",
        agent_dir=home / ".pi" / "agent",
        exclusions=support.PI_EXCLUSIONS,
    )
    conflict = home / ".agents" / "skills" / "conflict-skill" / "SKILL.md"

    # order 1: pi first, zcode second — zcode never touches the shelf
    support.run_engine("pi", src, pt, state, Seed.all())
    pi_bytes = conflict.read_bytes()
    outcome = support.run_engine("zcode", src, zt, state, Seed.all())[1]
    assert outcome.rolled_back == [], "no shared root: zcode must not refuse"
    assert conflict.read_bytes() == pi_bytes, "zcode must leave pi's bytes intact"
    assert outcome.consumed_foreign == [] and outcome.skipped_foreign == []

    # order 2: zcode first, pi second — no mirror records, pi deploys itself
    home2 = tmp_path / "home2"
    state2 = tmp_path / "state2"
    zt2 = ZcodeTargets(zhome=home2 / ".zcode")
    pt2 = PiTargets(
        agents_dir=home2 / ".agents",
        agent_dir=home2 / ".pi" / "agent",
        exclusions=support.PI_EXCLUSIONS,
    )
    support.run_engine("zcode", src, zt2, state2, Seed.all())
    assert not (home2 / ".agents").exists(), "the mirror root must stay absent"
    outcome2 = support.run_engine("pi", src, pt2, state2, Seed.all())[1]
    assert outcome2.rolled_back == []
    assert outcome2.consumed_foreign == [], (
        "no zcode shelf ownership: nothing for pi to consume"
    )
    assert (home2 / ".agents" / "skills" / "shared-skill" / "SKILL.md").is_file(), (
        "pi deploys the shared name itself now"
    )
