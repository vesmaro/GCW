"""zcode profile: path mapping + translations (design §1.2, §1.4).

Paths (install_zcode.py:8-13):
    skill       <zhome>/skills/<name>/
    agent       <zhome>/agents/gcw-<slug>.md
    instruction <zhome>/gcw/instructions/<stem>.md
    prompt      <zhome>/commands/<name>.md      (slash command)
    rule        always-on CR digest inside the <zhome>/AGENTS.md managed block

Translations (Ф4-S1: the engine's own verbatim port — installer/
translations.py; the legacy import died on a release payload, #113)
from integrations/zcode/install_zcode.py:
    agents   convert_agent (:547-580) — tools table (:161-193), slugs
             (:420-427), name registry (:430-448), adapter preamble
             (:509-529), instruction-path rewrite (:533-544)
    prompts  convert_prompt (:587-620)
    skills   SKILL.md instruction-path rewrite (:1119-1125), verbatim otherwise
    canon    render_agents_md (:1412-1416) + canon_digest (:707-767)
    handoffs HANDOFF_SKILLS skipped (:141-149)

The mirror surface (~/.agents/skills) is RETIRED (SY-98, issue #98):
per the owner directive 2026-12-15 (a separate isolated catalog per
harness channel, no shared roots between channels) the zcode profile
no longer deploys a second skill copy there. Cross-harness surfaces
are served by their own channel profiles (pi profile -> PI home,
vscode_plugin profile -> VS Code clone); the retirement trigger was
the 2026-12-15 10:16 incident (an engine run resurrected 127 mirror
skills on top of the gcw@agent-plugins plugin channel).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from installer.engine import Deployment, MarkerWrite, RunContext
from installer.ownership import SURFACE_MIRROR, SURFACE_ZCODE
from installer.plan import PlanStep
from installer import translations as zc  # the ported install_zcode.py (Ф4-S1)
from installer.translations import patch_sources


@dataclass
class ZcodeTargets:
    zhome: Path  # the .zcode storage root

    @property
    def skills_dir(self) -> Path:
        return self.zhome / "skills"

    @property
    def agents_dir(self) -> Path:
        return self.zhome / "agents"

    @property
    def instructions_dir(self) -> Path:
        return self.zhome / "gcw" / "instructions"

    @property
    def commands_dir(self) -> Path:
        return self.zhome / "commands"

    @property
    def agents_md(self) -> Path:
        return self.zhome / "AGENTS.md"

    def target_dirs(self) -> list[Path]:
        return [
            self.skills_dir,
            self.agents_dir,
            self.instructions_dir,
            self.commands_dir,
        ]


class ZcodeProfile:
    name = "zcode"

    # -- engine protocol -----------------------------------------------------

    def retired_surfaces(self) -> frozenset:
        """The mirror surface (~/.agents/skills) is RETIRED (SY-98, issue
        #98; owner word 2026-12-16 «хвост закрываем» closes the tail): the
        profile stopped deploying it (f01764d4), so its dormant records in
        existing registries are retired-surface residue. The engine prunes
        THIS profile's mirror records at the persist point — records only,
        never files (old homes keep their bytes; shared homes are pi-shelf
        territory)."""
        return frozenset({SURFACE_MIRROR})

    def patch_sources(self, source_root: Path, repo_canonical: str | None):
        return patch_sources(source_root, repo_canonical)

    def begin_run(self, ctx: RunContext, targets: ZcodeTargets) -> None:
        # Name registry for display-name -> slug rewrites
        # (install_zcode.py:430-448). The legacy builder scans the PLUGIN
        # carriers, which do not exist in a rollback snapshot tree (the
        # snapshot carries exactly the lock's hub-shaped source_paths) —
        # live-gate finding 2026-11-16: an empty registry silently
        # disabled the @GCW -> slug rewrites of every rollback-deployed
        # agent (phantom-id protection kept the raw display names). The
        # registry is therefore built from the ENGINE index (hub
        # precedence, spec §6.2) and MERGED over the legacy scan so
        # real-tree spellings stay identical and snapshot trees still
        # rewrite fully.
        registry: dict[str, str] = {}
        import re as _re

        for (kind, stem), comp in sorted(ctx.index.components.items()):
            if kind != "agent":
                continue
            slug = zc.agent_slug(stem)
            display = comp.display_name or stem
            registry[display] = slug
            if display.lower().startswith("gcw:"):
                bare = display.split(":", 1)[1].strip()
                registry[bare] = slug
                registry[_re.sub(r"[^a-zA-Z0-9-]+", "-", bare.lower()).strip("-")] = slug
            registry[stem] = slug
        try:
            legacy = zc.build_name_registry()
        except Exception:
            legacy = {}
        ctx.state["name_registry"] = {**legacy, **registry}

    def target_dirs(self, targets: ZcodeTargets) -> list[Path]:
        return targets.target_dirs()

    def render_component(
        self, step: PlanStep, targets: ZcodeTargets, ctx: RunContext
    ) -> list[Deployment]:
        comp = ctx.index.component(*step.comp_key)
        assert comp is not None
        label = f"{comp.kind}-{comp.id}"
        if comp.kind == "skill":
            if comp.id in zc.HANDOFF_SKILLS:
                ctx.report.append(
                    f"Skip (handed off to Vesma — run `vesma integration setup`): skill {comp.id}"
                )
                return []
            files = _skill_files_with_rewrite(comp, targets.instructions_dir)
            return [
                Deployment(
                    final=targets.skills_dir / comp.id,
                    target_dir=targets.skills_dir,
                    files=files,
                    is_dir=True,
                    surface=SURFACE_ZCODE,
                    label=label,
                ),
            ]
        if comp.kind == "agent":
            src = ctx.source_root / comp.carriers[0]
            instr_dir = targets.instructions_dir
            registry = ctx.state["name_registry"]
            # convert_agent (install_zcode.py:547-580) — full translation.
            slug, converted = zc.convert_agent(src, instr_dir, registry)
            out_name = f"{slug}.md"
            return [
                Deployment(
                    final=targets.agents_dir / out_name,
                    target_dir=targets.agents_dir,
                    files={out_name: converted.encode("utf-8")},
                    is_dir=False,
                    surface=SURFACE_ZCODE,
                    label=label,
                )
            ]
        if comp.kind == "instruction":
            src_name = next(iter(comp.files))
            stem = src_name[: -len(".instructions.md")]
            out_name = stem + ".md"  # install_zcode.py:1172
            return [
                Deployment(
                    final=targets.instructions_dir / out_name,
                    target_dir=targets.instructions_dir,
                    files={out_name: comp.files[src_name]},
                    is_dir=False,
                    surface=SURFACE_ZCODE,
                    label=label,
                )
            ]
        if comp.kind == "prompt":
            src = ctx.source_root / comp.carriers[0]
            name, converted = zc.convert_prompt(src)  # install_zcode.py:587-620
            out_name = f"{name}.md"
            return [
                Deployment(
                    final=targets.commands_dir / out_name,
                    target_dir=targets.commands_dir,
                    files={out_name: converted.encode("utf-8")},
                    is_dir=False,
                    surface=SURFACE_ZCODE,
                    label=label,
                )
            ]
        return []  # rule: rides in the AGENTS.md digest

    def render_plugin(
        self, step: PlanStep, targets: ZcodeTargets, ctx: RunContext
    ) -> list[Deployment]:
        return []  # zcode has no plugin registry; members deploy as components

    def post_install(
        self, plan: list[PlanStep], targets: ZcodeTargets, ctx: RunContext
    ) -> list[MarkerWrite]:
        # install_all's final mutation (install_zcode.py:1404-1411): the
        # AGENTS.md managed block, generated from canon/registry.md.
        block = zc.render_agents_md(targets.zhome)
        return [
            MarkerWrite(
                path=targets.agents_md,
                block=block,
                marker_begin=zc.MARKER_BEGIN,
                marker_end=zc.MARKER_END,
                surface=SURFACE_ZCODE,
                profile=self.name,
                trusted_root=targets.zhome,
            )
        ]

    def orphan_cleanup_scope(self, targets: ZcodeTargets):
        """F2-tail scope (installer/orphans.py; 2026-12-15 incident).

        ONLY the zcode-domain flat dirs are converged. Explicitly OUT of
        scope (owner directive 2026-12-15):
        - the mirror surface (~/.agents/skills, К-6): the ~/.agents tree
          belongs to the Pi channel — the zcode channel never converges it;
        - AGENTS.md (the marker surface is not a flat dir);
        - anything without a zcode-profile ownership record (vesma-setup
          flats, hand-placed skills) — the record filter guarantees it.

        HANDOFF_SKILLS are exempt from removal while present (legacy
        remove_orphans doctrine: the canon moved to the Vesma pack, the
        file has not "left the set")."""
        from installer.orphans import OrphanScope

        return OrphanScope(
            dirs=(
                (targets.skills_dir, SURFACE_ZCODE),
                (targets.agents_dir, SURFACE_ZCODE),
                (targets.instructions_dir, SURFACE_ZCODE),
                (targets.commands_dir, SURFACE_ZCODE),
            ),
            exempt=frozenset(zc.HANDOFF_SKILLS),
        )


def _skill_files_with_rewrite(comp, instr_dir: Path) -> dict[str, bytes]:
    """SKILL.md gets the instruction-path rewrite (install_zcode.py:1119-1125);
    every other file is verbatim."""
    out: dict[str, bytes] = {}
    for rel, data in comp.files.items():
        if rel == "SKILL.md":
            text = data.decode("utf-8")
            out[rel] = zc.rewrite_instruction_paths(text, instr_dir).encode("utf-8")
        else:
            out[rel] = data
    return out
