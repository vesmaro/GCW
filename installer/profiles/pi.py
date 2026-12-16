"""pi profile: path mapping + translations (design §1.3, §1.4).

Paths (install.sh:7-10):
    agent       <agents_root>/<slug>.md          (PI_AGENTS_DIR overrides)
    skill       <agents_root>/skills/<name>/     (same root, skills/ subdir)
    canon core  <agent_dir>/AGENTS.md            (PI_AGENT_DIR; marker block)
    instruction NOT deployed as a file — digest+index live in the canon
                core; agents read it via inheritGlobalContext: true
                (build-bridge.py:346-354)
    prompt      no channel (bridge generates agents+skills only)

Translations (Ф4-S1: the engine's own verbatim port — installer/
pi_bridge.py; the legacy import died on a release payload, #113) from
integrations/pi/build-bridge.py:
    PROFILE_TO_TOOLS / FALLBACK_TOOLS (:44-87), EXTENSION_TOOLS +
    apply_extension_tools (:97-252), TIER_TO_THINKING (:103-106),
    slugify (:192-195), yaml_scalar (:203-226), _rewrite_atgcw
    (:255-279), SKILL_EXTRA_CONSUMERS (:130-135) — the agent-assembly
    loop itself is a line-faithful port of main() pass 2 (:316-386)
    because the assembly lives inside main().
    Canon core: installer.pi_bridge.render_pi_canon_block() (a verbatim
    port of integrations/pi/canon_core.py:64-101, canon state via
    installer.translations).

Skill source precedence (spec §6.2): canonical flat file wins over the
plugin copy; plugin skills deploy their TOP-LEVEL FILES only
(build-bridge.py:407-424). exclusions.txt = "native pi skill wins"
skip-set (install.sh:354-362) — profile data, honored verbatim as a
COMPAT INPUT (archcom 24.11, вариант E).

Shared-shelf exclusions (verdict E, Г-4): the DYNAMIC truth is the
ownership registry — every skill name zcode owns on the mirror surface
of pi's shelf is EXCLUDED from pi's write-set before render and
CONSUMED from the shelf instead (skip-with-consumption; the lock
records it as consumed_foreign). Self-heal: when zcode's ownership of
a name disappears (uninstall), the name drops out of the dynamic set
and pi deploys it itself on the next run. Any absence of the name
source refuses the whole pi run (SHELF-SOURCE, fail-closed) — an empty
registry is a legitimate "no zcode" state, an unreadable one is not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from installer.engine import Deployment, MarkerWrite, RunContext
from installer.errors import SHELF_SOURCE, InstallerError
from installer.ownership import SURFACE_MIRROR, SURFACE_PI
from installer.plan import PlanStep
from installer import pi_bridge as bb  # the ported build-bridge.py (Ф4-S1)
from installer.pi_bridge import render_pi_canon_block
from installer.translations import MARKER_BEGIN, MARKER_END, patch_sources

_GCW_PREFIX_RE = re.compile(r"^GCW:\s*")


@dataclass
class PiTargets:
    agents_dir: Path  # agents + skills root (PI_AGENTS_DIR equivalent)
    agent_dir: Path  # canon core owner (PI_AGENT_DIR equivalent)
    exclusions: tuple[str, ...] = field(default_factory=tuple)

    @property
    def skills_dir(self) -> Path:
        return self.agents_dir / "skills"

    @property
    def canon_target(self) -> Path:
        return self.agent_dir / "AGENTS.md"

    def target_dirs(self) -> list[Path]:
        return [self.agents_dir, self.skills_dir, self.agent_dir]


class PiProfile:
    name = "pi"

    # -- engine protocol -----------------------------------------------------

    def retired_surfaces(self) -> frozenset:
        """No retired surfaces: pi deploys every surface it ever did. The
        hook exists so the engine's retired-surface prune (SY-98 tail) is
        a per-profile declaration — a pi install must never prune another
        profile's dormant records (conservative shared-home behavior)."""
        return frozenset()

    def patch_sources(self, source_root: Path, repo_canonical: str | None):
        return patch_sources(source_root, repo_canonical)

    def begin_run(self, ctx: RunContext, targets: PiTargets) -> None:
        # Г-4 (verdict E): the dynamic shared-shelf exclusion source. The
        # engine fail-closed-loads the ownership registry and hands it over
        # via ctx.state BEFORE begin_run; its absence here is an
        # integration defect and refuses the run — guessing an empty
        # exclusion set is exactly the silent-skip Г-4 forbids.
        ownership = ctx.state.get("ownership")
        if ownership is None:
            raise InstallerError(
                SHELF_SOURCE,
                "pi shelf exclusions: the ownership registry was not provided "
                "(ctx.state['ownership'] missing) — refusing to guess the shared "
                "shelf state (Г-4, archcom 24.11 verdict E, fail-closed)",
            )
        ctx.state["consumed_foreign"] = ownership.shared_names(
            root=targets.skills_dir,
            owner_profile="zcode",
            surface=SURFACE_MIRROR,
            kind="skill",
        )
        # P2-1 guard (review 2026-11-24): zcode DOES own mirror-surface
        # skills, yet none of them resolved under this shelf's prefix —
        # a path-spelling divergence resolve() could not unify (bind-mount
        # aliases like /run/host/... vs /home/...). An empty exclusion set
        # here would silently deploy pi forms over zcode's shelf bytes
        # (incident #100 class), so the run refuses instead of guessing.
        # TODO(Ф3) P2-2 (review 2026-11-24, fast-follow): TOCTOU window —
        # pi reads the exclusions inside ITS OWN mutex; a parallel zcode
        # run may mutate the shelf AFTER this read, leaving a stale
        # consumed set. Closed operationally by canon Г-5 (sequential
        # installer runs); the engine-side shelf-read fix lands with Ф3.
        mirror_records = [
            rec
            for rec in ownership.records.values()
            if rec.profile == "zcode" and rec.surface == SURFACE_MIRROR and rec.kind == "skill"
        ]
        if mirror_records and not ctx.state["consumed_foreign"]:
            raise InstallerError(
                SHELF_SOURCE,
                "pi shelf exclusions: the registry holds "
                f"{len(mirror_records)} zcode mirror-surface skill record(s) "
                f"(e.g. {mirror_records[0].path}) but none resolve under this "
                f"shelf root ({targets.skills_dir}) — path-spelling divergence "
                "(symlink home normalized, bind-mount alias suspected); "
                "refusing to deploy over a possibly zcode-owned shared shelf "
                "(Г-4/P2-1, fail-closed — an empty exclusion set is not a guess "
                "the engine may make)",
            )
        # Pass 1 of build-bridge.py:297-309: collect every spelling of an
        # agent's display name -> its pi slug.
        name_to_slug: dict[str, str] = {}
        short_to_slug: dict[str, str] = {}
        for (kind, stem), comp in sorted(ctx.index.components.items()):
            if kind != "agent":
                continue
            name = comp.display_name or stem
            slug = bb.slugify(name)
            name_to_slug[name] = slug
            short_to_slug[_GCW_PREFIX_RE.sub("", name)] = slug
        ctx.state["name_to_slug"] = name_to_slug
        ctx.state["short_to_slug"] = short_to_slug
        # Build-time integrity (re-review P3-4, build-bridge.py:151-174):
        # both halves of every SKILL_EXTRA_CONSUMERS link must resolve.
        available = {cid for (kind, cid) in ctx.index.components if kind == "skill"}
        slugs = set(name_to_slug.values())
        bad = {
            agent: sorted(set(skills) - available)
            for agent, skills in bb.SKILL_EXTRA_CONSUMERS.items()
            if set(skills) - available
        }
        if bad:
            raise SystemExit(
                "build error: SKILL_EXTRA_CONSUMERS references unknown skills — "
                + "; ".join(f"{agent}: {missing}" for agent, missing in bad.items())
            )
        unknown = set(bb.SKILL_EXTRA_CONSUMERS) - slugs
        if unknown:
            raise SystemExit(
                "build error: SKILL_EXTRA_CONSUMERS references unknown agent slugs — "
                + ", ".join(sorted(unknown))
            )

    def target_dirs(self, targets: PiTargets) -> list[Path]:
        return targets.target_dirs()

    def render_component(
        self, step: PlanStep, targets: PiTargets, ctx: RunContext
    ) -> list[Deployment]:
        comp = ctx.index.component(*step.comp_key)
        assert comp is not None
        label = f"{comp.kind}-{comp.id}"
        if comp.kind == "skill":
            # Г-4 (verdict E) FIRST: a zcode-owned shared-shelf name never
            # reaches the renderer — pi consumes the deployed bytes from
            # the shelf instead (skip-with-consumption; the engine turns
            # the empty render into a consumed_foreign outcome entry and
            # the lock's consumed_foreign record).
            consumed = ctx.state.get("consumed_foreign") or {}
            if comp.id in consumed:
                ctx.report.append(
                    f"~ consume skill '{comp.id}' from the shared shelf "
                    f"(zcode-owned, mirror surface) — skip-with-consumption (E/Г-4)"
                )
                return []
            if comp.id in targets.exclusions:
                ctx.report.append(f"~ skip skill '{comp.id}' (native Pi skill wins)")
                return []
            # build-bridge.py:407-424 — top-level FILES of the plugin copy
            # (nested dirs were never bridged); canonical skills arrive as
            # their single SKILL.md.
            files = {Path(rel).name: data for rel, data in comp.files.items() if "/" not in rel}
            return [
                Deployment(
                    final=targets.skills_dir / comp.id,
                    target_dir=targets.skills_dir,
                    files=files,
                    is_dir=True,
                    surface=SURFACE_PI,
                    label=label,
                )
            ]
        if comp.kind == "agent":
            src = ctx.source_root / comp.carriers[0]
            content = _generate_agent(ctx, comp.id, src)
            slug = bb.slugify(comp.display_name or comp.id)
            out_name = f"{slug}.md"
            return [
                Deployment(
                    final=targets.agents_dir / out_name,
                    target_dir=targets.agents_dir,
                    files={out_name: content.encode("utf-8")},
                    is_dir=False,
                    surface=SURFACE_PI,
                    label=label,
                )
            ]
        return []  # instruction/rule/prompt: no direct file channel

    def render_plugin(
        self, step: PlanStep, targets: PiTargets, ctx: RunContext
    ) -> list[Deployment]:
        return []  # members deploy as components; no pi-side registry in home

    def post_install(
        self, plan: list[PlanStep], targets: PiTargets, ctx: RunContext
    ) -> list[MarkerWrite]:
        # render_pi_canon_block() — the same generated core the zcode
        # installer bakes (canon_core.py:64-101 port); the dirty-registry
        # and sha256 guards run at index time (engine) / legacy canon phase.
        block = render_pi_canon_block()
        return [
            MarkerWrite(
                path=targets.canon_target,
                block=block,
                marker_begin=MARKER_BEGIN,
                marker_end=MARKER_END,
                surface=SURFACE_PI,
                profile=self.name,
                trusted_root=targets.agent_dir,
            )
        ]


def _plugin_of(ctx: RunContext, comp) -> str | None:
    """The plugin that owns this component, resolved by MEMBERSHIP, not by
    the canonical carrier.

    Cutover finding A (2026-11-24): the F1 scan order puts the hub carrier
    first (agents/<stem>.agent.md), so for every plugin agent
    carriers[0] is the hub copy and the old carriers[0]-prefix check
    returned None — all 46 pi agents silently lost the owning plugin's
    skills attachment (skills still worked only because a canonical
    skill's carriers[0] IS the plugin path). The owner is now resolved
    the way plugin.json declares it: the first plugin in the canonical
    order whose members list carries the component id (installer index
    plugins/<p>/agents|skills), falling back to a plugin-dir carrier in
    the same order — the bridge's own directory-scan semantics
    (build-bridge.py pass 2 iterates plugins/*/agents/). Deterministic:
    canonical plugin order, first match wins; parity doctrine (NAME-DUP
    byte-identity) makes the choice byte-neutral when several carriers
    exist."""
    for plugin_name in ctx.index.plugin_order:
        plugin = ctx.index.plugins.get(plugin_name)
        if plugin is None:
            continue
        if comp.id in plugin.members.get(comp.kind, ()):
            return plugin_name
    prefix = "plugins/"
    for plugin_name in ctx.index.plugin_order:
        plugin = ctx.index.plugins.get(plugin_name)
        if plugin is None:
            continue
        dir_prefix = plugin.dir_rel + "/"
        if any(c.startswith(dir_prefix) for c in comp.carriers if c.startswith(prefix)):
            return plugin_name
    return None


def _generate_agent(ctx: RunContext, stem: str, src: Path) -> str:
    """Line-faithful port of build-bridge.py pass 2 (:316-386).

    Only the assembly loop is ported (it lives inside legacy main()); the
    transformations themselves are the imported bb functions.
    """
    text = src.read_text(encoding="utf-8")
    fields, body = bb.parse_fm(text)
    name = fields.get("name", stem)
    slug = bb.slugify(name)
    tools_str, ext_ids = bb.apply_extension_tools(
        bb.PROFILE_TO_TOOLS.get(fields.get("tool_profile", "").strip(), bb.FALLBACK_TOOLS)
    )
    out_fm = {
        "name": slug,
        "description": fields.get("description", "").strip(),
        "tools": tools_str,
    }
    if ext_ids:
        # build-bridge.py:340-344 — emitted right after `tools`, only when
        # extension tools are in the allowlist.
        out_fm["subagentOnlyExtensions"] = ", ".join(ext_ids)
    out_fm["systemPromptMode"] = "replace"
    out_fm["inheritProjectContext"] = "true"
    out_fm["inheritGlobalContext"] = "true"  # build-bridge.py:346-354
    out_fm["inheritSkills"] = "false"
    display = _GCW_PREFIX_RE.sub("", name)
    if display and display != slug:
        out_fm["aliases"] = display
    if fields.get("model_tier", "").strip() in bb.TIER_TO_THINKING:
        out_fm["thinking"] = bb.TIER_TO_THINKING[fields["model_tier"].strip()]
    # Native skill attachment (build-bridge.py:360-365): the owning
    # plugin's skills DIR listing (sorted, dot entries excluded) plus the
    # cross-plugin session/feedback consumers. The skills dir hangs off
    # the plugin's INDEXED directory (Plugin.dir_rel): a manifest name
    # may differ from the directory name, and the bridge lists
    # directories, not manifest entries (build-bridge.py:320-324).
    agent_skills: set[str] = set(bb.SKILL_EXTRA_CONSUMERS.get(slug, ()))
    plugin_name = _plugin_of(ctx, ctx.index.component("agent", stem))
    plugin = ctx.index.plugins.get(plugin_name) if plugin_name else None
    if plugin is not None:
        sk_dir = ctx.source_root / plugin.dir_rel / "skills"
        if sk_dir.is_dir():
            agent_skills.update(
                sorted(s for s in {p.name for p in sk_dir.iterdir()} if not s.startswith("."))
            )
    if agent_skills:
        out_fm["skills"] = ", ".join(sorted(agent_skills))
    fm_block = "---\n" + "\n".join(
        f"{k}: {bb.yaml_scalar(v)}" for k, v in out_fm.items() if v
    ) + "\n---\n"

    new_body = body
    # build-bridge.py:369-373 — @GCW rewrite, a2a renames, backtick collapse.
    new_body = bb._rewrite_atgcw(
        new_body, ctx.state["name_to_slug"], ctx.state["short_to_slug"]
    )
    new_body = new_body.replace("send_a2a", "contact_supervisor").replace(
        "load_context", "(read the supervisor-provided context)"
    )
    new_body = re.sub(r"``([^`\n]+?)``", r"`\1`", new_body)
    # build-bridge.py:375-379 — strip leading blank lines; one blank line
    # after the frontmatter fence.
    new_body = new_body.lstrip("\n")
    return fm_block + "\n" + new_body
