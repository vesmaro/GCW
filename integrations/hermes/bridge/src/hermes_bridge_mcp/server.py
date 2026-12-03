"""hermes-bridge-mcp server: one read-only tool, ``hermes_recall_project``.

Phase 0 prototype surface (contract.md §4, Phase 0 — Spike). The tool is a
proxy to vesma recall scoped by project slug:

- with a ``query``: hybrid search via ``vesma_search``, published entries
  only (raw/processing memory never leaves the store through this bridge);
- without: latest session checkpoint via ``vesma_recall_context``.

All failures return a structured ``{"ok": false, "error": ...}`` payload
instead of raising, so the calling side always gets a machine-readable
answer. (MCP isError semantics are a deliberate simplification here —
flagged for the Phase 0 MVP review.)
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from mcp.server.mcpserver import MCPServer

from .vesma_client import VesmaBackendError, VesmaClient

logger = logging.getLogger("hermes_bridge.server")

PROJECT_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
DEFAULT_LIMIT = 5
MAX_LIMIT = 20
MAX_QUERY_LEN = 512


def validate_recall_args(project_slug: str, query: str, limit: int) -> tuple[str, str, int]:
    """Boundary validation for the single tool. Raises ValueError on bad input."""
    if not isinstance(project_slug, str) or not PROJECT_SLUG_RE.match(project_slug):
        raise ValueError(f"project_slug must match {PROJECT_SLUG_RE.pattern!r}, got {project_slug!r}")
    query = (query or "").strip()
    if len(query) > MAX_QUERY_LEN:
        raise ValueError(f"query must be at most {MAX_QUERY_LEN} chars, got {len(query)}")
    try:
        limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"limit must be an integer, got {limit!r}") from exc
    limit = max(1, min(limit, MAX_LIMIT))
    return project_slug, query, limit


async def recall_project(
    client: VesmaClient,
    project_slug: str,
    query: str = "",
    limit: int = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Proxy one recall request to vesma. Read-only; published-only for search."""
    try:
        project_slug, query, limit = validate_recall_args(project_slug, query, limit)
    except ValueError as exc:
        logger.warning("recall_project rejected invalid arguments: %s", exc)
        return {
            "ok": False,
            "error": {"kind": "invalid_arguments", "message": str(exc)},
        }
    started = time.monotonic()
    try:
        if query:
            backend = "vesma_search"
            result = await client.call_tool_readonly(
                backend,
                {"query": query, "project": project_slug, "limit": limit, "status": "published"},
            )
        else:
            backend = "vesma_recall_context"
            result = await client.call_tool_readonly(backend, {"project": project_slug})
    except VesmaBackendError as exc:
        logger.error(
            "recall_project failed project=%s backend=%s error=%s", project_slug, backend if query else "vesma_recall_context", exc
        )
        return {
            "ok": False,
            "error": {"kind": "backend_unavailable", "message": str(exc)},
        }
    elapsed_ms = int((time.monotonic() - started) * 1000)
    logger.info(
        "recall_project ok project=%s backend=%s limit=%d took_ms=%d",
        project_slug,
        backend,
        limit,
        elapsed_ms,
    )
    return {"ok": True, "backend": backend, "project": project_slug, "result": result}


def build_server(client: VesmaClient | None = None) -> MCPServer:
    """Assemble the MCP server with exactly one read-only tool."""
    vesma = client if client is not None else VesmaClient()
    server = MCPServer("hermes-bridge-mcp")

    @server.tool()
    async def hermes_recall_project(
        project_slug: str, query: str = "", limit: int = DEFAULT_LIMIT
    ) -> dict[str, Any]:
        """Recall a project's memory from vesma (read-only, published entries only).

        With a query: hybrid search scoped to the project slug.
        Without a query: the project's latest session checkpoint context.
        Returns {"ok": true, ...} or {"ok": false, "error": {...}}.
        """
        return await recall_project(vesma, project_slug, query=query, limit=limit)

    return server
