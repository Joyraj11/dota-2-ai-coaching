"""Hero guide: what this hero should be doing in this phase, and the next spike.

From packs/heroes/<slug>.yaml (phases, build_path, spikes) and, when present, the
reference timings in packs/reference/<slug>.json. Assumed knowledge, with its source.
Pure: same hero, time and items give the same guide.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.items.roles import load_hero_notes, load_hero_reference
from core.knowledge.pack import PatchPack, UnknownRecord
from core.phases import game_phase


def clock_text(seconds: float | int | None) -> str:
    if seconds is None:
        return "?"
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


def owned_items(state: dict[str, Any], pack: PatchPack) -> set[str]:
    """Owned item keys (without the item_ prefix), from the live inventory."""
    owned: set[str] = set()
    for entry in (state.get("items") or {}).values():
        if not isinstance(entry, dict) or entry.get("name") in (None, "empty"):
            continue
        found = pack.item(entry["name"])
        owned.add(str(entry["name"]).removeprefix("item_"))
        if not isinstance(found, UnknownRecord):
            owned.add(str(found["key"]))
    return owned


def _key(pack: PatchPack, name: str) -> str:
    found = pack.item(name)
    return name if isinstance(found, UnknownRecord) else str(found["key"])


def next_in_path(
    path: list[str], owned: set[str], pack: PatchPack, *, skip_boots: bool = True
) -> str | None:
    """The first item of the build path not yet owned. Any upgraded boots count as boots."""
    boots = {"power_treads", "phase_boots", "arcane_boots", "travel_boots", "boots"}
    for name in path:
        key = _key(pack, name)
        if key in owned:
            continue
        if skip_boots and key in boots and owned & boots:
            continue
        return key
    return None


def hero_guide(
    state: dict[str, Any], pack: PatchPack, *, root: Path | None = None
) -> dict[str, Any] | None:
    hero = pack.hero(state.get("hero_name") or state.get("hero_id"))
    if not isinstance(hero, dict):
        return None
    slug = str(hero.get("slug") or "")
    notes = load_hero_notes(slug, root=root)
    if not notes or not notes.get("phases"):
        return None
    game_time = state.get("clock_time")
    phase = game_phase(game_time)
    owned = owned_items(state, pack)
    reference = load_hero_reference(slug, root=root)
    path = [str(x) for x in notes.get("build_path") or notes.get("core_items") or []]
    next_item = next_in_path(path, owned, pack)
    spikes = [_key(pack, str(x)) for x in notes.get("spikes") or []]
    next_spike = next((s for s in spikes if s not in owned), None)
    source = "hero notes"

    def timing(key: str | None) -> dict[str, Any] | None:
        if not key or not reference:
            return None
        row = ((reference.get("items") or {}).get(key) or {}).get("time")
        if not row:
            return None
        return {
            "median": row["median"],
            "p25": row["p25"],
            "p75": row["p75"],
            "games": reference.get("games"),
            "source": reference.get("source"),
        }

    spike_text = None
    if next_spike:
        when = timing(next_spike)
        spike_text = pack.display_item(next_spike)
        if when:
            spike_text += f" (pros: about {clock_text(when['median'])})"
            source = "hero notes and reference pack"
    job = " ".join(str(notes["phases"].get(phase) or "").split())
    next_text = None
    if next_item:
        when = timing(next_item)
        next_text = pack.display_item(next_item)
        if when and isinstance(game_time, int):
            late = int(game_time - when["p75"])
            next_text += f", pros finish it about {clock_text(when['median'])}"
            if late > 0:
                next_text += f" (you are {clock_text(late)} past their usual range)"
    return {
        "hero": slug,
        "phase": phase,
        "job": job,
        "next_item": next_item,
        "next_item_text": next_text,
        "next_item_timing": timing(next_item),
        "next_spike": next_spike,
        "next_spike_text": spike_text,
        "next_spike_timing": timing(next_spike),
        "build_path": [_key(pack, p) for p in path],
        "source": source,
    }


__all__ = ["clock_text", "hero_guide", "next_in_path", "owned_items"]
