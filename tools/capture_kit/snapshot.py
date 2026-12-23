"""Small helpers for reading one filtered snapshot."""

from __future__ import annotations

from typing import Any

ITEM_SLOTS = ("slot", "stash", "teleport", "neutral", "preserved_neutral")


def get(snapshot: dict[str, Any], *keys: str) -> Any:
    node: Any = snapshot["game"]
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def format_clock(seconds: object) -> str:
    if not isinstance(seconds, int):
        return "unknown time"
    sign = "-" if seconds < 0 else ""
    return f"{sign}{abs(seconds) // 60}:{abs(seconds) % 60:02d}"


def short(name: object, prefix: str) -> str:
    return "unknown" if name is None else str(name).removeprefix(prefix)


def held_items(snapshot: dict[str, Any], charges: bool = True) -> dict[str, str]:
    """Slot -> item for every slot that is not empty."""
    held = {}
    for slot, item in (get(snapshot, "items") or {}).items():
        name = item.get("name")
        if not slot.startswith(ITEM_SLOTS) or name in (None, "empty"):
            continue
        count = item.get("charges") if charges else None
        held[slot] = short(name, "item_") + (f" ({count})" if count else "")
    return held
