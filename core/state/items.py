"""Tell buy, sell, move, combine, drop and courier delivery apart.

A purchase away from base lowers gold at once. The item appears only when the
courier delivers it, so a gold drop with no inventory change is a pending buy,
not a sale and not a drop.

Passive gold moves by 1 or 2 between GSI messages. Sales in the Phase 0 bot
games returned 55 or more. A change smaller than 25 is treated as income, not
as a transaction. Item costs themselves stay out of code until the patch pack.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

ITEM_PREFIXES = ("slot", "stash", "teleport", "neutral", "preserved_neutral")
# Below the cheapest shop item, above passive gold between two messages.
TRANSACTION_GOLD = 25


def held_slots(items: dict[str, Any] | None) -> dict[str, str]:
    held: dict[str, str] = {}
    if not items:
        return held
    for slot, item in items.items():
        if not isinstance(item, dict):
            continue
        if not str(slot).startswith(ITEM_PREFIXES):
            continue
        name = item.get("name")
        if name in (None, "empty"):
            continue
        held[str(slot)] = str(name)
    return held


def bag(slots: dict[str, str]) -> Counter[str]:
    return Counter(slots.values())


def item_events(
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    gold_before: int | None,
    gold_after: int | None,
    pending_gold: int | None,
    *,
    buyback_before: int | None = None,
    buyback_after: int | None = None,
    last_hits_before: int | None = None,
    last_hits_after: int | None = None,
) -> tuple[list[tuple[str, dict[str, Any]]], int | None]:
    """Return (events, new pending purchase gold)."""
    if after is None:
        return [], pending_gold

    old = held_slots(before)
    new = held_slots(after)
    old_bag, new_bag = bag(old), bag(new)
    gained = new_bag - old_bag
    lost = old_bag - new_bag
    delta = None
    if gold_before is not None and gold_after is not None:
        delta = gold_after - gold_before
    spent = -delta if delta is not None and delta < 0 else 0
    gained_gold = delta if delta is not None and delta > 0 else 0
    bought = spent >= TRANSACTION_GOLD
    sold_gold = gained_gold >= TRANSACTION_GOLD and (
        last_hits_before is None or last_hits_after is None or last_hits_after == last_hits_before
    )
    buyback = (
        buyback_before is not None
        and buyback_after is not None
        and buyback_after > buyback_before + 1
    )
    events: list[tuple[str, dict[str, Any]]] = []
    pending = pending_gold

    if old == new:
        if bought and not buyback:
            pending = (pending or 0) + spent
            events.append(("item_pending_delivery", {"gold_spent": spent}))
        return events, pending

    if not gained and not lost:
        moved = [
            {"item": new[slot], "from": _previous_slot(old, new[slot], slot), "to": slot}
            for slot in sorted(new)
            if old.get(slot) != new[slot]
        ]
        if moved:
            events.append(("item_moved", {"moves": moved}))
        return events, pending

    if lost and gained and not sold_gold:
        events.append(
            (
                "item_combined",
                {"consumed": sorted(lost.elements()), "produced": sorted(gained.elements())},
            )
        )
        return events, pending

    if gained and not lost:
        names = sorted(gained.elements())
        if pending and not bought:
            events.append(("item_delivered", {"items": names, "gold_spent": pending}))
            pending = None
        elif bought:
            events.append(("item_bought", {"items": names, "gold_spent": spent}))
            pending = None
        else:
            events.append(("item_gained", {"items": names}))
        return events, pending

    if lost and not gained:
        names = sorted(lost.elements())
        if sold_gold:
            events.append(("item_sold", {"items": names, "gold_gained": gained_gold}))
        else:
            events.append(("item_dropped", {"items": names}))
        return events, pending

    if lost:
        names = sorted(lost.elements())
        kind = "item_sold" if sold_gold else "item_dropped"
        payload: dict[str, Any] = {"items": names}
        if sold_gold:
            payload["gold_gained"] = gained_gold
        events.append((kind, payload))
    if gained:
        names = sorted(gained.elements())
        if bought:
            events.append(("item_bought", {"items": names, "gold_spent": spent}))
        else:
            events.append(("item_gained", {"items": names}))
    return events, pending


def _previous_slot(old: dict[str, str], item: str, new_slot: str) -> str | None:
    for slot, name in old.items():
        if name == item and slot != new_slot and old.get(new_slot) != item:
            return slot
    for slot, name in old.items():
        if name == item and slot != new_slot:
            return slot
    return None
