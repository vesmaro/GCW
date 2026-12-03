"""Tests for the A2A Agent Card generation and consistency.

Companion to:
  - scripts/generate_a2a_cards.py
  - docs/a2a/schemas/agent-card.schema.json
  - docs/rfcs/0001-a2a-routing.md
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


PLUGINS_DIR = _repo_root() / "plugins"
A2A_DIR = _repo_root() / "a2a" / "agents"
SCHEMA_PATH = _repo_root() / "docs" / "a2a" / "schemas" / "agent-card.schema.json"
GENERATOR = _repo_root() / "scripts" / "generate_a2a_cards.py"


import sys
sys.path.insert(0, str(_repo_root() / "scripts"))
from generate_a2a_cards import _tolerant_yaml_load  # noqa: E402

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def generated_cards() -> dict[str, dict]:
    """Generate all cards via the script, then return {a2a_id: card}."""
    result = subprocess.run(
        [sys.executable, str(GENERATOR)],
        cwd=_repo_root(),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"generate_a2a_cards.py failed:\nSTDOUT:\n{result.stdout}\n"
        f"STDERR:\n{result.stderr}"
    )
    cards: dict[str, dict] = {}
    for path in sorted(A2A_DIR.glob("*.json")):
        cards[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return cards


# ---------------------------------------------------------------------------
# Test 1: every user-invocable senior has an Agent Card
# ---------------------------------------------------------------------------

def _iter_user_invocable_agents() -> list[Path]:
    out: list[Path] = []
    for plugin_dir in sorted(PLUGINS_DIR.iterdir()):
        if not plugin_dir.is_dir():
            continue
        agents_dir = plugin_dir / "agents"
        if not agents_dir.is_dir():
            continue
        for f in sorted(agents_dir.glob("*.agent.md")):
            text = f.read_text(encoding="utf-8")
            m = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
            if not m:
                continue
            # Use the tolerant loader shared with the generator, so that
            # handoffs: prompt: lines with unquoted colons don't fail us.
            fm = _tolerant_yaml_load(m.group(1))
            if not isinstance(fm, dict):
                continue
            ui = fm.get("user-invocable")
            if ui is True or (isinstance(ui, str) and ui.strip().lower() in ("true", "yes", "on")):
                out.append(f)
    return out


def test_every_senior_has_agent_card():
    """Every user-invocable senior must have a generated Agent Card."""
    seniors = _iter_user_invocable_agents()
    assert seniors, "no seniors found"
    missing = []
    for s in seniors:
        stem = s.stem.replace(".agent", "")
        expected_id = f"gcw-{stem}"
        if not (A2A_DIR / f"{expected_id}.json").is_file():
            missing.append(f"{s}: expected {expected_id}.json")
    assert not missing, f"Seniors without Agent Cards:\n" + "\n".join(missing)


# ---------------------------------------------------------------------------
# Test 2: every card validates against the JSON Schema
# ---------------------------------------------------------------------------

def test_every_card_validates_against_schema(generated_cards, schema):
    """Generated Agent Cards must conform to the JSON Schema."""
    bad: list[str] = []
    try:
        import jsonschema
    except ImportError:
        pytest.skip("jsonschema not installed")
    validator = jsonschema.Draft202012Validator(schema)
    for a2a_id, card in generated_cards.items():
        for err in validator.iter_errors(card):
            bad.append(f"{a2a_id}: {err.json_path}: {err.message}")
    assert not bad, "Invalid Agent Cards:\n" + "\n".join(bad)


# ---------------------------------------------------------------------------
# Test 3: every card has unique id, name, plugin, agent_file
# ---------------------------------------------------------------------------

def test_cards_have_unique_identifiers(generated_cards):
    """A2A id, name, plugin/agent_file combo must all be unique across cards."""
    seen_id: dict[str, str] = {}
    seen_name: dict[str, str] = {}
    seen_path: dict[str, str] = {}
    dups: list[str] = []
    for a2a_id, card in generated_cards.items():
        cid = card.get("id")
        if cid in seen_id:
            dups.append(f"duplicate id {cid!r} in {a2a_id} and {seen_id[cid]}")
        seen_id[cid] = a2a_id
        cname = card.get("name")
        if cname in seen_name:
            dups.append(f"duplicate name {cname!r} in {a2a_id} and {seen_name[cname]}")
        seen_name[cname] = a2a_id
        path_key = f"{card.get('plugin')}::{card.get('agent_file')}"
        if path_key in seen_path:
            dups.append(f"duplicate plugin+path {path_key!r}")
        seen_path[path_key] = a2a_id
    assert not dups, "Duplicate identifiers:\n" + "\n".join(dups)


# ---------------------------------------------------------------------------
# Test 4: every accepts_routes_from target resolves to a real card
# ---------------------------------------------------------------------------

def test_every_accepts_routes_from_target_resolves(generated_cards):
    """Targets in accepts_routes_from must match another card's id."""
    known = {card["id"] for card in generated_cards.values()}
    broken: list[str] = []
    for a2a_id, card in generated_cards.items():
        for target in card.get("routing", {}).get("accepts_routes_from", []):
            if target not in known:
                broken.append(f"{a2a_id}: target {target!r} has no matching card")
    assert not broken, "Broken routing targets:\n" + "\n".join(broken)


# ---------------------------------------------------------------------------
# Test 5: every card's agent_file actually exists
# ---------------------------------------------------------------------------

def test_every_agent_file_exists(generated_cards):
    """The path in 'agent_file' must exist under the plugin directory."""
    missing: list[str] = []
    for a2a_id, card in generated_cards.items():
        plugin = card.get("plugin", "")
        rel = card.get("agent_file", "")
        full = _repo_root() / "plugins" / plugin / rel
        if not full.is_file():
            missing.append(f"{a2a_id}: file not found: {full.relative_to(_repo_root())}")
    assert not missing, "Missing agent files:\n" + "\n".join(missing)


# ---------------------------------------------------------------------------
# Test 6: at least 1 senior has routing_keywords (sanity)
# ---------------------------------------------------------------------------

def test_some_seniors_have_routing_keywords(generated_cards):
    """At least one senior should have routing_keywords (auto or manual).

    This is a soft check; it doesn't require every senior to have keywords.
    """
    with_kw = [c["id"] for c in generated_cards.values() if c.get("routing", {}).get("routing_keywords")]
    assert with_kw, "No senior has routing_keywords — manual review needed for discoverability"


# ---------------------------------------------------------------------------
# Routing-table parsing shared by tests 7-8
# ---------------------------------------------------------------------------

_ROUTING_TABLE_HEADING = re.compile(r"^### Your (?:A2A )?routing table\s*$", re.M)
_GCW_ID = re.compile(r"`(gcw-[a-z0-9-]+)`")


def _body_routing_targets(agent_md: Path) -> set[str]:
    """Extract A2A target ids from a senior body's '### Your routing table'.

    Only the formal outbound A2A table counts (rows of the last column);
    prose mentions and Agent-tool (@GCW:) delegation elsewhere are out of
    scope for R1 (they are not send_a2a routes).
    """
    text = agent_md.read_text(encoding="utf-8")
    m = _ROUTING_TABLE_HEADING.search(text)
    if not m:
        return set()
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.M)
    section = rest[: nxt.start()] if nxt else rest
    targets: set[str] = set()
    for line in section.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or "---" in stripped:
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 3 or cells[0] == "If the task is about...":
            continue
        targets.update(_GCW_ID.findall(cells[-1]))
    return targets


# ---------------------------------------------------------------------------
# Test 7: every body routing target whitelists the sender (R1 drift guard)
# ---------------------------------------------------------------------------

def test_body_routing_targets_whitelist_the_sender(generated_cards):
    """Sender's A2A id must appear in every target's accepts_routes_from.

    Closes the route-drift class fixed in 095ebdd and the 2026-10-03 sweep:
    a body routing table declaring S -> T is a runtime R1 promise, so T's
    card must list S, or send_a2a fails with R1_NOT_WHITELISTED.
    Sender id follows the generator's derive_a2a_id rule (gcw-<stem>).
    """
    drifts: list[str] = []
    for a2a_id, card in generated_cards.items():
        agent_md = _repo_root() / "plugins" / card.get("plugin", "") / card.get("agent_file", "")
        for target in sorted(_body_routing_targets(agent_md)):
            target_card = generated_cards.get(target)
            if target_card is None:
                drifts.append(f"{a2a_id} -> {target}: no Agent Card for target")
                continue
            wl = target_card.get("routing", {}).get("accepts_routes_from", [])
            if a2a_id not in wl:
                drifts.append(f"{a2a_id} -> {target}: sender not in target's accepts_routes_from")
    assert not drifts, "A2A route drifts (R1 will reject these at runtime):\n" + "\n".join(drifts)


# ---------------------------------------------------------------------------
# Test 8: accepts_routes_from lists stay alphabetically sorted
# ---------------------------------------------------------------------------

def test_accepts_routes_from_is_sorted(generated_cards):
    """Hand-maintained whitelists must stay alphabetically sorted.

    The union-with-existing merge in generate_a2a_cards.py preserves hand
    edits as-is, so ordering discipline lives here (pattern of 095ebdd).
    """
    unsorted_cards: list[str] = []
    for a2a_id, card in generated_cards.items():
        wl = card.get("routing", {}).get("accepts_routes_from", [])
        if wl != sorted(wl):
            unsorted_cards.append(f"{a2a_id}: {wl}")
    assert not unsorted_cards, "Unsorted accepts_routes_from:\n" + "\n".join(unsorted_cards)
