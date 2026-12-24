"""P3-A9: the 40 golden scenarios, with acceptable and forbidden answers."""

from __future__ import annotations

import json
from pathlib import Path

from core.items.engine import recommend
from tests.scenarios.helpers import empty_items, lineup, roles, state

ROOT = Path(__file__).resolve().parents[4]
GOLD = json.loads((ROOT / "tests/scenarios/f_gold.json").read_text("utf-8"))


def _answer(rec: dict) -> str:
    if rec["action"]["type"] == "keep_gold":
        return "keep_gold"
    return rec["action"]["item"] or "none"


def scenario_state(case_id: str) -> dict:
    if case_id == "g01":
        return state()
    if case_id == "g02":
        return state(
            clock_time=1500,
            gold=3500,
            gpm=600,
            items=empty_items("power_treads", "black_king_bar", "manta"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_windrunner",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
        )
    if case_id == "g03":
        return state(
            gold=3600,
            gpm=600,
            clock_time=1200,
            items=empty_items("power_treads", "ogre_axe", "mithril_hammer"),
        )
    if case_id == "g04":
        return state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            gold=2800,
            gpm=520,
            clock_time=900,
            items=empty_items("power_treads", "bottle"),
        )
    if case_id == "g05":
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
    if case_id == "g06":
        return state(
            hero_name="npc_dota_hero_axe",
            team_slot=2,
            entered_role=3,
            gold=2300,
            clock_time=900,
            items=empty_items("phase_boots"),
        )
    if case_id == "g07":
        heroes = lineup()
        heroes["dire_4"] = "npc_dota_hero_riki"
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            gold=900,
            clock_time=900,
            items=empty_items("arcane_boots"),
            entered_heroes=heroes,
        )
    if case_id == "g08":
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            gold=1800,
            clock_time=1200,
            deaths=4,
            items=empty_items("arcane_boots"),
        )
    if case_id == "g09":
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            gold=200,
            gpm=250,
            clock_time=700,
            items=empty_items("boots"),
        )
    if case_id == "g10":
        return state(
            clock_time=40 * 60,
            gold=2800,
            buyback_cost=2500,
            items=empty_items("power_treads", "black_king_bar", "manta", "satanic"),
        )
    if case_id == "g11":
        return state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            entered_items=[],
            items=empty_items("power_treads", "bottle"),
        )
    if case_id == "g14":
        heroes = lineup()
        heroes["dire_1"] = "npc_dota_hero_not_real"
        return state(entered_heroes=heroes)
    if case_id == "g15":
        return state(
            hero_name="npc_dota_hero_spectre",
            gold=2800,
            clock_time=1000,
            items=empty_items("power_treads"),
        )
    if case_id == "g16":
        return state(
            hero_name="npc_dota_hero_phantom_assassin",
            gold=2800,
            clock_time=1000,
            items=empty_items("power_treads"),
        )
    if case_id == "g17":
        return state(
            hero_name="npc_dota_hero_slark",
            gold=2800,
            clock_time=1000,
            items=empty_items("power_treads"),
        )
    if case_id == "g18":
        return state(
            hero_name="npc_dota_hero_juggernaut",
            gold=2800,
            clock_time=1000,
            items=empty_items("power_treads", "bfury"),
        )
    if case_id == "g19":
        heroes = lineup()
        heroes["dire_2"] = "npc_dota_hero_lina"
        heroes["dire_5"] = "npc_dota_hero_skywrath_mage"
        return state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            gold=2500,
            clock_time=1000,
            items=empty_items("power_treads", "bottle"),
            entered_heroes=heroes,
        )
    if case_id == "g20":
        heroes = lineup()
        heroes["dire_2"] = "npc_dota_hero_storm_spirit"
        heroes["dire_1"] = "npc_dota_hero_weaver"
        return state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            gold=3200,
            clock_time=1200,
            items=empty_items("power_treads", "bottle"),
            entered_heroes=heroes,
        )
    if case_id == "g21":
        return state(
            hero_name="npc_dota_hero_axe",
            team_slot=2,
            entered_role=3,
            gold=2400,
            clock_time=1000,
            items=empty_items("phase_boots", "blink"),
        )
    if case_id == "g22":
        heroes = lineup()
        heroes["dire_1"] = "npc_dota_hero_phantom_lancer"
        return state(
            hero_name="npc_dota_hero_axe",
            team_slot=2,
            entered_role=3,
            gold=2600,
            clock_time=1200,
            items=empty_items("phase_boots", "blink"),
            entered_heroes=heroes,
        )
    if case_id == "g23":
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            gold=2000,
            clock_time=1200,
            items=empty_items("arcane_boots"),
        )
    if case_id == "g24":
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            gold=2000,
            clock_time=1100,
            items=empty_items("arcane_boots"),
        )
    if case_id == "g25":
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            gold=250,
            clock_time=600,
            items=empty_items("boots"),
        )
    if case_id == "g26":
        heroes = lineup()
        heroes["dire_4"] = "npc_dota_hero_riki"
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            gold=800,
            clock_time=900,
            items=empty_items("arcane_boots"),
            entered_heroes=heroes,
        )
    if case_id == "g27":
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            gold=1800,
            clock_time=1200,
            items=empty_items("arcane_boots"),
        )
    if case_id == "g28":
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            gold=1800,
            clock_time=1100,
            items=empty_items("arcane_boots"),
        )
    if case_id == "g29":
        return state(clock_time=180, gold=700, gpm=300, items=empty_items("quelling_blade"))
    if case_id == "g30":
        return state(
            items=empty_items("power_treads", "black_king_bar"),
            gold=2500,
            clock_time=1100,
        )
    if case_id == "g31":
        return state(
            clock_time=1500,
            gold=3500,
            gpm=600,
            items=empty_items("power_treads", "black_king_bar", "manta"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_windrunner",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
            entered_items=[
                {
                    "hero": "npc_dota_hero_phantom_assassin",
                    "item": "butterfly",
                    "kind": "entered",
                }
            ],
        )
    if case_id == "g32":
        data = state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            items=empty_items("power_treads", "bottle"),
        )
        data["entered_roles"] = {"radiant_2": 2}
        return data
    if case_id == "g33":
        return state(
            hero_name="npc_dota_hero_axe",
            team_slot=2,
            entered_role=3,
            entered_heroes={},
            entered_roles={},
            items=empty_items("phase_boots"),
        )
    if case_id == "g34":
        return state(
            hero_name="npc_dota_hero_lina",
            team_slot=1,
            entered_role=2,
            gold=3000,
            gpm=550,
            clock_time=800,
            items=empty_items("power_treads", "bottle"),
        )
    if case_id == "g35":
        return state(
            hero_name="npc_dota_hero_axe",
            team_slot=2,
            entered_role=3,
            gold=2200,
            clock_time=1100,
            items=empty_items("phase_boots", "blink"),
        )
    if case_id == "g36":
        heroes = lineup()
        heroes["dire_3"] = "npc_dota_hero_broodmother"
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            gold=1800,
            clock_time=1100,
            items=empty_items("arcane_boots"),
            entered_heroes=heroes,
        )
    if case_id == "g37":
        return state(
            hero_name="npc_dota_hero_lion",
            team_slot=3,
            entered_role=4,
            entered_mode="turbo",
            clock_time=22 * 60,
            gold=2800,
            buyback_cost=2500,
            items=empty_items("arcane_boots", "force_staff", "glimmer_cape"),
        )
    if case_id == "g38":
        items = empty_items(
            "arcane_boots",
            "magic_wand",
            "glimmer_cape",
            "force_staff",
            "pavise",
            "ghost",
        )
        return state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            entered_role=5,
            items=items,
            gold=2000,
            clock_time=1600,
        )
    if case_id == "g39":
        heroes = lineup()
        heroes["dire_3"] = "npc_dota_hero_bristleback"
        heroes["dire_1"] = "npc_dota_hero_ursa"
        return state(
            clock_time=1500,
            gold=4000,
            items=empty_items("power_treads", "black_king_bar"),
            entered_heroes=heroes,
        )
    if case_id == "g40":
        data = state(
            hero_name="npc_dota_hero_crystal_maiden",
            team_slot=4,
            items=empty_items("arcane_boots"),
            gold=1800,
            clock_time=1200,
        )
        data["entered_role"] = None
        data["entered_roles"] = {}
        return data
    if case_id == "g41":
        return state(
            hero_name="npc_dota_hero_earthshaker",
            team_slot=0,
            entered_role=2,
            gold=1296,
            gpm=420,
            clock_time=366,
            items=empty_items("boots"),
        )
    if case_id == "g42":
        return state(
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
        )
    return state()


def test_golden_file_has_40_scenarios():
    assert len(GOLD) >= 40
    roles_seen = {row["role"] for row in GOLD if row["role"]}
    assert roles_seen >= {1, 2, 3, 4, 5}
    for role in range(1, 6):
        assert sum(1 for row in GOLD if row["role"] == role) >= 6


def test_p3_a9_golden_scenarios(pack):
    failures = []
    for case in GOLD:
        case_id = case["id"]
        if case_id == "g12":
            answers = []
            for role, hero, slot in (
                (1, "npc_dota_hero_sven", 0),
                (2, "npc_dota_hero_lina", 1),
                (3, "npc_dota_hero_axe", 2),
                (4, "npc_dota_hero_lion", 3),
                (5, "npc_dota_hero_crystal_maiden", 4),
            ):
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
                answers.append(_answer(rec))
            if len(set(answers)) < 3:
                failures.append(f"g12 answers not different enough: {answers}")
            continue
        if case_id == "g13":
            before = recommend(
                state(
                    clock_time=1500,
                    gold=3500,
                    items=empty_items("power_treads", "black_king_bar", "manta"),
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
                    gold=3500,
                    items=empty_items("power_treads", "black_king_bar", "manta"),
                    entered_heroes=lineup(
                        dire=(
                            "npc_dota_hero_sven",
                            "npc_dota_hero_nevermore",
                            "npc_dota_hero_tidehunter",
                            "npc_dota_hero_earthshaker",
                            "npc_dota_hero_lion",
                        )
                    ),
                ),
                pack,
            )
            if _answer(before) == _answer(after):
                failures.append(f"g13 advice did not change: {_answer(before)}")
            if _answer(before) != "monkey_king_bar":
                failures.append(f"g13 expected MKB before swap, got {_answer(before)}")
            continue
        rec = recommend(scenario_state(case_id), pack)
        got = _answer(rec)
        if (
            case["acceptable"]
            and got not in case["acceptable"]
            and "five_roles" not in case["acceptable"]
            and "changed" not in case["acceptable"]
        ):
            failures.append(f"{case_id} got {got}, acceptable {case['acceptable']}")
        if got in case["forbidden"]:
            failures.append(f"{case_id} forbidden {got}")
        if case_id == "g11":
            text = " ".join(rec["unknowns"] + [row["text"] for row in rec["why"]])
            if (
                "enemy items" not in text.lower()
                and "No enemy items entered" not in rec["unknowns"]
            ):
                failures.append("g11 did not state unknown enemy items")
        unknown_listed = any("unknown" in item.lower() for item in rec["unknowns"])
        if case_id == "g14" and not unknown_listed:
            failures.append("g14 did not degrade with an unknown")
        if case_id == "g31":
            why = " ".join(row["text"] for row in rec["why"])
            if "entered" not in why.lower() and not any(
                row.get("fact") == "entered" for row in rec["why"]
            ):
                failures.append("g31 did not mark the entered item")
        if case_id == "g32" and rec["roles"]["dire_2"]["kind"] != "assumed":
            failures.append("g32 treated a guessed role as entered")
        if case_id == "g40" and rec.get("role") is not None:
            failures.append("g40 guessed the player's own role")
        if case_id == "g40" and "Your role is unknown" not in rec["unknowns"]:
            failures.append("g40 did not say the role is unknown")
        if case_id == "g41":
            why = " ".join(row["text"] for row in rec["why"])
            if "position 5" in why.lower():
                failures.append("g41 advised as position 5")
            if rec.get("role") != 2:
                failures.append(f"g41 used role {rec.get('role')}")
        if rec["strength"] not in {"strong", "moderate", "close call"}:
            failures.append(f"{case_id} bad strength {rec['strength']}")
        _ = roles
    assert failures == [], failures
