#!/usr/bin/env python3
"""Refresh schemas/vesma-memory-tools.json from a live `vesma mcp-server`.

The W4 memory-fragment contract gate (``scripts/check_memory_fragment.py``,
a hard step of ``make verify``) compares the managed fragment against the
committed MCP schema snapshot. CI has no vesma install — the snapshot is a
COMMITTED artifact and the gate works from the file; this live probe is the
developer/release-gate option that keeps the snapshot honest.

What it does: spawn ``vesma mcp-server`` over stdio, run the MCP handshake
(initialize → notifications/initialized → tools/list), and rewrite the
snapshot with ONLY the tool names + the server version. The snapshot is
secret-free by construction — names and a version string, nothing else, no
timestamps (a deterministic file; a re-run over the same server produces
identical bytes).

Honesty contract: when the ``vesma`` CLI is unavailable, does not answer,
or answers malformed — refuse LOUDLY (exit 1, instruction on stderr) and
leave the committed snapshot untouched. A silently stale snapshot would
defeat the whole contract; a refused refresh is visible and fixable.

Usage:
    python3 scripts/refresh_vesma_memory_schema.py            # write snapshot
    python3 scripts/refresh_vesma_memory_schema.py --check    # compare only
    python3 scripts/refresh_vesma_memory_schema.py --cli PATH # another binary
"""

from __future__ import annotations

import argparse
import json
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

REPO_DEFAULT = Path(__file__).resolve().parents[1]
if str(REPO_DEFAULT) not in sys.path:
    sys.path.insert(0, str(REPO_DEFAULT))  # the `installer` package lives here

from installer.memory_fragment import (  # noqa: E402
    SNAPSHOT_REL,
    SNAPSHOT_SCHEMA_VERSION,
)

#: Protocol version announced in the initialize request. Any modern MCP
#: server negotiates down; the probe does not depend on the negotiated value.
_PROTOCOL_VERSION = "2024-11-05"

#: Seconds the probe waits for any single server response before refusing.
#: A healthy local stdio server answers in well under a second; the budget
#: covers cold starts (uv/python resolution inside the CLI wrapper).
_TIMEOUT_SECONDS = 30.0


def _build_snapshot(server_version: str, tools: list[str]) -> dict:
    """The snapshot payload: names + server version, nothing else."""
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "server_version": server_version,
        "tools": sorted(tools),
    }


def _request(proc: subprocess.Popen[str], payload: dict, responses: "queue.Queue[str]") -> dict:
    """Send one JSON-RPC request, return the first response with its id.

    Responses the server pushes that are not answers (log-level
    notifications, other ids) are consumed and skipped; the watchdog thread
    keeps reading stdout so a chatty server cannot deadlock the pipe."""
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    deadline = threading.Event()
    timer = threading.Timer(_TIMEOUT_SECONDS, deadline.set)
    timer.start()
    try:
        while not deadline.is_set():
            try:
                line = responses.get(timeout=0.5)
            except queue.Empty:
                continue
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except ValueError:
                continue  # a non-JSON log line — skip, never crash the probe
            if isinstance(message, dict) and message.get("id") == payload.get("id"):
                return message
        raise TimeoutExpiredError(f"no response to id={payload.get('id')} "
                                  f"within {_TIMEOUT_SECONDS}s")
    finally:
        timer.cancel()


class TimeoutExpiredError(Exception):
    """The server did not answer in time — a loud probe refusal."""


def _reader(proc: subprocess.Popen[str], responses: "queue.Queue[str]") -> None:
    """Push stdout lines into the queue until the pipe closes."""
    assert proc.stdout is not None
    for line in proc.stdout:
        responses.put(line)


def probe(cli: str) -> tuple[str, list[str]]:
    """Run the stdio handshake against `cli mcp-server`; (server_version, tool names).

    Raises ProbeError (with the instruction text) on every failure mode:
    missing binary, spawn failure, timeout, malformed/errored response,
    empty tools list."""
    if shutil.which(cli) is None and not Path(cli).is_file():
        raise ProbeError(f"`{cli}` is not on PATH — install the vesma CLI first "
                         "(the memory canon ships from the vesma project; see "
                         "`vesma integration setup`)")
    try:
        proc = subprocess.Popen(
            [cli, "mcp-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError as exc:
        raise ProbeError(f"cannot spawn `{cli} mcp-server`: {exc}") from None
    responses: "queue.Queue[str]" = queue.Queue()
    reader = threading.Thread(target=_reader, args=(proc, responses), daemon=True)
    reader.start()
    try:
        init = _request(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": _PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "gcw-memory-schema-refresh", "version": "1.0"},
                },
            },
            responses,
        )
        if "error" in init:
            raise ProbeError(f"initialize refused: {init['error']}")
        result = init.get("result") or {}
        server_version = str((result.get("serverInfo") or {}).get("version", ""))
        # The notification has no id and expects no response.
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()
        listing = _request(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, responses)
        if "error" in listing:
            raise ProbeError(f"tools/list refused: {listing['error']}")
        listed_tools = (listing.get("result") or {}).get("tools") or []
        names = [str(t.get("name", "")) for t in listed_tools]
        if not names or not all(names):
            raise ProbeError("tools/list returned no usable tool names — "
                             "refusing to write an empty snapshot")
        return server_version, names
    except TimeoutExpiredError as exc:
        raise ProbeError(f"`{cli} mcp-server` did not answer: {exc}") from None
    except BrokenPipeError:
        raise ProbeError(f"`{cli} mcp-server` closed the pipe mid-handshake "
                         "(server crashed or refused the connection)") from None
    finally:
        try:
            proc.stdin.close()
        except (OSError, ValueError):
            pass
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


class ProbeError(Exception):
    """The live probe failed — loud refusal, snapshot untouched."""


def load_snapshot(path: Path) -> dict:
    """Parse the committed snapshot; ValueError on a malformed file."""
    text = path.read_text(encoding="utf-8")
    doc = json.loads(text)
    if not isinstance(doc, dict) or not isinstance(doc.get("tools"), list):
        raise ValueError("snapshot must be an object with a tools: list")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cli", default="vesma", help="vesma CLI binary (default: vesma)")
    ap.add_argument(
        "--root",
        default=None,
        help="repo root (default: the repo this script lives in)",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="probe and compare against the committed snapshot WITHOUT rewriting it",
    )
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_DEFAULT
    snapshot_path = root / SNAPSHOT_REL

    try:
        server_version, names = probe(args.cli)
    except ProbeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print(
            "The committed snapshot was NOT touched. Fix the vesma install "
            "and re-run; CI relies on the committed file (do not hand-edit it — "
            "it is written only by this probe).",
            file=sys.stderr,
        )
        return 1

    fresh = _build_snapshot(server_version, names)
    if args.check:
        if not snapshot_path.is_file():
            print(f"STALE: {snapshot_path} does not exist — run without --check "
                  "to write it", file=sys.stderr)
            return 1
        try:
            committed = load_snapshot(snapshot_path)
        except (OSError, ValueError) as exc:
            print(f"ERROR: committed snapshot unreadable: {exc}", file=sys.stderr)
            return 1
        if committed == fresh:
            print(f"✓ snapshot fresh: {len(fresh['tools'])} tools, "
                  f"server {fresh['server_version']}")
            return 0
        stale = sorted(set(fresh["tools"]) - set(committed["tools"]))
        gone = sorted(set(committed["tools"]) - set(fresh["tools"]))
        print(f"STALE: committed snapshot differs from live server "
              f"(committed server {committed.get('server_version', '?')!r}, "
              f"live {fresh['server_version']!r})", file=sys.stderr)
        if stale:
            print(f"  new on the server (not in snapshot): {stale}", file=sys.stderr)
        if gone:
            print(f"  in snapshot but gone from the server: {gone}", file=sys.stderr)
        print("Re-run without --check to rewrite the snapshot, then commit it.",
              file=sys.stderr)
        return 1

    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
    print(f"✓ snapshot written: {snapshot_path} "
          f"({len(fresh['tools'])} tools, server {fresh['server_version']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
