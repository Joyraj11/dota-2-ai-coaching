"""Decision engine cycle: phase tags, the Now line after a purchase, contracts."""

from __future__ import annotations

from core.blueprint.hero import hero_guide
from core.blueprint.stub import fixed_blueprint
from core.decide.contracts import T2, candidate, evidence, recommendation
from core.decide.engine import DecisionEngine
from core.state.models import OBSERVED
from tests.scenarios.helpers import empty_items, state


def cycle(engine, pack, data):
    plan = fixed_blueprint(
        hero=data["hero_name"], role=1, game_time=data["clock_time"], guide=hero_guide(data, pack)
    )
    return engine.run(data, blueprint=plan, timers={"timers": []})


def live(clock, gold, *owned, **extra):
    return state(
        clock_time=clock,
        gold=gold,
        gpm=450,
        items=empty_items(*owned),
        hero_alive=True,
        match_key="m1",
        entered_heroes={},
        entered_roles={},
        **extra,
    )


def test_every_candidate_and_recommendation_has_a_game_phase():
    for clock, phase in ((300, "early"), (1200, "mid"), (2400, "late")):
        row = candidate(
            domain="items",
            action={"type": "x"},
            tier=T2,
            headline="h",
            why_now="w",
            evidence_rows=[evidence("e", OBSERVED, "r")],
            confidence="moderate",
            game_time=clock,
        )
        assert row["game_phase"] == phase
        rec = recommendation(row, others=[], game_time=clock, blueprint_version=1, patch="7.42a")
        assert rec["game_phase"] == phase


def test_spike_message_is_plain_and_goes_away_after_the_purchase(pack):
    engine = DecisionEngine(pack)
    first = cycle(engine, pack, live(500, 1000, "quelling_blade", "power_treads"))
    shown = first["interruption"]
    assert shown and shown["headline"].startswith("Mask of Madness: 800 gold to go")
    assert "farm before you join" not in shown["headline"]
    after = cycle(engine, pack, live(560, 150, "quelling_blade", "power_treads", "mask_of_madness"))
    assert after["interruption"] is None
    assert (after["panels"]["economy"] or {}).get("action", {}).get("item") == "item_echo_sabre"


def test_no_spike_message_for_items_that_are_not_spikes(pack):
    engine = DecisionEngine(pack)
    result = cycle(engine, pack, live(200, 600, "boots"))
    assert all(
        c["domain"] != "readiness" or "Power Treads" not in c["headline"]
        for c in result["candidates"]
    )


def test_now_line_hidden_while_paused(pack):
    engine = DecisionEngine(pack)
    cycle(engine, pack, live(500, 1000, "power_treads"))
    paused = cycle(engine, pack, live(510, 1000, "power_treads", paused=True))
    assert paused["interruption"] is None
