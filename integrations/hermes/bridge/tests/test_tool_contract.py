"""Contract tests for the Phase 0 prototype surface.

Transport-light by design: the tool handler is exercised through the plain
``recall_project`` function with a fake backend, so no child process is
spawned here. The read-only allowlist is tested against the real
``VesmaClient`` (the check fires before any process spawn).
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from hermes_bridge_mcp.server import recall_project, validate_recall_args
from hermes_bridge_mcp.vesma_client import VesmaBackendError, VesmaClient


def run(coro):
    return asyncio.run(coro)


class FakeVesmaClient:
    """Records calls; never spawns anything."""

    def __init__(self, raise_on: str | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.raise_on = raise_on

    async def call_tool_readonly(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.raise_on is not None:
            raise VesmaBackendError(self.raise_on)
        self.calls.append((tool, arguments))
        return {"is_error": False, "texts": ['{"stub": true}']}


# --- boundary validation -------------------------------------------------------

@pytest.mark.parametrize("bad", ["", "UPPER", "has space", "../etc", "-lead", None, 42])
def test_slug_validation_rejects_bad_slugs(bad):
    with pytest.raises(ValueError):
        validate_recall_args(bad, "", 5)


def test_limit_clamped_into_range():
    assert validate_recall_args("example-project", "", 0)[2] == 1
    assert validate_recall_args("example-project", "", 999)[2] == 20
    assert validate_recall_args("example-project", "", 7)[2] == 7


def test_query_over_length_limit_rejected():
    with pytest.raises(ValueError):
        validate_recall_args("example-project", "x" * 513, 5)


# --- routing -------------------------------------------------------------------

def test_query_routes_to_published_search():
    fake = FakeVesmaClient()
    result = run(recall_project(fake, "example-project", query="hermes session api", limit=3))
    assert result["ok"] is True
    assert result["backend"] == "vesma_search"
    tool, args = fake.calls[0]
    assert tool == "vesma_search"
    assert args == {
        "query": "hermes session api",
        "project": "example-project",
        "limit": 3,
        "status": "published",
    }


def test_empty_query_routes_to_recall_context():
    fake = FakeVesmaClient()
    result = run(recall_project(fake, "gcw", query="   "))
    assert result["ok"] is True
    assert result["backend"] == "vesma_recall_context"
    assert fake.calls[0] == ("vesma_recall_context", {"project": "gcw"})


# --- failure mode --------------------------------------------------------------

def test_backend_down_returns_structured_error():
    fake = FakeVesmaClient(raise_on="cannot start vesma MCP backend")
    result = run(recall_project(fake, "gcw", query="anything"))
    assert result["ok"] is False
    assert result["error"]["kind"] == "backend_unavailable"


def test_invalid_arguments_return_structured_error_not_exception():
    fake = FakeVesmaClient()
    result = run(recall_project(fake, "BAD SLUG!!", query="x"))
    assert result["ok"] is False
    assert result["error"]["kind"] == "invalid_arguments"
    assert fake.calls == []  # nothing reached the backend


# --- read-only guarantee -------------------------------------------------------

@pytest.mark.parametrize("write_tool", ["vesma_add", "vesma_save_context", "vesma_tags", "vesma_delete"])
def test_write_tools_never_pass_allowlist(write_tool):
    client = VesmaClient(command=["true"])  # would spawn instantly if reached
    with pytest.raises(VesmaBackendError):
        run(client.call_tool_readonly(write_tool, {}))


def test_default_command_from_env(monkeypatch):
    monkeypatch.setenv("HERMES_BRIDGE_VESMA_CMD", "/opt/vesma/bin/vesma mcp-server --config /tmp/c.yaml")
    from hermes_bridge_mcp.vesma_client import default_vesma_command

    assert default_vesma_command() == ["/opt/vesma/bin/vesma", "mcp-server", "--config", "/tmp/c.yaml"]
