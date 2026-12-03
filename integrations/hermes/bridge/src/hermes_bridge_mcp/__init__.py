"""hermes-bridge-mcp — Phase 0 prototype (read-only, single tool).

PROTOTYPE for review. Not wired into any runtime, not registered in any
MCP client config. See README.md for the spike verdict and boundaries.
"""

from .server import build_server, recall_project
from .vesma_client import ALLOWED_VESMA_TOOLS, VesmaBackendError, VesmaClient

__version__ = "0.0.1a0"

__all__ = [
    "ALLOWED_VESMA_TOOLS",
    "VesmaBackendError",
    "VesmaClient",
    "build_server",
    "recall_project",
    "__version__",
]
