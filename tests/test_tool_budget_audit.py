"""Tests for the tool_budget_audit package (plan_ref ECC/F0/S2, wave v1).

Synthetic fixtures ONLY. Covers: the weight math (words×1.3 relative
scale), heavy/bloated flags (roadmap T2), inventory build on a
synthetic GCW-shaped tree, reproducibility (two runs → identical
counters, T1), fail-closed reading (missing anchors, corrupt YAML/JSON,
broken frontmatter — all operational errors, never silent undercounts),
snapshot round-trip + tamper refusal, delta mode showing ONLY changes,
budget-block validation + the ok/warning/critical/stale_cap ladder,
cap suggestion (ceil 1.2×), the CLI exit contract (0 within caps /
1 warning / 2 critical / 3 error, argparse misuse → 3), the coarse
vesma usage mapping, and the real catalog acceptance: the `budget:`
block of tool-profiles.yaml is machine-readable, covers every live
profile, and every cap equals ceil(1.2 × the current weight) from the
first-run baseline (2026-12-10, commit ac70327afd15). Sequential by
contract (CR-016).

Fixture arithmetic (deliberate, keeps the heavy median stable across
the delta test): 2 agents (10 and 3 description words → 13.0/3.9);
5 profiles — tiny 1 grant (1.3), base/aux/mid 2 grants each (2.6),
wide 5 grants (6.5). With 5 profiles the median is the exact middle
element (2.6, no float averaging) both before AND after mid grows to
3.9 — only `wide` is heavy in both inventories, so the delta lists
exactly one changed profile and nothing else.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tool_budget_audit import (
    ToolBudgetAuditError,
    UNITS,
    build_inventory,
    budget_from_doc,
    compare,
    evaluate,
    exit_code_for,
    ident_segments,
    load_snapshot,
    load_usage,
    prose_words,
    suggest_caps,
    weight_of,
    write_snapshot,
)
from tool_budget_audit.budget import BudgetSpec
from tool_budget_audit.model import heavy_flags

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[1]

ALL_PROFILES = ("aux", "base", "mid", "tiny", "wide")


# ── synthetic fixture tree ───────────────────────────────────────────────
def write_budget_file(path: Path, caps: dict) -> Path:
    lines = ["budget:", "  version: 1", f"  units: {UNITS}",
             "  derived_from: synthetic test baseline",
             "  warning_at_pct: 100", "  critical_at_pct: 125", "  profiles:"]
    for name, cap in sorted(caps.items()):
        lines.append(f"    {name}: {cap}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def make_tree(tmp_path: Path) -> Path:
    """A minimal GCW-shaped surface: 2 agents, 5 profiles (the heavy
    fixture arithmetic is in the module docstring), 2 MCP servers."""
    root = tmp_path / "repo"
    (root / "agents").mkdir(parents=True)
    (root / "mcp").mkdir(parents=True)
    (root / "agents" / "big.agent.md").write_text(
        "---\nname: \"GCW: Big\"\ndescription: one two three four five six "
        "seven eight nine ten\ntool_profile: mid\n---\nBody.\n",
        encoding="utf-8")
    (root / "agents" / "small.agent.md").write_text(
        "---\nname: GCW-Small\ndescription: tiny but fine\n"
        "tool_profile: tiny\n---\nBody.\n", encoding="utf-8")
    (root / "tool-profiles.yaml").write_text(
        "version: 3\n"
        "profiles:\n"
        "  tiny:\n    tools:\n    - read\n"
        "  base:\n    tools:\n    - read\n    - execute\n"
        "  aux:\n    tools:\n    - read\n    - search\n"
        "  mid:\n    tools:\n    - read\n    - execute\n"
        "  wide:\n    tools:\n    - read\n    - search\n    - todos\n"
        "    - web\n    - edit\n"
        "role_defaults: {}\n", encoding="utf-8")
    (root / "mcp" / "mcp.json").write_text(json.dumps({
        "servers": {
            "vesma": {"type": "stdio", "command": "vesma",
                      "args": ["mcp-server"]},
            "hub": {"command": "python3", "args": ["-m", "hub"]}}}),
        encoding="utf-8")
    return root


def run_cli(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRIPTS_DIR)
    return subprocess.run(
        [sys.executable, "-m", "tool_budget_audit", *args],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(root))


# ── weight math (relative scale) ─────────────────────────────────────────
def test_weight_math_relative_scale():
    assert prose_words("one two three") == 3
    assert ident_segments("vesma/vesma_search_graph") == 4
    assert ident_segments("read") == 1
    assert ident_segments("a2a-orchestrator/*") == 3
    assert weight_of(10, 0) == 13.0
    assert weight_of(0, 5) == 6.5
    # integers first, ONE rounding at the edge — deterministic everywhere
    assert weight_of(3, 7) == round(10 * 1.3, 1) == 13.0


def test_heavy_flags_are_median_relative():
    # median 2.6; ≥2× median (5.2) → only the wide profile is heavy
    assert heavy_flags([1.3, 2.6, 6.5]) == [False, False, True]
    assert heavy_flags([]) == []
    assert heavy_flags([9.9]) == [False]


# ── inventory build + reproducibility (T1) ──────────────────────────────
def test_inventory_on_synthetic_tree(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    assert [a.name for a in inv.agents] == ["GCW: Big", "GCW-Small"]
    assert inv.agents[0].description_words == 10
    assert inv.agents[0].weight == 13.0
    assert inv.agents[0].profile == "mid"
    profiles = {p.name: p for p in inv.profiles}
    assert profiles["tiny"].weight == 1.3
    assert profiles["base"].weight == 2.6
    assert profiles["aux"].weight == 2.6
    assert profiles["mid"].weight == 2.6
    assert profiles["wide"].weight == 6.5
    assert profiles["wide"].flag == "heavy"        # ≥2× median (2.6)
    assert profiles["mid"].flag is None
    assert profiles["wide"].grants == ("read", "search", "todos", "web", "edit")
    assert [s.name for s in inv.servers] == ["hub", "vesma"]
    totals = inv.totals
    assert totals["units"] == UNITS
    assert totals["agents_count"] == 2 and totals["profiles_count"] == 5
    assert totals["grants_total"] == 12 and totals["grants_unique"] == 6
    assert totals["mcp_servers"] == 2
    assert totals["surface_weight"] == 32.5        # 16.9 + 15.6
    assert totals["heavy_profiles"] == 1


def test_two_runs_identical_counters(tmp_path):
    """Roadmap T1: the inventory is reproducible — two runs over one
    tree give identical counters AND an identical state_digest."""
    root = make_tree(tmp_path)
    first, second = build_inventory(root), build_inventory(root)
    assert first.canonical_payload() == second.canonical_payload()
    assert first.totals == second.totals
    assert first.state_digest() == second.state_digest()


# ── fail-closed reading ──────────────────────────────────────────────────
def test_missing_anchor_is_operational_error(tmp_path):
    root = make_tree(tmp_path)
    (root / "tool-profiles.yaml").unlink()
    with pytest.raises(ToolBudgetAuditError):
        build_inventory(root)
    proc = run_cli(root, "inventory", "--root", str(root))
    assert proc.returncode == 3 and "missing" in proc.stderr


def test_corrupt_yaml_is_operational_error_not_undercount(tmp_path):
    root = make_tree(tmp_path)
    (root / "tool-profiles.yaml").write_text(
        "profiles:\n\tp: [1]\n", encoding="utf-8")   # tab → subset refusal
    with pytest.raises(ToolBudgetAuditError):
        build_inventory(root)


def test_corrupt_mcp_json_is_operational_error(tmp_path):
    root = make_tree(tmp_path)
    (root / "mcp" / "mcp.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ToolBudgetAuditError):
        build_inventory(root)


def test_broken_agent_frontmatter_is_operational_error(tmp_path):
    root = make_tree(tmp_path)
    (root / "agents" / "broken.agent.md").write_text(
        "---\ndescription: a: b\n---\nBody.\n", encoding="utf-8")
    with pytest.raises(ToolBudgetAuditError):
        build_inventory(root)


def test_bad_root_is_operational_error(tmp_path):
    with pytest.raises(ToolBudgetAuditError):
        build_inventory(tmp_path / "nowhere")


# ── snapshot persistence + tamper refusal ────────────────────────────────
def test_snapshot_round_trip_and_tamper_refusal(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    path = tmp_path / "snap" / "snapshot.json"
    write_snapshot(inv, path)
    restored = load_snapshot(path)
    assert restored.totals == inv.totals
    assert restored.state_digest() == inv.state_digest()
    # hand-edit the payload → refused. Weight is a derived field (ignored
    # on load), so the tamper must touch SOURCE data: grants.
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["inventory"]["profiles"][0]["grants"] = ["read", "execute", "smuggled"]
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ToolBudgetAuditError):
        load_snapshot(path)


# ── delta mode: changes only ─────────────────────────────────────────────
def test_delta_shows_only_changes(tmp_path):
    root = make_tree(tmp_path)
    old = build_inventory(root)
    (root / "agents" / "new.agent.md").write_text(
        "---\nname: GCW-New\ndescription: fresh agent here\n"
        "tool_profile: wide\n---\nBody.\n", encoding="utf-8")
    (root / "agents" / "small.agent.md").unlink()
    (root / "tool-profiles.yaml").write_text(
        "version: 3\n"
        "profiles:\n"
        "  tiny:\n    tools:\n    - read\n"
        "  base:\n    tools:\n    - read\n    - execute\n"
        "  aux:\n    tools:\n    - read\n    - search\n"
        "  mid:\n    tools:\n    - read\n    - execute\n    - edit\n"
        "  wide:\n    tools:\n    - read\n    - search\n    - todos\n"
        "    - web\n    - edit\n"
        "role_defaults: {}\n", encoding="utf-8")
    new = build_inventory(root)
    delta = compare(old, new)
    assert delta.has_changes
    assert [a.path for a in delta.agents_added] == ["agents/new.agent.md"]
    assert [a.path for a in delta.agents_removed] == ["agents/small.agent.md"]
    assert delta.agents_changed == []              # big.agent.md untouched
    changed = {c["name"]: c for c in delta.profiles_changed}
    assert set(changed) == {"mid"}                 # ONLY the touched profile
    assert changed["mid"]["grants_added"] == ["edit"]
    assert changed["mid"]["grants_removed"] == []
    assert changed["mid"]["weight"] == {"old": 2.6, "new": 3.9}
    assert delta.unchanged == {"agents": 1, "profiles": 4, "servers": 2}
    moved = delta.totals_delta()
    assert "agents_count" not in moved             # +1 added, −1 removed
    assert "agents_weight" not in moved            # 3.9 out, 3.9 in
    assert moved["profiles_weight"] == {"old": 15.6, "new": 16.9}
    assert moved["grants_total"] == {"old": 12, "new": 13}
    assert moved["surface_weight"] == {"old": 32.5, "new": 33.8}
    assert "mcp_servers" not in moved              # unchanged key absent


def test_delta_identical_snapshots_is_empty(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    delta = compare(inv, inv)
    assert not delta.has_changes
    assert delta.unchanged == {"agents": 2, "profiles": 5, "servers": 2}
    assert delta.totals_delta() == {}


def test_diff_cli_against_fresh_scan(tmp_path):
    root = make_tree(tmp_path)
    snap = tmp_path / "base.json"
    assert run_cli(root, "inventory", "--root", str(root),
                   "--out", str(snap)).returncode == 0
    (root / "agents" / "new.agent.md").write_text(
        # 7 description words → 9.1: keeps the agents' median below the
        # 2× line so no heavy flag flips and the delta stays 1 change
        "---\nname: GCW-New\ndescription: another agent joins the "
        "audit surface today\n---\nBody.\n", encoding="utf-8")
    proc = run_cli(root, "diff", "--old", str(snap), "--root", str(root))
    assert proc.returncode == 0
    assert "AGENT added agents/new.agent.md" in proc.stdout
    assert "result: 1 change(s)" in proc.stdout
    proc = run_cli(root, "diff", "--old", str(snap), "--root", str(root),
                   "--json")
    payload = json.loads(proc.stdout)
    assert payload["changes"]["agents"]["added"][0]["path"] == \
        "agents/new.agent.md"
    assert payload["unchanged"]["profiles"] == 5


# ── budget block: validation + suggestion ────────────────────────────────
def test_budget_block_validation():
    good = {"budget": {"version": 1, "units": UNITS,
                       "derived_from": "first run 2026-12-10",
                       "warning_at_pct": 100, "critical_at_pct": 125,
                       "profiles": {"tiny": 2, "mid": 4}}}
    spec = budget_from_doc(good, "<synthetic>")
    assert spec.caps == {"tiny": 2, "mid": 4}
    assert spec.as_dict()["units"] == UNITS
    bad_cases = [
        {},                                                  # no block
        {"budget": {"version": 2, "units": UNITS, "profiles": {"a": 1}}},
        {"budget": {"version": 1, "units": "tokens", "profiles": {"a": 1}}},
        {"budget": {"version": 1, "units": UNITS}},          # profiles missing
        {"budget": {"version": 1, "units": UNITS, "profiles": {}}},
        {"budget": {"version": 1, "units": UNITS, "profiles": {"a": -1}}},
        {"budget": {"version": 1, "units": UNITS, "profiles": {"a": 1.5}}},
        {"budget": {"version": 1, "units": UNITS, "profiles": {"a": 1},
                    "unknown_key": True}},
        {"budget": {"version": 1, "units": UNITS, "profiles": {"a": 1},
                    "critical_at_pct": 10, "warning_at_pct": 20}},
    ]
    for bad in bad_cases:
        with pytest.raises(ToolBudgetAuditError):
            budget_from_doc(bad, "<synthetic>")


def test_suggest_caps_is_ceil_of_factor_times_weight(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    caps = suggest_caps(inv, factor=1.2)
    for profile in inv.profiles:
        assert caps[profile.name] == math.ceil(1.2 * profile.weight)
    assert caps == {"aux": 4, "base": 4, "mid": 4, "tiny": 2, "wide": 8}
    with pytest.raises(ToolBudgetAuditError):
        suggest_caps(inv, factor=1.0)   # a cap at the healthy max is not one


# ── check: verdict ladder + heavy/bloated (T2) ───────────────────────────
def test_check_ladder_ok_warning_critical(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    all_ok = {"tiny": 2, "base": 3, "aux": 3, "mid": 3, "wide": 8}
    verdicts = {v.profile: v for v in evaluate(inv, BudgetSpec(caps=dict(all_ok)))}
    assert all(v.state == "ok" for v in verdicts.values())
    assert exit_code_for(list(verdicts.values())) == 0
    # wide weight 6.5: cap 6 → warning (>100%, ≤125% of cap = 7.5)
    warning = dict(all_ok, wide=6)
    verdicts = {v.profile: v for v in evaluate(inv, BudgetSpec(caps=warning))}
    assert verdicts["wide"].state == "warning"
    assert not verdicts["wide"].bloated
    assert exit_code_for(list(verdicts.values())) == 1
    # cap 4 → critical line 5.0 < 6.5 → critical = bloated
    critical = dict(all_ok, wide=4)
    verdicts = {v.profile: v for v in evaluate(inv, BudgetSpec(caps=critical))}
    assert verdicts["wide"].state == "critical"
    assert verdicts["wide"].bloated                # the T2 bloated flag
    assert exit_code_for(list(verdicts.values())) == 2


def test_check_fails_closed_on_uncapped_profile(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    with pytest.raises(ToolBudgetAuditError) as exc:
        evaluate(inv, BudgetSpec(caps={"tiny": 2}))
    message = str(exc.value)
    assert "aux" in message and "base" in message \
        and "mid" in message and "wide" in message


def test_check_flags_stale_caps(tmp_path):
    root = make_tree(tmp_path)
    inv = build_inventory(root)
    budget = BudgetSpec(caps={"tiny": 2, "base": 3, "aux": 3, "mid": 3,
                              "wide": 8, "ghost": 5})
    verdicts = {v.profile: v for v in evaluate(inv, budget)}
    assert verdicts["ghost"].state == "stale_cap"
    assert exit_code_for(list(verdicts.values())) == 1


# ── CLI exit contract (0/1/2/3) ──────────────────────────────────────────
def test_cli_check_exit_0_within_caps(tmp_path):
    root = make_tree(tmp_path)
    budget = write_budget_file(tmp_path / "budget.yaml",
                               {"tiny": 2, "base": 3, "aux": 3, "mid": 3,
                                "wide": 8})
    proc = run_cli(root, "check", "--root", str(root),
                   "--budget", str(budget))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "within caps" in proc.stdout
    assert "words×1.3" in proc.stdout              # the unit label contract


def test_cli_check_exit_1_warning(tmp_path):
    root = make_tree(tmp_path)
    budget = write_budget_file(tmp_path / "budget.yaml",
                               {"tiny": 2, "base": 3, "aux": 3, "mid": 3,
                                "wide": 6})
    proc = run_cli(root, "check", "--root", str(root),
                   "--budget", str(budget))
    assert proc.returncode == 1
    assert "WARNING" in proc.stdout


def test_cli_check_exit_2_critical_bloated(tmp_path):
    root = make_tree(tmp_path)
    budget = write_budget_file(tmp_path / "budget.yaml",
                               {"tiny": 2, "base": 3, "aux": 3, "mid": 3,
                                "wide": 4})
    proc = run_cli(root, "check", "--root", str(root),
                   "--budget", str(budget), "--json")
    assert proc.returncode == 2
    payload = json.loads(proc.stdout)
    bloated = [v for v in payload["verdicts"] if v["bloated"]]
    assert [v["profile"] for v in bloated] == ["wide"]
    assert payload["exit_code"] == 2


def test_cli_check_exit_3_operational_errors(tmp_path):
    root = make_tree(tmp_path)
    # no budget block in the tree's tool-profiles.yaml → refuses to gate
    proc = run_cli(root, "check", "--root", str(root))
    assert proc.returncode == 3
    assert "budget" in proc.stderr.lower()
    # uncapped live profile → refuses to gate
    budget = write_budget_file(tmp_path / "budget.yaml", {"tiny": 2})
    proc = run_cli(root, "check", "--root", str(root),
                   "--budget", str(budget))
    assert proc.returncode == 3
    assert "uncapped" in proc.stderr
    # bad root → 3
    proc = run_cli(root, "check", "--root", str(tmp_path / "nowhere"))
    assert proc.returncode == 3
    # argparse misuse → 3, never 2 (2 = critical is reserved)
    proc = run_cli(root, "check", "--definitely-not-a-flag")
    assert proc.returncode == 3


# ── coarse vesma usage mapping ───────────────────────────────────────────
def test_usage_mapping_is_coarse_and_honest(tmp_path):
    usage_file = tmp_path / "usage.json"
    usage_file.write_text(json.dumps({"sessions": [
        {"date": "2026-12-09", "tokens_in": 100, "tokens_out": 50},
        {"date": "2026-12-10", "tokens_out": 70},
        "not-a-dict"]}), encoding="utf-8")
    block = load_usage(usage_file)
    assert block.sessions == 2 and block.skipped_entries == 1
    assert block.tokens_in_total == 100 and block.tokens_out_total == 120
    methodology = block.as_dict()["methodology"]
    assert "coarse" in methodology

    root = make_tree(tmp_path)
    proc = run_cli(root, "inventory", "--root", str(root),
                   "--json", "--usage", str(usage_file))
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    mapping = payload["usage_mapping"]
    assert mapping["tokens_out_total"] == 120
    assert len(mapping["caveats"]) >= 2            # honest limitation lines

    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(ToolBudgetAuditError):
        load_usage(bad)


# ── renderers' unit-label contract ───────────────────────────────────────
def test_renderers_carry_words_x_1_3_label(tmp_path):
    root = make_tree(tmp_path)
    proc = run_cli(root, "inventory", "--root", str(root), "--md",
                   str(tmp_path / "report.md"))
    assert proc.returncode == 0
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "words×1.3" in md
    assert "heavy" in md
    proc = run_cli(root, "inventory", "--root", str(root))
    assert "words×1.3" in proc.stdout
    assert "not tokens" in proc.stdout


# ── real catalog acceptance (budget block from the first run) ───────────
def test_real_budget_block_machine_readable_and_derived_from_first_run():
    """Acceptance: the `budget:` block of the repo tool-profiles.yaml is
    machine-readable, covers EVERY live profile, and every cap equals
    ceil(1.2 × the current weight) — i.e. it still derives from the
    first-run baseline (2026-12-10, commit ac70327afd15). A red here
    means the surface grew past a cap: re-derive the caps and update the
    block (a deliberate edit — by design loud, not silent)."""
    from config_shield.yamlmini import parse
    doc = parse((REPO_ROOT / "tool-profiles.yaml").read_text(encoding="utf-8"),
                "tool-profiles.yaml")
    budget = budget_from_doc(doc, "tool-profiles.yaml")
    assert budget.as_dict()["units"] == UNITS
    assert "first run 2026-12-10" in budget.derived_from
    assert budget.warning_at_pct == 100 and budget.critical_at_pct == 125

    inventory = build_inventory(REPO_ROOT)
    live = {p.name for p in inventory.profiles}
    missing = live - set(budget.caps)
    assert not missing, f"budget block lost coverage of: {sorted(missing)}"
    stale = set(budget.caps) - live
    assert not stale, f"budget block carries stale caps: {sorted(stale)}"
    for profile in inventory.profiles:
        expected = math.ceil(1.2 * profile.weight)
        assert budget.caps[profile.name] == expected, (
            f"cap for {profile.name} drifted from the first-run baseline "
            f"(block says {budget.caps[profile.name]}, the first-run "
            f"formula gives {expected}) — re-derive the caps deliberately")


def test_real_check_exit_0():
    proc = run_cli(REPO_ROOT, "check", "--root", str(REPO_ROOT))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "within caps" in proc.stdout


def test_real_inventory_totals_are_sane():
    inventory = build_inventory(REPO_ROOT)
    totals = inventory.totals
    assert totals["agents_count"] >= 40
    assert totals["profiles_count"] >= 20
    assert totals["grants_total"] >= totals["grants_unique"] >= 30
    assert totals["mcp_servers"] >= 1
    assert totals["surface_weight"] > 0


# ── selftest + bootstrap ─────────────────────────────────────────────────
def test_selftest_command():
    proc = run_cli(REPO_ROOT, "selftest")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "selftest OK" in proc.stdout


def test_cli_plain_file_mode_bootstrap():
    proc = subprocess.run(
        [sys.executable, "-I",
         str(SCRIPTS_DIR / "tool_budget_audit" / "__main__.py"), "selftest"],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
