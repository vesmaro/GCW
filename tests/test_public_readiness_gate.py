"""Public-readiness gate (`scripts/public_readiness_gate.py`): scan modes and
the private/public split of its blocklist (ADR 0037).

The gate is published itself, so it must not spell out the internal names it
is supposed to catch. Those patterns live in the private
`.ci/public-readiness-blocklist.txt`; the gate reads the file from its OWN
repository and fills its INTERNAL slots from it, line by line. These tests
run in the private repository and in a published clone alike: the two
branches (file present / file absent) are exercised on a copy of the gate
that lives in a repository of its own, with synthetic patterns.

Needles that would trip the gate are assembled at run time — a literal in
this file would itself be a blocklist hit in the tree the tests protect.
"""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "scripts" / "public_readiness_gate.py"
INTERNAL = ROOT / ".ci" / "public-readiness-blocklist.txt"
ALLOWLIST = ROOT / ".ci" / "public-readiness-allowlist.txt"
INFO_LINE = "scanning with the generic patterns only"

# credential-shaped line (class e); assembled — see the module docstring
LEAK_LINE = "Authorization: Bearer " + "x" * 24
# home-path-shaped needle (class a); assembled — see the module docstring
HOME_PATH = "/var/" + "home/" + "someone"


def load_gate_module():
    spec = importlib.util.spec_from_file_location("public_readiness_gate_under_test", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_gate(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)


def tree(path: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return path


def synthetic_internal(module) -> list[str]:
    """One harmless pattern per INTERNAL slot of the gate's spine."""
    lines: list[str] = []
    number = 0
    for cls, pattern, _description in module.SPINE:
        if pattern is module.INTERNAL:
            number += 1
            lines.append(f"{cls} | synthinternal{number} | synthetic internal name {number}")
    return lines


def gate_home(path: Path, internal_lines: list[str] | None,
              allowlist_lines: list[str] | None = None) -> Path:
    """A copy of the gate living in a repository of its own — with the private
    blocklist and/or the reviewed allowlist only when lines are given."""
    (path / "scripts").mkdir(parents=True)
    shutil.copy(GATE, path / "scripts" / GATE.name)
    if internal_lines is not None or allowlist_lines is not None:
        (path / ".ci").mkdir(exist_ok=True)
        if internal_lines is not None:
            (path / ".ci" / INTERNAL.name).write_text("\n".join(internal_lines) + "\n",
                                                      encoding="utf-8")
        if allowlist_lines is not None:
            (path / ".ci" / ALLOWLIST.name).write_text("\n".join(allowlist_lines) + "\n",
                                                       encoding="utf-8")
    return path / "scripts" / GATE.name


# ── modes ──────────────────────────────────────────────────────────────────────


def test_default_mode_is_green_on_this_repository():
    proc = run_gate(GATE)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "✓ public-readiness gate" in proc.stdout


def test_root_scans_any_directory_by_its_own_allowlist(tmp_path):
    root = tree(tmp_path / "root", {
        "docs/a.md": f"{LEAK_LINE}\n",
        ".ci/public-readiness-allowlist.txt": "docs/a.md | Bearer | fixture\n",
    })
    proc = run_gate(GATE, "--root", root)
    assert proc.returncode == 0, proc.stdout
    assert "allowed [e] docs/a.md:1" in proc.stdout

    (root / ".ci" / "public-readiness-allowlist.txt").unlink()
    proc = run_gate(GATE, "--root", root)
    assert proc.returncode == 2
    assert "docs/a.md:1" in proc.stdout


def test_root_must_be_a_directory(tmp_path):
    proc = run_gate(GATE, "--root", tmp_path / "missing")
    assert proc.returncode == 3
    assert "--root is not a directory" in proc.stderr


def test_strict_mode_honors_only_the_private_reviewed_allowlist(tmp_path):
    """--strict (the mirror) consumes the SAME reviewed allowlist as the
    default mode — but only the copy living in the gate's OWN repository,
    never one carried by the scanned tree: an export cannot weaken the gate."""
    clean = tree(tmp_path / "clean", {"docs/a.md": "clean\n"})
    proc = run_gate(GATE, "--root", clean, "--strict")
    assert proc.returncode == 0, proc.stdout
    assert "gate (strict): no blocklist hits" in proc.stdout

    # a hit covered by an entry of the gate's own repository passes strict —
    # the reviewed mention (path glob | needle | reason) is the single source
    reviewed = gate_home(tmp_path / "reviewed",
                         synthetic_internal(load_gate_module()),
                         [f"docs/a.md | {HOME_PATH} | intentional mention\n"])
    target = tree(tmp_path / "target", {"docs/a.md": f"see {HOME_PATH}/notes\n"})
    proc = run_gate(reviewed, "--root", target, "--strict")
    assert proc.returncode == 0, proc.stdout
    assert f"allowed [a] docs/a.md:1: {HOME_PATH}" in proc.stdout

    # the same tree, scanned by a gate whose repository has no such entry,
    # still fails — and the scanned tree's OWN allowlist does not excuse it
    permit = tree(tmp_path / "permit", {
        "docs/a.md": f"see {HOME_PATH}/notes\n",
        ".ci/public-readiness-allowlist.txt": f"docs/a.md | {HOME_PATH} | fixture\n",
    })
    strict_bare = gate_home(tmp_path / "bare", synthetic_internal(load_gate_module()))
    proc = run_gate(strict_bare, "--root", permit, "--strict")
    assert proc.returncode == 2
    assert "docs/a.md:1" in proc.stdout
    assert "strict): FAIL — 1 blocklist hit(s)" in proc.stdout
    # the non-strict scan of the same tree IS governed by the tree's allowlist
    assert run_gate(GATE, "--root", permit).returncode == 0


# ── the private blocklist: present / absent ────────────────────────────────────


def test_gate_with_the_internal_blocklist_catches_internal_names(tmp_path):
    lines = synthetic_internal(load_gate_module())
    script = gate_home(tmp_path / "home", lines)
    target = tree(tmp_path / "target", {
        "docs/a.md": "mentions synthinternal3\nmentions synthinternal1\n",
        "docs/b.md": "clean\n",
    })

    proc = run_gate(script, "--root", target, "--strict")

    assert proc.returncode == 2
    # the class comes from the file; one class per line, the spine order decides which
    assert "  [b] synthetic internal name 3\n      docs/a.md:1:" in proc.stdout
    assert "  [a] synthetic internal name 1\n      docs/a.md:2:" in proc.stdout
    assert "docs/b.md" not in proc.stdout
    assert INFO_LINE not in proc.stdout


def test_gate_without_the_internal_blocklist_scans_generic_shapes_only(tmp_path):
    script = gate_home(tmp_path / "home", None)
    dirty = tree(tmp_path / "dirty", {
        "docs/a.md": "mentions synthinternal3\n",
        "docs/b.md": f"{LEAK_LINE}\n",
    })
    proc = run_gate(script, "--root", dirty, "--strict")
    assert proc.returncode == 2
    assert "docs/b.md:1" in proc.stdout  # the generic credential shape is still caught
    assert "docs/a.md" not in proc.stdout  # the internal name is not known here
    assert INFO_LINE in proc.stdout  # and the gate says so

    clean = tree(tmp_path / "clean", {"docs/a.md": "mentions synthinternal3\n"})
    proc = run_gate(script, "--root", clean, "--strict")
    assert proc.returncode == 0, proc.stdout
    assert INFO_LINE in proc.stdout


def test_internal_blocklist_must_fill_every_slot_in_order(tmp_path):
    lines = synthetic_internal(load_gate_module())
    target = tree(tmp_path / "target", {"docs/a.md": "clean\n"})

    short = gate_home(tmp_path / "short", lines[:-1])
    proc = run_gate(short, "--root", target)
    assert proc.returncode == 3
    assert "INTERNAL slots" in proc.stderr

    swapped = list(lines)
    swapped[0] = "b" + swapped[0][1:]
    proc = run_gate(gate_home(tmp_path / "swapped", swapped), "--root", target)
    assert proc.returncode == 3
    assert "slot of the spine" in proc.stderr

    proc = run_gate(gate_home(tmp_path / "malformed", ["no separators here"]), "--root", target)
    assert proc.returncode == 3
    assert "bad internal blocklist line" in proc.stderr

    broken = list(lines)
    broken[2] = "b | ( | unclosed group"
    proc = run_gate(gate_home(tmp_path / "broken", broken), "--root", target)
    assert proc.returncode == 3
    assert "does not compile" in proc.stderr


# ── the private repository ─────────────────────────────────────────────────────


@pytest.mark.skipif(not INTERNAL.is_file(),
                    reason="the private internal blocklist is not part of this tree (a published clone)")
def test_private_blocklist_fills_the_spine_and_leaks_nothing_into_the_gate_source():
    module = load_gate_module()
    compiled, has_internal = module.compile_blocklist()

    assert has_internal
    assert len(compiled) == len(module.SPINE)
    source = GATE.read_text(encoding="utf-8")
    position = 0
    for cls, pattern, _description in module.SPINE:
        got_cls, regex, description = compiled[position]
        assert got_cls == cls
        position += 1
        if pattern is not module.INTERNAL:
            continue
        # the pattern, its description and anything it matches stay out of the published script
        assert regex.pattern not in source and description not in source
        for line in source.splitlines():
            assert not regex.search(line), \
                f"internal pattern of class {cls} matches the gate source: {line!r}"


def test_internal_blocklist_is_never_published():
    """The manifest keeps the whole of .ci/ excluded and no include rule may
    name the private blocklist."""
    manifest = (ROOT / "public-surface.txt").read_text(encoding="utf-8")
    rules = [line.split("#", 1)[0].split() for line in manifest.splitlines()]
    rules = [rule for rule in rules if rule]
    assert ["exclude", ".ci/"] in rules or ["exclude", ".ci"] in rules
    assert not any(rule[0] == "include" and INTERNAL.name in rule[1] for rule in rules)
