"""Smoke tests for the GCW plugins.

These run against the real repository artefacts (not the temp_repo fixture) and assert:
- Each plugin's plugin.json parses as JSON.
- Every referenced skill exists nested under the plugin.
- Every referenced agent exists nested under the plugin.
- Worker agents (non-orchestrator) declare `user-invocable: false`.
- Shared skills stay byte-identical between canonical, plugin, and pi copies.
"""

import re
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = ROOT / "plugins"
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import manage_customizations as mc  # noqa: E402

GCW_PLUGINS = sorted(p.name for p in PLUGINS_DIR.iterdir() if p.is_dir())

CANONICAL_DIR = ROOT / "skills-canonical"

# Worker agents (must have user-invocable: false). Keyed by plugin directory name.
# Anything not listed here is treated as a user-invocable orchestrator.
# Refreshed from plugins/*/agents/*.agent.md frontmatter (issue #57): the old table
# predated the #49-era worker renames/removals and listed 6 non-existent files.
# The reverse assertion at the bottom of test_plugin_worker_agents_are_not_user_invocable
# now fails if this table drifts from the actual user-invocable flags again.
WORKER_AGENTS = {
    "gcw-code-review": [
        "cr-refactorer",
        "cr-specialist-reviewer",
    ],
    "gcw-cascade": [
        "cascade-code",
        "cascade-design",
        "cascade-docs",
        "cascade-quality",
        "cascade-security",
    ],
    "gcw-engineering": [
        "c-developer",
        "cpp-developer",
        "csharp-developer",
        "fullstack-integrator",
        "go-developer",
        "java-developer",
        "python-developer",
        "rust-developer",
        "vision-analyst",
    ],
    "gcw-frontend": [
        "kotlin-developer",
        "swift-developer",
        "ts-developer",
    ],
    "gcw-product": [
        "data-analyst",
        "target-user-group",
        "user-advocate",
    ],
    "gcw-research": [
        "research-web-scout",
        "research-fact-checker",
        "research-summarizer",
        "research-analyzer",
    ],
    "gcw-session": [
        "session-operator",
    ],
    "gcw-troubleshoot": [
        "ts-hypothesis-generator",
        "ts-hypothesis-verifier",
        "ts-repro-tester",
        "ts-observability-correlator",
    ],
}


def _read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            k, _, v = line.partition(":")
            out[k.strip()] = v.strip()
    return out


@pytest.mark.parametrize("plugin", GCW_PLUGINS)
def test_plugin_manifest_references_resolve(plugin):
    plugin_dir = PLUGINS_DIR / plugin
    manifest, kind, _ = mc._load_plugin_manifest(plugin_dir)

    assert manifest["name"] == plugin, f"{kind} name '{manifest['name']}' must match dir '{plugin}'"
    assert "version" in manifest

    for skill_name in manifest.get("skills", []):
        assert mc._resolve_skill_source(plugin_dir, skill_name) is not None, (
            f"{plugin}: missing skill {skill_name}"
        )

    for agent_name in manifest.get("agents", []):
        assert mc._resolve_agent_source(plugin_dir, agent_name) is not None, (
            f"{plugin}: missing agent {agent_name}"
        )


@pytest.mark.parametrize("plugin", GCW_PLUGINS)
def test_plugin_worker_agents_are_not_user_invocable(plugin):
    plugin_dir = PLUGINS_DIR / plugin
    workers = WORKER_AGENTS.get(plugin, [])
    for agent_name in workers:
        agent_md = mc._resolve_agent_source(plugin_dir, agent_name)
        assert agent_md is not None, f"{plugin}/{agent_name}: missing"
        fm = _read_frontmatter(agent_md)
        ui = fm.get("user-invocable", "").lower()
        assert ui == "false", (
            f"{plugin}/{agent_name}: worker must declare 'user-invocable: false', got {ui!r}"
        )
    # Reverse guard (issue #57): every agent that actually declares
    # user-invocable: false must be listed in WORKER_AGENTS, so the table
    # cannot go stale again (it did once: 6 phantom entries, 7 missed workers).
    actual_workers = []
    for agent_md in sorted(plugin_dir.glob("agents/*.agent.md")):
        fm = _read_frontmatter(agent_md)
        if fm.get("user-invocable", "").lower() == "false":
            actual_workers.append(agent_md.stem.removesuffix(".agent"))
    assert sorted(workers) == actual_workers, (
        f"{plugin}: WORKER_AGENTS drifted from actual agents "
        f"(table={sorted(workers)}, actual={actual_workers}) — refresh the table"
    )


# Twin-consistency gate for shared skills (issue #73).
#
# `git-workflow-detailed` ships in 4 byte-identical copies: the canonical
# source plus the three plugin copies (synced by scripts/sync_shared_skills.py,
# gated by `make verify`). The pi bridge copy used to be part of this table
# too, gated by `make pi-verify` — since the Ф3 decommit the generated
# integrations/pi copies are out of git, and pi-side byte parity is pinned
# by the render oracle instead (`make pi-render-check` /
# scripts/pi_render_check.py: fresh legacy bridge render == engine render).
# `make verify` compares canonical vs plugins but has no cross-plugin
# transitive view — this test is the one gate that compares ALL remaining
# copies in one place, so a hand-edit to any single twin fails CI here even
# when the make-level gate happens to be green (e.g. a plugin copy edited
# together with skills-canonical/).
#
# Extend TWINNED_SKILLS when another skill grows a third copy: key is the
# skill name, value lists every byte-identical location relative to ROOT.
TWINNED_SKILLS = {
    "a11y-audit": [
        "skills-canonical/a11y-audit.SKILL.md",
        "plugins/gcw-engineering/skills/a11y-audit/SKILL.md",
        "plugins/gcw-frontend/skills/a11y-audit/SKILL.md",
        "plugins/gcw-core/skills/a11y-audit/SKILL.md",
    ],
    "clarifying-questions": [
        "skills-canonical/clarifying-questions.SKILL.md",
        "plugins/gcw-research/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-product/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-engineering/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-frontend/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-qa/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-ops/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-security/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-techwriter/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-model-ops/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-concierge/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-agent-architect/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-gitops/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-design/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-ml/skills/clarifying-questions/SKILL.md",
        "plugins/gcw-core/skills/clarifying-questions/SKILL.md",
    ],
    "clean-architecture-rules": [
        "skills-canonical/clean-architecture-rules.SKILL.md",
        "plugins/gcw-code-review/skills/clean-architecture-rules/SKILL.md",
        "plugins/gcw-engineering/skills/clean-architecture-rules/SKILL.md",
        "plugins/gcw-core/skills/clean-architecture-rules/SKILL.md",
    ],
    "competency-matrix": [
        "skills-canonical/competency-matrix.SKILL.md",
        "plugins/gcw-docs/skills/competency-matrix/SKILL.md",
        "plugins/gcw-executor/skills/competency-matrix/SKILL.md",
        "plugins/gcw-research/skills/competency-matrix/SKILL.md",
        "plugins/gcw-code-review/skills/competency-matrix/SKILL.md",
        "plugins/gcw-troubleshoot/skills/competency-matrix/SKILL.md",
        "plugins/gcw-session/skills/competency-matrix/SKILL.md",
        "plugins/gcw-product/skills/competency-matrix/SKILL.md",
        "plugins/gcw-engineering/skills/competency-matrix/SKILL.md",
        "plugins/gcw-frontend/skills/competency-matrix/SKILL.md",
        "plugins/gcw-qa/skills/competency-matrix/SKILL.md",
        "plugins/gcw-ops/skills/competency-matrix/SKILL.md",
        "plugins/gcw-security/skills/competency-matrix/SKILL.md",
        "plugins/gcw-techwriter/skills/competency-matrix/SKILL.md",
        "plugins/gcw-model-ops/skills/competency-matrix/SKILL.md",
        "plugins/gcw-concierge/skills/competency-matrix/SKILL.md",
        "plugins/gcw-agent-architect/skills/competency-matrix/SKILL.md",
        "plugins/gcw-gitops/skills/competency-matrix/SKILL.md",
        "plugins/gcw-design/skills/competency-matrix/SKILL.md",
        "plugins/gcw-ml/skills/competency-matrix/SKILL.md",
        "plugins/gcw-core/skills/competency-matrix/SKILL.md",
    ],
    "dev-self-check": [
        "skills-canonical/dev-self-check.SKILL.md",
        "plugins/gcw-engineering/skills/dev-self-check/SKILL.md",
        "plugins/gcw-frontend/skills/dev-self-check/SKILL.md",
    ],
    "diagram-authoring": [
        "skills-canonical/diagram-authoring.SKILL.md",
        "plugins/gcw-docs/skills/diagram-authoring/SKILL.md",
        "plugins/gcw-techwriter/skills/diagram-authoring/SKILL.md",
        "plugins/gcw-core/skills/diagram-authoring/SKILL.md",
    ],
    "docs-style-guide": [
        "skills-canonical/docs-style-guide.SKILL.md",
        "plugins/gcw-docs/skills/docs-style-guide/SKILL.md",
        "plugins/gcw-techwriter/skills/docs-style-guide/SKILL.md",
        "plugins/gcw-core/skills/docs-style-guide/SKILL.md",
    ],
    "feedback-report": [
        "skills-canonical/feedback-report.SKILL.md",
        "plugins/gcw-docs/skills/feedback-report/SKILL.md",
        "plugins/gcw-executor/skills/feedback-report/SKILL.md",
        "plugins/gcw-product/skills/feedback-report/SKILL.md",
        "plugins/gcw-engineering/skills/feedback-report/SKILL.md",
        "plugins/gcw-frontend/skills/feedback-report/SKILL.md",
        "plugins/gcw-qa/skills/feedback-report/SKILL.md",
        "plugins/gcw-ops/skills/feedback-report/SKILL.md",
        "plugins/gcw-security/skills/feedback-report/SKILL.md",
        "plugins/gcw-techwriter/skills/feedback-report/SKILL.md",
        "plugins/gcw-model-ops/skills/feedback-report/SKILL.md",
        "plugins/gcw-concierge/skills/feedback-report/SKILL.md",
        "plugins/gcw-agent-architect/skills/feedback-report/SKILL.md",
        "plugins/gcw-gitops/skills/feedback-report/SKILL.md",
        "plugins/gcw-design/skills/feedback-report/SKILL.md",
        "plugins/gcw-ml/skills/feedback-report/SKILL.md",
        "plugins/gcw-core/skills/feedback-report/SKILL.md",
    ],
    "frontend-designer": [
        "skills-canonical/frontend-designer.SKILL.md",
        "plugins/gcw-docs/skills/frontend-designer/SKILL.md",
        "plugins/gcw-frontend/skills/frontend-designer/SKILL.md",
        "plugins/gcw-core/skills/frontend-designer/SKILL.md",
    ],
    "gcw-scope-discipline": [
        "skills-canonical/gcw-scope-discipline.SKILL.md",
        "plugins/gcw-docs/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-product/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-engineering/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-frontend/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-qa/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-ops/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-security/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-techwriter/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-model-ops/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-concierge/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-agent-architect/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-gitops/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-design/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-ml/skills/gcw-scope-discipline/SKILL.md",
        "plugins/gcw-core/skills/gcw-scope-discipline/SKILL.md",
    ],
    "gcw-senior-charter": [
        "skills-canonical/gcw-senior-charter.SKILL.md",
        "plugins/gcw-docs/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-product/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-engineering/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-frontend/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-qa/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-ops/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-security/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-techwriter/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-model-ops/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-concierge/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-agent-architect/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-gitops/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-design/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-ml/skills/gcw-senior-charter/SKILL.md",
        "plugins/gcw-core/skills/gcw-senior-charter/SKILL.md",
    ],
    "gcw-team-directory": [
        "skills-canonical/gcw-team-directory.SKILL.md",
        "plugins/gcw-product/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-engineering/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-frontend/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-qa/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-ops/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-security/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-techwriter/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-model-ops/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-concierge/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-agent-architect/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-gitops/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-design/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-ml/skills/gcw-team-directory/SKILL.md",
        "plugins/gcw-core/skills/gcw-team-directory/SKILL.md",
    ],
    "gcw-tool-profiles": [
        "skills-canonical/gcw-tool-profiles.SKILL.md",
        "plugins/gcw-product/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-engineering/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-frontend/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-qa/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-ops/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-security/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-techwriter/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-model-ops/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-concierge/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-agent-architect/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-gitops/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-design/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-ml/skills/gcw-tool-profiles/SKILL.md",
        "plugins/gcw-core/skills/gcw-tool-profiles/SKILL.md",
    ],
    "git-workflow-detailed": [
        "skills-canonical/git-workflow-detailed.SKILL.md",
        "plugins/gcw-ops/skills/git-workflow-detailed/SKILL.md",
        "plugins/gcw-gitops/skills/git-workflow-detailed/SKILL.md",
        "plugins/gcw-core/skills/git-workflow-detailed/SKILL.md",
    ],
    "markdown-authoring": [
        "skills-canonical/markdown-authoring.SKILL.md",
        "plugins/gcw-docs/skills/markdown-authoring/SKILL.md",
        "plugins/gcw-techwriter/skills/markdown-authoring/SKILL.md",
        "plugins/gcw-core/skills/markdown-authoring/SKILL.md",
    ],
    "model-routing": [
        "skills-canonical/model-routing.SKILL.md",
        "plugins/gcw-executor/skills/model-routing/SKILL.md",
        "plugins/gcw-research/skills/model-routing/SKILL.md",
        "plugins/gcw-code-review/skills/model-routing/SKILL.md",
        "plugins/gcw-troubleshoot/skills/model-routing/SKILL.md",
        "plugins/gcw-product/skills/model-routing/SKILL.md",
        "plugins/gcw-engineering/skills/model-routing/SKILL.md",
        "plugins/gcw-frontend/skills/model-routing/SKILL.md",
        "plugins/gcw-qa/skills/model-routing/SKILL.md",
        "plugins/gcw-ops/skills/model-routing/SKILL.md",
        "plugins/gcw-security/skills/model-routing/SKILL.md",
        "plugins/gcw-techwriter/skills/model-routing/SKILL.md",
        "plugins/gcw-model-ops/skills/model-routing/SKILL.md",
        "plugins/gcw-concierge/skills/model-routing/SKILL.md",
        "plugins/gcw-agent-architect/skills/model-routing/SKILL.md",
        "plugins/gcw-gitops/skills/model-routing/SKILL.md",
        "plugins/gcw-design/skills/model-routing/SKILL.md",
        "plugins/gcw-ml/skills/model-routing/SKILL.md",
        "plugins/gcw-core/skills/model-routing/SKILL.md",
    ],
    "observability-correlation": [
        "skills-canonical/observability-correlation.SKILL.md",
        "plugins/gcw-ops/skills/observability-correlation/SKILL.md",
        "plugins/gcw-troubleshoot/skills/observability-correlation/SKILL.md",
        "plugins/gcw-core/skills/observability-correlation/SKILL.md",
    ],
    "response-style-examples": [
        "skills-canonical/response-style-examples.SKILL.md",
        "plugins/gcw-concierge/skills/response-style-examples/SKILL.md",
    ],
    "self-verify-before-report": [
        "skills-canonical/self-verify-before-report.SKILL.md",
        "plugins/gcw-docs/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-executor/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-product/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-engineering/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-frontend/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-qa/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-ops/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-security/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-techwriter/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-model-ops/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-concierge/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-agent-architect/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-gitops/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-design/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-ml/skills/self-verify-before-report/SKILL.md",
        "plugins/gcw-core/skills/self-verify-before-report/SKILL.md",
    ],
    "shadow-sync": [
        "skills-canonical/shadow-sync.SKILL.md",
        "plugins/gcw-docs/skills/shadow-sync/SKILL.md",
        "plugins/gcw-product/skills/shadow-sync/SKILL.md",
        "plugins/gcw-engineering/skills/shadow-sync/SKILL.md",
        "plugins/gcw-frontend/skills/shadow-sync/SKILL.md",
        "plugins/gcw-qa/skills/shadow-sync/SKILL.md",
        "plugins/gcw-ops/skills/shadow-sync/SKILL.md",
        "plugins/gcw-security/skills/shadow-sync/SKILL.md",
        "plugins/gcw-techwriter/skills/shadow-sync/SKILL.md",
        "plugins/gcw-agent-architect/skills/shadow-sync/SKILL.md",
        "plugins/gcw-gitops/skills/shadow-sync/SKILL.md",
        "plugins/gcw-design/skills/shadow-sync/SKILL.md",
        "plugins/gcw-core/skills/shadow-sync/SKILL.md",
    ],
    "silent-failure-hunt": [
        "skills-canonical/silent-failure-hunt.SKILL.md",
        "plugins/gcw-code-review/skills/silent-failure-hunt/SKILL.md",
        "plugins/gcw-troubleshoot/skills/silent-failure-hunt/SKILL.md",
        "plugins/gcw-core/skills/silent-failure-hunt/SKILL.md",
    ],
    "spec-mining": [
        "skills-canonical/spec-mining.SKILL.md",
        "plugins/gcw-engineering/skills/spec-mining/SKILL.md",
        "plugins/gcw-docs/skills/spec-mining/SKILL.md",
        "plugins/gcw-core/skills/spec-mining/SKILL.md",
    ],
    "team-workflow-protocol": [
        "skills-canonical/team-workflow-protocol.SKILL.md",
        "plugins/gcw-docs/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-executor/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-research/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-code-review/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-troubleshoot/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-session/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-product/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-engineering/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-frontend/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-qa/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-ops/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-security/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-techwriter/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-model-ops/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-concierge/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-agent-architect/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-gitops/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-design/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-ml/skills/team-workflow-protocol/SKILL.md",
        "plugins/gcw-core/skills/team-workflow-protocol/SKILL.md",
    ],
    "test-integrity": [
        "skills-canonical/test-integrity.SKILL.md",
        "plugins/gcw-code-review/skills/test-integrity/SKILL.md",
        "plugins/gcw-engineering/skills/test-integrity/SKILL.md",
        "plugins/gcw-frontend/skills/test-integrity/SKILL.md",
        "plugins/gcw-qa/skills/test-integrity/SKILL.md",
    ],
    "terminal-safety-examples": [
        "skills-canonical/terminal-safety-examples.SKILL.md",
        "plugins/gcw-concierge/skills/terminal-safety-examples/SKILL.md",
    ],
    "user-profile": [
        "skills-canonical/user-profile.SKILL.md",
        "plugins/gcw-product/skills/user-profile/SKILL.md",
    ],
}


@pytest.mark.parametrize("skill_name", sorted(TWINNED_SKILLS))
def test_shared_skill_twins_are_byte_identical(skill_name):
    paths = [ROOT / rel for rel in TWINNED_SKILLS[skill_name]]
    for p in paths:
        assert p.is_file(), f"{skill_name}: missing twin copy at {p.relative_to(ROOT)}"
    contents = {rel: (ROOT / rel).read_bytes() for rel in TWINNED_SKILLS[skill_name]}
    ref_rel, ref = next(iter(contents.items()))
    divergent = [rel for rel, data in contents.items() if data != ref]
    assert not divergent, (
        f"{skill_name}: byte-identity broken — {', '.join(divergent)} "
        f"diverges from {ref_rel}. Edit skills-canonical/ only, then run "
        f"`make sync-shared-skills` (see skills-canonical/README.md "
        f"'How to edit a shared skill')."
    )


def test_twinned_table_lists_every_plugin_copy_of_shared_skills():
    """The hand table must not lag behind the tree.

    For every skill in `SHARED_SKILLS` the table names the canonical file
    and exactly the plugin copies on disk; a shared skill carried by two
    or more plugins must be in the table at all ([ORG-v2]/S2, 2026-12-10:
    the completeness check found the gcw-ml legs and the gcw-core legs
    missing — a leg missing from the table escapes the cross-copy
    comparison above). Hub copies are left out on purpose — carrier ->
    hub parity is the hub builder's own gate in `make verify`.
    """
    import sync_shared_skills as sss

    assert set(TWINNED_SKILLS) <= set(sss.SHARED_SKILLS), (
        "TWINNED_SKILLS names skills that are no longer shared: "
        f"{sorted(set(TWINNED_SKILLS) - set(sss.SHARED_SKILLS))}"
    )
    for name in sorted(sss.SHARED_SKILLS):
        on_disk = sorted(
            p.relative_to(ROOT).as_posix()
            for p in PLUGINS_DIR.glob(f"*/skills/{name}/SKILL.md")
        )
        if name not in TWINNED_SKILLS:
            assert len(on_disk) < 2, (
                f"{name}: carried by {len(on_disk)} plugins but missing from TWINNED_SKILLS"
            )
            continue
        assert TWINNED_SKILLS[name][0] == f"skills-canonical/{name}.SKILL.md", name
        listed = sorted(r for r in TWINNED_SKILLS[name] if r.startswith("plugins/"))
        assert on_disk == listed, (
            f"{name}: TWINNED_SKILLS drifted from the tree — "
            f"missing={sorted(set(on_disk) - set(listed))}, "
            f"stale={sorted(set(listed) - set(on_disk))}"
        )
