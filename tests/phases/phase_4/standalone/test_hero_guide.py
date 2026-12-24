"""Hero guide: Sven's job by phase, next core item and next spike with pro timings."""

from __future__ import annotations

from core.blueprint.engine import build_blueprint
from core.blueprint.hero import hero_guide, next_in_path
from core.blueprint.stub import fixed_blueprint
from core.dashboard import with_fresh_guide
from core.draft.pack import cached_draft_pack
from core.phases import PHASE_EDGES, game_phase
from tests.scenarios.helpers import empty_items, lineup, roles, state


def sven(clock: int, *owned: str, **extra):
    return state(clock_time=clock, items=empty_items(*owned), **extra)


def test_phase_edges():
    assert game_phase(None) == "early"
    assert game_phase(-30) == "early"
    assert game_phase(PHASE_EDGES[0] - 1) == "early"
    assert game_phase(PHASE_EDGES[0]) == "mid"
    assert game_phase(PHASE_EDGES[1] - 1) == "mid"
    assert game_phase(PHASE_EDGES[1]) == "late"


def test_laning_sven_is_told_to_farm_and_get_mask_of_madness(pack):
    guide = hero_guide(sven(413, "quelling_blade", "power_treads", "magic_wand"), pack)
    assert guide["phase"] == "early"
    assert "jungle camps" in guide["job"]
    assert guide["next_item"] == "mask_of_madness"
    assert "10:20" in guide["next_item_text"]
    assert guide["next_spike"] == "mask_of_madness"


def test_next_item_moves_along_the_build(pack):
    guide = hero_guide(sven(1000, "power_treads", "mask_of_madness"), pack)
    assert guide["phase"] == "mid"
    assert guide["next_item"] == "echo_sabre"
    assert guide["next_spike"] == "blink"
    assert "Blink in" in guide["job"]


def test_late_item_says_how_far_behind(pack):
    guide = hero_guide(sven(800, "power_treads"), pack)
    assert "past their usual range" in guide["next_item_text"]


def test_any_upgraded_boots_count_as_boots(pack):
    path = ["power_treads", "mask_of_madness"]
    assert next_in_path(path, {"phase_boots"}, pack) == "mask_of_madness"
    assert next_in_path(path, set(), pack) == "power_treads"


def test_hero_without_phase_notes_has_no_guide(pack):
    assert hero_guide(state(hero_name="npc_dota_hero_lina"), pack) is None
    assert hero_guide(state(hero_name=None), pack) is None


def test_blueprint_leads_with_the_hero_job_and_keeps_the_team_job(pack):
    data = sven(413, "power_treads", entered_heroes=lineup(), entered_roles=roles())
    plan = build_blueprint(data, pack, cached_draft_pack(pack.patch), roles=roles())
    assert plan["your_job_now"] == plan["hero_guide"]["job"]
    assert plan["team_job"] and plan["team_job"] != plan["your_job_now"]
    assert plan["power_spike"].startswith("Mask of Madness")
    assert plan["next_item"].startswith("Mask of Madness")


def test_stub_uses_the_hero_job_before_the_lineup_is_saved(pack):
    data = sven(413, "power_treads")
    stub = fixed_blueprint(
        hero=data["hero_name"], role=1, game_time=413, guide=hero_guide(data, pack)
    )
    assert stub["stub"] is True
    assert "jungle camps" in stub["your_job_now"]
    assert stub["next_item"].startswith("Mask of Madness")


def test_guide_follows_purchases_between_plan_revisions(pack):
    plan = {"your_job_now": "old", "power_spike": "old", "stub": False}
    fresh = with_fresh_guide(plan, sven(1000, "power_treads", "mask_of_madness"), pack)
    assert fresh["next_item"].startswith("Echo Sabre")
    assert fresh["stub"] is False
