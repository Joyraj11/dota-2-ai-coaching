"""Pure reducer: (state, input, clock) → (new state, events). The clock is passed in."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from core.state.items import bag, held_slots, item_events
from core.state.lifecycle import coaching_allowed, is_stale, next_phase
from core.state.models import (
    EVENT_SCHEMA,
    IDLE,
    PLAYING,
    STALE,
    UNSUPPORTED,
    Event,
    MatchState,
    initial_state,
)

STATUS_FLAGS = (
    "silenced",
    "stunned",
    "disarmed",
    "magicimmune",
    "hexed",
    "muted",
    "break",
    "smoked",
    "has_debuff",
)

ANCIENT_NAMES = ("dota_goodguys_fort", "dota_badguys_fort")


def reduce(
    state: MatchState | None,
    incoming: dict[str, Any],
    clock: float,
) -> tuple[MatchState, list[Event]]:
    """Apply one input. `clock` is monotonic or recording time, never read here."""
    current = (state or initial_state()).copy()
    kind = incoming.get("type", "gsi")
    if kind == "tick":
        return _tick(current, clock)
    if kind == "entered":
        return _entered(current, incoming, clock)
    if kind == "gsi":
        return _gsi(current, incoming, clock)
    return current, []


def _tick(state: MatchState, clock: float) -> tuple[MatchState, list[Event]]:
    events: list[Event] = []
    if state.pending_item_loss is not None:
        for kind, payload in state.pending_item_loss["events"]:
            if kind in {"item_dropped", "item_sold"}:
                events.append(_event(state, kind, clock, payload))
        state.pending_item_loss = None
    if is_stale(state, clock) and not state.stale:
        state.phase_before_stale = state.phase
        state.stale = True
        state.phase = STALE
        state.coaching_enabled = False
        silent = clock - (state.last_clock or 0)
        events.append(_event(state, "stale", clock, {"silent_for": silent}))
    return state, events


def _entered(
    state: MatchState, incoming: dict[str, Any], clock: float
) -> tuple[MatchState, list[Event]]:
    events: list[Event] = []
    if "role" in incoming and incoming["role"] is not None:
        role = incoming["role"]
        if state.entered_role is not None and state.entered_role != role:
            events.append(
                _event(state, "role_swapped", clock, {"from": state.entered_role, "to": role})
            )
        state.entered_role = int(role)
        events.append(_event(state, "role_entered", clock, {"role": state.entered_role}))
        own = _own_slot_key(state)
        if own:
            state.entered_roles[own] = state.entered_role
    if "mode" in incoming and incoming["mode"] is not None:
        state.entered_mode = str(incoming["mode"])
        events.append(_event(state, "mode_entered", clock, {"mode": state.entered_mode}))
    if "heroes" in incoming and isinstance(incoming["heroes"], dict):
        previous = dict(state.entered_heroes)
        state.entered_heroes = {str(k): str(v) for k, v in incoming["heroes"].items()}
        if previous and previous != state.entered_heroes:
            events.append(
                _event(
                    state,
                    "hero_lineup_changed",
                    clock,
                    {"from": previous, "to": dict(state.entered_heroes)},
                )
            )
        events.append(
            _event(state, "heroes_entered", clock, {"heroes": dict(state.entered_heroes)})
        )
    if "roles" in incoming and isinstance(incoming["roles"], dict):
        previous_roles = dict(state.entered_roles)
        for slot, role in incoming["roles"].items():
            if role is None:
                state.entered_roles.pop(str(slot), None)
                continue
            value = int(role)
            if value < 1 or value > 5:
                continue
            state.entered_roles[str(slot)] = value
        if previous_roles != state.entered_roles:
            events.append(
                _event(
                    state,
                    "roles_entered",
                    clock,
                    {"from": previous_roles, "to": dict(state.entered_roles)},
                )
            )
        own = _own_slot_key(state)
        # The Role choice wins. A roles map must not replace it with another slot's value
        # unless that map is correcting the player's own slot to the same choice.
        if own and state.entered_role in {1, 2, 3, 4, 5}:
            state.entered_roles[own] = state.entered_role
        elif own and own in state.entered_roles:
            state.entered_role = state.entered_roles[own]
    if "item" in incoming and isinstance(incoming["item"], dict):
        entry = dict(incoming["item"])
        if entry.get("undo"):
            removed = _undo_item(state, entry)
            if removed is not None:
                events.append(_event(state, "item_entry_undone", clock, removed))
        else:
            entry["kind"] = "entered"
            state.entered_items.append(entry)
            events.append(_event(state, "item_entered", clock, entry))
    _refresh_phase(state, clock, events, started=False)
    _note_unknowns(state)
    return state, events


def _gsi(
    state: MatchState, incoming: dict[str, Any], clock: float
) -> tuple[MatchState, list[Event]]:
    events: list[Event] = []
    spectating = bool(incoming.get("spectating"))
    data = incoming.get("data") or incoming.get("game") or {}
    if not isinstance(data, dict):
        data = {}

    fingerprint = _fingerprint(data, spectating)
    if fingerprint == state.last_fingerprint:
        state.snapshots_skipped += 1
        state.last_clock = clock
        if state.stale:
            events.extend(_recover(state, clock))
        return state, events

    game_map = data.get("map") if isinstance(data.get("map"), dict) else {}
    game_time = game_map.get("game_time") if isinstance(game_map.get("game_time"), int) else None
    restarted = (
        game_time is not None
        and state.last_game_time is not None
        and game_time < state.last_game_time - 1
        and not spectating
    )
    if restarted:
        events.append(_event(state, "match_restarted", clock, {"game_time": game_time}))
        kept_role, kept_mode = state.entered_role, state.entered_mode
        kept_roles = dict(state.entered_roles)
        state = initial_state()
        state.entered_role, state.entered_mode = kept_role, kept_mode
        state.entered_roles = kept_roles

    first = state.snapshots_applied == 0
    previous_hero = state.hero_name
    previous_items = state.items
    previous_gold = state.gold
    previous_alive = state.hero_alive
    previous_paused = state.paused
    previous_abilities = _ability_names(state.abilities)
    previous_buyback = state.buyback_cooldown
    previous_last_hits = state.last_hits

    state.spectating = spectating
    if spectating:
        state.coaching_enabled = False
        state.phase = UNSUPPORTED
        state.last_clock = clock
        state.last_fingerprint = fingerprint
        state.snapshots_applied += 1
        if first or not any(e.kind == "spectating" for e in events):
            events.append(_event(state, "spectating", clock, {"coaching_enabled": False}))
        return state, events

    _apply_observed(state, data)
    own = _own_slot_key(state)
    if own and state.entered_role is not None and own not in state.entered_roles:
        state.entered_roles[own] = state.entered_role
    state.last_clock = clock
    state.last_game_time = game_time if game_time is not None else state.last_game_time
    state.last_fingerprint = fingerprint
    state.snapshots_applied += 1
    state.match_key = _match_key(state)

    if state.stale:
        events.extend(_recover(state, clock))

    if first:
        mid = state.game_state == "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"
        state.started_mid_match = mid
        events.append(
            _event(
                state,
                "match_started",
                clock,
                {"mid_match": mid, "game_state": state.game_state},
            )
        )

    if previous_hero and state.hero_name and previous_hero != state.hero_name:
        events.append(
            _event(
                state,
                "hero_swapped",
                clock,
                {"from": previous_hero, "to": state.hero_name},
            )
        )

    ability_names = _ability_names(state.abilities)
    if previous_abilities and ability_names and previous_abilities != ability_names:
        events.append(
            _event(
                state,
                "abilities_changed",
                clock,
                {"from": sorted(previous_abilities), "to": sorted(ability_names)},
            )
        )

    if previous_items is not None:
        item_changes, pending, held_loss = _stable_item_events(
            state,
            previous_items,
            previous_gold,
            previous_buyback,
            previous_last_hits,
        )
        state.pending_purchase_gold = pending
        state.pending_item_loss = held_loss
        for kind, payload in item_changes:
            events.append(_event(state, kind, clock, payload))

    if previous_alive is True and state.hero_alive is False:
        events.append(_event(state, "hero_died", clock, {"respawn_seconds": state.respawn_seconds}))
    if previous_alive is False and state.hero_alive is True:
        events.append(_event(state, "hero_respawned", clock, {}))

    if state.paused and not previous_paused:
        events.append(_event(state, "paused", clock, {}))
    if previous_paused and not state.paused:
        events.append(_event(state, "resumed", clock, {}))

    _note_public_events(state, data, clock, events)
    _refresh_phase(state, clock, events, started=first)
    _note_unknowns(state)
    return state, events


def _apply_observed(state: MatchState, data: dict[str, Any]) -> None:
    game_map = data.get("map") if isinstance(data.get("map"), dict) else {}
    player = data.get("player") if isinstance(data.get("player"), dict) else {}
    hero = data.get("hero") if isinstance(data.get("hero"), dict) else {}

    # A missing field is unknown. It is never read as zero or false.
    # If a whole block is absent, keep the previous observed values.
    if game_map:
        state.game_state = game_map.get("game_state")
        state.clock_time = game_map.get("clock_time")
        state.game_time = game_map.get("game_time")
        state.daytime = game_map.get("daytime") if "daytime" in game_map else None
        state.win_team = game_map.get("win_team")
        for side in ("radiant", "dire"):
            score = game_map.get(f"{side}_score")
            setattr(state, f"{side}_score", score if isinstance(score, int) else None)
        if "paused" in game_map and isinstance(game_map["paused"], bool):
            state.paused = game_map["paused"]

    if player:
        state.team = player.get("team_name")
        slot = player.get("team_slot")
        state.team_slot = slot if isinstance(slot, int) else None
        state.gold = player.get("gold")
        state.gold_reliable = player.get("gold_reliable")
        state.gold_unreliable = player.get("gold_unreliable")
        state.last_hits = player.get("last_hits")
        state.denies = player.get("denies")
        state.kills = player.get("kills")
        state.deaths = player.get("deaths")
        state.assists = player.get("assists")
        state.gpm = player.get("gpm")
        state.xpm = player.get("xpm")

    if hero:
        # Hero id 0 during selection is not a hero.
        hid = hero.get("id")
        state.hero_id = hid if hid not in (None, 0) else None
        state.hero_name = hero.get("name")
        state.hero_level = hero.get("level")
        alive = hero.get("alive")
        state.hero_alive = alive if isinstance(alive, bool) else None
        state.health = hero.get("health")
        state.max_health = hero.get("max_health")
        state.mana = hero.get("mana")
        state.max_mana = hero.get("max_mana")
        state.xpos = hero.get("xpos")
        state.ypos = hero.get("ypos")
        state.respawn_seconds = hero.get("respawn_seconds")
        state.buyback_cost = hero.get("buyback_cost")
        state.buyback_cooldown = hero.get("buyback_cooldown")

    if hero:
        flags: dict[str, bool | None] = {}
        for flag in STATUS_FLAGS:
            value = hero.get(flag) if flag in hero else None
            flags[flag] = value if isinstance(value, bool) else None
        state.status = flags

    if "items" in data:
        state.items = data["items"] if isinstance(data.get("items"), dict) else None
    if "abilities" in data:
        state.abilities = data["abilities"] if isinstance(data.get("abilities"), dict) else None
    if isinstance(data.get("buildings"), dict):
        # Own side only: the filter already dropped the enemy.
        own = data["buildings"].get(state.team) if state.team else None
        state.buildings = own if isinstance(own, dict) else data["buildings"]
        health, known = _ancient(state.buildings)
        state.ancient_health = health
        state.ancient_health_known = known
    # Minimap is Amber and stays out of live state.


def _stable_item_events(
    state: MatchState,
    previous_items: dict[str, Any],
    previous_gold: int | None,
    previous_buyback: int | None,
    previous_last_hits: int | None,
) -> tuple[list[tuple[str, dict[str, Any]]], int | None, dict[str, Any] | None]:
    """Ignore a one-snapshot disappearance. Real GSI sometimes hides an item for one message."""
    changes, pending = item_events(
        previous_items,
        state.items,
        previous_gold,
        state.gold,
        state.pending_purchase_gold,
        buyback_before=previous_buyback,
        buyback_after=state.buyback_cooldown,
        last_hits_before=previous_last_hits,
        last_hits_after=state.last_hits,
    )
    lost_now = any(kind in {"item_dropped", "item_sold"} for kind, _ in changes)
    if state.pending_item_loss is not None:
        held = state.pending_item_loss
        before = bag(held_slots(held["items"]))
        now = bag(held_slots(state.items))
        if not (before - now):
            # The missing items came back. It was a one-snapshot flicker.
            kept = [
                pair
                for pair in changes
                if pair[0] not in {"item_dropped", "item_sold", "item_gained"}
            ]
            return kept, pending, None
        flushed = [(kind, payload) for kind, payload in held["events"]]
        rest = [pair for pair in changes if pair[0] not in {"item_dropped", "item_sold"}]
        return flushed + rest, pending, None
    if lost_now:
        held = {
            "items": previous_items,
            "gold": previous_gold,
            "last_hits": previous_last_hits,
            "events": changes,
        }
        kept = [pair for pair in changes if pair[0] not in {"item_dropped", "item_sold"}]
        return kept, pending, held
    return changes, pending, None


def _ancient(buildings: dict[str, Any] | None) -> tuple[int | None, bool]:
    if not buildings:
        return None, False
    for name in ANCIENT_NAMES:
        block = buildings.get(name)
        if isinstance(block, dict) and "health" in block:
            health = block["health"]
            if isinstance(health, int):
                return health, True
            return None, False
    return None, False


def _refresh_phase(state: MatchState, clock: float, events: list[Event], started: bool) -> None:
    previous = state.phase
    if state.stale:
        state.phase = STALE
        state.coaching_enabled = False
        return
    state.phase = next_phase(state)
    state.coaching_enabled = coaching_allowed(state)
    if state.phase != previous and not (started and previous == IDLE):
        events.append(_event(state, "lifecycle", clock, {"from": previous, "to": state.phase}))
    elif started and state.phase != IDLE:
        events.append(_event(state, "lifecycle", clock, {"from": IDLE, "to": state.phase}))


def _recover(state: MatchState, clock: float) -> list[Event]:
    state.stale = False
    restored = state.phase_before_stale or PLAYING
    state.phase_before_stale = None
    state.phase = restored
    return [_event(state, "recovered", clock, {"phase": restored})]


def _note_public_events(
    state: MatchState, data: dict[str, Any], clock: float, events: list[Event]
) -> None:
    raw = data.get("events")
    if not isinstance(raw, list):
        return
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        kind = entry.get("event_type")
        game_time = entry.get("game_time")
        key = f"{kind}:{game_time}"
        if not kind or key in state.seen_events:
            continue
        state.seen_events.append(key)
        # Roshan and Aegis are announced to both teams. Player numbers are Red
        # and never reach this reducer.
        if kind in {"roshan_killed", "aegis_picked_up", "aegis_denied"}:
            keys = ("event_type", "game_time", "killed_by_team", "snatched")
            payload = {k: entry[k] for k in keys if k in entry}
            events.append(_event(state, str(kind), clock, payload))


def _note_unknowns(state: MatchState) -> None:
    missing = []
    if state.hero_name is None:
        missing.append("hero")
    if state.gold is None:
        missing.append("gold")
    if state.clock_time is None:
        missing.append("clock")
    if state.items is None:
        missing.append("items")
    if not state.ancient_health_known:
        missing.append("ancient_health")
    if not state.entered_heroes:
        missing.append("lineup")
    if state.entered_mode is None:
        missing.append("game_mode")
    if state.entered_role is None:
        missing.append("role")
    state.unknowns = missing


def _event(state: MatchState, kind: str, clock: float, data: dict[str, Any]) -> Event:
    state.event_seq += 1
    return Event(
        schema=EVENT_SCHEMA,
        seq=state.event_seq,
        kind=kind,
        clock=clock,
        game_time=state.game_time,
        data=data,
    )


def _fingerprint(data: dict[str, Any], spectating: bool) -> str:
    blob = json.dumps({"s": spectating, "d": data}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def _match_key(state: MatchState) -> str:
    # match_id is 0 in test games and is never stored. Clock + hero + team is enough
    # to tell matches apart inside one process.
    hero = state.hero_name or "unknown"
    team = state.team or "unknown"
    return f"{team}:{hero}"


def _own_slot_key(state: MatchState) -> str | None:
    team = state.team
    slot = state.team_slot
    if team not in {"radiant", "dire"} or not isinstance(slot, int) or slot < 0 or slot > 4:
        return None
    return f"{team}_{slot + 1}"


def _undo_item(state: MatchState, entry: dict[str, Any]) -> dict[str, Any] | None:
    hero = entry.get("hero")
    item = entry.get("item")
    for index in range(len(state.entered_items) - 1, -1, -1):
        current = state.entered_items[index]
        if hero and current.get("hero") != hero:
            continue
        if item and current.get("item") != item:
            continue
        return state.entered_items.pop(index)
    return None


def _ability_names(abilities: dict[str, Any] | None) -> frozenset[str]:
    if not abilities:
        return frozenset()
    names = set()
    for entry in abilities.values():
        if isinstance(entry, dict) and entry.get("name"):
            names.add(str(entry["name"]))
    return frozenset(names)
