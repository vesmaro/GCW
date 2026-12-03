"""Profile package: harness-specific path mapping + translations (§1.4).

The engine core knows nothing about harnesses; each profile module is
"данные + трансляции": path templates per kind, translation functions
inherited VERBATIM from the three legacy installers (imported, not
re-implemented — so dual-run byte parity is structural, not aspirational),
and the surface layout for ownership records.
"""

from installer.profiles.copilot import CopilotProfile, CopilotTargets  # noqa: F401
from installer.profiles.pi import PiProfile, PiTargets  # noqa: F401
from installer.profiles.zcode import ZcodeProfile, ZcodeTargets  # noqa: F401

PROFILES = {
    "copilot": CopilotProfile,
    "zcode": ZcodeProfile,
    "pi": PiProfile,
}


def get_profile(name: str):
    try:
        return PROFILES[name]
    except KeyError:
        raise KeyError(f"unknown profile {name!r} (known: {sorted(PROFILES)})") from None


def resolve_targets(
    profile: str,
    *,
    home=None,
    agents_dir=None,
    agent_dir=None,
    source_root=None,
):
    """Build the profile's Targets from explicit args > env > defaults
    (the legacy resolution order, design §1). `home` means the profile's
    storage root: zhome for zcode, .copilot root for copilot; pi takes
    agents_dir/agent_dir separately (PI_AGENTS_DIR / PI_AGENT_DIR)."""
    import os
    from pathlib import Path

    from installer.profiles.copilot import CopilotTargets
    from installer.profiles.pi import PiTargets
    from installer.profiles.zcode import ZcodeTargets

    if profile == "zcode":
        zhome = Path(home or os.environ.get("ZCODE_HOME") or (Path.home() / ".zcode"))
        return ZcodeTargets(zhome=zhome)
    if profile == "copilot":
        copilot_home = Path(
            home or os.environ.get("COPILOT_HOME") or (Path.home() / ".copilot")
        )
        return CopilotTargets(home=copilot_home)
    if profile == "pi":
        excl: tuple[str, ...] = ()
        excl_path = Path(source_root or "") / "integrations" / "pi" / "exclusions.txt"
        if source_root and excl_path.is_file():
            names = []
            for line in excl_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    names.append(line)
            excl = tuple(names)
        ad = Path(agents_dir or os.environ.get("PI_AGENTS_DIR") or (Path.home() / ".agents"))
        agd = Path(agent_dir or os.environ.get("PI_AGENT_DIR") or (Path.home() / ".pi" / "agent"))
        return PiTargets(agents_dir=ad, agent_dir=agd, exclusions=excl)
    raise KeyError(f"unknown profile {profile!r} (known: {sorted(PROFILES)})")
