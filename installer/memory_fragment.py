"""The W4 subagent memory fragment — one managed constant set (archcom 149def1f).

Why this module exists: 0 of 51 agent profiles carried memory-tool grants
and 54.5% of subagents ran without memory access (audit П-11, card
1b4ab8a5). W4 grants the five vesma memory tools to 15 key roles as a
MANAGED FRAGMENT — a single definition point that survives parity bumps of
the tool-profile catalog and the role bodies, the way the graph-grant set
is managed in ``tool-profiles.yaml``'s header. Runtime injection was
REJECTED by the architectural committee — this slice grants, it never
injects.

The fragment lives in three places that must agree (gate:
``scripts/check_memory_fragment.py``, wired into ``make verify`` after
``check_memory_handoff``):

1. ``tool-profiles.yaml`` — the 9 target profiles carry the five canon
   grants ``vesma/<tool>`` (TARGET_PROFILES);
2. the 15 role bodies ``agents/<stem>.agent.md`` — each carries the
   canonical one-liner (MEMORY_ONE_LINER; the anchor surface is the five
   tool names verbatim — a body may adapt the wording around them, but the
   names must stand);
3. the vesma server itself — the committed MCP schema snapshot
   ``schemas/vesma-memory-tools.json`` (refreshed live by
   ``scripts/refresh_vesma_memory_schema.py``; CI has no vesma install and
   runs the gate from the committed file).

How the grants materialize on zcode: the canon grammar ``vesma/<tool>``
single is renamed to ``mcp__plugin_vesma_vesma__<tool>`` by BOTH zcode
channels — the plugin-pack builder (the ``_MCP_PLUGIN_PREFIXES`` registry,
one-organism SY-01) and the install bridge (namespace unified 2026-12-16,
card gcw-converter-namespace-fix: zcode binds MCP session tools only under
``mcp__plugin_<pluginId>_<serverName>__``).
ZCODE_FORMS is DERIVED by calling the builder's rename function
(``zcode_tools``) — never re-derived by hand, so a renamed/unclassified
vesma carrier dies loudly at import instead of silently mis-namespacing.
"""
from __future__ import annotations

from collections import Counter

from installer.zcode_plugin_build import zcode_tools

#: Snapshot schema version (bump on any incompatible shape change).
SNAPSHOT_SCHEMA_VERSION = 1

#: Repo-relative home of the committed MCP schema snapshot.
SNAPSHOT_REL = "schemas/vesma-memory-tools.json"

#: The five vesma memory tools the fragment grants — canonical server
#: names, exactly as ``vesma mcp-server`` lists them (tools/list).
MEMORY_TOOLS: tuple[str, ...] = (
    "vesma_recall_context",
    "vesma_search",
    "vesma_save_context",
    "vesma_add",
    "vesma_assemble_context",
)

#: The canon ``<server>/<tool>`` grant forms the 9 tool profiles carry.
MEMORY_GRANTS: tuple[str, ...] = tuple(f"vesma/{tool}" for tool in MEMORY_TOOLS)

#: The 15 role stems (``agents/<stem>.agent.md``) the fragment covers.
TARGET_ROLES: tuple[str, ...] = (
    "executor",
    "agent-architect",
    "git-workflow-specialist",
    "docs-writer",
    "tech-writer",
    "code-reviewer",
    "tech-lead",
    "senior-system-engineer",
    "senior-qa-engineer",
    "senior-security-engineer",
    "senior-frontend-developer",
    "senior-dba",
    "sre-devops",
    "task-manager",
    "troubleshooter",
)

#: The 9 tool profiles the 15 roles resolve to (each must carry ALL five
#: grants — explicit singles even where a ``vesma/*`` wildcard is present,
#: the loud-edit rule of the graph set).
TARGET_PROFILES: tuple[str, ...] = (
    "implementer",
    "implementer-backend",
    "orchestrator",
    "writer",
    "qa",
    "security-auditor",
    "dba",
    "devops",
    "task-orchestrator",
)

#: The canonical one-liner the 15 role bodies anchor. The five backticked
#: tool names are the PIN SURFACE (checked verbatim, word-bounded); the
#: surrounding wording is the recommended shared form — bodies may adapt
#: it, never the names. Contains none of the canon literals the
#: memory-handoff gate forbids: the prose is client-side tool guidance
#: only, the canon itself stays owned by the vesma pack.
MEMORY_ONE_LINER: str = (
    "**Memory (vesma tools):** recall project context at session start "
    "(`vesma_recall_context`); search memory before decisions "
    "(`vesma_search`); checkpoint significant state (`vesma_save_context`); "
    "record durable gotchas/decisions (`vesma_add`); apply "
    "`vesma_assemble_context` before substantive answers — or use the "
    "assembled block provided by the orchestrator, if one is given. "
    "Skip silently if the vesma tools are absent."
)


def zcode_forms() -> tuple[str, ...]:
    """The materialized zcode names of the fragment grants — derived by
    REUSING the plugin-pack builder's rename logic (``zcode_tools``), so
    the fragment and the pack can never disagree about the spelling. A
    carrier unclassification (e.g. ``vesma`` dropped from
    ``_MCP_PLUGIN_PREFIXES``) raises the builder's loud ``BuildRefused``
    here, at import of the fragment — never a silent bare-MCP leak."""
    return tuple(
        zcode_tools(list(MEMORY_GRANTS), agent="memory_fragment", stats=Counter())
    )


#: The expected materialized names, evaluated once at import (the constant
#: the contract gate and tests pin): mcp__plugin_vesma_vesma__<tool> x5.
ZCODE_FORMS: tuple[str, ...] = zcode_forms()
