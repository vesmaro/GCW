"""mcp/mcp.json rule: server risks, env exposure, supply chain."""
from __future__ import annotations

import re

from ..model import Finding
from ..secretlayer import _KEY_MARKER, _PLACEHOLDER  # shared value gates
from ..surface import KIND_MCP

_BOOTSTRAP_COMMANDS = frozenset({"npx", "uvx", "bunx"})
_PIN = re.compile(r"@[^/@]+$")


def _server_findings(item, name: str, server: dict) -> list[Finding]:
    findings: list[Finding] = []
    if not isinstance(server, dict):
        findings.append(Finding(
            rule_id="GCW-MCP-003", category="misconfiguration", severity="high",
            title="MCP server entry is not an object (fail-closed)",
            path=item.relpath, line=1, detail=f"server={name}",
            structural_key=f"server-shape:{name}"))
        return findings

    command = server.get("command")
    server_type = server.get("type")
    url = server.get("url")

    if url is not None or server_type in ("http", "sse", "streamable-http"):
        findings.append(Finding(
            rule_id="GCW-MCP-004", category="mcp", severity="low",
            title="Remote MCP endpoint (out-of-process trust decision)",
            path=item.relpath, line=1, detail=f"server={name}",
            structural_key=f"remote:{name}"))
    elif command is None and server_type is None:
        findings.append(Finding(
            rule_id="GCW-MCP-005", category="mcp", severity="medium",
            title="MCP server declares neither command nor type",
            path=item.relpath, line=1, detail=f"server={name}",
            structural_key=f"undefined:{name}"))

    if isinstance(command, str) and command in _BOOTSTRAP_COMMANDS:
        args = server.get("args")
        args = args if isinstance(args, list) else []
        package = next((a for a in args if isinstance(a, str) and not a.startswith("-")), "")
        accepts_yes = any(a in ("-y", "--yes", "-n") for a in args if isinstance(a, str))
        if package and accepts_yes and not _PIN.search(package):
            findings.append(Finding(
                rule_id="GCW-SC-001", category="supply_chain", severity="medium",
                title="Unpinned bootstrap package executed non-interactively",
                path=item.relpath, line=1,
                detail=f"server={name} package={package}",
                structural_key=f"npx:{name}:{package}"))

    env = server.get("env")
    if isinstance(env, dict):
        for key, value in env.items():
            if not isinstance(key, str) or not _KEY_MARKER.search(key):
                continue
            if not isinstance(value, str) or not value:
                continue
            if _PLACEHOLDER.match(value.strip()) or value.strip().startswith("$"):
                continue
            findings.append(Finding(
                rule_id="GCW-EXP-001", category="exposure", severity="medium",
                title="Credential-marked literal env value in MCP server config",
                path=item.relpath, line=1,
                detail=f"server={name} env={key} len={len(value)}",
                structural_key=f"env:{name}:{key}"))
    return findings


def run(ctx) -> list[Finding]:
    findings: list[Finding] = []
    for item in ctx.files:
        if item.kind != KIND_MCP:
            continue
        if item.read_issue or item.parse_error:
            continue  # structure rule already fired
        doc = item.doc
        if not isinstance(doc, dict) or not isinstance(doc.get("servers"), dict):
            findings.append(Finding(
                rule_id="GCW-MCP-001", category="misconfiguration", severity="high",
                title="mcp.json has no servers mapping (fail-closed)",
                path=item.relpath, line=1, structural_key="no-servers"))
            continue
        for name in sorted(doc["servers"]):
            findings.extend(_server_findings(item, name, doc["servers"][name]))
    return findings
