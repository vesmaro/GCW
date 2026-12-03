#!/usr/bin/env python3
"""GCW → Pi bridge — transformation library + render oracle (since Ф3).

Reads the GCW Copilot plugins (plugins/*, skills-canonical/*) and renders
Pi-format subagent agents + Pi skills + a manifest describing them.

Role since the Ф3 decommit (hub-architecture, design §8): this module is
NO LONGER a standalone generator whose output is committed — the generated
integrations/pi/agents, integrations/pi/skills and manifest.json were
removed from git, and the engine's pi profile generates at the install
step from the source (installer/profiles/pi.py, which imports THIS
module's translations verbatim as `bb`). `main()` survives as the FRESH
RENDER ORACLE: installer/profiles/_legacy.py:bridge_render() redirects its
output into a temp dir and byte-compares the result against the engine's
render (VG-09' oracle, `make pi-render-check`, the release-train mirror
gate). Legacy consumers (install.sh against a deployed/self-assembled
bridge copy) are unchanged.

Legacy standalone form (still works, output is untracked):
    python3 integrations/pi/build-bridge.py
Install via the engine (the supported path):
    python3 -m installer install all --profile pi
"""
from __future__ import annotations
import json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_repo_root(start: str) -> str:
    """Walk up from `start` until a directory containing both `plugins/` and
    `skills-canonical/` is found. Keeps the builder location-independent."""
    d = start
    for _ in range(8):
        if os.path.isdir(os.path.join(d, "plugins")) and os.path.isdir(os.path.join(d, "skills-canonical")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    raise SystemExit(f"could not locate GCW repo root (plugins/ + skills-canonical/) above {start}")


REPO = _find_repo_root(HERE)
PI_DIR = HERE
PLUGINS = os.path.join(REPO, "plugins")
CANON = os.path.join(REPO, "skills-canonical")
OUT_AGENTS = os.path.join(PI_DIR, "agents")
OUT_SKILLS = os.path.join(PI_DIR, "skills")
MANIFEST = os.path.join(PI_DIR, "manifest.json")
PI_PREFIX = "integrations/pi/"  # stored in manifest pi_file / pi_dir fields

# ---- mappings ----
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


def _available_skill_names() -> set:
    """Every skill name the bridge can mirror (canonical + plugin copies)."""
    names = set()
    for s in os.listdir(CANON):
        if s.endswith(".SKILL.md"):
            names.add(s[: -len(".SKILL.md")])
    for plugin in os.listdir(PLUGINS):
        sk_dir = os.path.join(PLUGINS, plugin, "skills")
        if os.path.isdir(sk_dir):
            names.update(s for s in os.listdir(sk_dir) if not s.startswith("."))
    return names


def assert_extra_consumers_valid(available: set) -> None:
    """Build-time integrity for SKILL_EXTRA_CONSUMERS (re-review P3-4).

    A typo would otherwise attach a skill name no agent can resolve — a
    silent dead reference in every generated frontmatter. Both halves must
    exist: the skill names AND the consumer agent slugs.
    """
    bad = {s: set(v) - available for s, v in SKILL_EXTRA_CONSUMERS.items() if set(v) - available}
    if bad:
        raise SystemExit(
            "build error: SKILL_EXTRA_CONSUMERS references unknown skills — "
            + "; ".join(f"{agent}: {sorted(missing)}" for agent, missing in bad.items())
            + ". Fix the names (or add the skill) before building the bridge."
        )


def assert_consumer_slugs_valid(slugs: set) -> None:
    unknown = set(SKILL_EXTRA_CONSUMERS) - slugs
    if unknown:
        raise SystemExit(
            "build error: SKILL_EXTRA_CONSUMERS references unknown agent slugs — "
            + ", ".join(sorted(unknown))
            + ". A slug that matches no plugins/*/agents/*.agent.md would silently attach nothing."
        )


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


def main() -> int:
    os.makedirs(OUT_AGENTS, exist_ok=True)
    os.makedirs(OUT_SKILLS, exist_ok=True)
    # clean prior output
    for f in os.listdir(OUT_AGENTS):
        if f.endswith(".md"):
            os.remove(os.path.join(OUT_AGENTS, f))
    for d in os.listdir(OUT_SKILLS):
        shutil.rmtree(os.path.join(OUT_SKILLS, d), ignore_errors=True)

    agents_meta: list[dict] = []
    skills_meta: list[dict] = []
    name_to_slug: dict[str, str] = {}
    short_to_slug: dict[str, str] = {}

    # pass 1: collect agent names/slugs
    for plugin in sorted(os.listdir(PLUGINS)):
        ag_dir = os.path.join(PLUGINS, plugin, "agents")
        if not os.path.isdir(ag_dir):
            continue
        for af in sorted(os.listdir(ag_dir)):
            if not af.endswith(".agent.md"):
                continue
            fields, _ = parse_fm(open(os.path.join(ag_dir, af)).read())
            name = fields.get("name", af[:-len(".agent.md")])
            slug = slugify(name)
            name_to_slug[name] = slug
            short_to_slug[re.sub(r'^GCW:\s*', '', name)] = slug

    # Build-time integrity for the native skill attachment (P3-4): a typo in
    # SKILL_EXTRA_CONSUMERS must fail the build loudly, not emit dead links.
    assert_extra_consumers_valid(_available_skill_names())
    assert_consumer_slugs_valid(set(name_to_slug.values()))

    # pass 2: translate agents
    for plugin in sorted(os.listdir(PLUGINS)):
        pp = os.path.join(PLUGINS, plugin)
        ag_dir = os.path.join(pp, "agents")
        sk_dir = os.path.join(pp, "skills")
        # dot-entries are plugin runtime state (e.g. `.remember/`), not skills
        skills_for_plugin = ([s for s in sorted(os.listdir(sk_dir)) if not s.startswith(".")]
                             if os.path.isdir(sk_dir) else [])
        if not os.path.isdir(ag_dir):
            continue
        for af in sorted(os.listdir(ag_dir)):
            if not af.endswith(".agent.md"):
                continue
            src = os.path.join(ag_dir, af)
            fields, body = parse_fm(open(src).read())
            name = fields.get("name", af[:-len(".agent.md")])
            slug = slugify(name)
            tools_str, ext_ids = apply_extension_tools(
                PROFILE_TO_TOOLS.get(fields.get("tool_profile", "").strip(), FALLBACK_TOOLS))
            out_fm = {
                "name": slug,
                "description": fields.get("description", "").strip(),
                "tools": tools_str,
            }
            if ext_ids:
                # Emitted right after `tools` and only when extension-provided
                # tools are in the allowlist — otherwise those tools are
                # ambient-only and invisible to foreground Pi children.
                out_fm["subagentOnlyExtensions"] = ", ".join(ext_ids)
            out_fm["systemPromptMode"] = "replace"
            out_fm["inheritProjectContext"] = "true"
            # pi-native-canon wave (2026-10-31): the GCW always-on canon core
            # lives in the Pi agent directory's AGENTS.md (default
            # ~/.pi/agent/AGENTS.md) — Pi's global context file. Without
            # `inheritGlobalContext: true` a subagent reads project
            # instructions but NOT that global core, so the canon digest and
            # instruction index would reach only the foreground session.
            out_fm["inheritGlobalContext"] = "true"
            out_fm["inheritSkills"] = "false"
            display = re.sub(r'^GCW:\s*', '', name)
            if display and display != slug:
                out_fm["aliases"] = display
            if fields.get("model_tier", "").strip() in TIER_TO_THINKING:
                out_fm["thinking"] = TIER_TO_THINKING[fields["model_tier"].strip()]
            # Native skill attachment: the plugin's own skills plus the
            # cross-plugin session/feedback disciplines this agent's contract
            # applies (see SKILL_EXTRA_CONSUMERS above).
            agent_skills = sorted(set(skills_for_plugin) | set(SKILL_EXTRA_CONSUMERS.get(slug, ())))
            if agent_skills:
                out_fm["skills"] = ", ".join(agent_skills)
            fm_block = "---\n" + "\n".join(f"{k}: {yaml_scalar(v)}" for k, v in out_fm.items() if v) + "\n---\n"

            new_body = body
            # @GCW: <Name> -> `slug` — known-name matching (issue #69), see
            # _rewrite_atgcw.
            new_body = _rewrite_atgcw(new_body, name_to_slug, short_to_slug)
            new_body = new_body.replace("send_a2a", "contact_supervisor").replace("load_context", "(read the supervisor-provided context)")
            new_body = re.sub(r'``([^`\n]+?)``', r'`\1`', new_body)

            # Normalize: strip leading blank lines from the source body so the
            # writer's own "\n" separator yields exactly one blank line after
            # the frontmatter fence (prevents MD012 in generated agents).
            new_body = new_body.lstrip("\n")
            open(os.path.join(OUT_AGENTS, slug + ".md"), "w").write(fm_block + "\n" + new_body)
            agents_meta.append({
                "gcw_plugin": plugin, "gcw_agent_file": af, "gcw_name": name,
                "pi_agent": slug, "pi_file": PI_PREFIX + "agents/" + slug + ".md",
                "model_tier": fields.get("model_tier", ""),
                "tool_profile": fields.get("tool_profile", ""),
                "skills": agent_skills,
            })

    # pass 3: skills (canonical first, else first plugin copy)
    seen: set[str] = set()
    for sname in sorted(os.listdir(CANON)):
        if not sname.endswith(".SKILL.md"):
            continue
        name = sname[:-len(".SKILL.md")]
        dst = os.path.join(OUT_SKILLS, name)
        os.makedirs(dst, exist_ok=True)
        shutil.copy2(os.path.join(CANON, sname), os.path.join(dst, "SKILL.md"))
        # sorted (issue #69): a bare os.listdir order is filesystem-dependent
        # (readdir/inode order), so a fresh clone could emit the consumers
        # array in a different order than the committed manifest and fail
        # `make pi-verify` on drift that is pure ordering.
        consumers = [p for p in sorted(os.listdir(PLUGINS))
                     if os.path.isfile(os.path.join(PLUGINS, p, "skills", name, "SKILL.md"))]
        skills_meta.append({"name": name, "pi_dir": PI_PREFIX + "skills/" + name + "/",
                            "source": "skills-canonical/" + sname, "consumers": consumers})
        seen.add(name)

    for plugin in sorted(os.listdir(PLUGINS)):
        sk_dir = os.path.join(PLUGINS, plugin, "skills")
        if not os.path.isdir(sk_dir):
            continue
        for sname in sorted(s for s in os.listdir(sk_dir) if not s.startswith(".")):
            if sname in seen:
                continue
            src_dir = os.path.join(sk_dir, sname)
            if not os.path.isdir(src_dir):
                continue
            dst = os.path.join(OUT_SKILLS, sname)
            os.makedirs(dst, exist_ok=True)
            for f in os.listdir(src_dir):
                sfile = os.path.join(src_dir, f)
                if os.path.isfile(sfile):
                    shutil.copy2(sfile, os.path.join(dst, f))
            skills_meta.append({"name": sname, "pi_dir": PI_PREFIX + "skills/" + sname + "/",
                                "source": f"plugins/{plugin}/skills/{sname}/", "consumers": [plugin]})
            seen.add(sname)

    json.dump({"agents": agents_meta, "skills": skills_meta}, open(MANIFEST, "w"), indent=2)
    print(f"Generated {len(agents_meta)} agents -> integrations/pi/agents/")
    print(f"Generated {len(skills_meta)} skills -> integrations/pi/skills/")
    print(f"Manifest -> integrations/pi/manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())