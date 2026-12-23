"""Clock-based timers from public patch rules. Paused clocks do not advance."""

from __future__ import annotations

from typing import Any

from core.knowledge.pack import PatchPack
from core.state.models import MatchState


def format_clock(seconds: int | None) -> str:
    if seconds is None:
        return "unknown"
    sign = "-" if seconds < 0 else ""
    value = abs(int(seconds))
    return f"{sign}{value // 60}:{value % 60:02d}"


def next_interval(clock: int, first: int, interval: int) -> int:
    if clock < first:
        return first
    elapsed = clock - first
    steps = elapsed // interval + 1
    return first + steps * interval


def roshan_window(kills: int, timings: dict[str, Any]) -> tuple[int, int]:
    shorten = int(timings.get("roshan_shorten_per_kill") or 0) * max(kills, 0)
    floor = int(timings.get("roshan_respawn_floor") or 300)
    low = max(floor, int(timings["roshan_respawn_min"]) - shorten)
    high = max(low, int(timings["roshan_respawn_max"]) - shorten)
    return low, high


def timers_for(
    state: MatchState | dict[str, Any],
    pack: PatchPack,
    *,
    roshan_dead_at: int | None = None,
    roshan_kills: int = 0,
    tormentor_dead_at: int | None = None,
) -> dict[str, Any]:
    data = state.to_dict() if isinstance(state, MatchState) else state
    clock = data.get("clock_time")
    paused = bool(data.get("paused"))
    timings = pack.timings
    if clock is None:
        return {
            "schema": 1,
            "clock": None,
            "clock_text": "unknown",
            "paused": paused,
            "running": False,
            "timers": [],
            "unknowns": ["clock"],
        }
    clock = int(clock)
    rows = [
        _until("bounty", "Bounty runes", clock, _next_bounty(clock, timings)),
        _until("power", "Power rune", clock, _next_power(clock, timings)),
        _until("wisdom", "Shrine of Wisdom", clock, next_interval(clock, 420, 420)),
        _until("lotus", "Lotus pool", clock, next_interval(clock, 180, 180)),
        _until("tormentor", "Tormentor", clock, _tormentor_at(clock, timings, tormentor_dead_at)),
        _day_night(clock, timings),
        _glyph(timings),
        _roshan(clock, timings, roshan_dead_at, roshan_kills),
    ]
    water = [t for t in timings.get("water_runes") or [] if t > clock]
    if water:
        rows.insert(1, _until("water", "Water runes", clock, water[0]))
    return {
        "schema": 1,
        "clock": clock,
        "clock_text": format_clock(clock),
        "paused": paused,
        "running": not paused,
        "timers": rows,
        "unknowns": [],
    }


def _next_bounty(clock: int, timings: dict[str, Any]) -> int:
    first = int(timings["bounty_first"])
    interval = int(timings["bounty_interval"])
    if clock < first:
        return first
    return next_interval(clock, first, interval) if clock >= first else first


def _next_power(clock: int, timings: dict[str, Any]) -> int:
    first = int(timings["power_first"])
    interval = int(timings["power_interval"])
    if clock < first:
        return first
    return next_interval(clock, first, interval)


def _tormentor_at(clock: int, timings: dict[str, Any], dead_at: int | None) -> int:
    first = int(timings["tormentor_first"])
    if dead_at is None:
        return first if clock < first else first
    respawn = dead_at + int(timings["tormentor_respawn"])
    return respawn


def _until(key: str, label: str, clock: int, at: int) -> dict[str, Any]:
    remaining = at - clock
    return {
        "id": key,
        "label": label,
        "at": at,
        "at_text": format_clock(at),
        "remaining": remaining,
        "remaining_text": format_clock(remaining) if remaining >= 0 else "now",
        "kind": "derived",
    }


def _day_night(clock: int, timings: dict[str, Any]) -> dict[str, Any]:
    period = int(timings["day_night_period"])
    if clock < 0:
        return {
            "id": "day_night",
            "label": "Day / night",
            "at": 0,
            "at_text": "0:00",
            "remaining": -clock,
            "remaining_text": format_clock(-clock),
            "kind": "derived",
            "phase": "pre-game",
        }
    index = clock // period
    nxt = (index + 1) * period
    phase = "day" if index % 2 == 0 else "night"
    row = _until("day_night", "Day / night", clock, nxt)
    row["phase"] = phase
    return row


def _glyph(timings: dict[str, Any]) -> dict[str, Any]:
    charges = int(timings["glyph_charges"])
    return {
        "id": "glyph",
        "label": "Glyph",
        "charges": charges,
        "replenish": int(timings["glyph_replenish"]),
        "between": int(timings["glyph_between"]),
        "text": f"{charges} charges, {int(timings['glyph_replenish']) // 60} min replenish",
        "kind": "derived",
        "remaining": None,
    }


def _roshan(
    clock: int,
    timings: dict[str, Any],
    dead_at: int | None,
    kills: int,
) -> dict[str, Any]:
    if dead_at is None:
        return {
            "id": "roshan",
            "label": "Roshan",
            "text": "Alive until marked dead. GSI does not send Roshan state.",
            "kind": "assumed",
            "remaining": None,
            "kills": kills,
        }
    low, high = roshan_window(kills, timings)
    earliest = dead_at + low
    latest = dead_at + high
    return {
        "id": "roshan",
        "label": "Roshan",
        "dead_at": dead_at,
        "earliest": earliest,
        "latest": latest,
        "earliest_text": format_clock(earliest),
        "latest_text": format_clock(latest),
        "remaining": earliest - clock,
        "remaining_text": format_clock(max(0, earliest - clock)),
        "window": [low, high],
        "kills": kills,
        "kind": "derived",
        "text": f"Back between {format_clock(earliest)} and {format_clock(latest)}",
    }
