"""Fail-closed YAML-subset parser for config_shield.

Supports exactly what the GCW config surface uses (verified against
``tool-profiles.yaml`` and all agents/skills frontmatter):

* nested mappings keyed by 2/4/...-space indentation;
* block lists of scalars — either deeper-indented or at the parent
  key's own indentation (both styles occur in tool-profiles.yaml);
* block scalars ``|`` / ``>`` with ``-`` chomping (blank lines inside
  are folded to the join rule of the header; ``+`` keep-chomping is
  refused — unused on this surface);
* scalar values: plain strings (may contain colons NOT followed by
  whitespace — ``board:queue`` is valid), single-quoted strings with
  the YAML ``''`` escape, double-quoted strings, integers,
  true/false/null;
* full-line ``#`` comments and trailing comments after unquoted values
  (`` #`` with preceding whitespace);
* simple inline lists ``[a, b]`` of plain scalars.

Everything else — tab indentation, anchors/tags/aliases, document
markers beyond the frontmatter fence, duplicate keys in one mapping,
plain values containing ``': '``, unterminated quotes — raises
:class:`ParseError` with the 1-based line. Raising is the contract:
a parser hole must never become a silent scanner bypass (archcommittee
2026-12-05 §3.1). The caller converts ParseError into a finding.
"""
from __future__ import annotations

import re
from typing import Any, Optional


class ParseError(Exception):
    """A document the subset cannot represent. ``line`` is 1-based."""

    def __init__(self, line: int, reason: str) -> None:
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


#: A colon followed by whitespace ends a plain scalar in YAML.
_COLON_SPACE = re.compile(r":\s")


def _strip_comment(raw: str) -> str:
    """Drop a trailing comment (`` #`` / ``\\t#``) — quote-aware: a ``#``
    inside a quoted value is kept; the scan tracks only the first,
    unmatched quote level of a plain scalar."""
    quote: str | None = None
    for i, ch in enumerate(raw):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch == "#" and i > 0 and raw[i - 1] in " \t":
            return raw[:i]
    return raw


def _unquote(text: str, line: int) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        inner = text[1:-1]
        if text[0] == '"':
            if '"' in inner or "\\" in inner:
                raise ParseError(line, "double-quoted string with escapes/quotes unsupported")
            return inner
        # single-quoted YAML escaping: '' -> '
        unescaped = inner.replace("''", "\x00")
        if "'" in unescaped:
            raise ParseError(line, "malformed single-quoted string")
        return unescaped.replace("\x00", "'")
    if text[:1] in "\"'":
        raise ParseError(line, "unterminated quoted string")
    return text


def _scalar(text: str, line: int) -> Any:
    if text in ("", "~", "null"):
        return None
    if text == "true":
        return True
    if text == "false":
        return False
    if text == "{}":
        return {}
    if text.startswith("{"):
        raise ParseError(line, "non-empty inline mappings are outside the supported subset")
    if text.startswith("["):
        if not text.endswith("]"):
            raise ParseError(line, "inline list not terminated")
        inner = text[1:-1].strip()
        if inner == "":
            return []
        return [_scalar(part.strip(), line) for part in inner.split(",")]
    if text.lstrip("-").isdigit():
        value = int(text)
        if text != str(value) and not (text.startswith("-") and text[1:] == str(-value)):
            raise ParseError(line, "malformed integer")
        return value
    for marker in ("&", "*", "|", ">", "!"):
        if text.startswith(marker):
            raise ParseError(line, f"{marker!r}-syntax outside the supported subset")
    return _unquote(text, line)


def _indent_of(raw: str, lineno: int) -> int:
    col = 0
    for ch in raw:
        if ch == " ":
            col += 1
        elif ch == "\t":
            raise ParseError(lineno, "tab indentation is outside the supported subset")
        else:
            break
    return col


def _logical_lines(text: str, source: str) -> list[tuple[int, int, str]]:
    """(lineno, indent, content) for every non-empty, non-comment line."""
    if "\x00" in text:
        raise ParseError(1, f"{source}: binary input (NUL byte)")
    out: list[tuple[int, int, str]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if stripped == "" or stripped.startswith("#"):
            continue
        indent = _indent_of(raw, lineno)
        content = _strip_comment(stripped).strip()
        if content == "":
            continue
        out.append((lineno, indent, content))
    return out


def _parse_block(lines: list[tuple[int, int, str]], i: int, indent: int,
                 source: str) -> tuple[Any, int]:
    """Parse one block (list or mapping) at ``indent`` from ``lines[i:]``.

    Returns (value, index of the first unconsumed line).
    """
    if i >= len(lines):
        raise ParseError(len(lines), f"{source}: unexpected end of input")
    if lines[i][1] != indent:
        raise ParseError(lines[i][0], f"{source}: expected indent {indent}, got {lines[i][1]}")

    if lines[i][2].startswith("- "):
        return _parse_list(lines, i, indent, source)
    return _parse_mapping(lines, i, indent, source)


def _parse_list(lines: list[tuple[int, int, str]], i: int, indent: int,
                source: str) -> tuple[list, int]:
    items: list[Any] = []
    while i < len(lines):
        lineno, cur_indent, content = lines[i]
        if cur_indent < indent:
            break
        if cur_indent > indent:
            raise ParseError(lineno, f"{source}: inconsistent list indentation "
                                     f"({cur_indent} > {indent})")
        if not content.startswith("- "):
            break  # a mapping key at this level ends the list (caller's concern)
        items.append(_scalar(content[2:].strip(), lineno))
        i += 1
    return items, i


def _parse_mapping(lines: list[tuple[int, int, str]], i: int, indent: int,
                   source: str) -> tuple[dict, int]:
    out: dict = {}
    list_pending_at: Optional[str] = None
    while i < len(lines):
        lineno, cur_indent, content = lines[i]
        if cur_indent < indent:
            break
        if cur_indent > indent:
            raise ParseError(lineno, f"{source}: inconsistent mapping indentation "
                                     f"({cur_indent} > {indent})")
        if content.startswith("- "):
            if list_pending_at is not None:
                # block list written at the parent key's own indentation
                items, i = _parse_list(lines, i, indent, source)
                out[list_pending_at] = items
                list_pending_at = None
                continue
            raise ParseError(lineno, f"{source}: list entry inside a mapping block")
        key_part, sep, value_part = content.partition(":")
        if not sep:
            raise ParseError(lineno, f"{source}: mapping entry without ':'")
        key = _unquote(key_part.strip(), lineno)
        if key == "":
            raise ParseError(lineno, f"{source}: empty mapping key")
        if key in out:
            raise ParseError(lineno, f"{source}: duplicate mapping key {key!r}")
        value = value_part.strip()
        if value in ("|", "|-", ">", ">-"):
            body: list[str] = []
            i += 1  # step past the header line
            while i < len(lines) and lines[i][1] > indent:
                body.append(lines[i][2])
                i += 1
            if not body:
                raise ParseError(lineno, f"{source}: block scalar with no body")
            # folding approximation: '> ' joins with spaces, '|' with newlines;
            # clip chomping (default) keeps one trailing newline, '-' strips it
            text_value = (" ".join(body) if value.startswith(">")
                          else "\n".join(body))
            if not value.endswith("-"):
                text_value += "\n"
            out[key] = text_value
            continue
        if value in ("|+", ">+"):
            raise ParseError(lineno, f"{source}: keep-chomping block scalar "
                                     "is outside the supported subset")
        if value == "":
            # nested mapping OR list on a deeper indent OR list at this indent
            if i + 1 < len(lines) and lines[i + 1][1] > indent:
                child, i = _parse_block(lines, i + 1, lines[i + 1][1], source)
                out[key] = child
                continue
            if i + 1 < len(lines) and lines[i + 1][1] == indent \
                    and lines[i + 1][2].startswith("- "):
                list_pending_at = key
                i += 1
                continue
            out[key] = None
            i += 1
            continue
        if _COLON_SPACE.search(value) and value[:1] not in "\"'":
            # a plain scalar may contain a colon only when NOT followed by
            # whitespace ("board:queue" is valid YAML; "a: b: c" is not)
            raise ParseError(lineno, f"{source}: plain value with ': ' "
                                     "is invalid YAML (quote the value)")
        out[key] = _scalar(value, lineno)
        i += 1
    return out, i


def parse(text: str, source: str = "<input>") -> Any:
    """Parse ``text`` (the supported subset) or raise :class:`ParseError`.

    ``source`` only decorates the error message; it must be a path or
    label, never scanned content.
    """
    if not isinstance(text, str):
        raise ParseError(0, f"{source}: input must be str")
    lines = _logical_lines(text, source)
    if not lines:
        return None
    value, next_i = _parse_block(lines, 0, lines[0][1], source)
    if next_i < len(lines):
        raise ParseError(lines[next_i][0], f"{source}: content after the document root")
    return value


def parse_frontmatter(text: str, source: str = "<md>") -> tuple[dict, int]:
    """Extract a ``---`` YAML frontmatter block from a markdown document.

    Returns ``(mapping, body_start_line)`` where ``body_start_line`` is
    the 1-based line after the closing ``---``. Raises :class:`ParseError`
    for missing/malformed markers or any subset violation inside.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ParseError(1, f"{source}: frontmatter opening '---' missing")
    end = None
    for i, raw in enumerate(lines[1:], start=2):
        if raw.strip() == "---":
            end = i
            break
    if end is None:
        raise ParseError(len(lines), f"{source}: frontmatter closing '---' missing")
    doc = parse("\n".join(lines[1:end - 1]), source)
    if doc is None:
        return {}, end + 1
    if not isinstance(doc, dict):
        raise ParseError(end, f"{source}: frontmatter is not a mapping")
    return doc, end + 1
