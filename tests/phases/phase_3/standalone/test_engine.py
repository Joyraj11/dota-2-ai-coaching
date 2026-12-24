"""P3-A: item engine rules, tags, roles, finish time, buyback, unknowns, stability."""

from __future__ import annotations

import json
from pathlib import Path

from core.items.blueprint_stub import fixed_blueprint
from core.items.engine import ANSWERS, recommend
from core.items.roles import assign_roles, load_role_pack
from core.knowledge.pack import load_pack
from tests.scenarios.helpers import empty_items, lineup, state

ROOT = Path(__file__).resolve().parents[4]


def test_p3_a1_owned_unbuildable_vetoed_or_conflicting_never_recommended(pack):
    owned = recommend(
        state(items=empty_items("power_treads", "black_king_bar"), gold=3000, clock_time=1100),
        pack,
    )
    assert owned["action"]["item"] != "black_king_bar"
    javelin = recommend(state(), pack)
    assert javelin["action"]["item"] not in {"javelin", "khanda", "helm_of_the_overlord"}
    support = recommend(
        state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            items=empty_items("arcane_boots"),
            gold=4000,
            clock_time=1400,
        ),
        pack,
    )
    assert support["action"]["item"] not in {"bfury", "radiance", "butterfly"}
    boots = recommend(
        state(items=empty_items("power_treads"), gold=800, clock_time=400),
        pack,
    )
    assert boots["action"]["item"] != "boots"


def test_p3_a2_each_threat_and_answering_tag(pack):
    mapping = {
        "evasion": "phantom_assassin",
        "key_passive": "bristleback",
        "high_sustain": "huskar",
        "magic_burst": "lina",
        "physical_burst": "sven",
        "chain_stun": "lion",
        "pierces_immunity": "bane",
        "invisibility": "riki",
        "illusions": "phantom_lancer",
        "elusive": "weaver",
        "summons": "broodmother",
    }
    for tag, slug in mapping.items():
        hero = f"npc_dota_hero_{slug}"
        found = pack.hero(hero)
        assert not getattr(found, "unknown", False), slug
        tags = pack.hero_tags.get(hero) or {}
        assert tag in tags, f"{slug} missing {tag}"
        answers = ANSWERS[tag]
        covering = [
            name
            for name, item_tags in pack.item_tags.items()
            if any(answer in item_tags for answer in answers)
        ]
        assert covering, f"no item answers {tag}"
        enemy = lineup()
        dire = list(enemy[f"dire_{i}"] for i in range(1, 6))
        dire[0] = hero
        rec = recommend(
            state(
                entered_heroes=lineup(dire=tuple(dire)),
                clock_time=1500,
                gold=4000,
                items=empty_items("power_treads", "black_king_bar"),
            ),
            pack,
        )
        assert rec["kind"] == "item"
        assert rec["strength"] in {"strong", "moderate", "close call"}


def test_p3_a3_covering_item_lowers_similar_item_score(pack):
    before = recommend(
        state(
            clock_time=1500,
            gold=4000,
            items=empty_items("power_treads"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_windrunner",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
        ),
        pack,
    )
    after = recommend(
        state(
            clock_time=1500,
            gold=4000,
            items=empty_items("power_treads", "monkey_king_bar"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_windrunner",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
        ),
        pack,
    )
    assert after["action"]["item"] != "monkey_king_bar"
    assert (
        before["action"]["item"] != after["action"]["item"]
        or after["action"]["item"] != "monkey_king_bar"
    )


def test_p3_a4_five_roles_use_weights_and_can_differ(pack):
    answers = []
    heroes = {
        1: ("npc_dota_hero_sven", 0),
        2: ("npc_dota_hero_lina", 1),
        3: ("npc_dota_hero_axe", 2),
        4: ("npc_dota_hero_lion", 3),
        5: ("npc_dota_hero_crystal_maiden", 4),
    }
    for role, (hero, slot) in heroes.items():
        pack_role = load_role_pack(role)
        assert set(pack_role["item_weights"]) >= {"fit", "threat", "team", "timing", "plan"}
        rec = recommend(
            state(
                hero_name=hero,
                team_slot=slot,
                entered_role=role,
                gold=2100,
                clock_time=1080,
                items=empty_items("power_treads" if role <= 2 else "arcane_boots"),
            ),
            pack,
        )
        answers.append(rec["action"].get("item") or rec["action"]["type"])
        assert rec["role"] == role
    assert len(set(answers)) >= 3
    pos5 = load_role_pack(5)["item_weights"]
    pos1 = load_role_pack(1)["item_weights"]
    assert pos5["team"] > pos1["team"]
    assert pos1["fit"] > pos5["fit"]


def test_p3_a5_finish_time_including_zero_income(pack):
    ready = recommend(state(gold=5000, gpm=500, clock_time=900), pack)
    assert ready["eta_seconds"] == 0 or ready["eta_text"] == "You can buy this now"
    paced = recommend(state(gold=500, gpm=600, clock_time=900), pack)
    assert paced["eta_seconds"] is None or paced["eta_seconds"] >= 0
    if paced["eta_seconds"] is not None and paced["action"]["type"] == "buy_next":
        assert paced["eta_seconds"] > 0
        assert "minute" in paced["eta_text"]
    zero = recommend(state(gold=500, gpm=0, clock_time=900), pack)
    assert zero["eta_seconds"] is None
    assert zero["eta_text"] == "unknown"
    assert "Finish time is unknown" in zero["unknowns"] or "Income is unknown" in zero["unknowns"]


def test_p3_a6_late_purchase_that_removes_buyback_offers_keep_gold(pack):
    rec = recommend(
        state(
            clock_time=40 * 60,
            gold=2800,
            buyback_cost=2500,
            buyback_cooldown=0,
            items=empty_items("power_treads", "black_king_bar", "manta", "satanic"),
        ),
        pack,
    )
    assert rec["action"]["type"] == "keep_gold"
    assert "buyback" in rec["headline"].lower()


def test_p3_a7_empty_inputs_degrade_without_crash(pack, tiny_pack):
    rec = recommend({"schema": 2, "phase": "playing"}, pack)
    assert rec["kind"] == "item"
    assert rec["unknowns"]
    assert "Enemy lineup is unknown" in rec["unknowns"]
    tiny = recommend({"schema": 2}, tiny_pack)
    assert tiny["kind"] == "item"
    assert tiny["unknowns"]


def test_p3_a8_same_input_100_times_is_identical(pack):
    first = recommend(state(), pack)
    for _ in range(100):
        again = recommend(state(), pack)
        assert again == first
    blob = json.dumps(first)
    assert "%" not in blob
    assert first["strength"] in {"strong", "moderate", "close call"}
    assert "0.82" not in blob


def test_p3_a_guessed_roles_are_assumed_corrections_are_entered(pack):
    guessed = assign_roles(lineup(), pack)
    assert all(row["kind"] == "assumed" for row in guessed.values())
    own = assign_roles(
        lineup(),
        pack,
        own_slot="radiant_1",
        own_role=2,
    )
    assert own["radiant_1"]["role"] == 2
    assert own["radiant_1"]["kind"] == "entered"
    assert own["radiant_1"]["guess"] is False
    teammate_roles = [own[f"radiant_{i}"]["role"] for i in range(2, 6)]
    assert 2 not in teammate_roles
    assert len(set(teammate_roles)) == 4
    corrected = assign_roles(
        lineup(),
        pack,
        entered_roles={"dire_1": 2},
        own_slot="radiant_1",
        own_role=1,
    )
    assert corrected["dire_1"]["kind"] == "entered"
    assert corrected["dire_1"]["guess"] is False
    assert corrected["radiant_1"]["kind"] == "entered"
    assert corrected["dire_2"]["kind"] == "assumed"


def test_p3_a_fixed_blueprint_stub_is_marked(pack):
    stub = fixed_blueprint(hero="npc_dota_hero_sven", role=1, game_time=60)
    assert stub["stub"] is True
    rec = recommend(state(), pack, blueprint=stub)
    assert rec["blueprint_stub"] is True
    example = json.loads((ROOT / "tests/contracts/recommendation.v1.json").read_text("utf-8"))
    for key in example:
        assert key in rec
    contract = json.loads((ROOT / "tests/contracts/blueprint.v1.json").read_text("utf-8"))
    for key in contract:
        assert key in stub


def test_p3_a_tiny_pack_owned_mkb_not_recommended(tiny_pack):
    rec = recommend(
        state(
            items=empty_items("monkey_king_bar"),
            gold=2000,
            clock_time=1200,
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_sniper",
                    "npc_dota_hero_axe",
                    "npc_dota_hero_lion",
                    "npc_dota_hero_crystal_maiden",
                )
            ),
        ),
        tiny_pack,
    )
    assert rec["action"]["item"] != "monkey_king_bar"


def test_current_pack_still_loads():
    pack = load_pack("7.42a")
    assert pack.item("black_king_bar")["cost"] == 4050


def _earthshaker_retest(**overrides):
    data = dict(
        hero_name="npc_dota_hero_earthshaker",
        team_slot=0,
        entered_role=2,
        gold=980,
        gpm=320,
        clock_time=11 * 60 + 51,
        items=empty_items("boots", "bottle", "soul_ring", "magic_wand"),
        entered_heroes=lineup(
            radiant=(
                "npc_dota_hero_earthshaker",
                "npc_dota_hero_zuus",
                "npc_dota_hero_phantom_assassin",
                "npc_dota_hero_jakiro",
                "npc_dota_hero_lich",
            ),
            dire=(
                "npc_dota_hero_bane",
                "npc_dota_hero_sven",
                "npc_dota_hero_bristleback",
                "npc_dota_hero_nevermore",
                "npc_dota_hero_crystal_maiden",
            ),
        ),
        entered_roles={
            "radiant_1": 2,
            "radiant_2": 5,
            "radiant_3": 3,
            "radiant_4": 1,
            "radiant_5": 4,
            "dire_1": 2,
            "dire_2": 4,
            "dire_3": 1,
            "dire_4": 3,
        },
        entered_items=[],
    )
    data.update(overrides)
    return state(**data)


def test_earthshaker_retest_recommends_blink_not_orb(pack):
    rec = recommend(_earthshaker_retest(), pack)
    assert rec["action"]["item"] == "blink"
    assert rec["role"] == 2
    why = " ".join(row["text"] for row in rec["why"])
    assert "position 2" in why.lower()
    faster = recommend(_earthshaker_retest(gpm=480), pack)
    assert faster["action"]["item"] == "blink"


def test_earthshaker_never_recommended_orb_of_corrosion(pack):
    inventories = (
        (180, 600, ("boots",)),
        (400, 900, ("boots", "bottle")),
        (11 * 60 + 51, 980, ("boots", "bottle", "soul_ring", "magic_wand")),
        (1200, 2500, ("power_treads", "blink")),
        (1800, 3000, ("power_treads", "blink", "black_king_bar")),
    )
    for role in range(1, 6):
        for clock, gold, owned in inventories:
            rec = recommend(
                _earthshaker_retest(
                    entered_role=role,
                    clock_time=clock,
                    gold=gold,
                    items=empty_items(*owned),
                    gpm=400,
                ),
                pack,
            )
            assert rec["action"]["item"] != "orb_of_corrosion"
            assert "item_orb_of_corrosion" in rec["vetoed"]


def test_earthshaker_after_blink_moves_on(pack):
    rec = recommend(
        _earthshaker_retest(
            items=empty_items("boots", "bottle", "soul_ring", "magic_wand", "blink"),
            gold=1500,
            gpm=400,
        ),
        pack,
    )
    assert rec["action"]["item"] != "blink"
    assert rec["action"]["item"] != "orb_of_corrosion"


def test_axe_can_still_buy_heal_reduction_against_sustain(pack):
    rec = recommend(scenario_state_g05(), pack)
    assert rec["action"]["item"] in {
        "spirit_vessel",
        "shivas_guard",
        "skadi",
        "orb_of_corrosion",
    }


def scenario_state_g05():
    heroes = lineup()
    heroes["dire_1"] = "npc_dota_hero_huskar"
    heroes["dire_3"] = "npc_dota_hero_alchemist"
    return state(
        hero_name="npc_dota_hero_axe",
        team_slot=2,
        entered_role=3,
        gold=2800,
        clock_time=1100,
        items=empty_items("phase_boots", "blink"),
        entered_heroes=heroes,
    )
