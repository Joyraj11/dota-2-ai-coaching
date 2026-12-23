"""Dashboard payload. The overlay, if built later, reads this same object."""

from __future__ import annotations

from typing import Any

from core.knowledge.pack import PatchPack, UnknownRecord
from core.state.models import MatchState
from core.timers import timers_for

DASHBOARD_SCHEMA = 1
SLOTS = (
    "radiant_1",
    "radiant_2",
    "radiant_3",
    "radiant_4",
    "radiant_5",
    "dire_1",
    "dire_2",
    "dire_3",
    "dire_4",
    "dire_5",
)


def dashboard_payload(
    state: MatchState | dict[str, Any],
    pack: PatchPack,
    *,
    health: dict[str, Any] | None = None,
    roshan_dead_at: int | None = None,
    roshan_kills: int = 0,
    tormentor_dead_at: int | None = None,
    backend: str = "up",
) -> dict[str, Any]:
    data = state.to_dict() if isinstance(state, MatchState) else dict(state)
    resolved = resolve_state(data, pack)
    confirm = confirm_view(data, pack)
    timers = timers_for(
        data,
        pack,
        roshan_dead_at=roshan_dead_at,
        roshan_kills=roshan_kills,
        tormentor_dead_at=tormentor_dead_at,
    )
    view = "normal"
    if backend != "up":
        view = "backend_down"
    elif data.get("stale"):
        view = "stale"
    elif _shown_unknown(data):
        view = "unknown"
    needs_confirm = data.get("phase") in {"draft", "confirm"} or not data.get("entered_heroes")
    if needs_confirm and view == "normal":
        view = "confirm"
    return {
        "schema": DASHBOARD_SCHEMA,
        "view": view,
        "backend": backend,
        "health": health or {},
        "state": resolved,
        "confirm": confirm,
        "timers": timers,
        "patch": {
            "version": pack.patch,
            "schema": pack.schema,
            "outdated": False,
        },
        # Overlay later reads this object. No overlay is built in Phase 2.
        "overlay_ready": {
            "clock": resolved.get("clock_text"),
            "hero": resolved.get("hero_display"),
            "gold": resolved.get("gold"),
            "next_timer": (timers.get("timers") or [None])[0],
        },
    }


def _shown_unknown(state: dict[str, Any]) -> bool:
    shown = {"hero", "gold", "clock", "items"}
    return any(name in shown for name in state.get("unknowns") or [])


def resolve_state(state: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    items = []
    raw_items = state.get("items") or {}
    if isinstance(raw_items, dict):
        for slot, entry in raw_items.items():
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if name in (None, "empty"):
                continue
            found = pack.item(name)
            items.append(
                {
                    "slot": slot,
                    "name": name,
                    "display": (
                        "unknown" if isinstance(found, UnknownRecord) else found["localized_name"]
                    ),
                    "unknown": isinstance(found, UnknownRecord),
                }
            )
    abilities = []
    raw_abilities = state.get("abilities") or {}
    if isinstance(raw_abilities, dict):
        for slot, entry in raw_abilities.items():
            if not isinstance(entry, dict) or not entry.get("name"):
                continue
            found = pack.ability(entry.get("name"))
            abilities.append(
                {
                    "slot": slot,
                    "name": entry.get("name"),
                    "display": (
                        "unknown" if isinstance(found, UnknownRecord) else found["localized_name"]
                    ),
                    "level": entry.get("level"),
                    "unknown": isinstance(found, UnknownRecord),
                }
            )
    clock = state.get("clock_time")
    return {
        **state,
        "hero_display": "unknown" if isinstance(hero, UnknownRecord) else hero["localized_name"],
        "hero_unknown": isinstance(hero, UnknownRecord),
        "items_resolved": items,
        "abilities_resolved": abilities,
        "clock_text": "unknown" if clock is None else _clock(clock),
        "gold_text": "unknown" if state.get("gold") is None else str(state.get("gold")),
    }


def own_slot(state: dict[str, Any]) -> str | None:
    team = state.get("team")
    slot = state.get("team_slot")
    if team not in {"radiant", "dire"} or not isinstance(slot, int) or slot < 0 or slot > 4:
        return None
    return f"{team}_{slot + 1}"


def confirm_view(state: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    entered = dict(state.get("entered_heroes") or {})
    locked = own_slot(state)
    own_hero = state.get("hero_name")
    if locked and own_hero:
        entered[locked] = own_hero
    slots = []
    for slot in SLOTS:
        raw = entered.get(slot)
        found = pack.hero(raw) if raw else None
        slots.append(
            {
                "slot": slot,
                "value": raw,
                "display": None
                if not raw
                else ("unknown" if isinstance(found, UnknownRecord) else found["localized_name"]),
                "unknown": bool(raw) and isinstance(found, UnknownRecord),
                "locked": slot == locked and bool(own_hero),
            }
        )
    heroes = [
        {"name": hero["name"], "localized_name": hero["localized_name"]}
        for hero in sorted(pack.heroes.values(), key=lambda row: row["localized_name"])
    ]
    own = pack.hero(own_hero) if own_hero else None
    return {
        "role": state.get("entered_role"),
        "mode": state.get("entered_mode"),
        "slots": slots,
        "heroes": heroes,
        "own_hero": own_hero,
        "own_hero_display": None
        if not own_hero
        else ("unknown" if isinstance(own, UnknownRecord) else own["localized_name"]),
        "own_side": state.get("team"),
        "own_slot": locked,
        "draft_from_gsi": False,
        "note": "The draft block is empty, so heroes are entered by hand.",
    }


def _clock(seconds: int) -> str:
    sign = "-" if seconds < 0 else ""
    value = abs(int(seconds))
    return f"{sign}{value // 60}:{value % 60:02d}"
