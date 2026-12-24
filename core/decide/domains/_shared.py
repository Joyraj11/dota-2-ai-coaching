"""Small readers over observed own-hero facts, shared by the domains."""

from __future__ import annotations

from typing import Any

from core.decide.context import DecisionContext

REGEN_ITEMS = (
    "item_flask",
    "item_tango",
    "item_faerie_fire",
    "item_magic_wand",
    "item_magic_stick",
    "item_bottle",
    "item_enchanted_mango",
)


def inventory(ctx: DecisionContext) -> dict[str, dict[str, Any]]:
    """Main inventory and backpack slots only: name -> entry."""
    items = ctx.state.get("items") or {}
    out: dict[str, dict[str, Any]] = {}
    if isinstance(items, dict):
        for slot, entry in items.items():
            if not slot.startswith("slot") or not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if name and name != "empty":
                out.setdefault(str(name), entry)
    return out


def ultimate(ctx: DecisionContext) -> dict[str, Any] | None:
    abilities = ctx.state.get("abilities") or {}
    if not isinstance(abilities, dict):
        return None
    for entry in abilities.values():
        if isinstance(entry, dict) and entry.get("ultimate") is True:
            return entry
    return None


def ready(entry: dict[str, Any] | None) -> bool | None:
    """True if learned and off cooldown, None if unknown."""
    if not entry:
        return None
    level = entry.get("level")
    cooldown = entry.get("cooldown")
    if not isinstance(level, int) or not isinstance(cooldown, int):
        return None
    return level > 0 and cooldown == 0


def item_cost(ctx: DecisionContext, name: str | None) -> int | None:
    if not name:
        return None
    found = ctx.pack.item(name)
    cost = found.get("cost") if isinstance(found, dict) else None
    return cost if isinstance(cost, int) else None


def side_of(value: Any, team: Any) -> str | None:
    if value in {"radiant", "dire", 2, 3} and team in {"radiant", "dire"}:
        name = {2: "radiant", 3: "dire"}.get(value, value)
        return "ours" if name == team else "theirs"
    return None
