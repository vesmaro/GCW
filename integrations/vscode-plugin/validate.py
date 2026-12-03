#!/usr/bin/env python3
"""Validate the built VS Code marketplace plugin distribution (dist/).

Checks the generated tree against the format proven by the shipped
github/awesome-copilot default marketplace:

- plugin.json: valid JSON, exactly the known Claude Code spec fields
  (unknown keys are rejected — strict runtimes discard them), name /
  version / author / repository / license / path arrays sane, NO icon key
  (the icon lives in README + assets/icons/), root and .github/plugin/
  copies byte-equal;
- every path referenced by the manifest exists;
- agents: gcw-*.md with frontmatter, GCW tier/profile keys RESOLVED
  (no `model_tier:` / `tool_profile:` left — the engine translator must
  have run), name + description present, AND portable (the policy below:
  no GCW-internal keys, no undocumented keys, no non-portable model pins);
- skills: every dir has SKILL.md, the frontmatter `name` equals the dir
  name and the name is plain kebab-case (VS Code silently fails to load
  anything else);
- slash skills — exactly one skill per canon prompt: VS Code runs prompt
  files only in Local harness sessions and the Local harness is deprecated
  (removal February 2027), so every canon prompt is generated into
  skills/<name>/SKILL.md; the validator recomputes what each canon prompt
  must produce and compares byte for byte, and refuses a skill that is
  neither a canon skill nor a canon prompt;
- no commands/ dir and no `commands` manifest key (a prompt file shipped
  as a prompt file reaches no Copilot session);
- marketplace index (.github/plugin/marketplace.json): awesome-copilot
  shape, pluginRoot "./plugins", single gcw entry whose version matches
  the plugin manifest;
- README pages: the machine-checkable counters line matches the actual
  counts, and the generated slash-skill table has one row per slash skill;
- no instructions/ dir inside the plugin (instructions are never packaged);
- content hygiene over every text file of the dist: FAIL on references to
  `drafts/` (internal drafts never ship), on absolute home paths (a private
  desk never ships) and on mangled path placeholders — a path with an empty
  segment (`plugins//plugin.json`), the trace of a `<name>` an upstream
  sanitizer ate; dangling repo-relative references are counted and reported
  (see scan_links);
- MCP servers referenced by agent `tools:` are reported, never failed on;
- LICENSE + icon asset present.

Exit 0 on pass, 1 on any finding. Stdlib only, no network.

Two policies live here as the single source of truth for BOTH enforcement
points — build.sh applies them while building, validate() judges the dist
by the very same code:

- the agent-frontmatter portability policy (DOCUMENTED_AGENT_KEYS,
  GCW_INTERNAL_AGENT_KEYS, PORTABLE_MODEL_RE and the helpers around them);
- the prompt-to-skill conversion (prompt_skill and the constants around it).

Usage:
  validate.py [DIST] [--src CANON | --no-canon] [--allow-model-pins] [--report-links]

  --src CANON         the canon tree the dist was built from; the slash-skill
                      parity is checked against it. Default: $GCW_SRC, else
                      the repository this script sits in
  --no-canon          no canon tree at hand: the parity check is SKIPPED and
                      reported as skipped — an explicit decision, never a
                      silent one
  --allow-model-pins   accept non-portable `model:` pins (private build;
                       same as GCW_PLUGIN_KEEP_MODELS=1 in the environment)
  --report-links       print every dangling reference and mangled path
                       placeholder, not only the counts
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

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

# ── agent frontmatter portability policy (shared with build.sh) ─────────────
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
GCW_INTERNAL_AGENT_KEYS = frozenset({"tier"})
# A model pin is portable for a public plugin only when it names a model every
# Copilot user has: the vendor-qualified Copilot models, "<model name>
# (copilot)" — the qualified form of the custom-agent reference, space
# included: `X(copilot)` is not that form and must not pass for it. Anything
# else (a private Ollama/cloud provider, a BYOK endpoint, an empty or untyped
# value) is dropped from the public build; GCW_PLUGIN_KEEP_MODELS=1 keeps it
# for a private build.
PORTABLE_MODEL_RE = re.compile(r"\s+\(copilot\)$", re.IGNORECASE)

# ── canon prompts → skills (shared with build.sh) ───────────────────────────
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

# ── content hygiene patterns ────────────────────────────────────────────────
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


# ── frontmatter helpers ─────────────────────────────────────────────────────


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


def model_is_portable(entries: list[str]) -> bool:
    """True iff every pinned model is vendor-qualified as a Copilot model."""
    return bool(entries) and all(PORTABLE_MODEL_RE.search(entry) for entry in entries)


def agent_frontmatter_findings(agent: str, text: str, *, allow_model_pins: bool) -> list[str]:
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
            "custom-agent-file-reference documents nor build.sh classifies as GCW-internal"
        )
    for key, lines in entries:
        if key != "model":
            continue
        head = re.match(r"^model:(.*)$", lines[0]).group(1)
        pinned = model_entries(head, lines[1:])
        if not model_is_portable(pinned) and not allow_model_pins:
            findings.append(
                f"agent {agent} pins a non-portable model {pinned} — a public plugin "
                "must not pin a model the user does not have (build without "
                "GCW_PLUGIN_KEEP_MODELS=1)"
            )
    return findings


# ── canon prompts → skills ──────────────────────────────────────────────────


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


# ── content hygiene ─────────────────────────────────────────────────────────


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


# ── the validator proper ────────────────────────────────────────────────────


def validate(dist: Path, *, allow_model_pins: bool = False, canon: Path | None = None) -> Report:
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
    for field in ("agents", "skills"):
        entries = manifest.get(field)
        if not isinstance(entries, list) or not entries:
            rep.fail(f"{field} must be a non-empty array of paths")
            continue
        for entry in entries:
            target = plugin / str(entry)
            rep.check(target.exists(), f"{field} path does not exist: {entry}")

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
        for finding in agent_frontmatter_findings(f.name, text, allow_model_pins=allow_model_pins):
            rep.fail(finding)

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
    # docs/en/third-party-credits.md as the carrier of their license texts and
    # attribution: it must ship with them, at the cited path.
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


USAGE = "usage: validate.py [DIST] [--src CANON | --no-canon] [--allow-model-pins] [--report-links]"
KNOWN_FLAGS = {"--allow-model-pins", "--report-links", "--no-canon"}


def main(argv: list[str] | None = None) -> int:
    rest = list(sys.argv[1:] if argv is None else argv)

    def usage(problem: str | None = None) -> int:
        if problem:
            print(problem, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    src_flag: str | None = None
    if "--src" in rest:
        at = rest.index("--src")
        if at + 1 >= len(rest) or rest[at + 1].startswith("--"):
            return usage("--src needs a path")
        src_flag = rest[at + 1]
        del rest[at: at + 2]
    unknown_flags = sorted({a for a in rest if a.startswith("--")} - KNOWN_FLAGS)
    if unknown_flags:
        return usage(f"unknown option(s): {unknown_flags}")
    positional = [a for a in rest if not a.startswith("--")]
    if len(positional) > 1:
        return usage()
    if src_flag is not None and "--no-canon" in rest:
        return usage("--src and --no-canon are mutually exclusive")

    allow_model_pins = "--allow-model-pins" in rest or os.environ.get("GCW_PLUGIN_KEEP_MODELS", "0") == "1"
    dist = Path(positional[0]) if positional else Path(__file__).resolve().parent / "dist"
    if not dist.is_dir():
        print(f"[vscode-plugin] ERROR: dist not built: {dist}")
        return 1
    # The canon tree: --src, else $GCW_SRC (as build.sh reads it), else the
    # repository this script sits in. None only by an explicit --no-canon.
    canon = None
    if "--no-canon" not in rest:
        canon = Path(src_flag or os.environ.get("GCW_SRC") or Path(__file__).resolve().parents[2])

    rep = validate(dist, allow_model_pins=allow_model_pins, canon=canon)
    if allow_model_pins:
        print("[vscode-plugin] WARNING: --allow-model-pins / GCW_PLUGIN_KEEP_MODELS=1 — PRIVATE build, agent model pins kept; never publish this dist")
    if "--report-links" in rest and dist.joinpath("plugins", "gcw").is_dir():
        drafts, homes, dangling, mangled = scan_links(dist)
        for title, rows in (("drafts/", drafts), ("home path", homes), ("dangling", dangling), ("mangled", mangled)):
            for rel, ref in rows:
                print(f"  [{title}] {rel} -> {ref}")
    if rep.failures:
        print(f"[vscode-plugin] FAIL: {len(rep.failures)} finding(s) in {dist}")
        for f in rep.failures:
            print(f"  - {f}")
        return 1
    for warning in rep.warnings:
        print(f"[vscode-plugin] note: {warning}")
    print(f"[vscode-plugin] OK: dist valid ({summarize(dist, canon=canon)})")
    return 0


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


if __name__ == "__main__":
    sys.exit(main())
