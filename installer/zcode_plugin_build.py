"""zcode channel plugin pack: the single build + policy + grammar-gate module.

Wave sync-automation, slice S1 (2026-12-15). Spec of record, in order:

- ``drafts/sync-wave-protocol-2026-12-15.md`` — the ratified wave core
  (D-S1/D-S2) and the fix slice FC-1..FC-8 (supersessions are binding);
- ``drafts/sync-wave-syseng-s1-2026-12-15.md`` — the S1 spec: §1 reuse
  mechanics, §2 gate contract E1..E10 + W1, §3 module shape/tests;
- ``drafts/sync-automation-design-2026-12-15.md`` — §3/N1 context.

Model: ``installer/vscode_plugin_build.py`` — one definition point for the
build + portability policy, a pure in-memory ``build_dist`` producing
``{rel-path: bytes}``, two gate layers BOTH before anything is written, then
``materialize``. S1 publishes nothing; the publish profile
(``installer/profiles/zcode_plugin.py``) is slice S2.

What is ported, from where (logic copied, never re-derived):

- from ``installer/vscode_plugin_build.py``: ``frontmatter_entries`` /
  ``join_frontmatter`` (the lossless frontmatter editor),
  ``_split_inline_list``, ``_collect_canon_skills`` (first-wins dedup with
  the byte-identity refusal), ``canon_prompts`` / ``canon_skill_names``,
  ``latest_version`` (the version is never invented), ``_walk_files`` /
  ``materialize``, the pure ``build_dist`` skeleton, ``Report``, the
  ``@@TOKEN@@`` leftover refusal of ``_render_templates``;
- from ``installer/translations.py``: ``COPILOT_TO_ZCODE_TOOLS`` (the
  builtin tool table — the same table the install channel uses) and
  ``agent_slug`` (the ``gcw-<stem>.md`` filename rules). NOT reused:
  ``_MCP_SINGLE_PREFIXES`` (they emit bare ``mcp__<server>__<tool>`` — hub
  defect class 2 in a plugin context), ``resolve_profile_tools`` (its
  canonical reorder does not match the pack grammar — the pack keeps the
  profile source order), ``convert_agent`` / ``translate_agent_body`` /
  adapter preamble / AGENTS.md machinery (install channel only — the pack
  carries hybrid frontmatter and verbatim bodies);
- from the hub marketplace validator ``tools/validate.py`` (FC-1): the
  grammar constants and the purity checks — see HUB_PIN below.

Hub validator pin (FC-1): ``COPILOT_NAMES``, ``ZCODE_BUILTIN_OK``,
``BARE_MCP_RE``, ``extract_tools``, ``check_tools_whitelist``, the
empty-``tools:`` checks and ``check_neutral`` below are a VERBATIM PORT of
the hub validator ``tools/validate.py``, pinned to the marketplace clone
``~/.zcode/cli/plugins/marketplaces/agent-plugins`` @
``46f5495afa3324617b50461a4a3995b674f9a01e`` (main, 2026-12-15;
``check_tools_whitelist`` :408-420 — ``*`` errs in the unknown-builtin
branch, the old ``:223`` exception is gone; empty ``tools:`` :438-439;
commands grammar :444-463; ``check_neutral`` :126-138). The constants are
SELF-CONTAINED DATA here — the build never reads the live hub file; the
lockstep port lives in ``tests/test_zcode_plugin_build.py``.

Conscious divergences from the hub validator (spec §2.3, FC-1/FC-2),
documented here once:

1. ``*`` wildcards: forbidden unconditionally (spec v2 §3). The hub at the
   pinned SHA also errors on ``*`` (unknown-builtin branch), so divergence
   #1 of the wave closed upstream — the builder keeps an explicit rule with
   its own refusal text anyway.
2. PyYAML missing = ERR in the builder (a pre-publish gate must not
   degrade); the hub warns outside CI and stays the second, post-publish
   layer.
3. ``tools:`` grammar is inline-only (``TOOLS_LINE_RE``): the converter
   emits only the inline form and refuses a block/flow form in the canon —
   ``TOOLS_LINE_RE`` is a builder convention, absent from the hub (FC-1
   finding).
4. E7/E8/E9/E10/E13 (manifest, marketplace fragment, role parity,
   composition + hygiene, neutrality extensions) are builder knowledge the
   hub partly lacks (it does not know the CHANGELOG or the canon).
5. A COMMAND without frontmatter fails the builder gate (E1); the hub at
   the pinned SHA skips frontmatter-less commands
   (``tools/validate.py`` :452-456 — ``continue``). The builder
   grammar-gates the whole emitted tree before publication, so it does
   not inherit the skip. Wording note: the "defect class 1..4" markers
   are the hub's AGENT grammar taxonomy (``tools:`` classes, spec §2);
   commands findings carry no class marker.

Hybrid frontmatter policy (D-S2, protocol finding 1): of a canon agent file
exactly ONE frontmatter block is touched — ``tools:`` (replaced in place,
or appended last when the canon carries none; the canon today carries none
in all 51 agents). ``name:`` stays verbatim (display forms — the hub role
parity gate compares name sets across channels), ``model_tier`` /
``tool_profile`` / ``tier`` / ``version`` / ``agents:`` stay verbatim, the
body stays verbatim byte-for-byte with no adapter preamble (50/51 live
files carry none; the one that does — ``gcw-researcher`` — is canon
content, FC-3, and body-verbatim preserves it). The slug lives only in the
output filename ``gcw-<stem>.md``. Explicit-wins (FC-6): an explicit canon
``tools:`` beats ``tool_profile:`` — no union.

models.yaml is NOT read (spec §3.2 deviation from the vscode builder
preflight, documented): ``model_tier:`` is pack-verbatim, never resolved.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from installer.translations import COPILOT_TO_ZCODE_TOOLS, agent_slug

try:
    import yaml
except ImportError:  # pragma: no cover - the gate refuses loudly instead
    yaml = None

# ── dist constants ───────────────────────────────────────────────────────────

PLUGIN_NAME = "gcw"
MANIFEST_REL = ".zcode-plugin/plugin.json"
MARKETPLACE_ENTRY_FILE = "marketplace-entry.json"
MARKETPLACE_ENTRY_SOURCE = "./plugins/gcw/zcode"
MARKETPLACE_ENTRY_NAME = "gcw"
EXPECTED_AUTHOR = {"name": "Korrnals"}
EXPECTED_LICENSE = "MIT"
# The exact manifest key set of the live instance (0.52.0 golden shape).
MANIFEST_FIELDS = {
    "name",
    "version",
    "description",
    "description_i18n",
    "author",
    "license",
    "skills",
    "commands",
    "agents",
}
# The exact marketplace-entry key set (golden 0.52.0 record shape). The
# merge into the shared marketplace.json surface is S1c/S2 — S1 emits the
# fragment only.
MARKETPLACE_ENTRY_FIELDS = {
    "name",
    "source",
    "version",
    "description",
    "displayName",
    "author",
    "category",
    "icon",
    "homepage",
    "examplePrompts",
    "heroImage",
}
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---", re.DOTALL)
# Builder-local inline contract (divergence #3): the converter emits and
# reads `tools:` only in this single-line inline form.
TOOLS_LINE_RE = re.compile(r"^tools:\s*\[(.*)\]\s*$")
# The composition of the zcode instance (spec §3.3, verified against the
# live 0.52.0 instance: nothing else ships).
INSTANCE_TOP_LEVEL = {"agents", "skills", "commands", "README.md", "LICENSE", ".zcode-plugin"}
CANON_PROMPT_GLOB = "plugins/*/prompts/gcw-*.prompt.md"
CANON_SKILL_GLOB = "plugins/gcw-*/skills/*"
TOOL_PROFILES_REL = "tool-profiles.yaml"

# ── grammar-gate constants (VERBATIM hub data, pinned — see HUB_PIN) ────────

# Copilot-harness tool names zcode cannot resolve (hub defect class 1,
# hotfix fa308d5).
COPILOT_NAMES = {
    "codebase", "runCommands", "editFiles", "findFiles", "usages", "fetch",
    "problems", "openSimpleBrowser", "changes", "terminalLastCommand", "runTasks",
    "search", "execute", "todo",
}
# Bare MCP references (hub defect class 2, hotfix 249d8a9): a plugin-context
# zcode resolves only plugin-namespaced names.
BARE_MCP_RE = re.compile(r"mcp__(?!plugin_)[A-Za-z0-9_-]+__")
ZCODE_BUILTIN_OK = {
    "Read", "Grep", "Glob", "TodoWrite", "WebFetch", "WebSearch",
    "Bash", "Edit", "Write", "ApplyPatch", "Agent",
}

# ── the GCW→zcode pack tool conversion tables ───────────────────────────────

# ── SY-01: the MCP-carrier registry (pinned fact-base, NOT live reading) ────

# The registry of MCP-server carriers, the fact-base behind
# ``_MCP_PLUGIN_PREFIXES`` below. PINNED DATA (FC-1 discipline: module data
# + pinned source; the build NEVER reads a live marketplace clone or plugin
# manifest). Provenance — TL cross-silo sweep 2026-12-15, wave
# sync-automation (open point SY-01):
# - Harness naming rule (memory card e3c74fdd-c16d-44c9-9de9-0a22ab7a8a84,
#   verified against the zcode.cjs bundle and live 2026-12-14): the session
#   tool name is ``mcp__plugin_<pluginId>_<serverName>__<tool>``, matched
#   by prefix; bare ``mcp__<server>__`` names exist only for servers
#   registered BY HAND in config.json (none today).
# - Carrier/consumer doctrine (one-organism W2, memory card 3f68d9f8,
#   project:vesma): a CARRIER is a plugin whose manifest declares/raises an
#   MCP server; a CONSUMER is a plugin whose agents reference a carrier's
#   tools through the plugin namespace. gcw is a consumer of
#   vesma/blender and carries no MCP server itself; the CLI registers bare
#   ``mcp__`` names only when the carrier is dead (carrier-skip, lesson
#   9e3d363f).
# The ``<pluginId>_<serverName>`` pair is NOT derivable from the pluginId
# (jira-tempo-mcp carries the server ``jira-tempo``): the table is data,
# never inference.
# Update rule: a carrier change (new plugin, renamed server) updates THIS
# registry in the wave/review that changes the referenced canon set;
# refuse-on-unclassified (``zcode_tools``) keeps unreferenced carriers and
# non-carriers out of the pack.
MCP_CARRIER_REGISTRY: dict[str, dict[str, str]] = {
    "vesma_vesma": {
        "plugin": "vesma",
        "server": "vesma",
        "market": "agent-plugins",
        "carrier_form": "hub plugin.json mcpServers, stdio command-form (one-organism W2)",
        "live_proof": "mcp__plugin_vesma_vesma__* resolves in live sessions (2026-12-15)",
        "referenced_by_gcw": "yes",
    },
    "blender_blender": {
        "plugin": "blender",
        "server": "blender",
        "market": "zcode-plugins-official (official market; the hub does not carry it)",
        "carrier_form": "official plugin manifest, stdio command-form",
        "live_proof": "mcp__plugin_blender_blender__* resolves in live sessions (2026-12-15)",
        "referenced_by_gcw": "yes (gcw = consumer)",
    },
    "jira-tempo-mcp_jira-tempo": {
        "plugin": "jira-tempo-mcp",
        "server": "jira-tempo",
        "market": "agent-plugins",
        "carrier_form": "hub plugin.json mcpServers",
        "live_proof": "pair != pluginId — proves the registry is pinned data, not derived",
        "referenced_by_gcw": "no",
    },
    "bathys_bathys": {
        "plugin": "bathys",
        "server": "bathys",
        "market": "agent-plugins",
        "carrier_form": "hub plugin.json mcpServers, stdio command-form "
        "${ZCODE_PLUGIN_ROOT}/mcp/run.sh",
        "live_proof": "registered pair in the hub plugin manifest",
        "referenced_by_gcw": "no",
    },
    # A carrier of the official market (6 stdio servers, command-form) the
    # gcw canon deliberately does NOT reference: it stays OUT of
    # ``_MCP_PLUGIN_PREFIXES`` — the canon carries no ``google-workspace/*``
    # grant, and refuse-on-unclassified must keep it that way until a canon
    # change names one of its servers (then: registry review first).
    # Schema note (review F-4): every registry entry carries the SAME field
    # set; a multi-server carrier names its servers in ``server``, its key
    # is the pluginId alone (no ``_`` pair suffix — nothing to compose).
    "google-workspace": {
        "plugin": "google-workspace",
        "server": "6 stdio servers (command-form)",
        "market": "official market",
        "carrier_form": "official plugin manifest, stdio command-form",
        "live_proof": "carrier of record; no gcw canon grant names its servers",
        "referenced_by_gcw": "no — outside _MCP_PLUGIN_PREFIXES by design",
    },
}


def _check_mcp_registry_wiring() -> None:
    """Preflight invariant over the SY-01 data (FC-1 wiring discipline):
    EVERY pair-shaped registry entry (key carries ``_``) must be
    self-consistent — ``plugin`` + ``_`` + ``server`` == the key — including
    the pairs the canon does not reference yet (bathys_bathys,
    jira-tempo-mcp_jira-tempo: a stale pair would mis-namespace a future
    canon grant); and every conversion-table entry must resolve to a pinned
    carrier of the registry. Runs at the top of ``build_dist`` — before any
    file is read; a wiring typo dies as a BuildRefused instead of silently
    mis-namespacing MCP tools."""
    for key, entry in MCP_CARRIER_REGISTRY.items():
        if "_" not in key:
            continue  # a multi-server carrier id (google-workspace): not a pair
        composed = f"{entry.get('plugin', '')}_{entry.get('server', '')}"
        if composed != key:
            raise BuildRefused(
                f"MCP_CARRIER_REGISTRY['{key}']: plugin/server fields compose to "
                f"'{composed}', not '{key}' — fix the registry entry (SY-01)"
            )
    for server, pair in _MCP_PLUGIN_PREFIXES.items():
        if pair not in MCP_CARRIER_REGISTRY:
            raise BuildRefused(
                f"_MCP_PLUGIN_PREFIXES['{server}'] = '{pair}' is not pinned in "
                "MCP_CARRIER_REGISTRY (SY-01) — classify the carrier in "
                "installer/zcode_plugin_build.py first"
            )


# Plugin-namespaced MCP singles (protocol finding 2 / SY-01): `<server>/<tool>`
# canon grants → `mcp__plugin_<plugin>_<server>__<tool>` — the form the live
# pack carries (agents/gcw-cascade-quality.md, agents/gcw-3d-animator.md of
# 0.52.0). The `<plugin>_<server>` pairs are the SUBSET of the MCP-carrier
# registry above whose servers the canon actually references (SY-01
# resolved: the registry is the fact-base, this table the referenced
# subset — wiring is checked at build preflight by
# `_check_mcp_registry_wiring`); a single whose server is not in this table
# is UNCLASSIFIED and refuses the build.
_MCP_PLUGIN_PREFIXES: dict[str, str] = {
    "vesma": "vesma_vesma",
    "blender": "blender_blender",
}
MCP_SINGLE_RE = re.compile(r"^([a-z0-9_-]+)/([a-z0-9_-]+)$")
# `<server>/*` wildcards are never concretized (the rule inherited from
# translations.py — concretizing would silently rewrite the Copilot-side
# contract) and the hub gate forbids wildcards; they are dropped from the
# concrete list, loudly counted.
MCP_WILDCARD_RE = re.compile(r"^([a-z0-9_-]+)/\*$")
# GCW tools with no zcode pack counterpart — dropped (the VSCODE_TOOL_DROPS
# precedent): `browser` (no browser tool in a plugin-context zcode) and
# `vscode` (ambiguous legacy name).
_ZCODE_TOOL_DROPS = frozenset({"browser", "vscode"})
# VS Code Copilot Chat EXTENSION tool names the canon tool-profiles.yaml
# grants deliberately (the VSCODE_TOOL_PASSTHROUGH families: the
# Python/Jupyter notebook family, the database client family,
# containerToolsConfig — 11 names, read from the real catalog 2026-12-15).
# The vscode channel passes them through because VS Code ignores a tool the
# user's setup lacks; a plugin-context zcode has no extension runtime, so
# they cannot resolve — and the E5 gate would reject them in the dist
# (unknown builtin). They are therefore a documented DROP class, loudly
# counted, matching the live 0.52.0 pack (its 5 affected agents carry no
# extension tools). Anything outside these five classes refuses the build —
# no silent drop: the pack carries no adapter preamble to cover one
# (protocol finding 6).
_ZCODE_EXTENSION_TOOLS = frozenset(
    {
        # Python + Jupyter extension tools (data/analytics wave)
        "configureNotebook",
        "configurePythonEnvironment",
        "getPythonEnvironmentInfo",
        "getPythonExecutableCommand",
        "installNotebookPackages",
        "installPythonPackage",
        "listNotebookPackages",
        # database client tool family (analytics wave)
        "dbclient-executeQuery",
        "dbclient-getDatabases",
        "dbclient-getTables",
        # container tools (devops wave)
        "containerToolsConfig",
    }
)

# ── content hygiene patterns (ported from the vscode validator) ─────────────
REPO_PATH_RE = re.compile(
    r"(?<![\w/.@-])((?:plugins|skills-canonical|skills|agents|instructions|docs|"
    r"canon|scripts|installer|integrations|tests|drafts|templates|schemas|a2a|"
    r"\.github)/[\w.@/-]+\.(?:md|py|sh|json|yaml|yml|txt))"
)
DRAFTS_PATH_RE = re.compile(r"(?<![\w/.@-])drafts/[\w.@/-]*", re.IGNORECASE)
HOME_PATH_RE = re.compile(
    r"(?<![\w.@-])/(?:(?:var/)?home|Users)/[A-Za-z0-9._-]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z]:\\Users\\[A-Za-z0-9._-]+"
)
TEXT_SUFFIXES = {".md", ".json", ".yaml", ".yml", ".txt", ".py", ".sh", ".css", ".js", ".html"}
MANGLED_PATH_TOKEN_RE = re.compile(
    r"(?<![\w./:@$\\-])[\w.@~<>-]+(?:/[\w.@~<>-]+)*//[\w.@~<>-]*(?:/+[\w.@~<>-]+)*/*"
)
PATH_ROOTS = frozenset(
    {
        "plugins", "skills", "agents", "instructions", "docs", "canon", "scripts",
        "installer", "integrations", "tests", "schemas", "a2a", "prompts", "rules",
        "drafts", "templates", ".github",
    }
)
FILE_SUFFIX_RE = re.compile(r"\.[A-Za-z0-9]{1,6}$")


class BuildRefused(Exception):
    """A builder precondition or gate refused the build.

    Every refusal text in this module is final and pinned by
    tests/test_zcode_plugin_build.py — edit the text only together with its
    test pin."""


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def fail(self, msg: str) -> None:
        self.failures.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    def check(self, ok: bool, msg: str) -> None:
        if not ok:
            self.fail(msg)


def _cap(items, n: int) -> str:
    """Report-list formatter (hub tools/validate.py ``cap``, verbatim)."""
    if not items:
        return "[]"
    shown = ", ".join(str(x) for x in items[:n])
    extra = len(items) - n
    return f"{shown} … +{extra} more" if extra > 0 else shown


def _require_yaml() -> None:
    """PyYAML missing = ERR (divergence #2): the builder is the pre-publish
    gate and must not degrade — the hub stays the second, post-publish layer."""
    if yaml is None:
        raise BuildRefused(
            "PyYAML is not installed — the builder cannot run its strict gates "
            "(gate E6); install PyYAML and rebuild"
        )


# ── frontmatter mechanics (ported from the vscode builder, verbatim) ────────


def split_frontmatter(text: str) -> tuple[str, str] | None:
    """(frontmatter body, remainder) of a fronted document, else None.

    The canon is LF-authored; a CRLF frontmatter fence does not match and
    the file refuses at gate E1 rather than being silently reshaped."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    return m.group(1), text[m.end():]


def frontmatter_entries(fm: str) -> list[tuple[str, list[str]]]:
    """Split a frontmatter body into (key, lines) blocks, losslessly.

    join_frontmatter(frontmatter_entries(fm)) == fm byte for byte, so
    replacing or appending one block never touches the bytes that stay."""
    entries: list[tuple[str, list[str]]] = []
    # split("\n"), not splitlines(): the final empty element carries the
    # trailing newline, which the roundtrip has to give back.
    for line in fm.split("\n"):
        kv = re.match(r"^([A-Za-z_-]+):(.*)$", line)
        if kv:
            entries.append((kv.group(1), [line]))
        elif entries:
            entries[-1][1].append(line)
        else:
            entries.append(("", [line]))
    return entries


def join_frontmatter(entries: list[tuple[str, list[str]]]) -> str:
    return "\n".join(line for _, lines in entries for line in lines)


def _split_inline_list(inner: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    quote = ""
    for ch in inner:
        if quote:
            if ch == quote:
                quote = ""
            else:
                buf.append(ch)
        elif ch in "'\"":
            quote = ch
        elif ch == ",":
            items.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    items.append("".join(buf).strip())
    return [item for item in items if item]


# ── hub grammar gate (VERBATIM port, pinned — see HUB_PIN) ──────────────────


def read_text_normalized(text: str) -> str:
    """CRLF → LF, so gate line parsing does not depend on the platform
    (hub ``read_text_normalized`` applied to in-memory text)."""
    return text.replace("\r\n", "\n")


def extract_tools(fm: str) -> list[str] | None:
    """The tools list of a frontmatter body — hub ``extract_tools`` verbatim
    (:378-405): flow style on one line, flow style across lines, block
    sequences; None when no ``tools:`` key is present."""
    lines = fm.splitlines()
    for i, ln in enumerate(lines):
        if not re.match(r"^tools:", ln):
            continue
        val = ln[len("tools:"):].strip()
        if val.startswith("["):  # flow style, possibly across lines
            buf, j = val, i
            while "]" not in buf and j + 1 < len(lines):
                j += 1
                buf += " " + lines[j].strip()
            body = buf[1:buf.index("]")] if "]" in buf else buf[1:]
            return [t.strip(" '\"") for t in body.split(",") if t.strip(" '\"")]
        if not val:  # block sequence (or an empty value)
            items = []
            for cont in lines[i + 1:]:
                if not cont.strip() or cont.lstrip().startswith("#"):
                    continue  # blank / comment lines never end the block
                item = re.match(r"^\s*-\s*(.+?)\s*$", cont)
                if not item:
                    break  # the block ends at the first non-item line (a new key, EOF)
                items.append(item.group(1).strip(" '\""))
            return items
        return [t.strip(" '\"") for t in val.split(",") if t.strip(" '\"")]
    return None


def check_tools_whitelist(rel: str, tools: list[str], where: str, rep: Report) -> None:
    """zcode grammar purity for one tools: list — hub ``check_tools_whitelist``
    verbatim (:408-420), reported into ``rep``. ``*`` lands in the unknown
    branch here (as at the pinned hub SHA) and additionally gets its own
    unconditional builder verdict below."""
    for t in tools:
        base = t.strip(" '\"")
        if base.lower() in COPILOT_NAMES:
            rep.fail(f"{rel}: copilot tool name '{base}' in {where} (gate E3, defect class 1)")
        elif base.startswith("mcp__"):
            if BARE_MCP_RE.match(base):
                rep.fail(
                    f"{rel}: bare MCP name '{base}' (gate E4, defect class 2) — "
                    "must be mcp__plugin_<plugin>_<server>__<tool>"
                )
        elif base == "*":
            rep.fail(
                f"{rel}: wildcard tool '{base}' in {where} — forbidden unconditionally "
                "in the pack (gate E5; spec v2 §3)"
            )
        elif base not in ZCODE_BUILTIN_OK:
            rep.fail(
                f"{rel}: unknown builtin '{base}' in {where} — silently dropped by "
                "zcode (gate E5, defect class 3)"
            )


def check_neutral(obj, label: str, rep: Report) -> None:
    """Harness neutrality — hub ``check_neutral`` verbatim (:126-138): the
    string values of `description`/`title` keys (recursing through
    description_i18n and containers) must not bind a harness."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "description_i18n":
                check_neutral(v, label, rep)
            elif isinstance(v, str) and k in ("description", "title"):
                if "zcode" in v.lower():
                    rep.fail(
                        f"{label}: description binds a harness ('zcode'): {v[:80]}..."
                    )
            else:
                check_neutral(v, label, rep)
    elif isinstance(obj, list):
        for v in obj:
            check_neutral(v, label, rep)


def grammar_findings(rel: str, text: str, *, where: str, inline_contract: bool, rep: Report) -> None:
    """Layer-2 grammar for one dist markdown file (E1/E2/E11 + the whitelist).

    ``inline_contract`` is the agents rule (E2): the tools entry must be
    exactly one inline line. Commands keep the hub form (E12): a tools list
    in any shape must pass the whitelist; absence is legitimate."""
    normalized = read_text_normalized(text)
    m = FRONTMATTER_RE.match(normalized)
    if not m:
        if inline_contract:
            rep.fail(f"{rel}: no frontmatter — zcode resolves nothing without it (gate E1, defect class 1)")
        else:
            # divergence #5: the hub skips frontmatter-less commands; the
            # builder gates the whole emitted tree (the "defect class"
            # markers are the agents taxonomy — none applies to commands)
            rep.fail(
                f"{rel}: no frontmatter — the builder grammar-gates the whole "
                "emitted tree (gate E1; the hub at the pinned SHA skips "
                "frontmatter-less commands — divergence #5)"
            )
        return
    fm = m.group(1)
    if inline_contract:
        # the exact `tools:` key — `tools_backup:` must not count
        exact_key = re.compile(r"^tools:(?![A-Za-z0-9_-])")
        key_lines = [line for line in fm.split("\n") if exact_key.match(line)]
        inline = [line for line in key_lines if TOOLS_LINE_RE.match(line)]
        tools = extract_tools(fm)
        if tools is None or len(key_lines) != 1 or len(inline) != 1:
            rep.fail(
                f"{rel}: no single inline `tools: [...]` line in frontmatter — the pack "
                "grammar is inline-only (gate E2, defect class 1)"
            )
            return
    else:
        tools = extract_tools(fm)
        if tools is None:
            return  # a command without tools: is legitimate (hub :444-448)
    if not tools:
        if inline_contract:
            rep.fail(
                f"{rel}: empty tools: list — zcode resolves nothing without it "
                "(gate E11, defect class 1)"
            )
        else:
            rep.fail(f"{rel}: empty tools: list in zcode commands — drop the key entirely (gate E12)")
        return
    check_tools_whitelist(rel, tools, where, rep)


def check_frontmatter_yaml(rel: str, text: str, rep: Report) -> None:
    """Strict YAML parse of one file's frontmatter (gate E6; hub
    ``check_frontmatter`` :109-123 with the builder's fail-closed PyYAML)."""
    _require_yaml()
    text = read_text_normalized(text)
    m = FRONTMATTER_RE.match(text)
    if not m:
        if text.startswith("---\n") and (rel.endswith("/SKILL.md") or Path(rel).parent.name == "agents"):
            rep.fail(f"{rel}: frontmatter opened but never closed (gate E6)")
        return
    try:
        yaml.safe_load(m.group(1))
    except Exception as exc:
        rep.fail(f"{rel}: frontmatter does not parse as strict YAML: {exc} (gate E6, defect class 4)")


# ── the builder (the channel-edited ports — each edit documented) ───────────


def latest_version(changelog: Path) -> str:
    """The latest RELEASED version from CHANGELOG (never invented) — the
    vscode builder's ``latest_version`` verbatim."""
    for line in changelog.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^## \[(\d+\.\d+\.\d+)\]", line)
        if m:
            return m.group(1)
    return ""


def load_tool_catalog(src: Path) -> dict[str, list[str]]:
    """The tool-profile catalog, read from EXACTLY ``<src>/tool-profiles.yaml``
    (FC-5): no env override, no CLI flag, no fallback lookup — a symlinked
    catalog is a foreign source and refuses. Unknown/empty profiles refuse at
    resolve time with the pinned path in the message."""
    path = src / TOOL_PROFILES_REL
    if path.is_symlink():
        raise BuildRefused(
            f"{path} is a symlink — the tool-profile catalog is pinned to "
            f"<src>/{TOOL_PROFILES_REL} (FC-5); pass the canon repo root as --src"
        )
    _require_yaml()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise BuildRefused(
            f"{path} does not parse as strict YAML: {exc} (the builder fails closed "
            "where the hub degrades — divergence #2)"
        ) from None
    profiles = data.get("profiles") if isinstance(data, dict) else None
    if not isinstance(profiles, dict):
        raise BuildRefused(f"{path}: top-level shape must be `profiles: <name>: tools: […]`")
    catalog: dict[str, list[str]] = {}
    for name, body in profiles.items():
        tools = body.get("tools") if isinstance(body, dict) else None
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            raise BuildRefused(
                f"{path}: profile '{name}' must carry a `tools:` list of strings"
            )
        catalog[str(name)] = list(tools)
    return catalog


def zcode_tools(names: list[str], *, agent: str, stats: Counter) -> list[str]:
    """Translate a resolved GCW `tools:` list to pack zcode names.

    Order-preserving dedup over the PROFILE SOURCE order (not the install
    channel's canonical reorder — the pack grammar keeps source order, as
    the live 0.52.0 instance does). Classification, in order:
    COPILOT_TO_ZCODE_TOOLS builtin → ``_MCP_PLUGIN_PREFIXES`` single →
    ``<server>/*`` wildcard (dropped, never concretized) →
    ``_ZCODE_TOOL_DROPS`` (dropped) → ``_ZCODE_EXTENSION_TOOLS`` (dropped —
    no extension runtime in a plugin-context zcode) → anything else REFUSES
    the build (refuse-on-unclassified, protocol finding 6: the pack carries
    no adapter preamble to cover a dropped grant)."""
    mapped: list[str] = []
    for name in names:
        if name in COPILOT_TO_ZCODE_TOOLS:
            for zt in COPILOT_TO_ZCODE_TOOLS[name]:
                if zt not in mapped:
                    mapped.append(zt)
        elif (single := MCP_SINGLE_RE.match(name)) and single.group(1) in _MCP_PLUGIN_PREFIXES:
            zt = f"mcp__plugin_{_MCP_PLUGIN_PREFIXES[single.group(1)]}__{single.group(2)}"
            if zt not in mapped:
                mapped.append(zt)
        elif MCP_WILDCARD_RE.match(name):
            stats["wildcards_dropped"] += 1
        elif name in _ZCODE_TOOL_DROPS or name in _ZCODE_EXTENSION_TOOLS:
            stats["known_drops"] += 1
        else:
            raise BuildRefused(
                f"agent {agent}: tool `{name}` is not classified for the zcode pack "
                "channel (COPILOT_TO_ZCODE_TOOLS / _MCP_PLUGIN_PREFIXES singles / "
                "`<server>/*` wildcards / _ZCODE_TOOL_DROPS / _ZCODE_EXTENSION_TOOLS) "
                "— classify it in installer/zcode_plugin_build.py before building"
            )
    return mapped


def _convert_agent(path: Path, catalog: dict[str, list[str]], stats: Counter) -> tuple[str, str]:
    """One canon `.agent.md` → (slug, pack markdown) — layer 1 of the gate.

    Hybrid policy: exactly the `tools:` block is touched (replaced in place,
    or appended last — the canon today carries none); everything else is
    byte-verbatim, the body included. Raises BuildRefused before composition
    so an infected agent never exists in the dist."""
    name = path.name
    text = path.read_text(encoding="utf-8")
    split = split_frontmatter(text)
    if split is None:
        raise BuildRefused(f"agent {name}: no frontmatter — zcode resolves nothing without it (gate E1)")
    fm, rest = split
    _require_yaml()
    try:
        parsed = yaml.safe_load(fm)
    except Exception as exc:
        raise BuildRefused(
            f"agent {name}: frontmatter does not parse as strict YAML: {exc} (gate E6)"
        ) from None
    if not isinstance(parsed, dict):
        raise BuildRefused(f"agent {name}: frontmatter is not a key mapping (gate E6)")
    entries = frontmatter_entries(fm)
    tools_blocks = [e for e in entries if e[0] == "tools"]
    if len(tools_blocks) > 1:
        raise BuildRefused(f"agent {name}: duplicate frontmatter key `tools`")

    if tools_blocks:
        # Explicit-wins (FC-6): the explicit list beats tool_profile:, no
        # union; the `tool_profile:` line itself stays pack-verbatim. Blank
        # and comment continuation lines are canon frontmatter shapes too
        # (24/51 canon agents carry a blank line inside frontmatter) — they
        # stay verbatim; anything else under `tools:` is not the inline
        # contract.
        lines = tools_blocks[0][1]
        inline = TOOLS_LINE_RE.match(lines[0])
        strays = [line for line in lines[1:] if line.strip() and not line.lstrip().startswith("#")]
        if not inline or strays:
            raise BuildRefused(
                f"agent {name}: `tools:` is not in the inline `[...]` form — the pack "
                "grammar is inline-only (gate E2); rewrite the canon list as "
                "tools: [a, b]"
            )
        resolved = _split_inline_list(inline.group(1))
        if not resolved:
            raise BuildRefused(
                f"agent {name}: explicit `tools:` is empty — an empty-handed agent (gate E11)"
            )
        stats["explicit_wins"] += 1
    else:
        profile_blocks = [e for e in entries if e[0] == "tool_profile"]
        if not profile_blocks:
            raise BuildRefused(
                f"agent {name}: carries neither `tool_profile:` nor an explicit "
                "`tools:` — the pack build cannot derive a tools list (preflight; "
                "gate E2 would fire on the dist)"
            )
        profile_lines = profile_blocks[0][1]
        prof_match = re.fullmatch(r"tool_profile:\s*([A-Za-z0-9_-]+)\s*", profile_lines[0])
        strays = [
            line for line in profile_lines[1:]
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if not prof_match or strays:
            raise BuildRefused(
                f"agent {name}: `tool_profile:` is not a single scalar value"
                + (" (it carries a block continuation)" if strays else "")
            )
        profile = prof_match.group(1)
        if profile not in catalog:
            raise BuildRefused(
                f"agent {name}: tool_profile `{profile}` is not in "
                f"{path.parent.parent / TOOL_PROFILES_REL} — fix the profile name or "
                "the catalog (FC-5: the catalog is pinned to <src>/tool-profiles.yaml)"
            )
        resolved = catalog[profile]
        if not resolved:
            raise BuildRefused(
                f"agent {name}: tool_profile `{profile}` resolves to an empty tools "
                "list in the catalog"
            )

    mapped = zcode_tools(resolved, agent=name, stats=stats)
    rendered = "tools: [" + ", ".join(mapped) + "]"
    kept: list[tuple[str, list[str]]] = []
    replaced = False
    for key, key_lines in entries:
        if key == "tools":
            kept.append(("tools", [rendered]))
            replaced = True
        else:
            kept.append((key, key_lines))
    if not replaced:
        kept.append(("tools", [rendered]))
    stats["tools_rendered"] += 1

    stem = name[: -len(".agent.md")]
    try:
        slug = agent_slug(stem)
    except ValueError as exc:
        raise BuildRefused(f"agent {name}: {exc}") from None
    return slug, f"---\n{join_frontmatter(kept).rstrip(chr(10))}\n---" + rest


def _build_agent_files(src_dir: Path, catalog: dict[str, list[str]], stats: Counter) -> dict[str, bytes]:
    """Every canon agent → {gcw-<stem>.md: pack bytes} (layer-1 refusals
    fire here, before composition)."""
    out: dict[str, bytes] = {}
    for f in sorted(src_dir.glob("*.agent.md")):
        slug, converted = _convert_agent(f, catalog, stats)
        out[f"{slug}.md"] = converted.encode("utf-8")
    return out


def _collect_canon_skills(source_root: Path) -> dict[str, bytes]:
    """Canon skill dirs under plugins/gcw-*/skills/ → dist files.

    The vscode builder's ``_collect_canon_skills`` verbatim: first-wins
    dedup; duplicate names must be byte-identical across canon copies —
    divergence kills the build; a skill dir without SKILL.md kills the
    build too."""
    files: dict[str, bytes] = {}
    kept_from: dict[str, Path] = {}
    kept_tree: dict[str, dict[str, bytes]] = {}  # also the seen-names set
    missing: list[str] = []
    departments = sorted(p for p in (source_root / "plugins").glob("gcw-*") if p.is_dir())
    for dept in departments:
        skills_dir = dept / "skills"
        if not skills_dir.is_dir():
            continue
        for skill in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            if not (skill / "SKILL.md").is_file():
                missing.append(str(skill))
                continue
            name = skill.name
            tree = _walk_files(skill)
            if name in kept_tree:
                if tree != kept_tree[name]:
                    raise BuildRefused(
                        f"skill '{name}' diverges between canon copies: "
                        f"'{kept_from[name]}' (kept) vs '{skill}' — shared skills "
                        "must be byte-identical (make sync-shared-skills)"
                    )
                continue
            kept_from[name] = skill
            kept_tree[name] = tree
            for rel, data in tree.items():
                files[f"skills/{name}/{rel}"] = data
    if missing:
        raise BuildRefused(f"canon skill dir(s) without SKILL.md: {' '.join(missing)}")
    return files


def canon_prompts(canon: Path) -> dict[str, list[Path]]:
    """The canon prompts by command name (the file stem): {name: [copies…]} —
    the vscode builder's ``canon_prompts`` verbatim."""
    found: dict[str, list[Path]] = {}
    for path in sorted(canon.glob(CANON_PROMPT_GLOB)):
        found.setdefault(path.name[: -len(".prompt.md")], []).append(path)
    return found


def canon_skill_names(canon: Path) -> set[str]:
    """Directory names under plugins/gcw-*/skills/ — the vscode builder's
    ``canon_skill_names`` verbatim."""
    return {path.name for path in canon.glob(CANON_SKILL_GLOB) if path.is_dir()}


def _prompt_command_bytes(name: str, copies: list[Path], canon: Path) -> bytes:
    """The pack command for canon prompt `name` — the canon prompt BYTES,
    verbatim (channel edit, documented: the vscode channel regenerates a
    skill with a generated name; the zcode channel copies the prompt file
    byte-for-byte as `commands/<stem>.md` — no provenance header, whose
    bytes are env-dependent (repo_display()) and would break the
    byte-stable build; the live 0.52.0 commands carry none)."""
    if len({copy.read_bytes() for copy in copies}) != 1:
        listed = ", ".join(os.path.relpath(copy, canon) for copy in copies)
        raise BuildRefused(f"prompt {name}.prompt.md diverges between canon copies: {listed}")
    return copies[0].read_bytes()


def _walk_files(root: Path) -> dict[str, bytes]:
    """Every file under `root` as {rel-under-root: bytes} (sorted walk) — the
    vscode builder's ``_walk_files`` verbatim."""
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def _render_templates(int_dir: Path, subs: dict[str, str]) -> dict[str, bytes]:
    """plugin.json, marketplace-entry.json, README.md from templates/ — the
    vscode builder's ``_render_templates`` mechanics (substitution + the
    unresolved-token refusal), with this channel's templates."""
    files: dict[str, bytes] = {}
    for template_name, rel in (
        ("plugin.json", MANIFEST_REL),
        ("marketplace-entry.json", MARKETPLACE_ENTRY_FILE),
        ("plugin-README.md", "README.md"),
    ):
        text = (int_dir / "templates" / template_name).read_text(encoding="utf-8")
        for key, value in subs.items():
            text = text.replace(key, value)
        leftover = re.findall(r"@@[A-Z_]+@@", text)
        if leftover:
            raise BuildRefused(
                f"unresolved template tokens in {template_name}: {sorted(set(leftover))}"
            )
        files[rel] = text.encode("utf-8")
    return files


@dataclass
class BuildResult:
    """One deterministic dist build (files + the counters the logs cite).

    ``files`` is the zcode INSTANCE exactly (what the hub serves at
    ``./plugins/gcw/zcode``). The marketplace fragment is deliberately kept
    OUT of ``files`` (acceptance #1: the instance carries exactly six
    groups) — it travels as ``marketplace_entry``/``marketplace_entry_bytes``
    and the CLI writes it to ``--fragment-out`` (merge into the shared
    marketplace.json surface is S1c/S2)."""

    files: dict[str, bytes] = field(default_factory=dict)  # rel-under-instance -> bytes
    version: str = ""
    agents: int = 0
    skills: int = 0
    commands: int = 0
    marketplace_entry: dict = field(default_factory=dict)
    marketplace_entry_bytes: bytes = b""
    warnings: list[str] = field(default_factory=list)
    stats: Counter = field(default_factory=Counter)


def build_dist(source_root: Path, *, int_dir: Path | None = None) -> BuildResult:
    """Build the zcode plugin pack from the canon.

    Pure: nothing is written to disk; the instance tree comes back as
    {rel-under-instance: bytes}. Deterministic for a given canon — no
    timestamps, no env-dependent bytes (the provenance header of the
    install channel never enters the pack). Both gate layers run before the
    caller may materialize; a layer-2 failure is a BuildRefused listing the
    findings."""
    src = Path(source_root)
    int_dir = Path(int_dir) if int_dir is not None else (
        Path(__file__).resolve().parents[1] / "integrations" / "zcode-plugin"
    )

    def _need(path: Path, message: str) -> None:
        if not path.exists():
            raise BuildRefused(message)

    # -- preflight (models.yaml deliberately absent: not read, spec §3.2) ----
    _require_yaml()
    _check_mcp_registry_wiring()  # SY-01: conversion table ⊆ pinned carriers
    _need(src / "agents", f"GCW canon not found: {src}/agents (pass the canon repo root as --src)")
    _need(src / "plugins", f"GCW plugins not found: {src}/plugins")
    _need(
        src / TOOL_PROFILES_REL,
        f"tool-profiles.yaml not found: {src}/{TOOL_PROFILES_REL} (the catalog is "
        "pinned to <src>/tool-profiles.yaml — FC-5)",
    )
    _need(src / "CHANGELOG.md", f"CHANGELOG.md not found: {src} (version source)")
    _need(src / "LICENSE", f"LICENSE not found: {src}")
    _need(
        int_dir / "templates" / "plugin-README.md",
        f"pack templates not found: {int_dir}/templates (the dist renders them)",
    )

    version = latest_version(src / "CHANGELOG.md")
    if not version:
        raise BuildRefused(f"no released version found in {src}/CHANGELOG.md")

    catalog = load_tool_catalog(src)
    stats: Counter = Counter()

    # -- agents: hybrid frontmatter, layer-1 refusals fire here ---------------
    agent_files = _build_agent_files(src / "agents", catalog, stats)
    if not agent_files:
        raise BuildRefused(f"no agents found in {src}/agents")

    # -- skills: whole canon dirs, first-wins byte-identity dedup -------------
    skill_files = _collect_canon_skills(src)
    if not skill_files:
        raise BuildRefused(f"no skills found under {src}/plugins/gcw-*/skills")

    # -- canon prompts → commands (verbatim bytes) ----------------------------
    prompts = canon_prompts(src)
    collisions = sorted(set(prompts) & canon_skill_names(src))
    if collisions:
        raise BuildRefused(
            f"prompt(s) {collisions} share a name with a canon skill — the plugin "
            "host keeps one artifact per name and silently drops the other; rename "
            "one of them in the canon"
        )
    command_files: dict[str, bytes] = {}
    for name, copies in sorted(prompts.items()):
        command_files[f"commands/{name}.md"] = _prompt_command_bytes(name, copies, src)
    if not command_files:
        raise BuildRefused(f"no gcw-*.prompt.md found under {src}/plugins/*/prompts")

    files: dict[str, bytes] = {}
    files.update({f"agents/{rel}": data for rel, data in agent_files.items()})
    files.update(skill_files)
    files.update(command_files)
    files["LICENSE"] = (src / "LICENSE").read_bytes()

    # -- manifest + marketplace fragment + README (computed counters) ---------
    files.update(
        _render_templates(
            int_dir,
            {
                "@@VERSION@@": version,
                "@@AGENTS_COUNT@@": str(len(agent_files)),
                "@@SKILLS_COUNT@@": str(len({rel.split("/", 2)[1] for rel in skill_files})),
                "@@COMMANDS_COUNT@@": str(len(command_files)),
            },
        )
    )
    # The fragment is not an instance artifact (acceptance #1: exactly six
    # groups) — validate the instance WITHOUT it, then carry it separately.
    fragment_bytes = files.pop(MARKETPLACE_ENTRY_FILE)
    try:
        entry = json.loads(fragment_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise BuildRefused(
            f"marketplace fragment does not parse as JSON: {exc} — the fragment "
            "template is broken; fix integrations/zcode-plugin/templates/"
            f"{MARKETPLACE_ENTRY_FILE}"
        ) from None

    # -- layer 2: the whole-tree gate, still before any write -----------------
    rep = validate_dist(files, canon=src, marketplace_entry=entry)
    if rep.failures:
        raise BuildRefused(
            "the dist failed the grammar gate (layer 2):\n- " + "\n- ".join(rep.failures)
        )

    return BuildResult(
        files=files,
        version=version,
        agents=len(agent_files),
        skills=len({rel.split("/", 2)[1] for rel in skill_files}),
        commands=len(command_files),
        marketplace_entry=entry,
        marketplace_entry_bytes=fragment_bytes,
        warnings=rep.warnings,
        stats=stats,
    )


# ── layer 2: the whole-tree validator ────────────────────────────────────────


def _in_memory_dir_exists(files: dict[str, bytes], rel: str) -> bool:
    return any(key == rel or key.startswith(rel + "/") for key in files)


def _mangled_paths(text: str) -> list[str]:
    """The vscode validator's ``mangled_paths`` verbatim (in-memory form)."""
    found: list[str] = []
    for match in MANGLED_PATH_TOKEN_RE.finditer(text):
        token = match.group(0)
        if (
            token.split("/", 1)[0] in PATH_ROOTS
            or token.startswith("~/")
            or token.count("/") >= 3
            or FILE_SUFFIX_RE.search(token.rstrip("/"))
        ):
            found.append(token)
    return found


def validate_dist(
    files: dict[str, bytes],
    *,
    canon: Path | None = None,
    marketplace_entry: dict | None = None,
) -> Report:
    """Judge a built instance tree (layer 2, in-memory): E7 manifest, E8
    marketplace fragment, E1..E5/E11 agent grammar, E12 commands grammar,
    E6 strict YAML, E9 role parity, E10 composition + canon identity +
    hygiene, W1 dangling references (warn).

    ``canon`` is the tree the dist was built from: with it, E9/E10 check
    role parity and byte identity against the canon; with None they are
    skipped — and said so, never silently. ``marketplace_entry`` is the
    parsed fragment (not part of the instance files — see BuildResult)."""
    rep = Report()

    # -- composition: exactly the six groups (E10) ----------------------------
    top = {key.split("/", 1)[0] for key in files}
    missing_top = sorted(INSTANCE_TOP_LEVEL - top)
    extra_top = sorted(top - INSTANCE_TOP_LEVEL)
    rep.check(
        not missing_top,
        f"missing instance artifact(s): {missing_top} (gate E10 — the instance carries "
        "agents/, skills/, commands/, README.md, LICENSE, .zcode-plugin/plugin.json)",
    )
    rep.check(
        not extra_top,
        f"instance artifact(s) {extra_top} are outside the zcode instance composition "
        "(gate E10; spec v2 §3)",
    )
    for key in sorted(files):
        if key.startswith("com.github.copilot") or key == "plugin.json" or key == "mcp.json":
            rep.fail(
                f"'{key}' is a forbidden artifact in the zcode instance (gate E10; spec v2 §3)"
            )
    manifest_bytes = files.get(MANIFEST_REL)
    manifest: dict | None = None
    if manifest_bytes is None:
        rep.fail(f"missing {MANIFEST_REL} — zcode cannot install this instance (gate E10)")
    else:
        # -- manifest (E7 + the E13 neutrality extension) ----------------------
        try:
            parsed = json.loads(manifest_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            rep.fail(f"{MANIFEST_REL}: not valid JSON: {exc} (gate E7)")
            parsed = None
        if not isinstance(parsed, dict):
            if parsed is not None:
                rep.fail(f"{MANIFEST_REL}: must be a JSON object (gate E7)")
        else:
            manifest = parsed
    if manifest is not None:
        rep.check(
            set(manifest) == MANIFEST_FIELDS,
            f"manifest fields must be exactly {sorted(MANIFEST_FIELDS)}, got {sorted(manifest)} (gate E7)",
        )
        rep.check(
            manifest.get("name") == PLUGIN_NAME,
            f"manifest name must be {PLUGIN_NAME!r}, got {manifest.get('name')!r} (gate E7)",
        )
        rep.check(
            bool(SEMVER_RE.match(str(manifest.get("version", "")))),
            f"manifest version is not semver: {manifest.get('version')!r} (gate E7)",
        )
        rep.check(
            manifest.get("author") == EXPECTED_AUTHOR,
            f"manifest author must be {EXPECTED_AUTHOR}, got {manifest.get('author')!r} (gate E7)",
        )
        rep.check(
            manifest.get("license") == EXPECTED_LICENSE,
            f"manifest license must be {EXPECTED_LICENSE!r}, got {manifest.get('license')!r} (gate E7)",
        )
        for key, val in sorted(manifest.items()):
            if isinstance(val, str) and val.startswith("./") and not _in_memory_dir_exists(files, val[2:]):
                rep.fail(
                    f"manifest path '{key}: {val}' does not resolve inside the instance (gate E7)"
                )
        check_neutral(manifest, f"manifest {MANIFEST_REL}", rep)

    # -- marketplace fragment (E8 + the E13 displayName extension) -------------
    if marketplace_entry is None:
        rep.warn("marketplace fragment NOT validated (none passed to validate_dist)")
    else:
        rep.check(
            isinstance(marketplace_entry, dict) and set(marketplace_entry) == MARKETPLACE_ENTRY_FIELDS,
            f"marketplace fragment fields must be exactly {sorted(MARKETPLACE_ENTRY_FIELDS)}, "
            f"got {sorted(marketplace_entry) if isinstance(marketplace_entry, dict) else type(marketplace_entry).__name__} (gate E8)",
        )
        if isinstance(marketplace_entry, dict):
            rep.check(
                marketplace_entry.get("name") == MARKETPLACE_ENTRY_NAME,
                f"marketplace fragment name must be {MARKETPLACE_ENTRY_NAME!r}, "
                f"got {marketplace_entry.get('name')!r} (gate E8)",
            )
            rep.check(
                marketplace_entry.get("source") == MARKETPLACE_ENTRY_SOURCE,
                f"marketplace fragment source must be {MARKETPLACE_ENTRY_SOURCE!r}, "
                f"got {marketplace_entry.get('source')!r} (gate E8)",
            )
            if manifest is not None:
                rep.check(
                    marketplace_entry.get("version") == manifest.get("version"),
                    f"marketplace fragment version {marketplace_entry.get('version')!r} != "
                    f"manifest version {manifest.get('version')!r} (gate E8)",
                )
            display = marketplace_entry.get("displayName")
            if isinstance(display, str) and "zcode" in display.lower():
                rep.fail(
                    f"marketplace fragment: displayName binds a harness ('zcode'): {display[:80]}... (gate E8/E13)"
                )
            check_neutral(marketplace_entry, "marketplace fragment", rep)
            prompts_field = marketplace_entry.get("examplePrompts")
            rep.check(
                isinstance(prompts_field, list) and all(isinstance(p, str) for p in prompts_field),
                "marketplace fragment examplePrompts must be a list of strings (gate E8)",
            )

    # -- agents: grammar (E1/E2/E3/E4/E5/E11) ----------------------------------
    agent_files = sorted(key for key in files if key.startswith("agents/") and key.endswith(".md"))
    rep.check(bool(agent_files), "no agent files under agents/ (gate E10)")
    for rel in agent_files:
        grammar_findings(rel, files[rel].decode("utf-8", errors="replace"), where="zcode instance",
                         inline_contract=True, rep=rep)

    # -- commands: grammar (E12) -----------------------------------------------
    for rel in sorted(key for key in files if key.startswith("commands/") and key.endswith(".md")):
        grammar_findings(rel, files[rel].decode("utf-8", errors="replace"), where="zcode commands",
                         inline_contract=False, rep=rep)

    # -- every markdown: strict frontmatter YAML (E6) --------------------------
    for rel in sorted(key for key in files if key.endswith(".md")):
        check_frontmatter_yaml(rel, files[rel].decode("utf-8", errors="replace"), rep)

    # -- canon parity (E9 + the E10 identity halves) ----------------------------
    if canon is None:
        rep.warn("canon parity NOT checked (no canon tree passed to validate_dist)")
    else:
        canon_agent_files = sorted((canon / "agents").glob("*.agent.md"))
        if not canon_agent_files:
            rep.fail(f"cannot check the canon parity: no agents under {canon}/agents — pass --src <repo>")
        # E9: the role-parity builder-side form. The hub compares the zcode
        # and vscode instance name sets post-publish (agent_names + the walk
        # at :858-869); both channels keep `name:` verbatim from the same
        # canon, so equality with the canon name set here implies the
        # cross-channel parity the hub enforces.
        _require_yaml()
        canon_names: dict[str, str] = {}
        dist_names: dict[str, str] = {}
        for path in canon_agent_files:
            m = FRONTMATTER_RE.match(read_text_normalized(path.read_text(encoding="utf-8", errors="replace")))
            if m:
                try:
                    fm = yaml.safe_load(m.group(1)) or {}
                except Exception:
                    continue  # E6 already refused the build at layer 1
                canon_names[path.name] = str(fm.get("name", path.name))
        for rel in agent_files:
            m = FRONTMATTER_RE.match(read_text_normalized(files[rel].decode("utf-8", errors="replace")))
            if m:
                try:
                    fm = yaml.safe_load(m.group(1)) or {}
                except Exception:
                    continue
                dist_names[rel] = str(fm.get("name", rel))
        only_dist = sorted(set(dist_names.values()) - set(canon_names.values()))
        only_canon = sorted(set(canon_names.values()) - set(dist_names.values()))
        rep.check(
            not only_dist and not only_canon,
            f"role parity broken (gate E9) — only in dist: {_cap(only_dist, 4)}; "
            f"only in canon: {_cap(only_canon, 4)}",
        )
        # E10a: agent file composition — the slug lives only in the filename.
        try:
            expected_names = {
                agent_slug(p.name[: -len(".agent.md")]) + ".md" for p in canon_agent_files
            }
        except ValueError as exc:
            rep.fail(f"canon agent filename does not satisfy the slug rules: {exc}")
            expected_names = set()
        got_names = {rel[len("agents/"):] for rel in agent_files}
        rep.check(
            got_names == expected_names,
            f"agents/ composition != canon (gate E10) — dist-only: {_cap(sorted(got_names - expected_names), 4)}; "
            f"canon-only: {_cap(sorted(expected_names - got_names), 4)}",
        )
        # E10b: skills byte-identity (first-wins already refused divergent
        # copies at layer 1 — recomputed here so the gate judges the tree
        # as it is, however it was produced).
        try:
            canon_skills = _collect_canon_skills(canon)
        except BuildRefused as exc:
            rep.fail(str(exc))
            canon_skills = {}
        dist_skills = {k: v for k, v in files.items() if k.startswith("skills/")}
        rep.check(
            dist_skills == canon_skills,
            f"skills/ are not the canon skills byte-for-byte (gate E10) — "
            f"{len(dist_skills)} dist files vs {len(canon_skills)} canon files",
        )
        # E10c: commands == canon prompts, 1:1, verbatim bytes.
        canon_prompt_files: dict[str, bytes] = {}
        for name, copies in sorted(canon_prompts(canon).items()):
            try:
                canon_prompt_files[f"commands/{name}.md"] = _prompt_command_bytes(name, copies, canon)
            except BuildRefused as exc:
                rep.fail(str(exc))
        dist_commands = {k: v for k, v in files.items() if k.startswith("commands/")}
        rep.check(
            dist_commands == canon_prompt_files,
            f"commands/ are not the canon prompts byte-for-byte, 1:1 (gate E10) — "
            f"{len(dist_commands)} dist commands vs {len(canon_prompt_files)} canon prompts",
        )
        # E10d: the version lockstep (E7 cross-half).
        released = latest_version(canon / "CHANGELOG.md") if (canon / "CHANGELOG.md").is_file() else ""
        rep.check(
            bool(released),
            f"no released version found in {canon}/CHANGELOG.md (gate E7)",
        )
        if released and manifest is not None:
            rep.check(
                manifest.get("version") == released,
                f"manifest version {manifest.get('version')!r} != CHANGELOG released "
                f"version {released!r} (gate E7)",
            )

    # -- content hygiene: drafts/, home paths, mangled paths FAIL; dangling warns
    dangling: list[tuple[str, str]] = []
    for rel in sorted(files):
        suffix = os.path.splitext(rel)[1]
        if suffix not in TEXT_SUFFIXES and rel != "LICENSE":
            continue
        text = read_text_normalized(files[rel].decode("utf-8", errors="replace"))
        for match in DRAFTS_PATH_RE.finditer(text):
            rep.fail(
                f"{rel}: references an internal draft `{match.group(0)}` — drafts never "
                "ship (gate E10); drop the reference at the source"
            )
        for match in HOME_PATH_RE.finditer(text):
            rep.fail(
                f"{rel}: contains an absolute home path `{match.group(0)}` — use `~/…` or "
                "a placeholder (gate E10)"
            )
        for token in _mangled_paths(text):
            rep.fail(
                f"{rel}: mangled path placeholder `{token}` — an empty path segment where "
                "a `<name>` used to be (gate E10); restore the generic form at the source"
            )
        bases = {"", os.path.dirname(rel), _skill_root_of(files, rel)}
        for match in REPO_PATH_RE.finditer(text):
            ref = match.group(1)
            if "//" in ref:
                continue  # a mangled placeholder: counted above
            if not any(
                _in_memory_dir_exists(files, f"{base}/{ref}" if base else ref) for base in bases
            ):
                dangling.append((rel, ref))
    for rel, ref in dangling:
        rep.warn(f"{rel}: dangling repo-relative reference `{ref}` (W1)")
    if dangling:
        by_top = Counter(ref.split("/", 1)[0] for _, ref in dangling)
        rep.warn(
            f"dangling repo-relative references: {len(dangling)} "
            f"(by top-level dir: {dict(by_top.most_common())}) (W1)"
        )
    return rep


def _skill_root_of(files: dict[str, bytes], rel: str) -> str:
    """Nearest ancestor dir of `rel` holding a SKILL.md ("" when none)."""
    parts = rel.split("/")[:-1]
    while parts:
        candidate = "/".join(parts)
        if f"{candidate}/SKILL.md" in files:
            return candidate
        parts = parts[:-1]
    return ""


# ── materialize + CLI (the vscode builder's, with the FC-8 hardening) ───────


def materialize(files: dict[str, bytes], out: Path) -> Path:
    """Write a built tree to `out` (rm -rf first — callers must have vetted
    the path; the CLI applies the containment rules below)."""
    import shutil

    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    for rel in sorted(files):
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(files[rel])
    return out


def _user_home() -> Path:
    """$HOME seam (FC-8 tests patch this; the semantic is Path.home())."""
    return Path.home()


def _out_containment_guard(out: Path, src: Path, int_dir: Path) -> None:
    """The output-path safety rules — the vscode builder's guard (:1470-1491)
    with the FC-8 hardening: materialize() rm -rf's `out`, so it must never
    be $HOME, the filesystem root, an ANCESTOR of $HOME, an existing profile
    root, the source tree (or its ancestor/parent), the integration dir, or
    anything inside the source tree. A directory merely INSIDE $HOME is
    legitimate (a build slot under the user's home) — only $HOME itself, the
    trees that contain it, and the profile roots are untouchable."""
    real_out = Path(os.path.realpath(out))
    real_src = Path(os.path.realpath(src))
    real_int = Path(os.path.realpath(int_dir))
    # $HOME is resolved onto the SAME real-path base as `out` (P2-1): on
    # Fedora-atomic-style setups /home is a symlink into /var/home, and an
    # unresolved spelling would miss the equality while materialize rm -rf's
    # the resolved tree.
    home = Path(os.path.realpath(_user_home()))
    if real_out == Path("/") or real_out == home or real_out in home.parents:
        raise BuildRefused(
            f"refusing --out {out} — it would be rm -rf'd and is $HOME, the filesystem "
            "root, or an ancestor of $HOME (FC-8)"
        )
    for profile_root in (".zcode", ".agents", ".copilot"):
        candidate = home / profile_root
        if candidate.exists() and real_out == Path(os.path.realpath(candidate)):
            raise BuildRefused(
                f"refusing --out {out} — it is an existing profile root ({candidate}) "
                "and would be rm -rf'd (FC-8)"
            )
    if real_out == real_src or real_out == real_int:
        raise BuildRefused(
            f"refusing --out {out} — it would be rm -rf'd and is the source tree, "
            "the integration dir, or the filesystem root"
        )
    if real_src in real_out.parents and real_out != real_int / "dist":
        raise BuildRefused(
            f"refusing --out {out} — inside the source tree; only "
            f"{real_int / 'dist'} is allowed there"
        )
    if real_out in real_src.parents:
        raise BuildRefused(
            f"refusing --out {out} — it is a parent of the source tree {src} "
            "and would be rm -rf'd"
        )


def _fragment_out_guard(fragment: Path, out: Path, src: Path) -> None:
    """--fragment-out safety (P3-3): the fragment is written AFTER
    materialize(), so a path inside the dist would pollute the just-built
    instance (or sit on `out` itself, rmtree'd a line earlier), and a path
    inside the source tree would overwrite the canon after a green build."""
    real_fragment = Path(os.path.realpath(fragment))
    real_out = Path(os.path.realpath(out))
    real_src = Path(os.path.realpath(src))
    if real_fragment == real_out or real_out in real_fragment.parents:
        raise BuildRefused(
            f"refusing --fragment-out {fragment} — it resolves inside the dist "
            f"{out}; the fragment must stay outside the published instance"
        )
    if real_fragment == real_src or real_src in real_fragment.parents:
        raise BuildRefused(
            f"refusing --fragment-out {fragment} — it resolves inside the source "
            f"tree {src}; writing it there would overwrite the canon"
        )


def log(message: str) -> None:
    print(f"[zcode-plugin] {message}")


def _refused(message: str) -> None:
    print(f"[zcode-plugin] ERROR: {message}", file=sys.stderr)


BUILD_USAGE = (
    "usage: python3 -m installer.zcode_plugin_build build "
    "--src CANON --out DIST [--int-dir DIR] [--fragment-out PATH] | "
    "validate --dist DIST --src CANON [--fragment PATH]"
)


def _parse_args(argv: list[str], flags: tuple[str, ...]) -> dict[str, str] | None:
    values: dict[str, str] = {}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in flags and i + 1 < len(argv):
            values[arg] = argv[i + 1]
            i += 2
            continue
        return None
    return values


def build_main(argv: list[str] | None = None) -> int:
    """`python3 -m installer.zcode_plugin_build {build,validate} …`."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("build", "validate"):
        print(f"[zcode-plugin] ERROR: {BUILD_USAGE}", file=sys.stderr)
        return 2
    command = argv[0]
    rest = argv[1:]
    if command == "build":
        args = _parse_args(rest, ("--src", "--out", "--int-dir", "--fragment-out"))
        if args is None or "--src" not in args or "--out" not in args:
            print(
                "[zcode-plugin] ERROR: build needs --src CANON and --out DIST",
                file=sys.stderr,
            )
            return 2
        src_path = Path(args["--src"])
        out_path = Path(args["--out"])
        int_path = Path(args["--int-dir"]) if "--int-dir" in args else (
            Path(__file__).resolve().parents[1] / "integrations" / "zcode-plugin"
        )
        try:
            _out_containment_guard(out_path, src_path, int_path)
            if "--fragment-out" in args:
                _fragment_out_guard(Path(args["--fragment-out"]), out_path, src_path)
            result = build_dist(src_path, int_dir=int_path)
            log(
                f"agents: tools lists rendered={result.stats['tools_rendered']} "
                f"(explicit-wins={result.stats['explicit_wins']}, wildcard grants "
                f"dropped={result.stats['wildcards_dropped']}, untranslatable drops="
                f"{result.stats['known_drops']})"
            )
            for warning in result.warnings:
                log(f"WARN: {warning}")
            materialize(result.files, out_path)
            if "--fragment-out" in args:
                fragment = Path(args["--fragment-out"])
                fragment.parent.mkdir(parents=True, exist_ok=True)
                fragment.write_bytes(result.marketplace_entry_bytes)
                log(f"marketplace fragment written: {fragment}")
            else:
                log(
                    "marketplace fragment computed but not written (pass --fragment-out)"
                )
            log(
                f"gcw zcode pack: version={result.version} agents={result.agents} "
                f"skills={result.skills} commands={result.commands}"
            )
            log(f"dist ready: {out_path}")
        except BuildRefused as exc:
            _refused(str(exc))
            return 1
        except OSError as exc:
            _refused(str(exc))
            return 1
        return 0

    # validate
    args = _parse_args(rest, ("--dist", "--src", "--fragment"))
    if args is None or "--dist" not in args or "--src" not in args:
        print(
            "[zcode-plugin] ERROR: validate needs --dist DIST and --src CANON",
            file=sys.stderr,
        )
        return 2
    dist_path = Path(args["--dist"])
    src_path = Path(args["--src"])
    entry = None
    if "--fragment" in args:
        try:
            entry = json.loads(Path(args["--fragment"]).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            _refused(f"marketplace fragment not readable as JSON: {exc}")
            return 1
    else:
        log("marketplace fragment NOT validated (--fragment missing)")
    try:
        files = _walk_files(dist_path)
        rep = validate_dist(files, canon=src_path, marketplace_entry=entry)
    except OSError as exc:
        _refused(str(exc))
        return 1
    for warning in rep.warnings:
        print(f"[zcode-plugin] WARN: {warning}")
    if rep.failures:
        print(f"[zcode-plugin] FAIL: {len(rep.failures)} gate finding(s)", file=sys.stderr)
        for failure in rep.failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    log(f"dist validated: {dist_path}")
    return 0


if __name__ == "__main__":
    sys.exit(build_main())
