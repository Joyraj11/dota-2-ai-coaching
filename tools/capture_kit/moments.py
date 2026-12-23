"""Paused moments and item changes, for comparing a recording with the screen."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from capture_kit.recorder import format_clock
from capture_kit.recordings import LoadedRecording, get, side_files

ITEM_SLOTS = ("slot", "stash", "teleport", "neutral", "preserved_neutral")
COMPARED = ("clock", "hero", "level", "health", "mana", "gold", "last hits", "K/D/A", "items")
ENEMY_MARKERS = "enemy markers"
TEAM_NUMBERS = {"radiant": 2, "dire": 3}


def paused_moments(recording: LoadedRecording) -> list[dict[str, Any]]:
    """The last snapshot of each pause, when every value has settled."""
    moments = []
    previous: dict[str, Any] | None = None
    for snapshot in recording.live():
        paused = get(snapshot, "map", "paused") is True
        if previous is not None and not paused:
            moments.append(previous)
        previous = snapshot if paused else None
    if previous is not None:
        moments.append(previous)
    return moments


def short(name: object, prefix: str) -> str:
    return "unknown" if name is None else str(name).removeprefix(prefix)


def held_items(snapshot: dict[str, Any]) -> dict[str, str]:
    """Slot -> item, with charges, for every slot that is not empty."""
    held = {}
    for slot, item in (get(snapshot, "items") or {}).items():
        name = item.get("name")
        if not slot.startswith(ITEM_SLOTS) or name in (None, "empty"):
            continue
        charges = item.get("charges")
        held[slot] = short(name, "item_") + (f" ({charges})" if charges else "")
    return held


def describe(snapshot: dict[str, Any]) -> dict[str, str]:
    def show(*keys: str) -> str:
        value = get(snapshot, *keys)
        return "unknown" if value is None else str(value)

    items = ", ".join(f"{slot}: {item}" for slot, item in held_items(snapshot).items())
    return {
        "clock": format_clock(get(snapshot, "map", "clock_time")),
        "hero": short(get(snapshot, "hero", "name"), "npc_dota_hero_"),
        "level": show("hero", "level"),
        "health": f"{show('hero', 'health')} / {show('hero', 'max_health')}",
        "mana": f"{show('hero', 'mana')} / {show('hero', 'max_mana')}",
        "gold": show("player", "gold"),
        "last hits": f"{show('player', 'last_hits')} (denies {show('player', 'denies')})",
        "K/D/A": "/".join(show("player", key) for key in ("kills", "deaths", "assists")),
        "items": items or ("none" if get(snapshot, "items") else "unknown"),
    }


def minimap_heroes(snapshot: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(allies, enemies) with a hero marker in the minimap block."""
    own = TEAM_NUMBERS.get(get(snapshot, "player", "team_name"))
    allies: set[str] = set()
    enemies: set[str] = set()
    for marker in (get(snapshot, "minimap") or {}).values():
        name, image = marker.get("unitname"), marker.get("image")
        if not str(name).startswith("npc_dota_hero_"):
            continue
        # Public notes say the team of a plain circle cannot be trusted.
        if image == "minimap_plaincircle":
            continue
        other_team = (
            own is not None
            and marker.get("team") in TEAM_NUMBERS.values()
            and (marker["team"] != own)
        )
        if image == "minimap_enemyicon" or other_team:
            enemies.add(short(name, "npc_dota_hero_"))
        else:
            allies.add(short(name, "npc_dota_hero_"))
    return allies, enemies


def _without_charges(item: str | None) -> str | None:
    return item and item.split(" (")[0]


def item_changes(recording: LoadedRecording) -> list[str]:
    """Slots whose item changed. Charges alone would bury these in noise."""
    lines = []
    before: dict[str, Any] | None = None
    for snapshot in recording.live():
        if get(snapshot, "items") is None:
            continue
        if before is not None:
            old, new = held_items(before), held_items(snapshot)
            changed = [
                f"{slot}: {old.get(slot, 'empty')} -> {new.get(slot, 'empty')}"
                for slot in sorted(old.keys() | new.keys())
                if _without_charges(old.get(slot)) != _without_charges(new.get(slot))
            ]
            if changed:
                gold = [get(s, "player", "gold") for s in (before, snapshot)]
                clock = format_clock(get(snapshot, "map", "clock_time"))
                lines.append(f"{clock:>7}  gold {gold[0]} -> {gold[1]}  " + "; ".join(changed))
        before = snapshot
    return lines


def run_check(
    recording: LoadedRecording,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Ask the player to compare each paused moment with its screenshot."""
    moments = paused_moments(recording)
    say(f"\n{recording.name}: {len(moments)} paused moments. Find the screenshot by its clock.")
    answers = []
    for number, snapshot in enumerate(moments, 1):
        shown = describe(snapshot)
        if recording.minimap:
            shown[ENEMY_MARKERS] = ", ".join(sorted(minimap_heroes(snapshot)[1])) or "none"
        say(f"\nMoment {number} of {len(moments)}")
        for name, value in shown.items():
            say(f"  {name:<14}{value}")
        if recording.minimap:
            say("  (enemy markers: 'no' if one was NOT visible on your minimap)")
        answer = _choose(ask, "Same as your screenshot? [y]es, [n]o, [s]kip: ", "yns")
        wrong: list[str] = []
        if answer == "n":
            names = list(shown)
            say("  " + "  ".join(f"{i}={name}" for i, name in enumerate(names, 1)))
            while not wrong:
                typed = ask("Numbers of the lines that differ, such as 4 6: ").replace(",", " ")
                picked = [int(part) for part in typed.split() if part.isdecimal()]
                wrong = [names[i - 1] for i in picked if 1 <= i <= len(names)]
        if answer != "s":
            answers.append(
                {
                    "clock": shown["clock"],
                    "wrong": wrong,
                    "enemies_shown": shown.get(ENEMY_MARKERS, "none") != "none",
                }
            )
    roshan = _choose(ask, "\nDid Roshan die in this game? [y]es, [n]o, [s]kip: ", "yns")
    result = {
        "schema": 1,
        "moments": answers,
        "roshan_died": {"y": True, "n": False, "s": None}[roshan],
    }
    path = side_files(recording.path)[1]
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    matched = sum(not a["wrong"] for a in answers)
    say(f"\nSaved: {matched} of {len(answers)} compared moments match.")
    return result


def _choose(ask: Callable[[str], str], question: str, options: str) -> str:
    while True:
        answer = ask(question).strip().lower()[:1]
        if answer and answer in options:
            return answer
