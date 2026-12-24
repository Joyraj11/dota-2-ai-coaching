"""Dashboard payload. The overlay, if built later, reads this same object."""

from __future__ import annotations

from typing import Any

from core.blueprint.engine import build_blueprint
from core.blueprint.hero import hero_guide
from core.blueprint.live import BlueprintTracker
from core.blueprint.stub import fixed_blueprint
from core.decide.engine import DecisionEngine
from core.draft.pack import cached_draft_pack
from core.items.engine import enemy_item_buttons
from core.items.roles import assign_roles
from core.items.slots import slot_label
from core.knowledge.pack import PatchPack, UnknownRecord
from core.state.models import MatchState
from core.timers import timers_for

DASHBOARD_SCHEMA = 2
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
    previous_recommendation: dict[str, Any] | None = None,
    previous_state: dict[str, Any] | None = None,
    pack_outdated: bool = False,
    tracker: BlueprintTracker | None = None,
    events: list[Any] | None = None,
    decisions: DecisionEngine | None = None,
) -> dict[str, Any]:
    data = state.to_dict() if isinstance(state, MatchState) else dict(state)
    if pack_outdated:
        data["pack_outdated"] = True
    resolved = resolve_state(data, pack)
    confirm = confirm_view(data, pack)
    timers = timers_for(
        data,
        pack,
        roshan_dead_at=roshan_dead_at,
        roshan_kills=roshan_kills,
        tormentor_dead_at=tormentor_dead_at,
    )
    blueprint = blueprint_for(data, pack, confirm["roles"], tracker=tracker, events=events)
    # Only the decision engine publishes advice. The item panel reads its economy panel.
    engine = decisions or DecisionEngine(pack)
    if decisions is None and previous_recommendation is not None:
        engine.items.previous = previous_recommendation
    result = engine.run(
        data, blueprint=blueprint, timers=timers, events=events, previous=previous_state
    )
    recommendation = economy_recommendation(result)
    enemies = enemy_item_panel(data, pack)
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
    lineup_saved = bool(data.get("entered_heroes"))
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
            "outdated": pack_outdated,
        },
        "blueprint": blueprint,
        "recommendation": recommendation,
        "now": result.get("interruption"),
        "decision": {
            "cycle_id": result.get("cycle_id"),
            "now": result.get("now"),
            "attention": result.get("attention"),
            "candidates": result.get("candidates"),
            "rejected": result.get("rejected"),
            "errors": result.get("errors"),
        },
        "enemy_items": enemies,
        "lineup_saved": lineup_saved,
        "setup_needed": (not lineup_saved)
        or data.get("entered_role") is None
        or data.get("entered_mode") is None,
        # Overlay later reads this object. No overlay is built in Phase 3.
        "overlay_ready": {
            "clock": resolved.get("clock_text"),
            "hero": resolved.get("hero_display"),
            "gold": resolved.get("gold"),
            "next_timer": (timers.get("timers") or [None])[0],
            "next_item": recommendation.get("headline"),
            "now": (result.get("interruption") or {}).get("headline"),
        },
    }


def economy_recommendation(result: dict[str, Any]) -> dict[str, Any]:
    """The item panel's recommendation.v1, taken from the decision result."""
    economy = (result.get("panels") or {}).get("economy") or {}
    rec = (economy.get("detail") or {}).get("item_recommendation")
    if rec:
        return rec
    if economy:
        return {
            "headline": economy.get("headline"),
            "why": economy.get("evidence") or [],
            "strength": economy.get("confidence"),
            "unknowns": economy.get("uncertainty"),
        }
    return {"headline": None, "why": [], "strength": None, "unknowns": []}


def blueprint_for(
    data: dict[str, Any],
    pack: PatchPack,
    roles: dict[str, Any],
    *,
    tracker: BlueprintTracker | None = None,
    events: list[Any] | None = None,
    decisions: DecisionEngine | None = None,
) -> dict[str, Any]:
    """The live blueprint once the side and lineup are known; the role default before."""
    ready = data.get("team") in {"radiant", "dire"} and bool(data.get("entered_heroes"))
    if not ready:
        return fixed_blueprint(
            hero=data.get("hero_name"),
            role=data.get("entered_role"),
            game_time=data.get("clock_time"),
            guide=hero_guide(data, pack),
        )
    if tracker is not None:
        plan = tracker.update(data, events or [], roles=roles)
    else:
        plan = build_blueprint(data, pack, cached_draft_pack(pack.patch), roles=roles)
    return with_fresh_guide(plan, data, pack)


def with_fresh_guide(plan: dict[str, Any], data: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    """The hero guide follows every purchase and phase change, between plan revisions."""
    guide = hero_guide(data, pack)
    if not guide:
        return plan
    return {
        **plan,
        "your_job_now": guide["job"] or plan.get("your_job_now"),
        "power_spike": guide["next_spike_text"] or plan.get("power_spike"),
        "next_item": guide["next_item_text"],
        "hero_guide": guide,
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
                    "slot_label": slot_label(slot),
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
    assigned = assign_roles(
        entered,
        pack,
        entered_roles=dict(state.get("entered_roles") or {}),
        own_slot=locked,
        own_role=state.get("entered_role"),
    )
    slots = []
    for slot in SLOTS:
        raw = entered.get(slot)
        found = pack.hero(raw) if raw else None
        role_row = assigned.get(slot) or {}
        slots.append(
            {
                "slot": slot,
                "value": raw,
                "display": None
                if not raw
                else ("unknown" if isinstance(found, UnknownRecord) else found["localized_name"]),
                "unknown": bool(raw) and isinstance(found, UnknownRecord),
                "locked": slot == locked and bool(own_hero),
                "role": (
                    state.get("entered_role")
                    if slot == locked and state.get("entered_role") in {1, 2, 3, 4, 5}
                    else role_row.get("role")
                ),
                "role_kind": (
                    "entered"
                    if slot == locked and state.get("entered_role") in {1, 2, 3, 4, 5}
                    else role_row.get("kind")
                ),
                "role_guess": False if slot == locked else bool(role_row.get("guess")),
            }
        )
    heroes = [
        {
            "name": hero["name"],
            "localized_name": hero["localized_name"],
            "typical_role": _typical_role_for(hero),
        }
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
        "roles": assigned,
        "note": (
            "The draft block is empty, so heroes are entered by hand. "
            "Your role is the Role choice above. Other heroes start as guesses. "
            "Correct any that are wrong."
        ),
    }


def enemy_item_panel(state: dict[str, Any], pack: PatchPack) -> dict[str, Any]:
    heroes = dict(state.get("entered_heroes") or {})
    team = state.get("team")
    side = "dire" if team == "radiant" else "radiant" if team == "dire" else None
    entered = [
        entry
        for entry in (state.get("entered_items") or [])
        if isinstance(entry, dict) and entry.get("item")
    ]
    rows = []
    if side:
        for index in range(1, 6):
            slot = f"{side}_{index}"
            name = heroes.get(slot)
            found = pack.hero(name) if name else None
            rows.append(
                {
                    "slot": slot,
                    "hero": name,
                    "display": None
                    if not name
                    else (
                        "unknown" if isinstance(found, UnknownRecord) else found["localized_name"]
                    ),
                    "buttons": enemy_item_buttons(name, pack) if name else [],
                    "entered": [
                        {
                            "item": entry.get("item"),
                            "display": pack.display_item(entry.get("item")),
                            "kind": "entered",
                        }
                        for entry in entered
                        if entry.get("hero") in {name, slot}
                    ],
                }
            )
    return {
        "enemies": rows,
        "unknowns": [] if entered else ["No enemy items entered"],
        "note": (
            "Enemy items are not in the live feed. Tap what you see. Entries are marked entered."
        ),
    }


def _typical_role_for(hero: dict[str, Any]) -> int:
    from core.items.roles import typical_role

    return typical_role(hero)


def _clock(seconds: int) -> str:
    sign = "-" if seconds < 0 else ""
    value = abs(int(seconds))
    return f"{sign}{value // 60}:{value % 60:02d}"
