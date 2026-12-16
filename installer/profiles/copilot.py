"""copilot profile: path mapping + translations (design §1.1, §1.4).

Paths (global scope, manage_customizations.py:44-49):
    skill       <copilot>/skills/<name>/
    agent       <copilot>/agents/<stem>.agent.md
    instruction <copilot>/instructions/<name>.instructions.md
    prompt      <copilot>/prompts/<name>.prompt.md
    plugin reg  <copilot>/installed-plugins/_local/<dir>/{plugin.json,_meta.json}

Translations (Ф4-S1: the engine's own verbatim port — installer/
translations.py; the legacy import died on a release payload, #113):
    agent body: model_tier -> model (scalar), tool_profile -> tools
    (resolve_agent_text, manage_customizations.py:308-319). Skills /
    instructions / prompts deploy verbatim (legacy copies them without
    rewriting — copy_skill/copy_instruction/copy_prompt :471-605).
    No AGENTS.md marker blocks: "No settings.json modification is
    required" — inclusion = file presence (:4-11).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from installer.engine import Deployment, MarkerWrite, RunContext
from installer.ownership import SURFACE_COPILOT
from installer.plan import PlanStep
from installer import translations as mc  # the ported manage_customizations (Ф4-S1)
from installer.translations import patch_sources

_AGENT_SUFFIX = ".agent.md"


@dataclass
class CopilotTargets:
    home: Path  # the .copilot root (global scope)

    @property
    def skills_dir(self) -> Path:
        return self.home / "skills"

    @property
    def agents_dir(self) -> Path:
        return self.home / "agents"

    @property
    def instructions_dir(self) -> Path:
        return self.home / "instructions"

    @property
    def prompts_dir(self) -> Path:
        return self.home / "prompts"

    @property
    def plugins_registry(self) -> Path:
        return self.home / "installed-plugins" / "_local"

    def target_dirs(self) -> list[Path]:
        return [
            self.skills_dir,
            self.agents_dir,
            self.instructions_dir,
            self.prompts_dir,
            self.plugins_registry,
        ]


class CopilotProfile:
    name = "copilot"

    # -- engine protocol -----------------------------------------------------

    def retired_surfaces(self) -> frozenset:
        """No retired surfaces: copilot deploys every surface it ever did
        (the engine's retired-surface prune, SY-98 tail, is a per-profile
        declaration — copilot records are never pruned)."""
        return frozenset()

    def patch_sources(self, source_root: Path, repo_canonical: str | None):
        return patch_sources(source_root, repo_canonical)

    def begin_run(self, ctx: RunContext, targets: CopilotTargets) -> None:
        pass

    def target_dirs(self, targets: CopilotTargets) -> list[Path]:
        return targets.target_dirs()

    def render_component(
        self, step: PlanStep, targets: CopilotTargets, ctx: RunContext
    ) -> list[Deployment]:
        comp = ctx.index.component(*step.comp_key)
        assert comp is not None
        surface = SURFACE_COPILOT
        label = f"{comp.kind}-{comp.id}"
        if comp.kind == "skill":
            return [
                Deployment(
                    final=targets.skills_dir / comp.id,
                    target_dir=targets.skills_dir,
                    files=dict(comp.files),
                    is_dir=True,
                    surface=surface,
                    label=label,
                )
            ]
        if comp.kind == "agent":
            src_name = next(iter(comp.files))
            text = comp.files[src_name].decode("utf-8")
            # Tier/profile resolution — manage_customizations.py:308-319
            # (_resolve_agent_text), the only copilot translation.
            resolved = mc._resolve_agent_text(text)
            out_name = comp.id + _AGENT_SUFFIX
            return [
                Deployment(
                    final=targets.agents_dir / out_name,
                    target_dir=targets.agents_dir,
                    files={out_name: resolved.encode("utf-8")},
                    is_dir=False,
                    surface=surface,
                    label=label,
                )
            ]
        if comp.kind == "instruction":
            src_name = next(iter(comp.files))
            return [
                Deployment(
                    final=targets.instructions_dir / src_name,
                    target_dir=targets.instructions_dir,
                    files={src_name: comp.files[src_name]},
                    is_dir=False,
                    surface=surface,
                    label=label,
                )
            ]
        if comp.kind == "prompt":
            # Parity note: legacy `install-all` never deploys prompts —
            # they arrive via install-plugin (or an explicit prompt seed
            # here). During the all-seed the component step is marked
            # installed_via "all", so it renders nothing.
            if step.installed_via == "all":
                return []
            src_name = next(iter(comp.files))
            return [
                Deployment(
                    final=targets.prompts_dir / src_name,
                    target_dir=targets.prompts_dir,
                    files={src_name: comp.files[src_name]},
                    is_dir=False,
                    surface=surface,
                    label=label,
                )
            ]
        return []  # rule: consumed via instructions, no file channel (§1.1)

    def render_plugin(
        self, step: PlanStep, targets: CopilotTargets, ctx: RunContext
    ) -> list[Deployment]:
        """installed-plugins/_local registry + plugin prompts (legacy model).

        install-all REGISTERS every plugin with installed_via
        "install-all" and deploys NO prompts
        (manage_customizations.py:2100-2105 + install-all dispatch —
        prompts historically arrive only via install-plugin). A
        standalone install-plugin writes "manual" (:916-960) and copies
        the plugin's prompts (:1068-1076). A bundle cascades its
        includes with "bundle:<name>" ownership (install_bundle
        :1100-1167), copying each include's prompts too, and writes its
        own meta with type/includes for cascade uninstall.
        """
        plugin = ctx.index.plugins[step.plugin_name]
        deployments: list[Deployment] = []
        is_bundle = plugin.manifest.get("type") == "bundle"
        if is_bundle and step.installed_via == "standalone":
            for include_name in plugin.includes:
                include = ctx.index.plugins[include_name]
                # Legacy ownership preservation (manage_customizations.py:944-948):
                # a bundle-owned _meta.json is never clobbered by a manual
                # registration.
                if _meta_owned_by_bundle(targets, include.name):
                    continue
                deployments.extend(_plugin_step_deployments(targets, include, ctx))
                deployments.append(
                    self._registry_deployment(
                        targets, include, "bundle:" + plugin.name, ctx
                    )
                )
            deployments.append(
                self._registry_deployment(targets, plugin, "manual", ctx, bundle_meta=True)
            )
            return deployments
        if step.installed_via != "all":
            deployments.extend(_plugin_step_deployments(targets, plugin, ctx))
        # Bundle-owned registration + identical payload = no registration
        # write at all (MUST-4 no-op doctrine): an update plan carries BOTH
        # the member's own step and the owning bundle's cascade, and the
        # two attribute the same registry dir differently (own step:
        # comp_id <member>; cascade: comp_id <bundle>). Letting the own
        # step re-register a bundle-owned dir flipped the ownership
        # record's id on every run and re-stamped the meta — the registry
        # bytes never converged. When the payload is identical and the
        # bundle owns the registration, the member's own step contributes
        # nothing the cascade has not already recorded.
        if not is_bundle and _registration_is_bundle_noop(targets, plugin, ctx):
            return deployments
        deployments.append(self._registry_deployment(targets, plugin, _meta_installed_via(step), ctx, bundle_meta=is_bundle))
        return deployments

    def _registry_deployment(
        self,
        targets: CopilotTargets,
        plugin,
        installed_via: str,
        ctx: RunContext,
        *,
        bundle_meta: bool = False,
    ) -> Deployment:
        import json
        import time

        plugin_dir = ctx.source_root / plugin.dir_rel
        plugin_json = (plugin_dir / "plugin.json").read_bytes()
        # A bundle-owned registration is never demoted by the member's own
        # plan step (MUST-4 no-op doctrine, 2026-12-03): an update plan
        # contains BOTH the include's own step and the owning bundle's
        # cascade, and the two disagree on installed_via ("manual" vs
        # "bundle:<owner>"). Letting the own step write "manual" swapped
        # the registry dir twice per run with fresh timestamps — the
        # metas oscillated and no run ever converged — and broke the
        # cascade-uninstall bookkeeping the "bundle:" attribution
        # carries. The bundle attribution is preserved verbatim instead;
        # with it stable, the stamp preservation below engages and a
        # converged registration renders byte-identical bytes.
        if (
            not bundle_meta
            and plugin.manifest.get("type") != "bundle"
        ):
            owned_via = _bundle_owned_via(targets, plugin.name)
            if owned_via is not None:
                installed_via = owned_via
        meta: dict = {
            "installed_via": installed_via,
            "installed_at": int(time.time()),
            "version": plugin.manifest.get("version", "0.0.0"),
        }
        if bundle_meta or plugin.manifest.get("type") == "bundle":
            meta["type"] = "bundle"
            meta["includes"] = plugin.manifest.get("includes", [])
        # Byte-shape of the legacy _meta.json writer
        # (manage_customizations.py:902-913: indent=2, sort_keys, trailing NL).
        meta_bytes = (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode("utf-8")
        final_dir = targets.plugins_registry / plugin.dir_rel.split("/")[-1]
        # Stamp preservation (MUST-4 no-op doctrine, 2026-12-03): the legacy
        # writer bakes installed_at epoch seconds into every registration, so
        # a re-run rendered different bytes on every call and a no-change
        # update churned the ownership digests whenever two runs straddled a
        # second boundary. When the DEPLOYED meta already equals the new
        # registration in every field EXCEPT the stamp, keep the deployed
        # bytes verbatim — the original stamp survives, the deployment
        # digest stays stable, and the engine's no-churn path engages.
        # Dual-run unaffected: _meta.json is in the sanctioned metadata
        # class (installed_at differs per run in BOTH legs by design).
        existing_meta = final_dir / "_meta.json"
        if existing_meta.is_file():
            try:
                old = json.loads(existing_meta.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                old = None
            if isinstance(old, dict):
                probe = dict(meta)
                probe["installed_at"] = old.get("installed_at")
                if old == probe:
                    meta_bytes = existing_meta.read_bytes()
        return Deployment(
            final=final_dir,
            target_dir=targets.plugins_registry,
            files={"plugin.json": plugin_json, "_meta.json": meta_bytes},
            is_dir=True,
            surface=SURFACE_COPILOT,
            label=f"plugin-{plugin.name}",
        )

    def post_install(
        self, plan: list[PlanStep], targets: CopilotTargets, ctx: RunContext
    ) -> list[MarkerWrite]:
        return []  # copilot writes no canonical lines into shared files (§1.1)


def _plugin_step_deployments(
    targets: CopilotTargets, plugin, ctx: RunContext
) -> list[Deployment]:
    """The non-registry side of a legacy install-plugin call.

    - plugin prompts -> <copilot>/prompts (manage_customizations.py:1068-1076:
      every *.prompt.md file in the plugin's prompts dir);
    - private assets: the plugin's templates/instructions/prompts subdirs
      copied wholesale to <copilot>/plugins/<dir>/<subdir> (:1032-1042);
    - ALL global instructions -> <copilot>/instructions (:1060-1064,
      INSTRUCTIONS_SRC glob).
    """
    out: list[Deployment] = []
    for comp_key, comp in sorted(ctx.index.components.items()):
        if comp_key[0] != "prompt":
            continue
        if not comp.source_path.startswith(plugin.dir_rel + "/prompts/"):
            continue
        src_name = next(iter(comp.files))
        out.append(
            Deployment(
                final=targets.prompts_dir / src_name,
                target_dir=targets.prompts_dir,
                files={src_name: comp.files[src_name]},
                is_dir=False,
                surface=SURFACE_COPILOT,
                label=f"prompt-{comp_key[1]}",
            )
        )
    # Private prompts dir (copytree semantics -> one dir deployment).
    private = sorted(
        comp_key
        for comp_key, comp in ctx.index.components.items()
        if comp_key[0] == "prompt" and comp.source_path.startswith(plugin.dir_rel + "/prompts/")
    )
    if private:
        files: dict[str, bytes] = {}
        for key in private:
            comp = ctx.index.components[key]
            src_name = next(iter(comp.files))
            files[src_name] = comp.files[src_name]
        plugin_dirname = plugin.dir_rel.split("/")[-1]
        out.append(
            Deployment(
                final=targets.home / "plugins" / plugin_dirname / "prompts",
                target_dir=targets.home / "plugins" / plugin_dirname,
                files=files,
                is_dir=True,
                surface=SURFACE_COPILOT,
                label=f"plugin-assets-{plugin.name}",
            )
        )
    # Global instructions ride along with every plugin install.
    for comp_key, comp in sorted(ctx.index.components.items()):
        if comp_key[0] != "instruction":
            continue
        if not comp.source_path.startswith(".github/instructions/"):
            continue
        src_name = next(iter(comp.files))
        out.append(
            Deployment(
                final=targets.instructions_dir / src_name,
                target_dir=targets.instructions_dir,
                files={src_name: comp.files[src_name]},
                is_dir=False,
                surface=SURFACE_COPILOT,
                label=f"instruction-{comp_key[1]}",
            )
        )
    return out


def _meta_installed_via(step: PlanStep) -> str:
    if step.installed_via == "all":
        return "install-all"
    if step.installed_via.startswith("bundle:"):
        return step.installed_via  # [ORG-v2]/S4: the plan now spells the
        # bundle attribution bundle:<name> directly (enum surface)
    if step.installed_via.startswith("plugin:"):
        return "bundle:" + step.installed_via.split(":", 1)[1]
    return "manual"


def _bundle_owned_via(targets: CopilotTargets, plugin_name: str) -> str | None:
    """The bundle attribution currently on the registry's _meta.json, or None.

    Reads the deployed meta directly so the caller can preserve the exact
    "bundle:<name>" spelling (unreadable/absent meta -> None)."""
    meta_path = targets.plugins_registry / plugin_name / "_meta.json"
    if not meta_path.is_file():
        return None
    import json

    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    via = str(data.get("installed_via", "")) if isinstance(data, dict) else ""
    return via if via.startswith("bundle:") else None


def _registration_is_bundle_noop(targets: CopilotTargets, plugin, ctx: RunContext) -> bool:
    """True when re-registering `plugin` would write only churn: the dir is
    bundle-owned AND its payload (plugin.json) is byte-identical to the
    source — the registration stamp/attribution are already correct."""
    owned_via = _bundle_owned_via(targets, plugin.name)
    if owned_via is None:
        return False
    plugin_dirname = plugin.dir_rel.split("/")[-1]
    deployed_json = targets.plugins_registry / plugin_dirname / "plugin.json"
    source_json = ctx.source_root / plugin.dir_rel / "plugin.json"
    try:
        return deployed_json.is_file() and source_json.is_file() and (
            deployed_json.read_bytes() == source_json.read_bytes()
        )
    except OSError:
        return False


def _meta_owned_by_bundle(targets: CopilotTargets, plugin_name: str) -> bool:
    meta_path = targets.plugins_registry / plugin_name / "_meta.json"
    if not meta_path.exists():
        return False
    import json

    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return False
    return str(data.get("installed_via", "")).startswith("bundle:")
