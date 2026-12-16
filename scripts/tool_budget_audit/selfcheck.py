"""In-memory synthetic selftest (no machine state, config_shield style).

Covers the invariants that do not need a tree: weight math, heavy
flags, budget-block validation, the cap verdict ladder + exit mapping,
delta detection on two constructed inventories, snapshot round-trip
integrity, and the renderers' unit-label contract (``words×1.3``
present, no absolute-token conversion anywhere).
"""
from __future__ import annotations

import json

from .budget import (BudgetSpec, DEFAULT_CRITICAL_PCT, DEFAULT_WARNING_PCT,
                     budget_from_doc, evaluate, exit_code_for, suggest_caps)
from .delta import compare
from .model import (SNAPSHOT_VERSION, UNITS, AgentEntry, Inventory,
                    ProfileEntry, ServerEntry, ToolBudgetAuditError,
                    heavy_flags, ident_segments, prose_words, weight_of)
from .reporter import (check_text, delta_markdown, delta_text,
                       inventory_markdown, inventory_text)


def _inv(agents, profiles, servers=(("vesma", "stdio"),)) -> Inventory:
    return Inventory(
        created_at="2026-12-10T00:00:00Z", commit="c0ffee", root="/tmp/x",
        agents=tuple(agents), profiles=tuple(profiles),
        servers=tuple(ServerEntry(name=n, kind=k) for n, k in servers))


def _check(name: str, fn, failed: list[str]) -> None:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 — the selftest reports, not crashes
        failed.append(f"{name}: {exc.__class__.__name__}: {exc}")


def run_selftest() -> list[str]:
    failed: list[str] = []

    def weight_math():
        assert prose_words("one two three") == 3
        assert ident_segments("vesma/vesma_search_graph") == 4
        assert ident_segments("read") == 1
        assert ident_segments("a2a-orchestrator/*") == 3
        assert weight_of(0, 0) == 0.0
        assert weight_of(3, 0) == 3.9
        assert weight_of(2, 2) == 5.2
        assert weight_of(10, 5) == round(15 * 1.3, 1)

    def heavy_flags_fire():
        flags = heavy_flags([1.3, 1.3, 1.3, 10.4])
        assert flags == [False, False, False, True]
        assert heavy_flags([]) == []
        assert heavy_flags([1.3]) == [False]
        assert heavy_flags([1.3, 1.3]) == [False, False]  # no median dominance

    def budget_block_validation():
        spec = budget_from_doc({
            "budget": {"version": 1, "units": UNITS,
                       "derived_from": "first run",
                       "warning_at_pct": DEFAULT_WARNING_PCT,
                       "critical_at_pct": DEFAULT_CRITICAL_PCT,
                       "profiles": {"p": 10}},
        }, "<synthetic>")
        assert spec.caps == {"p": 10}
        assert spec.as_dict()["units"] == UNITS
        for bad in (
            {},                                       # no block
            {"budget": {"version": 2, "units": UNITS, "profiles": {"p": 1}}},
            {"budget": {"version": 1, "units": "tokens", "profiles": {"p": 1}}},
            {"budget": {"version": 1, "units": UNITS}},               # no profiles
            {"budget": {"version": 1, "units": UNITS, "profiles": {}}},
            {"budget": {"version": 1, "units": UNITS, "profiles": {"p": -1}}},
            {"budget": {"version": 1, "units": UNITS, "profiles": {"p": "10"}}},
            {"budget": {"version": 1, "units": UNITS, "profiles": {"p": 1},
                        "wat": 1}},                                   # unknown key
            {"budget": {"version": 1, "units": UNITS, "profiles": {"p": 1},
                        "critical_at_pct": 5, "warning_at_pct": 10}},  # critical<warning
        ):
            try:
                budget_from_doc(bad, "<synthetic>")
            except ToolBudgetAuditError:
                continue
            raise AssertionError(f"malformed block accepted: {bad!r}")

    def verdict_ladder_and_exit():
        budget = BudgetSpec(caps={"a": 10, "b": 10, "c": 100, "ghost": 5})
        inv = _inv([], [ProfileEntry(name="a", grants=(), tool_segments=5),
                        ProfileEntry(name="b", grants=(), tool_segments=9),
                        ProfileEntry(name="c", grants=(), tool_segments=100)])
        verdicts = {v.profile: v for v in evaluate(inv, budget)}
        assert verdicts["a"].state == "ok"
        assert verdicts["b"].state == "warning"        # over cap, ≤125%
        assert verdicts["c"].state == "critical" and verdicts["c"].bloated
        assert verdicts["ghost"].state == "stale_cap"
        assert exit_code_for(list(verdicts.values())) == 2
        assert exit_code_for([verdicts["a"], verdicts["b"]]) == 1
        assert exit_code_for([verdicts["a"]]) == 0
        uncapped = BudgetSpec(caps={})
        try:
            evaluate(inv, uncapped)
        except ToolBudgetAuditError:
            pass
        else:
            raise AssertionError("uncapped profile did not fail closed")

    def suggest_caps_ceil():
        inv = _inv([], [ProfileEntry(name="a", grants=(), tool_segments=5),
                        ProfileEntry(name="b", grants=(), tool_segments=3)])
        caps = suggest_caps(inv, factor=1.2)
        # weight_of(0,5)=6.5 → cap ceil(7.8)=8; weight_of(0,3)=3.9 → cap ceil(4.68)=5
        assert caps == {"a": 8, "b": 5}
        try:
            suggest_caps(inv, factor=1.0)
        except ToolBudgetAuditError:
            pass
        else:
            raise AssertionError("factor 1.0 accepted (cap = healthy max?)")

    def delta_only_changes():
        old = _inv(
            [AgentEntry(path="agents/a.md", name="A", profile="p1",
                        description_words=10, inline_tool_segments=0)],
            [ProfileEntry(name="p1", grants=("read", "execute"),
                          tool_segments=2)])
        new = _inv(
            [AgentEntry(path="agents/a.md", name="A", profile="p1",
                        description_words=12, inline_tool_segments=0),
             AgentEntry(path="agents/b.md", name="B", profile=None,
                        description_words=1, inline_tool_segments=0)],
            [ProfileEntry(name="p1", grants=("read",),
                          tool_segments=1)])
        delta = compare(old, new)
        assert delta.has_changes
        assert len(delta.agents_added) == 1
        assert not delta.agents_removed
        assert len(delta.agents_changed) == 1
        assert "description_words" in delta.agents_changed[0]["fields"]
        assert delta.profiles_changed[0]["grants_removed"] == ["execute"]
        # changed entities sit in the intersection but are NOT "unchanged"
        assert delta.unchanged == {"agents": 0, "profiles": 0, "servers": 1}
        moved = delta.totals_delta()
        assert moved["agents_weight"]["old"] == 13.0
        assert moved["agents_weight"]["new"] == round(13 * 1.3, 1)
        identical = compare(old, old)
        assert not identical.has_changes
        assert identical.unchanged == {"agents": 1, "profiles": 1, "servers": 1}

    def snapshot_round_trip_integrity():
        inv = _inv([AgentEntry(path="agents/a.md", name="A", profile="p",
                               description_words=4, inline_tool_segments=0)],
                   [ProfileEntry(name="p", grants=("read",), tool_segments=1)])
        doc = inv.as_dict()
        assert doc["snapshot_version"] == SNAPSHOT_VERSION
        restored = Inventory.from_dict(json.loads(json.dumps(doc)))
        assert restored.totals == inv.totals
        assert restored.state_digest() == inv.state_digest()
        tampered = json.loads(json.dumps(doc))
        tampered["totals"]["agents_weight"] = 0.0
        try:
            Inventory.from_dict(tampered)
        except ToolBudgetAuditError:
            pass
        else:
            raise AssertionError("tampered totals accepted")

    def renderers_carry_units_and_no_token_language():
        inv = _inv([AgentEntry(path="agents/a.md", name="A", profile="p",
                               description_words=20, inline_tool_segments=0)],
                   [ProfileEntry(name="p", grants=("read", "edit"),
                                 tool_segments=2)])
        budget = BudgetSpec(caps={"p": 4})
        verdicts = evaluate(inv, budget)
        texts = [
            inventory_text(inv, None),
            inventory_markdown(inv, None),
            delta_text(compare(inv, inv)),
            delta_markdown(compare(inv, inv)),
            check_text(verdicts, budget, inv),
        ]
        for text in texts:
            assert "words×1.3" in text, "renderer lost the unit label"

    for name, fn in [
        ("weight_math", weight_math),
        ("heavy_flags", heavy_flags_fire),
        ("budget_block_validation", budget_block_validation),
        ("verdict_ladder_and_exit", verdict_ladder_and_exit),
        ("suggest_caps_ceil", suggest_caps_ceil),
        ("delta_only_changes", delta_only_changes),
        ("snapshot_round_trip", snapshot_round_trip_integrity),
        ("renderers_units_contract", renderers_carry_units_and_no_token_language),
    ]:
        _check(name, fn, failed)
    return failed
