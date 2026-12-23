"""Pack validation: unique IDs, recipes exist, recipe costs add up."""

from __future__ import annotations

from typing import Any

from core.knowledge.pack import PATCH_PACK_SCHEMA, PatchPack


class PackError(ValueError):
    pass


def validate_pack(pack: PatchPack | dict[str, Any]) -> list[str]:
    data = pack.data if isinstance(pack, PatchPack) else pack
    problems: list[str] = []
    if int(data.get("schema", 0)) != PATCH_PACK_SCHEMA:
        problems.append("schema")
    heroes = data.get("heroes") or {}
    items = data.get("items") or {}
    hero_ids = [hero.get("id") for hero in heroes.values()]
    if len(hero_ids) != len(set(hero_ids)):
        problems.append("duplicate hero id")
    item_ids = [item.get("id") for item in items.values()]
    if len(item_ids) != len(set(item_ids)):
        problems.append("duplicate item id")
    names = [item.get("name") for item in items.values()]
    if len(names) != len(set(names)):
        problems.append("duplicate item name")
    by_key = {}
    for item in items.values():
        by_key[item["key"]] = item
        by_key[item["name"]] = item
    for item in items.values():
        if not item.get("created"):
            continue
        parts_cost = 0
        for part in item.get("components") or []:
            found = by_key.get(part) or by_key.get(f"item_{part}")
            if found is None:
                problems.append(f"missing recipe part {part} for {item['name']}")
                continue
            cost = found.get("cost")
            if not isinstance(cost, int):
                problems.append(f"recipe part {part} has no cost")
                continue
            parts_cost += cost
        if item.get("shop") and isinstance(item.get("cost"), int) and item["cost"] > 0:
            total = parts_cost + int(item.get("recipe_cost") or 0)
            if total != item["cost"]:
                problems.append(
                    f"recipe cost for {item['name']}: parts {total} != item {item['cost']}"
                )
    if problems:
        raise PackError("; ".join(problems))
    return problems
