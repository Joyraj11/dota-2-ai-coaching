"""Readable names for GSI item slots. Internal keys such as slot0 stay in state."""

from __future__ import annotations

SLOT_LABELS = {
    **{f"slot{i}": f"Inventory {i + 1}" for i in range(6)},
    **{f"slot{i}": f"Backpack {i - 5}" for i in range(6, 9)},
    **{f"stash{i}": f"Stash {i + 1}" for i in range(6)},
    "teleport0": "Town Portal",
    "neutral0": "Neutral item",
    "preserved_neutral0": "Preserved neutral",
}


def slot_label(slot: str | None) -> str:
    if not slot:
        return "unknown"
    return SLOT_LABELS.get(str(slot), str(slot).replace("_", " "))
