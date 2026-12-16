"""tool-profiles.yaml rule: structure, grant hygiene, agent cross-checks.

Categories: ``tool_profiles`` (structure), ``permissions`` (grant
breadth), ``agents`` (agents referencing unknown profiles).

The known vocabulary is module state seeded from the defaults below and
extendable per deployment via the scoring-config ``known_tools`` /
``known_namespaces`` extras (the CLI resets it after every run).
"""
from __future__ import annotations

from ..model import ConfigShieldError, Finding
from ..surface import KIND_AGENT, KIND_PROFILES

#: Native (non-namespaced) tool vocabulary of the GCW surface. A name
#: outside this set is the "wrong toolReferenceName" incident class
#: (2026-08-05 edit-failure): the agent silently runs without the tool.
#: Extend per deployment via the ``known_tools`` scoring-config extra.
DEFAULT_KNOWN_NATIVE = frozenset({
    "read", "search", "todos", "web", "edit", "execute", "browser",
    "agent", "vscode",
    "configureNotebook", "configurePythonEnvironment",
    "getPythonEnvironmentInfo", "getPythonExecutableCommand",
    "installNotebookPackages", "installPythonPackage",
    "listNotebookPackages", "containerToolsConfig",
    "dbclient-executeQuery", "dbclient-getDatabases", "dbclient-getTables",
})

#: Grant namespaces with adapter materialization contracts. ``mcp`` is
#: reserved for MCP-server wildcards (always flagged as a breadth grant).
DEFAULT_KNOWN_NAMESPACES = frozenset({
    "vesma", "blender", "a2a-orchestrator", "mcp",
})

# `budget` is the machine-readable tool-surface budget block (plan_ref
# ECC/F0/S2, consumed by `scripts/tool_budget_audit check`): audit data
# that grants nothing — tool grants still live only in `profiles`.
KNOWN_TOP_KEYS = frozenset({"version", "profiles", "role_defaults", "budget"})

_KNOWN_NATIVE: set[str] = set(DEFAULT_KNOWN_NATIVE)
_KNOWN_NAMESPACES: set[str] = set(DEFAULT_KNOWN_NAMESPACES)


def configure_known(tools: list, namespaces: list) -> None:
    """Extend the known tool/namespace vocabulary (deployment extras)."""
    for label, values, target in (("known_tools", tools, _KNOWN_NATIVE),
                                  ("known_namespaces", namespaces,
                                   _KNOWN_NAMESPACES)):
        for value in values:
            if not isinstance(value, str) or not value:
                raise ConfigShieldError(
                    f"scoring config: {label} entries must be non-empty strings")
            target.add(value)


def reset_known() -> None:
    _KNOWN_NATIVE.clear()
    _KNOWN_NATIVE.update(DEFAULT_KNOWN_NATIVE)
    _KNOWN_NAMESPACES.clear()
    _KNOWN_NAMESPACES.update(DEFAULT_KNOWN_NAMESPACES)


def _doc(ctx):
    for item in ctx.files:
        if item.kind == KIND_PROFILES and not item.read_issue \
                and item.parse_error == "":
            return item
    return None


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    item = _doc(ctx)
    if item is None:
        return findings  # unreadable/unparseable: structure rule already fired

    doc = item.doc
    if not isinstance(doc, dict) or not isinstance(doc.get("profiles"), dict):
        findings.append(Finding(
            rule_id="GCW-TP-001", category="misconfiguration", severity="high",
            title="tool-profiles.yaml has no profiles mapping (fail-closed)",
            path=item.relpath, line=1, structural_key="no-profiles"))
        return findings

    for key in sorted(set(doc) - KNOWN_TOP_KEYS):
        findings.append(Finding(
            rule_id="GCW-TP-002", category="tool_profiles", severity="low",
            title="Unknown top-level key in tool-profiles.yaml",
            path=item.relpath, line=1, detail=f"key={key}",
            structural_key=f"topkey:{key}"))

    version = doc.get("version")
    if version is None or not isinstance(version, int) or isinstance(version, bool):
        findings.append(Finding(
            rule_id="GCW-TP-003", category="tool_profiles", severity="low",
            title="tool-profiles.yaml version missing or not an integer",
            path=item.relpath, line=1, detail=f"version={version!r}",
            structural_key="version"))

    profiles: dict = doc["profiles"]
    known_native = _KNOWN_NATIVE
    known_ns = _KNOWN_NAMESPACES

    profile_names: set[str] = set()
    for name in sorted(profiles):
        profile_names.add(name)
        profile = profiles[name]
        if not isinstance(profile, dict) or not isinstance(profile.get("tools"), list):
            findings.append(Finding(
                rule_id="GCW-TP-004", category="misconfiguration", severity="high",
                title="Profile without a tools list (fail-closed)",
                path=item.relpath, line=1, detail=f"profile={name}",
                structural_key=f"profile-shape:{name}"))
            continue
        tools = profile["tools"]
        if not tools:
            findings.append(Finding(
                rule_id="GCW-TP-005", category="tool_profiles", severity="low",
                title="Profile grants no tools",
                path=item.relpath, line=1, detail=f"profile={name}",
                structural_key=f"empty:{name}"))
        for tool in tools:
            findings.extend(_check_tool(item, name, tool, known_native, known_ns))

    # cross-check: every agent frontmatter tool_profile must exist
    for agent in ctx.md_files(KIND_AGENT):
        fm = agent.fm or {}
        ref = fm.get("tool_profile")
        if isinstance(ref, str) and ref and ref not in profile_names:
            findings.append(Finding(
                rule_id="GCW-AG-002", category="agents", severity="medium",
                title="Agent references an unknown tool profile",
                path=agent.relpath, line=1, detail=f"profile={ref}",
                structural_key=f"profile-ref:{ref}"))
    return findings


def _check_tool(item, profile: str, tool, known_native, known_ns) -> list[Finding]:
    if not isinstance(tool, str) or not tool:
        return [Finding(
            rule_id="GCW-TP-008", category="tool_profiles", severity="medium",
            title="Non-string tool grant",
            path=item.relpath, line=1, detail=f"profile={profile}",
            structural_key=f"tool-type:{profile}")]
    if tool == "*":
        return [Finding(
            rule_id="GCW-PM-001", category="permissions", severity="high",
            title="Bare wildcard grant ('*') — all tools",
            path=item.relpath, line=1, detail=f"profile={profile}",
            structural_key=f"grant:*:{profile}")]
    if "/" in tool:
        ns, _, rest = tool.partition("/")
        if ns not in known_ns:
            return [Finding(
                rule_id="GCW-TP-006", category="tool_profiles", severity="medium",
                title="Grant from an unknown namespace",
                path=item.relpath, line=1, detail=f"profile={profile} tool={tool}",
                structural_key=f"grant:{tool}:{profile}")]
        if rest == "*":
            severity = "medium" if ns == "mcp" else "low"
            rule_id = "GCW-PM-002" if ns == "mcp" else "GCW-PM-003"
            title = ("Full MCP wildcard grant ('mcp/*')"
                     if ns == "mcp" else
                     f"Namespace-wide wildcard grant ('{ns}/*')")
            return [Finding(
                rule_id=rule_id, category="permissions", severity=severity,
                title=title,
                path=item.relpath, line=1, detail=f"profile={profile} tool={tool}",
                structural_key=f"grant:{tool}:{profile}")]
        return []
    if tool not in known_native:
        return [Finding(
            rule_id="GCW-TP-007", category="tool_profiles", severity="medium",
            title="Unknown native tool name (toolReferenceName incident class)",
            path=item.relpath, line=1, detail=f"profile={profile} tool={tool}",
            structural_key=f"grant:{tool}:{profile}")]
    return []
