"""Pi bridge emitter tests (issue #59).

`integrations/pi/build-bridge.py` emits agent frontmatter by string
interpolation; `parse_fm` strips the source's surrounding double quotes, so a
description containing ': ' (e.g. 'GCW: Docs Writer') used to land UNQUOTED in
the generated file — `yaml.safe_load` then rejects the whole frontmatter with
"mapping values are not allowed here" (observed on gcw-tech-writer.md:3).
These tests pin the `yaml_scalar` guard and sweep every generated agent.
"""

import importlib.util
import json
import os
import shutil
import re
import subprocess
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]

# build-bridge.py has a dash in its name — load it as a module by path.
_spec = importlib.util.spec_from_file_location(
    "build_bridge", ROOT / "integrations" / "pi" / "build-bridge.py"
)
build_bridge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_bridge)
yaml_scalar = build_bridge.yaml_scalar


@pytest.fixture(scope="session")
def pi_render(tmp_path_factory):
    """A FRESH legacy-bridge render (Ф3 form of the committed-copy sweeps).

    The generated integrations/pi/agents, skills and manifest.json are out
    of git since the decommit — sweeping the committed copies is
    impossible, and sweeping a snapshot would be weaker than sweeping what
    the bridge renders RIGHT NOW. The module instance is fresh (its own
    globals), its OUT_* constants are redirected into a temp dir (the
    release_preflight technique — the repo tree is never mutated)."""
    out = tmp_path_factory.mktemp("pi-fresh-render")
    spec = importlib.util.spec_from_file_location(
        "build_bridge_fresh", ROOT / "integrations" / "pi" / "build-bridge.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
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
    assert list(agents.glob("*.md")), "fresh render produced no agents"
    return out


def test_yaml_scalar_plain_values_pass_through():
    assert yaml_scalar("read, grep, find") == "read, grep, find"
    assert yaml_scalar("(GCW) Research orchestrator — decomposes tasks") == "(GCW) Research orchestrator — decomposes tasks"


def test_yaml_scalar_colon_space_is_quoted():
    # The exact issue #59 shape: 'GCW: Docs Writer' inside a description.
    v = "(GCW) Companion to GCW: Docs Writer (which owns the docs system)."
    out = yaml_scalar(v)
    assert out == '"' + v + '"'
    assert yaml.safe_load("k: " + out) == {"k": v}


def test_yaml_scalar_trailing_colon_is_quoted():
    v = "ends with colon:"
    out = yaml_scalar(v)
    assert out.startswith('"')
    assert yaml.safe_load("k: " + out) == {"k": v}


def test_yaml_scalar_comment_marker_is_quoted():
    v = "value with # comment"
    out = yaml_scalar(v)
    assert out.startswith('"')
    assert yaml.safe_load("k: " + out) == {"k": v}


def test_yaml_scalar_leading_indicator_is_quoted():
    for v in ("- dash-looking", "| pipe", "'single", '"double', "[flow", "{map", "#hash", "&anchor", "*alias", "@at", "!tag", "%dir", "`tick", "?question"):
        out = yaml_scalar(v)
        assert out.startswith('"'), v
        assert yaml.safe_load("k: " + out) == {"k": v}, v


def test_yaml_scalar_escapes_embedded_quotes_and_backslashes():
    v = 'path C:\\tools with "quotes" and GCW: colon'
    out = yaml_scalar(v)
    assert yaml.safe_load("k: " + out) == {"k": v}


def test_all_pi_agent_frontmatter_parses(pi_render):
    """Every generated agent frontmatter must survive yaml.safe_load.

    Pre-fix (issue #59): gcw-tech-writer.md failed with
    'mapping values are not allowed here'.
    """
    files = sorted((pi_render / "agents").glob("*.md"))
    assert len(files) >= 36, f"expected the full bridge, got {len(files)} files"
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert text.startswith("---"), f"{f.name}: missing frontmatter"
        fm = text.split("---", 2)[1]
        try:
            data = yaml.safe_load(fm)
        except yaml.YAMLError as e:
            raise AssertionError(f"{f.name}: yaml.safe_load failed: {e}") from e
        assert isinstance(data, dict), f"{f.name}: frontmatter is not a mapping"
        assert data.get("name"), f"{f.name}: missing name"


# ---------------------------------------------------------------------------
# Issue #69 — @GCW: rewrite hardening + manifest determinism
# ---------------------------------------------------------------------------

_REWRITE_REGISTRY = {
    # full-name spellings (name_to_slug shape)
    "GCW: Product Manager": "gcw-product-manager",
    "GCW: Tech Lead": "gcw-tech-lead",
    "GCW: Senior System Engineer": "gcw-senior-system-engineer",
    "GCW: Data Analyst": "gcw-data-analyst",
    "GCW: Data": "gcw-data",  # synthetic prefix collision: must NEVER win
}


class TestAtGcwRewrite:
    """_rewrite_atgcw matches the longest KNOWN agent name; unknown or
    wrapped names are left untouched instead of becoming phantom ids."""

    def test_known_bare_name_rewritten(self):
        out = build_bridge._rewrite_atgcw(
            "route to @GCW: Tech Lead for engineering",
            _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == "route to `gcw-tech-lead` for engineering"

    def test_known_full_name_after_sigil_rewritten(self):
        # "@GCW: GCW: Tech Lead" — full-name spelling directly after the sigil.
        out = build_bridge._rewrite_atgcw(
            "call @GCW: GCW: Tech Lead now",
            _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == "call `gcw-tech-lead` now"

    def test_wrapped_name_not_fragmented(self):
        # The issue #69 shape: the name wraps across source lines. The old
        # greedy regex matched the fragment "Product" (\\s* ate the newline)
        # and emitted a phantom `gcw-product` + orphaned "Manager`" residue.
        src = "prioritisation (`@GCW: Product\nManager`) owns the call"
        out = build_bridge._rewrite_atgcw(
            src, _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == src  # untouched — never a partial-name phantom

    def test_template_placeholder_line_not_swallowed(self):
        # Concierge routing template: "@GCW:" alone, next line starts "Why:".
        # The old regex ate the newline and rewrote it to `gcw-why`.
        src = "```text\n\nRoute to: @GCW:\nWhy:\nWhat to ask them:\n\n```"
        out = build_bridge._rewrite_atgcw(
            src, _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == src

    def test_unknown_name_left_untouched(self):
        # No agent "GCW: Product Analyst" exists — an unrewritten display
        # name stays readable; a wrong slug silently breaks dispatch.
        src = "dashboards — that is `@GCW: Product Analyst`"
        out = build_bridge._rewrite_atgcw(
            src, _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == src

    def test_longest_known_name_wins(self):
        out = build_bridge._rewrite_atgcw(
            "delegate to @GCW: Data Analyst (tier 2)",
            _REWRITE_REGISTRY,
            {k.split(":", 1)[1].strip(): v for k, v in _REWRITE_REGISTRY.items()},
        )
        assert out == "delegate to `gcw-data-analyst` (tier 2)"


A2A_AGENTS = ROOT / "a2a" / "agents"


def _fence_states(lines):
    """Marker-aware fence classification (mirrors lint-markdown._fence_states)."""
    states, in_block, marker = [], False, ""
    for line in lines:
        stripped = line.strip()
        if not in_block:
            if stripped.startswith("````"):
                in_block, marker = True, "````"
            elif stripped.startswith("```"):
                in_block, marker = True, "```"
        elif stripped.startswith(marker):
            in_block, marker = False, ""
        states.append(in_block)
    return states


def test_pi_agent_gcw_ids_resolve(pi_render):
    """Issue #69 acceptance guard: every backticked ``gcw-*`` id in the
    generated pi agents (outside fenced code blocks) must resolve to a real
    artifact — a pi agent file, a pi skill dir, or an a2a card.

    Pre-fix: 11 phantom occurrences (gcw-product ×5, gcw-tech ×3,
    gcw-senior ×1, gcw-senior-system ×1, gcw-senior-frontend ×1) produced by
    the greedy line-bounded @GCW regex rewriting wrapped names.
    """
    agents_dir = pi_render / "agents"
    skills_dir = pi_render / "skills"
    pat = re.compile(r"`(gcw-[a-z0-9-]+)`")
    phantoms = []
    for f in sorted(agents_dir.glob("*.md")):
        lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
        fences = _fence_states(lines)
        for i, line in enumerate(lines):
            if fences[i]:
                continue  # template/example content, not a live reference
            for m in pat.finditer(line):
                sid = m.group(1)
                resolves = (
                    (agents_dir / f"{sid}.md").is_file()
                    or (skills_dir / sid / "SKILL.md").is_file()
                    or (A2A_AGENTS / f"{sid}.json").is_file()
                )
                if not resolves:
                    phantoms.append(f"{f.name}:{i + 1}: `{sid}`")
    assert not phantoms, (
        f"Phantom gcw-* ids in generated pi agents (no agent/skill/a2a "
        f"artifact): {phantoms}"
    )


def test_manifest_consumers_sorted(pi_render):
    """Issue #69 item 1 guard: consumers arrays must be sorted so the
    manifest is filesystem-order independent (bare os.listdir order used to
    make fresh clones fail the bridge drift check on pure-ordering drift)."""
    manifest = json.loads((pi_render / "manifest.json").read_text(encoding="utf-8"))
    skills = manifest.get("skills", [])
    assert skills, "manifest has no skills entries"
    unsorted_entries = [
        s["name"] for s in skills if s.get("consumers") != sorted(s["consumers"])
    ]
    assert not unsorted_entries, f"unsorted consumers arrays: {unsorted_entries}"


# ---------------------------------------------------------------------------
# Removal cycle — install.sh ownership-diff against the previous installed.json
# ---------------------------------------------------------------------------

class TestInstallRemovalCycle:
    """install.sh must remove what IT previously installed (recorded in
    installed.json) once the entity leaves the bridge set — in a single
    install run, no manual --uninstall. Foreign files without a record and
    exclusions.txt skip-set skills are never touched."""

    @staticmethod
    def _make_bridge(root: Path) -> Path:
        """A minimal synthetic bridge dir (install.sh is SCRIPT_DIR-relative)."""
        src = root / "bridge"
        (src / "agents").mkdir(parents=True)
        (src / "skills" / "keep-skill").mkdir(parents=True)
        (src / "skills" / "keep-skill" / "SKILL.md").write_text("# keep\n", encoding="utf-8")
        (src / "skills" / "doomed-skill").mkdir()
        (src / "skills" / "doomed-skill" / "SKILL.md").write_text("# doomed\n", encoding="utf-8")
        for name in ("gcw-keeper", "gcw-doomed"):
            (src / "agents" / f"{name}.md").write_text(
                f"---\nname: {name}\ndescription: test\n---\nbody\n", encoding="utf-8"
            )
        manifest = {
            "agents": [
                {"pi_file": f"integrations/pi/agents/{n}.md"}
                for n in ("gcw-keeper", "gcw-doomed")
            ],
            "skills": [{"name": n} for n in ("keep-skill", "doomed-skill")],
        }
        (src / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (src / "exclusions.txt").write_text("# native wins\nnative-skill\n", encoding="utf-8")
        shutil.copy2(ROOT / "integrations" / "pi" / "install.sh", src / "install.sh")
        return src

    @staticmethod
    def _install(src: Path, home: Path, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(src / "install.sh"), *extra],
            env={**os.environ, "PI_AGENTS_DIR": str(home)},
            capture_output=True,
            text=True,
            check=True,
        )

    def test_install_removes_left_set_entities_and_keeps_foreign_and_excluded(self, tmp_path):
        src = self._make_bridge(tmp_path)
        home = tmp_path / "agents-home"

        # Generation 1: keeper + doomed are deployed and recorded.
        self._install(src, home)
        assert (home / "gcw-doomed.md").exists()
        assert (home / "skills" / "doomed-skill").is_dir()

        # Between installs: a foreign agent appears (no record) and an old
        # pre-exclusion deploy of native-skill exists (now in exclusions.txt).
        (home / "jtm-foreigner.md").write_text("foreign\n", encoding="utf-8")
        (home / "skills" / "native-skill").mkdir()
        (home / "skills" / "native-skill" / "SKILL.md").write_text("# native\n", encoding="utf-8")
        log = json.loads((src / "installed.json").read_text(encoding="utf-8"))
        log["skills"].append({"name": "native-skill"})
        (src / "installed.json").write_text(json.dumps(log), encoding="utf-8")

        # Generation 2: doomed agent + doomed skill leave the bridge set.
        (src / "agents" / "gcw-doomed.md").unlink()
        shutil.rmtree(src / "skills" / "doomed-skill")
        manifest = {
            "agents": [{"pi_file": "integrations/pi/agents/gcw-keeper.md"}],
            "skills": [{"name": "keep-skill"}],
        }
        (src / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = self._install(src, home).stdout

        assert not (home / "gcw-doomed.md").exists()
        assert not (home / "skills" / "doomed-skill").exists()
        assert "removed orphan agent gcw-doomed (left the GCW set)" in out
        assert "removed orphan skill doomed-skill (left the GCW set)" in out
        # Survivors: current set, foreign file, excluded skip-set skill.
        assert (home / "gcw-keeper.md").exists()
        assert (home / "skills" / "keep-skill" / "SKILL.md").exists()
        assert (home / "jtm-foreigner.md").exists()
        assert (home / "skills" / "native-skill" / "SKILL.md").exists()
        assert "native-skill" not in out
        # The fresh log lists only the current set — uninstall stays exact.
        log = json.loads((src / "installed.json").read_text(encoding="utf-8"))
        assert {a["pi_file"].split("/")[-1] for a in log["agents"]} == {"gcw-keeper.md"}
        assert {s["name"] for s in log["skills"]} == {"keep-skill"}

    def test_dry_run_reports_orphans_without_deleting(self, tmp_path):
        src = self._make_bridge(tmp_path)
        home = tmp_path / "agents-home"
        self._install(src, home)

        (src / "agents" / "gcw-doomed.md").unlink()
        manifest = {
            "agents": [{"pi_file": "integrations/pi/agents/gcw-keeper.md"}],
            "skills": [{"name": "keep-skill"}],
        }
        (src / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = self._install(src, home, "--dry-run").stdout

        assert (home / "gcw-doomed.md").exists()
        assert "[dry-run] would remove orphan agent gcw-doomed" in out
