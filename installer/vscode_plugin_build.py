"""VS Code marketplace plugin: the single build + portability-policy module.

One definition, three enforcement points (the "общий модуль" refactor of
S2a-v1, 2026-12-04):

- ``integrations/vscode-plugin/build.sh`` — the human/CI build entry; it
  keeps its own shell preflight (output-path safety, canon presence) and
  delegates the whole tree build to the ``build`` subcommand of this module;
- ``integrations/vscode-plugin/validate.py`` — a shim re-exporting this
  module and keeping only the CLI (usage/default paths live at the
  script's location); every policy and validator function is defined HERE;
- the installer engine profile ``vscode-plugin``
  (``installer/profiles/vscode_plugin.py``) — builds, validates and
  publishes the distribution to the marketplace remote in one command.

Everything below that carries a legacy provenance comment is a VERBATIM
port (logic copied, never re-derived) from:

- ``integrations/vscode-plugin/validate.py`` (pre-refactor, 2026-12-04):
  the agent-frontmatter portability policy, the prompt-to-skill
  conversion, the content hygiene scans and the validator;
- ``integrations/vscode-plugin/build.sh`` (pre-refactor): the dist
  assembly (agent translation + portability filtering, first-wins skill
  dedup with the byte-identity refusal, the prompt skills, the manifests,
  the README rendering). All refusal/log message texts are preserved
  byte-for-byte — the builder tests pin them.

Determinism: the build is byte-stable for a given canon (no timestamps),
which is what makes the marketplace publish idempotent (a byte-equal
dist produces no commit and no push) and the no-op doctrine of the
engine profile (MUST-4) observable.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from installer.translations import _resolve_agent_text, patch_sources

# ── dist constants (build.sh + validate.py, shared) ─────────────────────────

PLUGIN_NAME = "gcw"
MARKETPLACE_REPO_NAME = "vscode-plugins"
DEFAULT_MARKETPLACE_REMOTE = "https://github.com/Korrnals/vscode-plugins.git"

# Exactly the fields awesome-copilot ships in plugin.json (Claude Code spec).
KNOWN_MANIFEST_FIELDS = {
    "name",
    "description",
    "version",
    "keywords",
    "author",
    "repository",
    "license",
    "agents",
    "commands",
    "skills",
}
# A spec field this plugin must NOT declare: `commands` points at prompt
# files, and prompt files run only in Local harness sessions (deprecated,
# removal February 2027). The canon prompts ship as skills/ instead.
FORBIDDEN_MANIFEST_FIELDS = frozenset({"commands"})
EXPECTED_NAME = "gcw"
EXPECTED_REPOSITORY = "https://github.com/Korrnals/vscode-plugins"
EXPECTED_LICENSE = "MIT"
EXPECTED_AUTHOR = {"name": "Korrnals"}
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
PLUGIN_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)

# ── agent frontmatter portability policy (validate.py, verbatim) ────────────
# Every frontmatter key documented for a custom agent file by
# https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference
# (read 2026-12-02). A key outside this set is either GCW-internal (below) or
# an unclassified leak — both are refused, so the next internal key cannot
# reach a published plugin the way `tier:` did.
DOCUMENTED_AGENT_KEYS = frozenset(
    {
        "name",
        "description",
        "tools",
        "model",
        "model-policy",
        "reasoning-effort",
        "argument-hint",
        "user-invocable",
        "disable-model-invocation",
        "infer",
        "target",
        "agents",
        "handoffs",
        "hooks",
        "mcp-servers",
        "advancedOptions",
        "skills",
        "github",
        "deferred-tool-loading",
        "strict-tools-list",
        "include-custom-instructions",
    }
)
# GCW-internal keys: consumed by GCW's own registries (scripts/gen_registry.py,
# scripts/generate_a2a_cards.py), unknown to VS Code. Dropped in EVERY build,
# private ones included — they carry no meaning for the runtime.
# `version` is the cascade component passport (CR-052): the canon carries it
# so the VG-11 legacy ratchet can tell born-versioned components from legacy
# ones; the version-bump policy stays open (ОВ-6) — classification, not removal.
GCW_INTERNAL_AGENT_KEYS = frozenset({"tier", "version"})
# The never-pin rule (owner directive 2026-12-05, live VS Code test): the
# VS Code output NEVER pins a model. The user picks the model in the UI, and
# a pin outside VS Code's model picker silently becomes the default model —
# a pin that names nothing the session can resolve. Every `model:` key the
# engine translator resolved is dropped from EVERY build (no portable/private
# distinction, no keep knob: those shipped pins nobody could resolve); a
# `model:` key in any dist output is a validator finding.

# ── the GCW→VS Code tool map (current Copilot grammar; 2026-12-17 rewrite) ──
# History: owner directive 2026-12-05 wrote this map in the .chatmode.md-era
# names (codebase/findFiles/grep, editFiles, runCommands/runTasks, fetch,
# openSimpleBrowser, plus the changes/terminalLastCommand/problems append).
# QA wave 2026-12-15 and the owner's 2026-12-17 word («оба канала криво —
# ЭТО КРИТИЧНО», card 501e416c) showed current VS Code silently IGNORES those
# names: they are names of the retired grammar, and an agent file carrying
# them loads starved — every listed tool silently unavailable. The current
# grammar (VS Code docs, read 2026-12-17: "Custom agent file reference",
# code.visualstudio.com/docs/agents/reference/custom-agent-file-reference —
# "In Copilot, `tools` supports the built-in aliases `execute`, `read`,
# `edit`, `search`, `agent`, `web`, and `todo`"; client-provided tools use
# canonical qualified references "such as `browser/<tool>`, `notebook/<tool>`,
# and `vscode/<tool>`"; "Extension tools retain `<extensionId>/<tool>`
# references"; MCP servers "`<server name>/*`"; the browser tool ids from
# "Use browser tools with agents", docs/agents/run/browser-tools). A name the
# session cannot resolve is still silently ignored — the silent degradation
# this map exists to prevent — so only doc-verified names are emitted.
VSCODE_TOOL_MAP: dict[str, tuple[str, ...]] = {
    # the built-in aliases — the grammar's own vocabulary, one name each
    "read": ("read",),
    "search": ("search",),
    "edit": ("edit",),
    "execute": ("execute",),
    "web": ("web",),
    # `todo` (singular) is the alias; the canon grants `todos`
    "todos": ("todo",),
    # subagent delegation is a first-class built-in tool (the custom-agent
    # reference's own orchestration example lists `tools: ['agent']`); an
    # `agents:`-restricted subagent list needs the `agent` tool in `tools`
    "agent": ("agent",),
    # the integrated browser tools are built-in (`workbench.browser.
    # enableChatTools`): the doc's open/navigate/read/verify quartet — the
    # capability envelope of the retired `openSimpleBrowser`. The interaction
    # and automation tools (click, hover, drag, type, dialog, Playwright)
    # exceed the canon's browser grant and stay unemitted.
    "browser": (
        "browser/openBrowserPage",
        "browser/navigatePage",
        "browser/readPage",
        "browser/screenshotPage",
    ),
    # ── extension tool families. The canon grants the extensions' bare
    # registration names; the current grammar requires the qualified
    # `<extensionId>/<tool>` form ("Don't strip these prefixes or replace
    # them with internal runtime registration names"). Sources read
    # 2026-12-17: Python environment tools — ms-python.python (VS Code 1.101
    # release notes; microsoft/vscode-python); notebook tools —
    # ms-toolsai.jupyter (microsoft/vscode-jupyter package.json,
    # contributes.languageModelTools); the container config tool —
    # ms-azuretools.vscode-containers (microsoft/vscode-containers monorepo,
    # extensions/vscode-containers/package.json contributes.languageModelTools:
    # toolReferenceName "containerToolsConfig", canBeReferencedInPrompt true).
    "getPythonEnvironmentInfo": ("ms-python.python/getPythonEnvironmentInfo",),
    "getPythonExecutableCommand": ("ms-python.python/getPythonExecutableCommand",),
    "installPythonPackage": ("ms-python.python/installPythonPackage",),
    "configurePythonEnvironment": ("ms-python.python/configurePythonEnvironment",),
    "configureNotebook": ("ms-toolsai.jupyter/configureNotebook",),
    "installNotebookPackages": ("ms-toolsai.jupyter/installNotebookPackages",),
    "listNotebookPackages": ("ms-toolsai.jupyter/listNotebookPackages",),
    "containerToolsConfig": ("ms-azuretools.vscode-containers/containerToolsConfig",),
}
# GCW tools with no doc-verified current-grammar reference — dropped (the
# honest degradation; the zcode-leg precedent, b0b26faa):
# - `vscode`: bare `vscode` is not a tool name; only qualified `vscode/<tool>`
#   references exist and the canon grants no specific editor tool.
# - `dbclient-*` (the Database Client family, analytics/dba wave): the
#   Copilot tools exist upstream (cweijan/vscode-database-client issues
#   #1591/#1593) but no primary source names the extension id this repo can
#   emit (the repo's package.json names a different extension and declares
#   no languageModelTools) — an invented id would be the same
#   silently-ignored-name defect under a qualified shape.
VSCODE_TOOL_DROPS = frozenset(
    {
        "vscode",
        "dbclient-executeQuery",
        "dbclient-getDatabases",
        "dbclient-getTables",
    }
)
# Already-qualified extension references (`<extensionId>/<tool>`) the canon
# may grant verbatim — none today: the canon writes bare registration names
# and the map qualifies them above. Kept as the structural slot so a future
# already-qualified grant is a loud, explicit edit. (MCP `server/tool` and
# `server/*` entries are matched separately by MCP_TOOL_RE and stay dropped —
# a VS Code session carries no GCW MCP inventory; revisit when the plugin
# ships session-ready MCP server configs.)
VSCODE_TOOL_PASSTHROUGH = frozenset()
# The legacy grammar appended `changes`, `terminalLastCommand`, `problems` to
# every declared tools list. Under the current grammar those names survive
# only as qualified client-tool references (`search/changes`,
# `read/terminalLastCommand`, `read/problems` — Local-harness reference
# forms; only `read/terminalLastCommand` is verified in Copilot-grammar docs,
# the custom-agents page's own example). Nothing is appended: an unverified
# qualified form is the same silent-ignore defect under a new shape. An agent
# with NO tools list is still left untouched — an omitted `tools:` grants
# all tools. (Re-add `read/terminalLastCommand` if the TL gate wants the
# last-command convenience back — it is the one doc-verified candidate.)
VSCODE_TOOL_APPEND: tuple[str, ...] = ()
# Every tool name a dist agent may list: exactly what the map can produce or
# the canon passes through. Anything else is a name VS Code cannot resolve —
# the starved agent this policy exists to prevent.
VSCODE_KNOWN_TOOLS = frozenset(
    name for names in VSCODE_TOOL_MAP.values() for name in names
).union(VSCODE_TOOL_APPEND).union(VSCODE_TOOL_PASSTHROUGH)
# The adapter note the builder appends to a translated agent body whose source
# mandates delegation through subagents (the GCW orchestrator model) AND whose
# SHIPPED tools list carries no `agent` tool and is not omitted (an omitted —
# or fully-dropped, which omits it too — list grants ALL tools, delegation
# included, so the with-you wording would be false): the mandate must become
# the with-you working mode, in the body itself. One paragraph, byte-stable —
# the validator checks its presence byte for byte. Under the legacy grammar
# the note went to every delegation-mandating body (the `agent` tool was
# dropped); since the 2026-12-17 rewrite maps `agent` → the built-in
# delegation tool, an orchestrator delegates natively and takes no note —
# the note XOR delegation capability is the invariant, and the validator
# enforces it in both directions (delegation-mandating body without the note
# must carry the `agent` tool or omit the list; a noted body must carry no
# delegation capability).
VSCODE_DELEGATION_RE = re.compile(r"delegat|subagent|runSubagent", re.IGNORECASE)
VSCODE_ADAPTER_NOTE = (
    "In VS Code this agent works WITH you, not through subagents: it plans, "
    "specifies, reviews and verifies; you (or your VS Code tools) perform the "
    "edits and commands it names. Ask it to plan before editing and to review "
    "after."
)

# ── canon prompts → skills (validate.py, verbatim) ──────────────────────────
# VS Code runs prompt files only in Local harness sessions, and the Local
# harness is deprecated for removal in February 2027 (the prompt-files page,
# read 2026-12-02); its advice is to convert prompt files to skills. The
# builder turns every canon prompt plugins/*/prompts/<name>.prompt.md into
# skills/<name>/SKILL.md. The name rules are the agent-skills reference's,
# verbatim in effect: only lowercase letters, digits and hyphens, no slashes,
# colons, dots or namespace prefixes, equal to the parent directory name, at
# most 64 characters — "Names with invalid characters cause the skill to
# silently fail to load".
SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SKILL_NAME_MAX = 64
SKILL_DESCRIPTION_MAX = 1024
# The frontmatter keys of a canon prompt the conversion reads. `name` is
# optional (it must equal the file stem). Anything else fails the build: a
# prompt file also takes `model`, `agent` and `tools`, and a pin placed there
# would reach a published plugin past the agent policy — nothing unclassified
# ships, exactly as with agent frontmatter.
PROMPT_SKILL_KEYS = frozenset({"description", "argument-hint", "name"})
# The keys whose value the conversion reads and checks: `description` always,
# `argument-hint` when present.
PROMPT_SKILL_CARRIED = ("description", "argument-hint")
# Where the canon keeps them (the builder globs the very same paths).
CANON_PROMPT_GLOB = "plugins/*/prompts/gcw-*.prompt.md"
CANON_SKILL_GLOB = "plugins/gcw-*/skills/*"
# A plain (unquoted) YAML scalar must not contain these: ": " reads as a
# nested mapping and " #" as a comment, so the parser silently loses the key.
_PLAIN_SCALAR_FORBIDDEN = (": ", " #")
_PLAIN_SCALAR_FORBIDDEN_START = "[]{}>&*!%@`|"

# ── content hygiene patterns (validate.py, verbatim) ────────────────────────
# A repo-relative reference to a file: a known top-level directory of the GCW
# repo followed by a path and a file extension.
REPO_PATH_RE = re.compile(
    r"(?<![\w/.@-])((?:plugins|skills-canonical|skills|agents|instructions|docs|"
    r"canon|scripts|installer|integrations|tests|drafts|templates|schemas|a2a|"
    r"\.github)/[\w.@/-]+\.(?:md|py|sh|json|yaml|yml|txt))"
)
# `drafts/…` — internal working drafts; never part of a published artifact.
DRAFTS_PATH_RE = re.compile(r"(?<![\w/.@-])drafts/[\w.@/-]*", re.IGNORECASE)
# An absolute home directory of a real user (POSIX and Windows). Tilde forms
# (`~/.copilot/…`) and placeholders (`<user-home>`) are legal: they name no desk.
HOME_PATH_RE = re.compile(
    r"(?<![\w.@-])/(?:(?:var/)?home|Users)/[A-Za-z0-9._-]+"
    r"|(?<![A-Za-z0-9_])[A-Za-z]:\\Users\\[A-Za-z0-9._-]+"
)
# An MCP tool reference inside an agent `tools:` list: "<server>/<tool>".
MCP_TOOL_RE = re.compile(r"^([a-z0-9_-]+)/([a-z0-9_*-]+)$")
TEXT_SUFFIXES = {".md", ".json", ".yaml", ".yml", ".txt", ".py", ".sh", ".css", ".js", ".html"}
# A path token with an empty segment: one or more segments, a double slash,
# then the rest. `://` never matches (the scheme colon breaks the token).
MANGLED_PATH_TOKEN_RE = re.compile(
    r"(?<![\w./:@$\\-])[\w.@~<>-]+(?:/[\w.@~<>-]+)*//[\w.@~<>-]*(?:/+[\w.@~<>-]+)*/*"
)
# …judged a path (and so mangled) when it starts like one: a known repo or
# home root, a multi-segment path, or a file by its extension. A bare
# `// comment`, `a//b` or `sed 's/=.*//'` is code, not a path.
PATH_ROOTS = frozenset(
    {
        "plugins", "skills", "agents", "instructions", "docs", "canon", "scripts",
        "installer", "integrations", "tests", "schemas", "a2a", "prompts", "rules",
        "drafts", "templates", ".github",
    }
)
FILE_SUFFIX_RE = re.compile(r"\.[A-Za-z0-9]{1,6}$")
# A README slash-skill table whose separator line is followed by a blank line.
SPLIT_TABLE_RE = re.compile(r"^\| (?:Skill|Скилл) \|[^\n]*\n\|---\|---\|\n\n", re.MULTILINE)


class BuildRefused(Exception):
    """A builder precondition refused the build (the bash `die` texts).

    The message text is byte-identical to the pre-refactor build.sh die
    message — the builder tests pin the substrings."""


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


# ── frontmatter helpers (validate.py, verbatim) ─────────────────────────────


def frontmatter(text: str) -> dict[str, str] | None:
    """Flat `key: value` view of the frontmatter (scalar keys only)."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            fm[kv.group(1)] = kv.group(2).strip().strip('"')
    return fm


def split_frontmatter(text: str) -> tuple[str, str] | None:
    """(frontmatter body, remainder) of a fronted document, else None."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    return m.group(1), text[m.end():]


def frontmatter_entries(fm: str) -> list[tuple[str, list[str]]]:
    """Split a frontmatter body into (key, lines) blocks, losslessly.

    A top-level key starts at a `key:` line in column 0; every later line
    that does not open a new key (indented block lists, nested maps, folded
    scalars, blank and comment lines) belongs to the key above it.
    join_frontmatter(frontmatter_entries(fm)) == fm, byte for byte, so
    dropping whole blocks never touches the keys that stay.
    """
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


def _scalar_outside_quotes(raw: str) -> str:
    """Value of a possibly quoted scalar, any trailing `# comment` removed."""
    raw = raw.strip()
    if raw[:1] in "'\"":
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def model_entries(head: str, continuation: list[str]) -> list[str]:
    """Model names of a `model:` frontmatter block.

    `head` is the text after `model:` on its own line, `continuation` the
    block's indented lines. Handles the three YAML shapes GCW writes: a
    scalar (what the engine translator emits), an inline list and a block
    list.
    """
    raw = head.strip()
    if raw.startswith("["):
        closing = _closing_bracket(raw)
        if closing >= 0:
            return _split_inline_list(raw[1:closing])
        # list left open on the key line: it closes on an indented line
        tail = raw[1:] + " " + " ".join(line.strip() for line in continuation)
        closing = _closing_bracket(tail)
        return _split_inline_list(tail if closing < 0 else tail[:closing])
    if raw == "":
        return [
            _scalar_outside_quotes(item.group(1))
            for line in continuation
            if (item := re.match(r"^\s*-\s+(.*)$", line))
        ]
    return [_scalar_outside_quotes(raw)]


def _closing_bracket(text: str) -> int:
    quote = ""
    for index, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "]":
            return index
    return -1


def tools_entries(head: str, continuation: list[str]) -> list[str]:
    """Tool names of a `tools:` frontmatter block.

    The same three YAML shapes GCW writes that model_entries parses — the
    parser is shape-level, not key-specific.
    """
    return model_entries(head, continuation)


def vscode_tools(names: list[str], *, agent: str) -> list[str]:
    """Map a resolved GCW `tools:` list to VS Code tool names.

    Order-preserving, deduplicated, VSCODE_TOOL_APPEND at the end. A GCW tool
    the map does not classify kills the build: an unresolvable name is exactly
    how agents end up starved — nothing unclassified ships, same as with
    frontmatter keys. (An agent with no `tools:` key at all never reaches this
    function — the caller leaves it untouched: in VS Code an omitted `tools:`
    grants all tools.)
    """
    mapped: list[str] = []
    for name in names:
        if name in VSCODE_TOOL_MAP:
            for vs in VSCODE_TOOL_MAP[name]:
                if vs not in mapped:
                    mapped.append(vs)
        elif name in VSCODE_TOOL_PASSTHROUGH:
            if name not in mapped:
                mapped.append(name)
        elif name in VSCODE_TOOL_DROPS or MCP_TOOL_RE.match(name):
            continue
        else:
            raise BuildRefused(
                f"agent {agent}: tool `{name}` is not classified by the GCW→VS Code "
                "tool map in installer/vscode_plugin_build.py (VSCODE_TOOL_MAP / "
                "VSCODE_TOOL_PASSTHROUGH / VSCODE_TOOL_DROPS) — classify it there "
                "before publishing"
            )
    return mapped + [name for name in VSCODE_TOOL_APPEND if name not in mapped]


def agent_frontmatter_findings(agent: str, text: str) -> list[str]:
    """Portability findings for one agent file (empty list = portable)."""
    split = split_frontmatter(text)
    if split is None:
        return []
    findings: list[str] = []
    entries = frontmatter_entries(split[0])
    keys = [key for key, _ in entries]
    internal = [key for key in keys if key in GCW_INTERNAL_AGENT_KEYS]
    if internal:
        findings.append(
            f"agent {agent} carries GCW-internal frontmatter key(s) {internal} — "
            "unknown to VS Code; the builder must drop them"
        )
    undocumented = [
        key for key in keys
        if key and key not in DOCUMENTED_AGENT_KEYS and key not in GCW_INTERNAL_AGENT_KEYS
    ]
    if undocumented:
        findings.append(
            f"agent {agent} carries frontmatter key(s) {undocumented} that neither "
            "custom-agent-file-reference documents nor the engine classifies as GCW-internal"
        )
    for key, lines in entries:
        if key == "model":
            # The never-pin rule: ANY model key is exactly one finding — the
            # VS Code output never pins a model, the user picks one in the UI.
            head = re.match(r"^model:(.*)$", lines[0]).group(1)
            pinned = model_entries(head, lines[1:])
            findings.append(
                f"agent {agent} pins a model {pinned} — the VS Code output never "
                "pins a model (the user picks one in the UI; a pin outside VS "
                "Code's picker silently becomes the default model): the builder "
                "must drop it"
            )
        elif key == "tools":
            head = re.match(r"^tools:(.*)$", lines[0]).group(1)
            for tool in tools_entries(head, lines[1:]):
                if tool not in VSCODE_KNOWN_TOOLS:
                    findings.append(
                        f"agent {agent} lists tool `{tool}` that the GCW→VS Code tool "
                        "map cannot produce — a name VS Code cannot resolve starves "
                        "the agent; rebuild"
                    )
    return findings


# ── canon prompts → skills (validate.py, verbatim) ──────────────────────────


class PromptSkillError(ValueError):
    """A canon prompt that must not become a skill; the message says why."""


_BLOCK_SCALAR_MARKERS = frozenset({">", "|", ">-", "|-", ">+", "|+"})


def _own_head(lines: list[str]) -> str:
    """The text after `key:` on the key's own line."""
    return re.match(r"^[A-Za-z_-]+:(.*)$", lines[0]).group(1).strip()


def _carried_scalar(name: str, key: str, lines: list[str]) -> str:
    """The value of a carried key as text, after the refusals that keep it
    readable: every shape a regex cannot read back as the text it looks like
    is refused here, so the skill never ships without its description."""
    own = _own_head(lines)
    continuation = [line.strip() for line in lines[1:] if line.strip()]
    if own in _BLOCK_SCALAR_MARKERS:
        # a folded/literal block: valid YAML, the lines are the value
        return " ".join(continuation)
    if continuation:
        raise PromptSkillError(
            f"prompt {name}: `{key}` continues on the next line without a YAML block "
            "marker (`>` or `|`) — a plain scalar cannot span lines"
        )
    if not own:
        return ""  # the caller names the key that must not be empty
    if own[:1] in "'\"":
        return _scalar_outside_quotes(own)
    unreadable = own[:1] in _PLAIN_SCALAR_FORBIDDEN_START or any(
        mark in own for mark in _PLAIN_SCALAR_FORBIDDEN
    )
    if unreadable:
        raise PromptSkillError(
            f"prompt {name}: `{key}` is an unquoted YAML scalar a parser cannot read "
            f"back as text ({own!r}) — quote the value"
        )
    return own


def prompt_scalars(name: str, text: str) -> dict[str, str]:
    """The carried values of a canon prompt: `description`, plus
    `argument-hint` when it has one. Raises PromptSkillError (see prompt_skill)."""
    split = split_frontmatter(text)
    if split is None:
        raise PromptSkillError(
            f"prompt {name}: no frontmatter — a skill needs a `description`"
        )
    entries: dict[str, list[str]] = {}
    for key, lines in frontmatter_entries(split[0]):
        if key == "":
            if any(line.strip() and not line.lstrip().startswith("#") for line in lines):
                raise PromptSkillError(f"prompt {name}: text before the first frontmatter key")
            continue
        if key not in PROMPT_SKILL_KEYS:
            raise PromptSkillError(
                f"prompt {name}: frontmatter key(s) {[key]} are not read by the "
                "prompt-to-skill conversion — classify them in validate.py "
                "PROMPT_SKILL_KEYS before publishing"
            )
        if key in entries:
            raise PromptSkillError(f"prompt {name}: duplicate frontmatter key `{key}`")
        entries[key] = lines
    if "description" not in entries:
        raise PromptSkillError(
            f"prompt {name}: no frontmatter `description` — it is what tells Copilot "
            "when to apply the skill"
        )
    values = {key: _carried_scalar(name, key, entries[key]) for key in PROMPT_SKILL_CARRIED if key in entries}
    if not values["description"]:
        raise PromptSkillError(f"prompt {name}: an empty `description`")
    if len(values["description"]) > SKILL_DESCRIPTION_MAX:
        raise PromptSkillError(
            f"prompt {name}: `description` is {len(values['description'])} characters, "
            f"the limit is {SKILL_DESCRIPTION_MAX}"
        )
    if not values.get("argument-hint", "x"):
        raise PromptSkillError(f"prompt {name}: an empty `argument-hint` — drop the key")
    if "name" in entries:
        declared = _carried_scalar(name, "name", entries["name"])
        if declared != name:
            raise PromptSkillError(
                f"prompt {name}: declares `name:` {declared!r} — a skill is named by "
                "its directory, here the prompt's file stem"
            )
    return values


def prompt_skill(name: str, text: str) -> str:
    """The SKILL.md generated from a canon prompt; `name` is its file stem.

    Frontmatter: a generated `name` line (the skill directory), then the
    prompt's own frontmatter verbatim — its `name` line, if any, replaced by
    the generated one; nothing is unquoted and re-quoted, so no value can be
    corrupted on the way. Body: the prompt body, verbatim. Raises
    PromptSkillError on anything that would ship a skill VS Code silently
    skips or never applies.
    """
    if not SKILL_NAME_RE.fullmatch(name) or len(name) > SKILL_NAME_MAX:
        raise PromptSkillError(
            f"prompt skill name {name!r} is not plain kebab-case (lowercase letters, "
            f"digits, hyphens; at most {SKILL_NAME_MAX} characters) — VS Code silently "
            "fails to load it"
        )
    prompt_scalars(name, text)
    fm, rest = split_frontmatter(text) or ("", "")
    if not rest.strip():
        raise PromptSkillError(f"prompt {name}: an empty body")
    out = f"---\nname: {name}\n"
    for key, lines in frontmatter_entries(fm):
        if key != "name":
            out += "\n".join(lines) + "\n"
    return out.rstrip("\n") + "\n---" + rest


def canon_prompts(canon: Path) -> dict[str, list[Path]]:
    """The canon prompts by skill name (the file stem): {name: [copies…]}."""
    found: dict[str, list[Path]] = {}
    for path in sorted(canon.glob(CANON_PROMPT_GLOB)):
        found.setdefault(path.name[: -len(".prompt.md")], []).append(path)
    return found


def canon_skill_names(canon: Path) -> set[str]:
    """Directory names under plugins/gcw-*/skills/ — what the builder copies."""
    return {path.name for path in canon.glob(CANON_SKILL_GLOB) if path.is_dir()}


def expected_prompt_skill(canon: Path, name: str, copies: list[Path]) -> str:
    """The SKILL.md the canon prompt `name` must have produced.

    Same-name canon copies must be byte-identical (the builder's rule too).
    """
    if len({copy.read_bytes() for copy in copies}) != 1:
        listed = ", ".join(os.path.relpath(copy, canon) for copy in copies)
        raise PromptSkillError(f"prompt {name}.prompt.md diverges between canon copies: {listed}")
    return prompt_skill(name, copies[0].read_text(encoding="utf-8"))


# ── content hygiene (validate.py, verbatim) ─────────────────────────────────


def text_files(root: Path) -> list[Path]:
    files = [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file() and (path.suffix in TEXT_SUFFIXES or path.name == "LICENSE")
    ]
    return files


Refs = list[tuple[str, str]]


def _skill_root(path: Path, stop: Path) -> Path | None:
    """Nearest ancestor of `path` that holds a SKILL.md (inside `stop`)."""
    current = path.parent
    while stop == current or stop in current.parents:
        if (current / "SKILL.md").is_file():
            return current
        if current == stop:
            return None
        current = current.parent
    return None


def mangled_paths(text: str) -> list[str]:
    """Path tokens in `text` that have an empty segment, `plugins//plugin.json`.

    The trace of a `<placeholder>` an upstream HTML sanitizer ate. Only a
    token that starts like a path counts (PATH_ROOTS, a home path, a
    multi-segment path, a file by its extension): `// comment`, `a//b` and
    `sed 's/=.*//'` are code, not paths.
    """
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


def scan_links(dist: Path) -> tuple[Refs, Refs, Refs, Refs]:
    """Content hygiene over the dist → (drafts refs, home paths, dangling, mangled).

    Each list holds (file relative to dist, match) tuples. A repo-relative
    reference is dangling when it resolves from none of its legitimate bases:
    the plugin root, the marketplace root, the directory of the file that
    cites it, and the root of the citing skill — skills cite their bundled
    resources relative to SKILL.md (`templates/…` inside a skill dir, also
    from files bundled in it), which is the documented form, not a dangling
    link. A reference with an empty path segment (`plugins//x.md`) is a
    mangled placeholder: neither a valid reference nor a missing file.
    """
    plugin = dist / "plugins" / "gcw"
    drafts: Refs = []
    homes: Refs = []
    dangling: Refs = []
    mangled: Refs = []
    seen: set[tuple[str, str]] = set()

    def keep(bucket: Refs, item: tuple[str, str]) -> None:
        if item not in seen:
            seen.add(item)
            bucket.append(item)

    for path in text_files(dist):
        rel = path.relative_to(dist).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in DRAFTS_PATH_RE.finditer(text):
            drafts.append((rel, match.group(0)))
        for match in HOME_PATH_RE.finditer(text):
            homes.append((rel, match.group(0)))
        for token in mangled_paths(text):
            keep(mangled, (rel, token))
        bases = (plugin, dist, path.parent, _skill_root(path, plugin))
        for match in REPO_PATH_RE.finditer(text):
            ref = match.group(1)
            if "//" in ref:
                continue  # a mangled placeholder: counted above, neither valid nor missing
            if not any(base is not None and (base / ref).exists() for base in bases):
                keep(dangling, (rel, ref))
    return drafts, homes, dangling, mangled


def mcp_servers(plugin: Path) -> dict[str, int]:
    """MCP servers referenced from agent `tools:` lists → number of agents.

    A server is counted once per agent, however many of its tools that agent
    lists.
    """
    counts: Counter[str] = Counter()
    agents_dir = plugin / "agents"
    for agent in sorted(agents_dir.glob("*.md")) if agents_dir.is_dir() else []:
        fm = frontmatter(agent.read_text(encoding="utf-8", errors="replace")) or {}
        servers = {
            match.group(1)
            for tool in re.findall(r"'([^']+)'", fm.get("tools", ""))
            if (match := MCP_TOOL_RE.match(tool))
        }
        counts.update(servers)
    return dict(counts.most_common())


# ── the validator proper (validate.py, verbatim) ────────────────────────────


def validate(dist: Path, *, canon: Path | None = None) -> Report:
    """Judge a built dist. `canon` is the tree it was built from: with it, the
    slash-skill parity is checked prompt by prompt; with None it is skipped
    and reported as skipped."""
    rep = Report()
    plugin = dist / "plugins" / "gcw"

    # -- manifest presence + byte-equality of the two copies -------------------
    root_manifest = plugin / "plugin.json"
    gh_manifest = plugin / ".github" / "plugin" / "plugin.json"
    if not root_manifest.is_file():
        rep.fail(f"missing {root_manifest}")
        return rep
    if not gh_manifest.is_file():
        rep.fail(f"missing {gh_manifest}")
        return rep
    root_bytes = root_manifest.read_bytes()
    rep.check(
        root_bytes == gh_manifest.read_bytes(),
        "plugin.json and .github/plugin/plugin.json differ (must be byte-equal)",
    )

    try:
        manifest = json.loads(root_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        rep.fail(f"plugin.json is not valid JSON: {exc}")
        return rep

    # -- manifest schema: exactly the known Claude Code spec fields ------------
    keys = set(manifest)
    unknown = keys - KNOWN_MANIFEST_FIELDS
    # A forbidden field is a spec field too (KNOWN), so it is neither
    # "unknown" nor "missing" — it gets its own verdict below.
    missing = KNOWN_MANIFEST_FIELDS - FORBIDDEN_MANIFEST_FIELDS - keys
    rep.check(not unknown, f"plugin.json has unknown fields: {sorted(unknown)}")
    rep.check(not missing, f"plugin.json is missing fields: {sorted(missing)}")
    rep.check("icon" not in keys, "plugin.json must not carry an 'icon' key (icon lives in README/assets)")
    forbidden = sorted(keys & FORBIDDEN_MANIFEST_FIELDS)
    rep.check(
        not forbidden,
        f"plugin.json declares {forbidden} — prompt files run only in Local harness sessions "
        "(deprecated, removal February 2027); the canon prompts ship as skills/",
    )

    rep.check(manifest.get("name") == EXPECTED_NAME, f"name must be {EXPECTED_NAME!r}, got {manifest.get('name')!r}")
    if isinstance(manifest.get("name"), str):
        rep.check(bool(PLUGIN_NAME_RE.match(manifest["name"])), f"name not lowercase-hyphen: {manifest['name']!r}")
    rep.check(
        bool(SEMVER_RE.match(str(manifest.get("version", "")))),
        f"version not semver: {manifest.get('version')!r}",
    )
    rep.check(manifest.get("author") == EXPECTED_AUTHOR, f"author must be {EXPECTED_AUTHOR}, got {manifest.get('author')!r}")
    rep.check(manifest.get("repository") == EXPECTED_REPOSITORY, f"repository must be {EXPECTED_REPOSITORY!r}")
    rep.check(manifest.get("license") == EXPECTED_LICENSE, f"license must be {EXPECTED_LICENSE!r}")
    rep.check(
        isinstance(manifest.get("keywords"), list) and len(manifest["keywords"]) > 0
        and all(isinstance(k, str) for k in manifest["keywords"]),
        "keywords must be a non-empty array of strings",
    )
    rep.check(
        isinstance(manifest.get("description"), str) and len(manifest["description"]) > 0,
        "description must be a non-empty string",
    )

    # -- manifest path targets exist -------------------------------------------
    for field_name in ("agents", "skills"):
        entries = manifest.get(field_name)
        if not isinstance(entries, list) or not entries:
            rep.fail(f"{field_name} must be a non-empty array of paths")
            continue
        for entry in entries:
            target = plugin / str(entry)
            rep.check(target.exists(), f"{field_name} path does not exist: {entry}")

    # -- agents: structure + portability policy --------------------------------
    agents_dir = plugin / "agents"
    agents: list[Path] = sorted(agents_dir.glob("*.md")) if agents_dir.is_dir() else []
    rep.check(len(agents) > 0, "no agent files under agents/")
    for f in agents:
        rep.check(f.name.startswith("gcw-") and f.name.endswith(".md"), f"agent file not gcw-*.md: {f.name}")
        text = f.read_text(encoding="utf-8", errors="replace")
        fm = frontmatter(text)
        if fm is None:
            rep.fail(f"agent has no frontmatter: {f.name}")
            continue
        rep.check("name" in fm, f"agent frontmatter missing name: {f.name}")
        rep.check("description" in fm, f"agent frontmatter missing description: {f.name}")
        for stale in ("model_tier", "tool_profile"):
            if stale in fm:
                rep.fail(f"agent {f.name} still carries unresolved `{stale}:` (translator must run)")
        for finding in agent_frontmatter_findings(f.name, text):
            rep.fail(finding)
        # The delegation-note invariant, enforced in BOTH directions: a body
        # that mandates delegation carries the adapter note XOR a delegation
        # capability. (a) A delegation-mandating body with no note must be
        # able to delegate natively (the `agent` tool in the list, or no
        # `tools:` at all — an omitted list grants all tools). (b) A noted
        # body must NOT carry a delegation capability: the note's with-you
        # wording is a promise that the agent cannot delegate, and a noted
        # body with the `agent` tool did not come from this builder. (The
        # note itself talks about subagents, so the detector cannot miss a
        # noted body.)
        split = split_frontmatter(text)
        if split is not None:
            tools_key = next(
                (lines for key, lines in frontmatter_entries(split[0]) if key == "tools"),
                None,
            )
            can_delegate = True
            if tools_key is not None:
                head = re.match(r"^tools:(.*)$", tools_key[0]).group(1)
                can_delegate = "agent" in tools_entries(head, tools_key[1:])
            noted = VSCODE_ADAPTER_NOTE in split[1]
            mandates = bool(VSCODE_DELEGATION_RE.search(split[1]))
            if mandates and not noted and not can_delegate:
                rep.fail(
                    f"agent {f.name} mandates delegation (subagents) but carries no VS Code "
                    "adapter note and no `agent` tool — rebuild (the builder appends it)"
                )
            if noted and can_delegate:
                rep.fail(
                    f"agent {f.name} carries the VS Code adapter note (works WITH you, cannot "
                    "delegate) but its tools list grants delegation (the `agent` tool, or no "
                    "`tools:` limit) — the note contradicts the frontmatter; rebuild (the "
                    "builder never pairs them)"
                )

    # -- skills ----------------------------------------------------------------
    skills_dir = plugin / "skills"
    skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else []
    rep.check(len(skill_dirs) > 0, "no skill dirs under skills/")
    seen_skills: set[str] = set()
    for d in skill_dirs:
        rep.check(
            bool(SKILL_NAME_RE.fullmatch(d.name)) and len(d.name) <= SKILL_NAME_MAX,
            f"skill dir name {d.name!r} is not plain kebab-case (lowercase letters, digits, "
            f"hyphens; at most {SKILL_NAME_MAX} characters) — VS Code silently fails to load it",
        )
        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            rep.fail(f"skill dir without SKILL.md: {d.name}")
            continue
        rep.check(d.name not in seen_skills, f"duplicate skill dir name: {d.name}")
        seen_skills.add(d.name)
        fm = frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
        if fm is None:
            rep.fail(f"SKILL.md has no frontmatter: {d.name}")
            continue
        rep.check(
            fm.get("name") == d.name,
            f"skill dir name != frontmatter name ({d.name} vs {fm.get('name')!r}) — VS Code silently skips it",
        )

    # -- no commands/: a prompt file reaches no Copilot session ----------------
    rep.check(
        not (plugin / "commands").exists(),
        "commands/ must not ship — prompt files run only in Local harness sessions (deprecated, "
        "removal February 2027); the canon prompts ship as skills/",
    )

    # -- slash skills: exactly one skill per canon prompt ----------------------
    # Recomputed from the canon with the generator the builder used
    # (prompt_skill), compared byte for byte. Without a canon tree the check
    # is skipped — and said so, never silently.
    slash_skills: list[str] = []
    parity_checked = False
    if canon is not None and not (canon / "plugins").is_dir():
        rep.fail(
            f"cannot check the slash-skill parity: no canon tree at {canon} — pass --src <repo>, "
            "or --no-canon to skip the check explicitly"
        )
        canon = None
    if canon is None:
        rep.warn("slash-skill parity NOT checked (--no-canon): no canon tree to compare the skills against")
    else:
        parity_checked = True
        prompts = canon_prompts(canon)
        canon_skills = canon_skill_names(canon)
        collisions = sorted(set(prompts) & canon_skills)
        rep.check(
            not collisions,
            f"canon prompt(s) {collisions} share a name with a canon skill — VS Code keeps one "
            "skill per name and silently drops the other; rename one of them in the canon",
        )
        for name, copies in sorted(prompts.items()):
            skill_md = skills_dir / name / "SKILL.md"
            if not skill_md.is_file():
                rep.fail(f"canon prompt {copies[0].name} has no skill: missing skills/{name}/SKILL.md")
                continue
            try:
                expected = expected_prompt_skill(canon, name, copies)
            except PromptSkillError as exc:
                rep.fail(str(exc))
                continue
            got = skill_md.read_text(encoding="utf-8", errors="replace")
            rep.check(
                got == expected,
                f"skills/{name}/SKILL.md is not what the canon prompt {copies[0].name} generates "
                "(name, description, argument-hint, body) — rebuild",
            )
            slash_skills.append(name)
        strangers = sorted({d.name for d in skill_dirs} - canon_skills - set(prompts))
        rep.check(
            not strangers,
            f"skill(s) {strangers} are neither a canon skill nor a canon prompt — nothing else ships under skills/",
        )

    # -- marketplace index -----------------------------------------------------
    index_path = dist / ".github" / "plugin" / "marketplace.json"
    if not index_path.is_file():
        rep.fail(f"missing marketplace index: {index_path}")
    else:
        try:
            index = json.loads(index_path.read_bytes().decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            rep.fail(f"marketplace.json is not valid JSON: {exc}")
            index = None
        if isinstance(index, dict):
            rep.check(index.get("name") == "vscode-plugins", f"marketplace name must be 'vscode-plugins', got {index.get('name')!r}")
            meta = index.get("metadata")
            rep.check(isinstance(meta, dict), "marketplace.metadata must be an object")
            if isinstance(meta, dict):
                rep.check(meta.get("pluginRoot") == "./plugins", f"metadata.pluginRoot must be './plugins', got {meta.get('pluginRoot')!r}")
                rep.check(meta.get("version") == manifest.get("version"), "metadata.version must match the plugin version")
            rep.check(isinstance(index.get("owner"), dict) and index["owner"].get("name") == "Korrnals", "marketplace.owner.name must be 'Korrnals'")
            plugins = index.get("plugins")
            rep.check(isinstance(plugins, list) and len(plugins) == 1, "marketplace.plugins must list exactly one plugin")
            if isinstance(plugins, list) and plugins:
                entry = plugins[0]
                rep.check(entry.get("name") == "gcw" and entry.get("source") == "gcw", f"marketplace entry must be gcw@source=gcw, got {entry!r}")
                rep.check(entry.get("version") == manifest.get("version"), "marketplace entry version must match the plugin manifest")

    # -- README counters + generated slash-skill table -------------------------
    agents_count = len(agents)
    skills_count = len(skill_dirs)
    counters_re = re.compile(r"Agents:\s*(\d+)\s*·\s*Skills:\s*(\d+)\s*·\s*Slash skills:\s*(\d+)")
    ru_counters_re = re.compile(r"Агенты:\s*(\d+)\s*·\s*Скиллы:\s*(\d+)\s*·\s*Слэш-скиллы:\s*(\d+)")
    # One row per slash skill, named as the user types it: in a plugin VS Code
    # prefixes a skill with the plugin name (/gcw:gcw-review).
    row_re = re.compile(rf"^\| `/{EXPECTED_NAME}:([a-z0-9-]+)` \|", re.MULTILINE)
    for readme, rx in ((plugin / "README.md", counters_re), (plugin / "README.ru.md", ru_counters_re)):
        if not readme.is_file():
            rep.fail(f"missing plugin README page: {readme.name}")
            continue
        text = readme.read_text(encoding="utf-8")
        m = rx.search(text)
        if m is None:
            rep.fail(f"{readme.name}: counters line not found")
            continue
        got = tuple(int(g) for g in m.groups())
        # without a canon tree the slash-skill count has nothing to match against
        want = (agents_count, skills_count, len(slash_skills)) if parity_checked else (agents_count, skills_count)
        rep.check(got[: len(want)] == want, f"{readme.name}: counters {got} != actual {want}")
        table_rows = row_re.findall(text)
        if parity_checked:
            rep.check(
                len(table_rows) == len(slash_skills),
                f"{readme.name}: slash-skill table rows {len(table_rows)} != {len(slash_skills)}",
            )
            rep.check(
                sorted(table_rows) == sorted(slash_skills),
                f"{readme.name}: slash-skill table names differ from the skills ({sorted(table_rows)} vs {sorted(slash_skills)})",
            )
        rep.check(len(table_rows) > 0, f"{readme.name}: the slash-skill table has no rows")
        # Header, separator and rows must be one table. A blank line after the
        # separator (the markdown fixer inserts one behind a bare template
        # token) renders the rows as loose pipe text — v0.45.0 shipped that.
        if table_rows:
            rep.check(
                SPLIT_TABLE_RE.search(text) is None,
                f"{readme.name}: slash-skill table header is separated from its rows by a blank line",
            )

    # -- assets + negative space ------------------------------------------------
    rep.check((plugin / "assets" / "icons" / "gcw.svg").is_file(), "missing assets/icons/gcw.svg")
    rep.check((plugin / "LICENSE").is_file(), "missing LICENSE")
    # The design skills distilled from MIT / Apache-2.0 sources cite
    # docs/en/third-party-credits.md as the carrier of their license texts
    # and attribution: it must ship with them, at the cited path.
    rep.check(
        (plugin / "docs" / "en" / "third-party-credits.md").is_file(),
        "missing docs/en/third-party-credits.md — the design skills' MIT/Apache-2.0 "
        "license texts and attribution must ship with the skills that cite them",
    )
    rep.check(not (plugin / "instructions").exists(), "instructions/ must not be packaged into the plugin")
    rep.check((dist / "README.md").is_file(), "missing marketplace root README.md")

    # -- content hygiene: drafts/, home paths and mangled paths FAIL ------------
    drafts, homes, dangling, mangled = scan_links(dist)
    for rel, ref in drafts:
        rep.fail(f"{rel}: references an internal draft `{ref}` — drafts never ship; drop the reference at the source")
    for rel, ref in homes:
        rep.fail(f"{rel}: contains an absolute home path `{ref}` — use `~/…` or `<user-home>`")
    for rel, token in mangled:
        rep.fail(
            f"{rel}: mangled path placeholder `{token}` — an empty path segment where a "
            "`<name>` used to be; restore the generic form at the source"
        )
    if dangling:
        by_top = Counter(ref.split("/", 1)[0] for _, ref in dangling)
        rep.warn(f"dangling repo-relative references: {len(dangling)} (by top-level dir: {dict(by_top.most_common())})")

    return rep


def summarize(dist: Path, canon: Path | None = None) -> str:
    plugin = dist / "plugins" / "gcw"
    n_agents = len(list((plugin / "agents").glob("*.md")))
    n_skills = len([p for p in (plugin / "skills").iterdir() if p.is_dir()])
    if canon is not None and (canon / "plugins").is_dir():
        n_slash = str(len(canon_prompts(canon)))
    else:
        n_slash = "n/a (--no-canon)"
    servers = mcp_servers(plugin)
    mcp = ", ".join(f"{name} ({count} agent(s))" for name, count in servers.items()) or "none"
    return (
        f"agents={n_agents}, skills={n_skills}, slash skills={n_slash}, "
        f"model pins={count_model_pins(plugin)}, mcp servers referenced: {mcp}"
    )


def count_model_pins(plugin: Path) -> int:
    agents_dir = plugin / "agents"
    count = 0
    for agent in sorted(agents_dir.glob("*.md")) if agents_dir.is_dir() else []:
        fm = frontmatter(agent.read_text(encoding="utf-8", errors="replace")) or {}
        if fm.get("model", "").strip():
            count += 1
    return count


# ── the builder (build.sh do_build, ported verbatim) ────────────────────────
# Every refusal message below is the byte-identical text of the pre-refactor
# build.sh / its inline python heredocs; the builder tests pin substrings.


def latest_version(changelog: Path) -> str:
    """The latest RELEASED version from CHANGELOG (never invented)."""
    import re as _re

    for line in changelog.read_text(encoding="utf-8").splitlines():
        m = _re.match(r"^## \[(\d+\.\d+\.\d+)\]", line)
        if m:
            return m.group(1)
    return ""


def _walk_files(root: Path) -> dict[str, bytes]:
    """Every file under `root` as {rel-under-root: bytes} (sorted walk)."""
    out: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            out[path.relative_to(root).as_posix()] = path.read_bytes()
    return out


def _build_agent_files(
    src_dir: Path,
) -> tuple[dict[str, bytes], int, int, int, int]:
    """The translated agents of the dist (build.sh translate_agents).

    Applies the three post-translation policies (owner directive 2026-12-05):
    the never-pin rule (every `model:` key drops), the GCW→VS Code tool map
    (`tools:` remapped through vscode_tools — an unclassified tool refuses the
    build) and the delegation adapter note (a body mandating subagents gets
    the with-you note appended). Returns ({gcw-<stem>.md: bytes},
    dropped_model_pins, dropped_internal_keys, tools_lists_remapped,
    adapter_notes_appended). Refusal texts are the verbatim heredoc texts
    (test-pinned).
    """
    dropped_models = 0
    dropped_internal = 0
    tools_remapped = 0
    notes_appended = 0
    out: dict[str, bytes] = {}
    for f in sorted(src_dir.glob("*.agent.md")):
        resolved = _resolve_agent_text(f.read_text(encoding="utf-8"))
        split = split_frontmatter(resolved)
        if split is None:
            raise BuildRefused(f"agent {f.name}: no frontmatter after translation")
        fm, rest = split
        entries = frontmatter_entries(fm)
        keys = {key for key, _ in entries}
        for stale in ("model_tier", "tool_profile"):
            if stale in keys:
                raise BuildRefused(
                    f"agent {f.name}: frontmatter still carries `{stale}` after "
                    "translation — catalog resolution failed (check models.yaml / "
                    "tool-profiles.yaml and the fallback parsers)"
                )
        unclassified = sorted(keys - DOCUMENTED_AGENT_KEYS - GCW_INTERNAL_AGENT_KEYS - {""})
        if unclassified:
            raise BuildRefused(
                f"agent {f.name}: frontmatter key(s) {unclassified} are neither "
                "documented by the custom-agent file reference nor classified as "
                "GCW-internal in installer/vscode_plugin_build.py — classify them "
                "there before publishing"
            )
        kept = []
        mapped: list[str] | None = None
        for key, lines in entries:
            if key in GCW_INTERNAL_AGENT_KEYS:
                dropped_internal += 1
                continue
            if key == "model":
                # The never-pin rule: VS Code output never pins a model — a pin
                # outside VS Code's model picker silently becomes the default
                # model (owner directive 2026-12-05).
                dropped_models += 1
                continue
            if key == "tools":
                # The resolved list must name tools the current VS Code
                # grammar resolves — otherwise VS Code silently ignores the
                # unknown names and the agent runs starved. Rewrite through
                # the GCW→VS Code tool map; a tool it does not classify fails
                # the build. An agent with no `tools:` key never gets here:
                # in VS Code an omitted `tools:` grants all tools.
                head = re.match(r"^tools:(.*)$", lines[0]).group(1)
                mapped = vscode_tools(tools_entries(head, lines[1:]), agent=f.name)
                if mapped:
                    rendered = "tools: [" + ", ".join(f"'{tool}'" for tool in mapped) + "]"
                    kept.append(("tools", [rendered]))
                    tools_remapped += 1
                continue
            kept.append((key, lines))
        text = f"---\n{join_frontmatter(kept).rstrip(chr(10))}\n---" + rest
        # VS Code delegates through the built-in `agent` tool only when the
        # shipped tools list carries it: a body that mandates delegation in an
        # agent whose SHIPPED list has no `agent` gets the adapter note
        # appended — the with-you working mode replaces the mandate, one
        # paragraph, nothing else in the body changes. (The note mentions
        # subagents, so a noted body always matches the detector: the
        # idempotence the validator relies on. An agent with no `tools:` key
        # — or whose every tool the map drops, the key omitting the list —
        # takes no note: VS Code grants ALL tools there, the `agent` tool
        # included, so the with-you wording would be false.)
        if (
            VSCODE_DELEGATION_RE.search(rest)
            and VSCODE_ADAPTER_NOTE not in rest
            and mapped
            and "agent" not in mapped
        ):
            text = text.rstrip("\n") + "\n\n" + VSCODE_ADAPTER_NOTE + "\n"
            notes_appended += 1
        stem = f.name[: -len(".agent.md")]
        out[f"gcw-{stem}.md"] = text.encode("utf-8")
    return out, dropped_models, dropped_internal, tools_remapped, notes_appended


def _collect_canon_skills(source_root: Path) -> dict[str, bytes]:
    """The canon skill dirs under plugins/gcw-*/skills/ → dist files.

    First-wins dedup; duplicate names must be byte-identical across canon
    copies — divergence kills the build (build.sh, review finding 2, P2);
    a canon skill dir without SKILL.md kills the build too (review finding 5,
    P3). Message texts preserved from the bash die calls.
    """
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


def _render_templates(
    int_dir: Path,
    *,
    version: str,
    agents: int,
    skills: int,
    slash_skills: int,
    prompts: dict[str, list[Path]],
) -> dict[str, bytes]:
    """plugin.json (both locations), marketplace.json, README pages.

    Ported verbatim from the build.sh manifest heredoc: same JSON shape,
    same dump parameters, same template substitution, same unresolved-token
    refusal.
    """
    workflow_skills = skills - slash_skills

    DESCRIPTION = (
        f"GCW — General Coding Workflow: a full IT-team of Copilot agents "
        f"({agents} specialists), {skills} workflow skills — {slash_skills} of them "
        f"slash skills converted from the GCW prompt files. Built from the canonical "
        f"GCW repository."
    )
    DESCRIPTION_RU = (
        f"GCW — General Coding Workflow: полноценная IT-команда агентов Copilot "
        f"({agents} специалистов), {skills} скиллов рабочих процессов, из них "
        f"{slash_skills} слэш-скиллов — из промптов GCW. Собирается из канонического "
        f"репозитория GCW."
    )

    manifest = {
        "name": "gcw",
        "description": DESCRIPTION,
        "version": version,
        "keywords": [
            "team", "agents", "workflow", "copilot", "multi-agent",
            "orchestration", "best-practices", "gcw",
        ],
        "author": {"name": "Korrnals"},
        "repository": "https://github.com/Korrnals/vscode-plugins",
        "license": "MIT",
        "agents": ["./agents"],
        "skills": ["./skills"],
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    marketplace = {
        "name": "vscode-plugins",
        "metadata": {
            "description": "GCW plugin marketplace — General Coding Workflow for VS Code Copilot",
            "version": version,
            "pluginRoot": "./plugins",
        },
        "owner": {"name": "Korrnals"},
        "plugins": [
            {
                "name": "gcw",
                "source": "gcw",
                "description": DESCRIPTION,
                "version": version,
            }
        ],
    }
    marketplace_bytes = (
        json.dumps(marketplace, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    def slash_skill_table(header: str) -> str:
        rows = []
        for name, copies in sorted(prompts.items()):
            desc = prompt_scalars(name, copies[0].read_text(encoding="utf-8"))["description"]
            rows.append(f"| `/{EXPECTED_NAME}:{name}` | {desc.replace('|', chr(92) + '|')} |")
        return header + "\n" + "\n".join(rows)

    def render(template_name: str, replacements: dict) -> str:
        text = (int_dir / "templates" / template_name).read_text(encoding="utf-8")
        for key, value in replacements.items():
            text = text.replace(key, value)
        leftover = re.findall(r"@@[A-Z_]+@@", text)
        if leftover:
            raise BuildRefused(
                f"unresolved template tokens in {template_name}: {sorted(set(leftover))}"
            )
        return text

    subs = {
        "@@VERSION@@": version,
        "@@AGENTS_COUNT@@": str(agents),
        "@@SKILLS_COUNT@@": str(skills),
        "@@WORKFLOW_SKILLS_COUNT@@": str(workflow_skills),
        "@@SLASH_SKILLS_COUNT@@": str(slash_skills),
        "@@DESCRIPTION@@": DESCRIPTION,
        "@@DESCRIPTION_RU@@": DESCRIPTION_RU,
        "@@SLASH_SKILLS_TABLE@@": slash_skill_table("| Skill | Purpose |\n|---|---|"),
        "@@SLASH_SKILLS_TABLE_RU@@": slash_skill_table("| Скилл | Назначение |\n|---|---|"),
    }
    files = {
        "plugins/gcw/plugin.json": manifest_bytes,
        "plugins/gcw/.github/plugin/plugin.json": manifest_bytes,
        ".github/plugin/marketplace.json": marketplace_bytes,
        "plugins/gcw/README.md": render("plugin-README.md", subs).encode("utf-8"),
        "plugins/gcw/README.ru.md": render("plugin-README.ru.md", subs).encode("utf-8"),
        "README.md": render("marketplace-README.md", subs).encode("utf-8"),
    }
    return files


@dataclass
class BuildResult:
    """One deterministic dist build (files + the counters the logs cite)."""

    files: dict[str, bytes] = field(default_factory=dict)  # rel-under-dist -> bytes
    version: str = ""
    agents: int = 0
    skills: int = 0
    prompt_skills: int = 0
    dropped_models: int = 0
    dropped_internal: int = 0
    tools_remapped: int = 0
    notes_appended: int = 0


def build_dist(
    source_root: Path,
    *,
    int_dir: Path | None = None,
) -> BuildResult:
    """Build the marketplace distribution from the canon (build.sh do_build).

    Pure: nothing is written to disk; the tree comes back as
    {rel-under-dist: bytes}. Deterministic for a given canon — no
    timestamps — which the marketplace publish relies on for its no-op
    idempotency. ``int_dir`` is the integrations/vscode-plugin dir holding
    templates/ and assets/icons/gcw.svg; default = this repo's.
    """
    src = Path(source_root)
    int_dir = Path(int_dir) if int_dir is not None else Path(__file__).resolve().parents[1] / "integrations" / "vscode-plugin"

    def _need(path: Path, message: str) -> None:
        if not path.exists():
            raise BuildRefused(message)

    # -- preflight: same checks, same texts as the bash preflight -------------
    _need(src / "agents", f"GCW canon not found: {src}/agents (set GCW_SRC=…)")
    _need(src / "plugins", f"GCW plugins not found: {src}/plugins")
    _need(src / "models.yaml", f"models.yaml not found: {src} (agent tier translation needs it)")
    _need(src / "tool-profiles.yaml", f"tool-profiles.yaml not found: {src} (tool-profile translation needs it)")
    _need(src / "CHANGELOG.md", f"CHANGELOG.md not found: {src} (version source)")
    _need(src / "LICENSE", f"LICENSE not found: {src}")
    _need(
        src / "docs" / "en" / "third-party-credits.md",
        f"third-party credits not found: {src}/docs/en/third-party-credits.md "
        "(the design skills cite it for their license texts)",
    )
    _need(
        int_dir / "assets" / "icons" / "gcw.svg",
        f"icon asset missing: {int_dir}/assets/icons/gcw.svg",
    )
    _need(
        int_dir / "templates" / "marketplace-README.md",
        f"README templates not found: {int_dir}/templates (the marketplace dist renders them)",
    )

    version = latest_version(src / "CHANGELOG.md")
    if not version:
        raise BuildRefused(f"no released version found in {src}/CHANGELOG.md")

    files: dict[str, bytes] = {}

    # -- agents (translated + the three policies applied) ---------------------
    with patch_sources(src):
        agent_files, dropped_models, dropped_internal, tools_remapped, notes_appended = (
            _build_agent_files(src / "agents")
        )
    if not agent_files:
        raise BuildRefused(f"no agents found in {src}/agents")
    for name, data in agent_files.items():
        files[f"plugins/gcw/agents/{name}"] = data

    # -- skills: whole canon dirs, first-wins byte-identity dedup --------------
    skill_files = _collect_canon_skills(src)
    if not skill_files:
        raise BuildRefused(f"no skills found under {src}/plugins/gcw-*/skills")
    files.update({f"plugins/gcw/{rel}": data for rel, data in skill_files.items()})
    canon_skill_count = len({rel.split("/", 2)[1] for rel in skill_files})

    # -- canon prompts → skills (VS Code never runs prompt files) --------------
    prompts = canon_prompts(src)
    collisions = sorted(set(prompts) & canon_skill_names(src))
    if collisions:
        raise BuildRefused(
            f"prompt(s) {collisions} share a name with a canon skill — VS Code keeps "
            "one skill per name and silently drops the other; rename one of them in the canon"
        )
    prompt_files: dict[str, bytes] = {}
    for name, copies in sorted(prompts.items()):
        try:
            text = expected_prompt_skill(src, name, copies)
        except PromptSkillError as exc:
            raise BuildRefused(str(exc)) from None
        prompt_files[f"skills/{name}/SKILL.md"] = text.encode("utf-8")
    if not prompt_files:
        raise BuildRefused(f"no gcw-*.prompt.md found under {src}/plugins/*/prompts")
    files.update({f"plugins/gcw/{rel}": data for rel, data in prompt_files.items()})

    skills_count = canon_skill_count + len(prompt_files)

    # -- LICENSE + third-party license texts + designer icon -------------------
    files["plugins/gcw/LICENSE"] = (src / "LICENSE").read_bytes()
    files["plugins/gcw/docs/en/third-party-credits.md"] = (
        src / "docs" / "en" / "third-party-credits.md"
    ).read_bytes()
    files["plugins/gcw/assets/icons/gcw.svg"] = (
        int_dir / "assets" / "icons" / "gcw.svg"
    ).read_bytes()

    # -- manifests + READMEs + marketplace index -------------------------------
    files.update(
        _render_templates(
            int_dir,
            version=version,
            agents=len(agent_files),
            skills=skills_count,
            slash_skills=len(prompt_files),
            prompts=prompts,
        )
    )

    return BuildResult(
        files=files,
        version=version,
        agents=len(agent_files),
        skills=skills_count,
        prompt_skills=len(prompt_files),
        dropped_models=dropped_models,
        dropped_internal=dropped_internal,
        tools_remapped=tools_remapped,
        notes_appended=notes_appended,
    )


def materialize(files: dict[str, bytes], out: Path) -> Path:
    """Write a built tree to `out` (rm -rf first — callers must have vetted
    the path; the CLI applies the same containment rules as build.sh)."""
    import shutil

    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    for rel in sorted(files):
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(files[rel])
    return out


def log(message: str) -> None:
    print(f"[vscode-plugin] {message}")


def _refused(message: str) -> None:
    print(f"[vscode-plugin] ERROR: {message}", file=sys.stderr)


# ── module CLI (the build subcommand build.sh calls) ────────────────────────

BUILD_USAGE = (
    "usage: python3 -m installer.vscode_plugin_build build "
    "--src CANON --out DIST [--int-dir DIR]"
)


def _out_containment_guard(out: Path, src: Path, int_dir: Path) -> None:
    """The build.sh output-path safety rules (review finding 4, P3), applied
    again at the module boundary: materialize() rm -rf's `out`, so it must
    never be able to eat the canon tree or anything outside the dist slot."""
    real_out = Path(os.path.realpath(out))
    real_src = Path(os.path.realpath(src))
    real_int = Path(os.path.realpath(int_dir))
    if real_out == Path("/") or real_out == real_src or real_out == real_int:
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


def build_main(argv: list[str] | None = None) -> int:
    """`python3 -m installer.vscode_plugin_build build …` — what build.sh runs."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] != "build":
        print(f"[vscode-plugin] ERROR: {BUILD_USAGE}", file=sys.stderr)
        return 2
    rest = argv[1:]
    src: str | None = None
    out: str | None = None
    int_dir: str | None = None
    i = 0
    while i < len(rest):
        arg = rest[i]
        if arg == "--src" and i + 1 < len(rest):
            src = rest[i + 1]
            i += 2
            continue
        if arg == "--out" and i + 1 < len(rest):
            out = rest[i + 1]
            i += 2
            continue
        if arg == "--int-dir" and i + 1 < len(rest):
            int_dir = rest[i + 1]
            i += 2
            continue
        print(f"[vscode-plugin] ERROR: {BUILD_USAGE}", file=sys.stderr)
        return 2
    if src is None or out is None:
        print("[vscode-plugin] ERROR: build needs --src CANON and --out DIST", file=sys.stderr)
        return 2

    src_path = Path(src)
    int_path = Path(int_dir) if int_dir else (
        Path(__file__).resolve().parents[1] / "integrations" / "vscode-plugin"
    )
    out_path = Path(out)
    try:
        _out_containment_guard(out_path, src_path, int_path)
        result = build_dist(src_path, int_dir=int_path)
        log(
            f"agents: model pins dropped={result.dropped_models} (VS Code never ships "
            "a pin — the user picks in the UI), GCW-internal keys dropped="
            f"{result.dropped_internal}, tools lists remapped={result.tools_remapped}, "
            f"delegation bodies adapted={result.notes_appended}"
        )
        materialize(result.files, out_path)
        log(
            f"gcw plugin: version={result.version} agents={result.agents} "
            f"skills={result.skills} (slash skills: {result.prompt_skills})"
        )
        log(f"dist ready: {out_path}")
    except BuildRefused as exc:
        _refused(str(exc))
        return 1
    except PromptSkillError as exc:
        _refused(str(exc))
        return 1
    except OSError as exc:
        _refused(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(build_main())
