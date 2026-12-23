"""Shared builders for Phase 3 golden scenarios and engine tests."""

from __future__ import annotations

from typing import Any


def empty_items(*owned: str) -> dict[str, dict[str, str]]:
    slots = {f"slot{i}": {"name": "empty"} for i in range(9)}
    slots |= {f"stash{i}": {"name": "empty"} for i in range(6)}
    slots["teleport0"] = {"name": "item_tpscroll"}
    slots["neutral0"] = {"name": "empty"}
    for index, name in enumerate(owned):
        key = name if name.startswith("item_") else f"item_{name}"
        slots[f"slot{index}"] = {"name": key}
    return slots


def lineup(
    *,
    radiant: tuple[str, str, str, str, str] | None = None,
    dire: tuple[str, str, str, str, str] | None = None,
) -> dict[str, str]:
    radiant = radiant or (
        "npc_dota_hero_sven",
        "npc_dota_hero_lina",
        "npc_dota_hero_axe",
        "npc_dota_hero_lion",
        "npc_dota_hero_crystal_maiden",
    )
    dire = dire or (
        "npc_dota_hero_juggernaut",
        "npc_dota_hero_nevermore",
        "npc_dota_hero_tidehunter",
        "npc_dota_hero_earthshaker",
        "npc_dota_hero_lion",
    )
    heroes = {f"radiant_{i}": radiant[i - 1] for i in range(1, 6)}
    heroes |= {f"dire_{i}": dire[i - 1] for i in range(1, 6)}
    return heroes


def roles() -> dict[str, int]:
    return {f"{side}_{i}": i for side in ("radiant", "dire") for i in range(1, 6)}


def state(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": 2,
        "phase": "playing",
        "team": "radiant",
        "team_slot": 0,
        "hero_name": "npc_dota_hero_sven",
        "gold": 2200,
        "gpm": 480,
        "clock_time": 840,
        "items": empty_items("power_treads", "magic_wand"),
        "entered_role": 1,
        "entered_mode": "normal",
        "entered_heroes": lineup(),
        "entered_roles": roles(),
        "entered_items": [],
        "buyback_cost": 400,
        "buyback_cooldown": 0,
        "deaths": 0,
    }
    data.update(overrides)
    return data
