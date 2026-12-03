"""Pi bridge translations (Ф4-S1, issue #113): the engine's own copy of the
GCW → Pi transformation library, the fresh-render oracle and the Pi canon
core block.

The transformation primitives are a VERBATIM port of
``integrations/pi/build-bridge.py:44-289`` (pure constants + regex
functions, no repo state — the copy is mechanically safe and the
dual-run byte parity gate keeps it honest). The payload does NOT carry
``integrations/`` (scripts/release/release-content.txt), so the pi
profile can no longer import the builder at module level (#113).

Two pieces intentionally stay runtime-bound to the legacy tree and are
therefore fail-closed over a payload tree:

- ``bridge_render`` — the Ф3 render oracle. It loads a FRESH instance of
  ``<source_root>/integrations/pi/build-bridge.py`` per call (a file
  load, never a package import) and runs the legacy ``main()`` as the
  INDEPENDENT second assembly implementation; porting the assembly here
  would turn the oracle into a self-comparison. Trees without the
  builder (a release payload) raise ``InstallerError(RENDER_DRIFT)`` —
  the oracle never silently passes (installer/verify.py guards the
  source-only mode from ever needing it).
- ``render_pi_canon_block`` is ported from
  ``integrations/pi/canon_core.py:44-101`` and reads the canon state
  through installer.translations (the same generated core the zcode
  installer bakes, single canon source of truth).

NOT ported (legacy-only until S4): the bridge's ``main()`` assembly
loops (they ARE the oracle), the manifest writer, ``canon_core``'s CLI,
``write_core``/``strip_core`` (the engine writes markers through
installer.markers).
"""

from __future__ import annotations

import importlib.util
import re
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import ModuleType

from installer.errors import RENDER_DRIFT, InstallerError
from installer import translations as _tr

# ── mappings (build-bridge.py:44-145) ───────────────────────────────────────
PROFILE_TO_TOOLS = {
    "orchestrator":        "read, grep, find, ls, bash, contact_supervisor, subagent",
    # Delivery senior (GCW: Task Manager): orchestrator shape (agent→subagent)
    # plus edit/write — Mode 3 dispatches assignments and Mode 1-2 write
    # tasks.yaml. Without this key the bridge emitted FALLBACK_TOOLS: no
    # subagent (dispatch dead) and no edit/write (store writes dead), while
    # the pre-promotion worker-executor mapping even had edit/write (review F1).
    "task-orchestrator":   "read, grep, find, ls, bash, edit, write, subagent, contact_supervisor",
    "implementer":         "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "implementer-backend": "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "worker-implementer":  "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "worker-executor":     "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "worker-readonly":     "read, grep, find, ls, bash, contact_supervisor",
    "worker-research":     "read, grep, find, ls, bash, web_search, fetch_content, contact_supervisor",
    # Read-only reviewer worker (user-advocate): subagent for vision-analyst
    # image delegation, web_search/fetch_content for the live-URL path;
    # no edit/write/bash — findings only, never mutates.
    "worker-reviewer":    "read, grep, find, ls, web_search, fetch_content, subagent, contact_supervisor",
    # Dispatch-only worker (target-user-group «Целевая группа пользователей»): subagent for
    # the per-profile user-advocate dispatch; no web_search/fetch_content
    # (briefs arrive as packs; the live-URL fetch is user-advocate's own
    # worker-reviewer mapping), no edit/write/bash — read-only panel
    # synthesis, never mutates.
    "worker-orchestrator": "read, grep, find, ls, subagent, contact_supervisor",
    "worker-writer":       "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "writer":              "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "reviewer":            "read, grep, find, ls, bash, contact_supervisor",
    "dba":                 "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "qa":                  "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "devops":              "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "security-auditor":   "read, grep, find, ls, bash, contact_supervisor",
    "data-analyst":       "read, grep, find, ls, bash, edit, write, contact_supervisor",
    "model-curator":      "read, grep, find, ls, bash, edit, write, contact_supervisor",
    # Design senior (GCW: UI/UX Designer): no bash — its denials are by design
    # (spec/finding work, never builds/tests); edit/write for specs and
    # subagent for vision-analyst screenshot delegation.
    "designer":           "read, grep, find, ls, edit, write, subagent, contact_supervisor",
    # Design-team coordinator (GCW: Design Studio): the designer twin's shape
    # minus edit/write — dispatch/briefing only, never authors specs or code
    # (review fix P2-2, 2026-10-01). Without this key the bridge fell back to
    # FALLBACK_TOOLS, which re-granted `bash` on every regen.
    "design-studio":      "read, grep, find, ls, subagent, contact_supervisor",
}
FALLBACK_TOOLS = "read, grep, find, ls, bash, contact_supervisor"

# Pi extension-provided tools (issue #51). Key: extension id exactly as it
# must appear in Pi's `subagentOnlyExtensions`. Value: ordered tool names the
# extension provides. Every extension's tools are injected into every agent's
# tools allowlist right after `bash` (present in all profiles), and the owning
# extension id is emitted as `subagentOnlyExtensions`. Without that field the
# extension's tools are ambient-only: foreground Pi children fail to see them
# and calls die with "tool not found" (incident 2026-09-05, memory-store
# records 923ce44f / 168b2de5).
EXTENSION_TOOLS = {
    "npm:context-mode": [
        "ctx_execute", "ctx_execute_file", "ctx_batch_execute",
        "ctx_search", "ctx_index", "ctx_fetch_and_index", "ctx_stats",
    ],
}
TIER_TO_THINKING = {
    "flagship": "high", "flagship-reasoning": "high", "strong-coding": "high",
    "strong-writing": "medium", "strong": "medium", "fast": "low", "cheap": "low",
}

# pi-native-canon wave (2026-10-31): session-lifecycle + feedback disciplines
# attached natively BEYOND the owning plugin. pi-subagents scopes skills per
# agent (`skills:` frontmatter; `inheritSkills` stays false), and the bridge
# only attaches a plugin's own skills — so orchestrators whose contracts say
# "Apply skill session-bootstrap" could not see the skill even though the
# file mirrors sit in integrations/pi/skills/ (and install to
# ~/.agents/skills/, Pi's native discovery path). The Copilot/zcode profile
# deploys these globally; Pi must attach them explicitly.
#
# The four session skills are the always-on session-lifecycle set
# (bootstrap / resume / refresh / checkpoint format — canon instruction
# `session-lifecycle`, CR-029, CR-040); `specialist-feedback` is the
# wave-closure feedback discipline every orchestrator applies. `handoff-format`
# stays plugin-local (session-operator carries it); the retired memory-bridge
# skill's contract lives in the Vesma pack now (`vesma integration setup`).
SESSION_SKILLS = (
    "session-bootstrap",
    "session-resume",
    "session-refresh",
    "checkpoint-format",
)
FEEDBACK_SKILLS = ("specialist-feedback",)
SKILL_EXTRA_CONSUMERS = {
    "gcw-tech-lead": (*SESSION_SKILLS, *FEEDBACK_SKILLS),
    "gcw-chief-of-staff": (*SESSION_SKILLS, *FEEDBACK_SKILLS),
    "gcw-task-manager": SESSION_SKILLS,
    "gcw-agent-architect": FEEDBACK_SKILLS,
}


# ── transformation primitives (build-bridge.py:187-289) ─────────────────────


def parse_fm(content: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n", content, re.S)
    if not m:
        return {}, content
    fields: dict = {}
    for line in m.group(1).splitlines():
        mm = re.match(r'^(\w[\w-]*)\s*:\s*(.*)$', line)
        if mm:
            v = mm.group(2).strip()
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1]
            fields[mm.group(1)] = v
    return fields, content[m.end():]


def slugify(name: str) -> str:
    s = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    s = re.sub(r'^gcw-', '', s)
    return ("gcw-" + s) if s else s


# Leading characters that make a plain YAML scalar parse as an indicator
# (block/flow markers, comments, anchors, aliases, quotes...).
_UNSAFE_LEAD = set("-?[]{}#&*!|>'\"%@" + "`")


def yaml_scalar(value: str) -> str:
    """Emit `value` as a single-line YAML scalar (issue #59).

    The plain form is kept when it round-trips; values YAML would misparse
    are emitted double-quoted with backslash/quote escaping:
    - a ':' followed by whitespace or end-of-line — e.g. a description
      containing 'GCW: Docs Writer' — previously emitted unquoted, which
      made `yaml.safe_load` reject the whole frontmatter with
      "mapping values are not allowed here";
    - a comment marker ('#' after whitespace, or leading);
    - a leading indicator character;
    - leading/trailing whitespace.
    Over-quoting is harmless (a double-quoted scalar still reads back as
    the same string), so the checks err on the quote side.
    """
    if (
        re.search(r":(\s|$)", value)
        or re.search(r"\s#", value)
        or value.startswith("#")
        or value[:1] in _UNSAFE_LEAD
        or value != value.strip()
    ):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def apply_extension_tools(tools_str: str) -> tuple[str, list[str]]:
    """Inject EXTENSION_TOOLS blocks into a tools string.

    Returns (new tools string, extension ids whose tools were injected).
    Each extension's tools are inserted as a contiguous block immediately
    after `bash` (appended at the end when `bash` is absent), skipping
    tools already present so re-runs are idempotent.
    """
    tools = [t.strip() for t in tools_str.split(",") if t.strip()]
    ext_ids: list[str] = []
    for ext_id, ext_tools in EXTENSION_TOOLS.items():
        if all(t in tools for t in ext_tools):
            # Short-circuit: already present. NOTE — this also skips emitting
            # the extension id, so a HAND-EDITED Pi agent that already lists
            # all extension tools but lacks `subagentOnlyExtensions` will not
            # get the field re-emitted on regen. Generated files never hit
            # this (source profiles carry no ctx_* tools), and hand-editing
            # generated Pi agents is forbidden by the `agent-authoring` skill
            # (extend EXTENSION_TOOLS here instead) — so the hole is empty.
            continue
        anchor = tools.index("bash") + 1 if "bash" in tools else len(tools)
        tools[anchor:anchor] = [t for t in ext_tools if t not in tools]
        ext_ids.append(ext_id)
    return ", ".join(tools), ext_ids


def _rewrite_atgcw(body: str, name_to_slug: dict, short_to_slug: dict) -> str:
    """Rewrite ``@GCW: <Name>`` references to backticked pi slugs.

    Issue #69: match the longest KNOWN agent name, never a greedy character
    class. The old pattern ``@GCW:\\s*([A-Za-z][\\w &/\\-]+)`` was line-bounded
    and greedy: a source name wrapped across lines ("@GCW: Product\\nManager`")
    matched the fragment "Product" (the ``\\s*`` ate the newline) and emitted a
    PHANTOM id (``gcw-product``) that resolves to no real agent; it even
    rewrote template text ("Route to: @GCW:\\nWhy:" -> ``gcw-why``). The
    alternation is built from the pass-1 name registry (full "GCW: X" and
    bare "X" spellings, longest first so "Senior System Engineer" wins over
    "Senior"), and an ``@GCW:`` reference to an unknown name is left
    UNTOUCHED rather than rewritten into a dead id — an unrewritten display
    name stays readable, a wrong slug silently breaks dispatch.
    """
    known = sorted({*name_to_slug, *short_to_slug}, key=len, reverse=True)
    pat = re.compile(r"@GCW:[ \t]*(" + "|".join(re.escape(n) for n in known) + ")")

    def _sub(m: "re.Match[str]") -> str:
        raw = m.group(1)
        return '`' + (name_to_slug.get(raw)
                      or short_to_slug.get(raw)
                      or slugify(raw)) + '`'

    return pat.sub(_sub, body)


# ── the fresh-render oracle (was installer/profiles/_legacy.py:bridge_render)


def _load_hyphenated(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bridge_render(source_root: Path) -> dict[tuple[str, str, str], bytes]:
    """Fresh legacy-bridge render over ``source_root`` — the Ф3 oracle.

    Since the Ф3 decommit the repo no longer carries the bridge's generated
    output (integrations/pi/agents|skills/manifest.json), so every consumer
    that used to compare against the committed copies must generate FRESH
    bytes instead: the VG-09' render oracle (installer/verify.py), the
    release-train mirror gate (scripts/release_preflight.py) and the
    render-parity check (scripts/pi_render_check.py) all render through
    this helper.

    Independence contract: a FRESH module instance of
    ``<source_root>/integrations/pi/build-bridge.py`` is loaded per call —
    never a shared instance whose globals a patch may have re-pointed.
    Its OUT_* / MANIFEST constants are redirected into a temp dir (the
    release_preflight technique — the repo tree is never mutated) and
    ``main()`` runs the complete legacy pipeline (pass 1 name registry,
    pass 2 agent assembly, pass 3 skill mirroring). The engine imports
    only the bridge's TRANSFORM primitives (ported above); main()'s
    assembly loops are the independent second implementation, which is
    exactly what the byte comparison below must keep honest.

    Returns ``{(kind, name, rel): bytes}`` where kind is ``"agent"`` (rel
    ``""``) or ``"skill"`` (rel = file path inside the skill dir). Raises
    ``InstallerError(RENDER_DRIFT)`` when the builder is missing or the
    build fails — the oracle fails closed, never silently passes.
    """
    bridge = Path(source_root) / "integrations" / "pi" / "build-bridge.py"
    if not bridge.is_file():
        raise InstallerError(
            RENDER_DRIFT,
            f"pi render oracle: builder not found ({bridge}) — fail closed "
            "(the Ф3 oracle renders fresh bytes, it never guesses)",
        )
    import tempfile

    with tempfile.TemporaryDirectory(prefix="gcw-bridge-render-") as td:
        out = Path(td)
        try:
            mod = _load_hyphenated(bridge, "gcw_pi_bridge_oracle")
            mod.OUT_AGENTS = str(out / "agents")
            mod.OUT_SKILLS = str(out / "skills")
            mod.MANIFEST = str(out / "manifest.json")
            buf = StringIO()
            with redirect_stdout(buf):
                rc = mod.main() or 0
        except SystemExit as e:  # the builder's own loud build errors
            raise InstallerError(
                RENDER_DRIFT, f"pi render oracle: bridge build failed: {e}"
            ) from e
        except Exception as e:
            raise InstallerError(
                RENDER_DRIFT,
                f"pi render oracle: bridge build crashed: {type(e).__name__}: {e}",
            ) from e
        if rc != 0:
            raise InstallerError(
                RENDER_DRIFT, f"pi render oracle: bridge builder exited {rc}"
            )
        rendered: dict[tuple[str, str, str], bytes] = {}
        agents_dir = out / "agents"
        if agents_dir.is_dir():
            for f in sorted(agents_dir.glob("*.md")):
                rendered[("agent", f.name, "")] = f.read_bytes()
        skills_dir = out / "skills"
        if skills_dir.is_dir():
            for d in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
                for f in sorted(d.rglob("*")):
                    if f.is_file():
                        rendered[("skill", d.name, f.relative_to(d).as_posix())] = (
                            f.read_bytes()
                        )
        if not rendered:
            raise InstallerError(
                RENDER_DRIFT,
                "pi render oracle: the bridge produced no agents and no skills "
                "— a silently empty oracle is a coverage hole, failing closed",
            )
        return rendered


# ── the Pi canon core block (canon_core.py:44-101) ──────────────────────────


def _pi_index_rows() -> str:
    """Instruction-canon index rows pointing at the CANONICAL repo files.

    The zcode core points at the deployed ~/.zcode/gcw/instructions copies;
    a Pi session has no such deploy, so rows reference the source of truth
    in the canonical repo instead.
    """
    rows = []
    for src in sorted(_tr.INSTRUCTIONS_SRC.glob("*.instructions.md")):
        stem = src.name[: -len(".instructions.md")]
        when = _tr.CANON_INDEX.get(stem)
        if not when:
            scalars, _, _ = _tr.split_frontmatter(src.read_text(encoding="utf-8"))
            when = _tr.unquote(scalars.get("description", "")).strip() or "as needed"
            when = re.sub(r"\s+", " ", when)
        rel = src.relative_to(_tr.REPO_ROOT).as_posix()
        rows.append(f"| `{_tr.repo_display()}/{rel}` | {when} |")
    return "\n".join(rows)


def render_pi_canon_block() -> str:
    """Render the marker-bounded Pi canon-core block (fail-closed digest).

    The same generated core the zcode installer bakes into
    ~/.zcode/AGENTS.md, written into Pi's global instructions file (the
    agent directory's AGENTS.md). The dirty-registry and sha256 guards
    run at engine index time — this renderer is the pure block assembly
    (canon_core.py:64-101 verbatim, canon state via installer.translations).
    """
    return f"""{_tr.MARKER_BEGIN}

# GCW — General Coding Workflow canon core for Pi

Generated by GCW `integrations/pi/canon_core.py` — the same generated core
the zcode installer deploys into ~/.zcode/AGENTS.md. Canonical repo:
{_tr.repo_display()}. The rules below are the always-on core distilled
from the canon registry. Content between the markers is regenerated on every
install — never edit it by hand; on conflict the registry record wins.

## Always-on canon core — generated from the canon registry

The canonical store of process rules is
`{_tr.repo_display()}/{_tr.CANON_REGISTRY_REL}`. This list is GENERATED
from the registry records marked `Always-on: true` (text = each record's
Distillation). Edit the registry via the CR-045 pipeline, then re-run
`make pi-install` — never edit this list by hand.

{_tr.canon_digest()}

## Instruction canon index — read on demand

| Read | When |
|---|---|
{_pi_index_rows()}

## Pi adapter

- GCW agents are Pi subagents installed in `~/.agents/` as `gcw-*`; delegate
  via the `subagent` tool. Generated agents set `inheritGlobalContext: true`,
  so this canon core reaches every GCW child session.
- GCW skills are installed as Pi skills in `~/.agents/skills/<name>/`; each
  agent lists the skills it owns in its `skills:` frontmatter.
- `@GCW: X` in any GCW body means: delegate to Pi subagent `gcw-x`.

{_tr.MARKER_END}"""
