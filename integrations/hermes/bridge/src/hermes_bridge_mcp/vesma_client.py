"""Read-only client to the vesma MCP server (stdio spawn).

The bridge never talks HTTP and never starts long-lived servers: for each
call it spawns ``vesma mcp-server`` as a child process, speaks MCP over the
child's stdin/stdout, and tears the child down within the SAME task.

Lifecycle is per-call on purpose: the MCP stdio transport is an anyio
task-group context manager, which must be entered and exited inside one
task — a persistent connection entered in one tools/call handler and
closed from another raises "Attempted to exit a cancel scope..." and kills
the backend (observed live in the Phase 0 spike). A persistent worker task
is an MVP optimization, not a prototype concern; recall calls are infrequent
and read-only, so the ~1-2 s spawn cost is acceptable.

Only read-only vesma tools are ever called — the allowlist below is
enforced in code, not by convention.
"""

from __future__ import annotations

import logging
import os
import shlex
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger("hermes_bridge.vesma")

# The only vesma tools this bridge may ever call. Both are pure reads;
# write-path tools (vesma_add, vesma_save_context, vesma_tags, ...) are
# deliberately absent so Phase 0 cannot widen the spoofing surface
# (contract.md §5, accepted risk: Phase 0 is read-only).
ALLOWED_VESMA_TOOLS = frozenset({"vesma_search", "vesma_recall_context"})

DEFAULT_VESMA_CMD = "vesma mcp-server"


def default_vesma_command() -> list[str]:
    """Command used to spawn the vesma MCP backend (env-overridable)."""
    raw = os.environ.get("HERMES_BRIDGE_VESMA_CMD", DEFAULT_VESMA_CMD)
    parts = shlex.split(raw)
    if not parts:
        raise VesmaBackendError("HERMES_BRIDGE_VESMA_CMD resolves to an empty command")
    return parts


class VesmaBackendError(RuntimeError):
    """The vesma MCP backend is unreachable, misconfigured, or failed a call."""


class VesmaClient:
    """Allowlist-guarded, per-call MCP client over a spawned ``vesma mcp-server``."""

    def __init__(self, command: list[str] | None = None) -> None:
        self._command = list(command) if command is not None else default_vesma_command()

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        params = StdioServerParameters(command=self._command[0], args=self._command[1:])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session

    async def call_tool_readonly(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call a whitelisted read-only vesma tool; return a plain dict payload."""
        if tool not in ALLOWED_VESMA_TOOLS:
            raise VesmaBackendError(f"tool {tool!r} is not on the read-only allowlist")
        try:
            async with self._session() as session:
                result = await session.call_tool(tool, arguments)
        except VesmaBackendError:
            raise
        except Exception as exc:  # noqa: BLE001 — normalized into the typed error below
            raise VesmaBackendError(f"vesma call {tool!r} failed: {exc}") from exc

        texts: list[str] = []
        for block in result.content:
            text = getattr(block, "text", None)
            if isinstance(text, str):
                texts.append(text)
        return {"is_error": bool(result.is_error), "texts": texts}
