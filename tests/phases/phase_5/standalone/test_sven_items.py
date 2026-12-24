"""Item advice for Sven follows his usual build; counters still win when they must."""

from __future__ import annotations

import pytest

from core.items.engine import recommend
from tests.scenarios.helpers import empty_items, lineup, roles, state

SCREENSHOT_LINEUP = lineup(
    radiant=(
        "npc_dota_hero_sven",
        "npc_dota_hero_skywrath_mage",
        "npc_dota_hero_viper",
        "npc_dota_hero_jakiro",
        "npc_dota_hero_tiny",
    ),
    dire=(
        "npc_dota_hero_luna",
        "npc_dota_hero_dragon_knight",
        "npc_dota_hero_sniper",
        "npc_dota_hero_vengefulspirit",
        "npc_dota_hero_lion",
    ),
)


def item(rec):
    return rec["action"]["item"]


@pytest.mark.parametrize("heroes", [SCREENSHOT_LINEUP, {}])
def test_end_of_lane_sven_with_treads_gets_mask_of_madness(pack, heroes):
    # The player's bot game at 6:53: Quelling Blade, Treads, Wand, 429 gold.
    data = state(
        clock_time=413,
        gold=429,
        gpm=292,
        items=empty_items("quelling_blade", "faerie_fire", "power_treads", "magic_wand"),
        entered_heroes=heroes,
        entered_roles=roles() if heroes else {},
    )
    rec = recommend(data, pack)
    assert item(rec) == "mask_of_madness"
    assert rec["why"][0]["text"].startswith("Next in Sven's usual build")
    assert "10:20" in rec["why"][0]["text"]


def test_after_mask_of_madness_with_little_gold_save_for_echo_sabre(pack):
    data = state(clock_time=560, gold=150, items=empty_items("power_treads", "mask_of_madness"))
    rec = recommend(data, pack)
    assert item(rec) == "echo_sabre"
    assert rec["component_next"]


@pytest.mark.parametrize("clock", [200, 413, 700, 1000])
def test_sven_never_gets_an_agility_band_or_support_items(pack, clock):
    data = state(clock_time=clock, gold=600, items=empty_items("power_treads"))
    assert item(recommend(data, pack)) not in {
        "wraith_band",
        "null_talisman",
        "orb_of_corrosion",
        "glimmer_cape",
        "urn_of_shadows",
    }


def test_full_inventory_after_lane_still_points_at_black_king_bar(pack):
    owned = (
        "mask_of_madness",
        "quelling_blade",
        "blink",
        "power_treads",
        "echo_sabre",
        "magic_wand",
    )
    data = state(
        clock_time=1500,
        gold=2500,
        gpm=450,
        items=empty_items(*owned),
        entered_heroes={},
        entered_roles={},
    )
    assert item(recommend(data, pack)) == "black_king_bar"


def test_three_long_disables_at_fourteen_minutes_still_want_bkb(pack):
    # Golden g01: the build path must not beat a real counter.
    assert item(recommend(state(), pack)) == "black_king_bar"
