"""Entry point: ``python -m hermes_bridge_mcp`` (stdio MCP transport).

Logging goes to stderr only — stdout is the MCP protocol channel.
"""

from __future__ import annotations

import logging
import os
import sys

from .server import build_server
from .vesma_client import VesmaClient


def main() -> None:
    logging.basicConfig(
        stream=sys.stderr,
        level=os.environ.get("HERMES_BRIDGE_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    server = build_server(VesmaClient())
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
