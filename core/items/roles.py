"""Role packs, hero notes, and guessed roles for all ten heroes.

Guessed roles are assumed. Only a correction the player saved is entered.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from core.knowledge.pack import PatchPack, UnknownRecord, packs_root
from core.state.models import ASSUMED, ENTERED

_ROLE_CACHE: dict[tuple[str, int], dict] = {}
_NOTE_CACHE: dict[tuple[str, str], dict | None] = {}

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

# Typical position from Valve role tags. First match wins, then slot is a lane hint.
ROLE_PRIORITY = (
    ("Carry", 1),
    ("Support", 5),
    ("Nuker", 2),
    ("Initiator", 3),
    ("Durable", 3),
    ("Disabler", 4),
    ("Escape", 2),
    ("Pusher", 3),
    ("Jungler", 1),
)

LANE_HINT = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}


def load_role_pack(role: int, *, root: Path | None = None) -> dict[str, Any]:
    folder = root or packs_root()
    key = (str(folder), int(role))
    cached = _ROLE_CACHE.get(key)
    if cached is not None:
        return cached
    path = folder / "roles" / f"pos{int(role)}.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    if not isinstance(data, dict) or int(data.get("role", 0)) != int(role):
        raise ValueError(f"invalid role pack {path}")
    _ROLE_CACHE[key] = data
    return data


def load_all_role_packs(*, root: Path | None = None) -> dict[int, dict[str, Any]]:
    return {role: load_role_pack(role, root=root) for role in range(1, 6)}


def load_hero_notes(slug: str, *, root: Path | None = None) -> dict[str, Any] | None:
    folder = root or packs_root()
    key = (str(folder), slug)
    if key in _NOTE_CACHE:
        return _NOTE_CACHE[key]
    path = folder / "heroes" / f"{slug}.yaml"
    if not path.is_file():
        _NOTE_CACHE[key] = None
        return None
    data = yaml.safe_load(path.read_text("utf-8"))
    notes = data if isinstance(data, dict) else None
    _NOTE_CACHE[key] = notes
    return notes


_REFERENCE_CACHE: dict[tuple[str, str], dict[str, Any] | None] = {}


def load_hero_reference(slug: str, *, root: Path | None = None) -> dict[str, Any] | None:
    """packs/reference/<slug>.json: item timings from strong players' games, if built."""
    folder = root or packs_root()
    key = (str(folder), slug)
    if key not in _REFERENCE_CACHE:
        path = folder / "reference" / f"{slug}.json"
        _REFERENCE_CACHE[key] = json.loads(path.read_text("utf-8")) if path.is_file() else None
    return _REFERENCE_CACHE[key]


def typical_role(hero: dict[str, Any] | UnknownRecord | None, slot: str | None = None) -> int:
    if not isinstance(hero, dict):
        return _lane_from_slot(slot) or 1
    notes_role = None
    slug = hero.get("slug")
    if slug:
        notes = load_hero_notes(str(slug))
        if notes and notes.get("role"):
            notes_role = int(notes["role"])
    if notes_role:
        return notes_role
    tags = list(hero.get("roles") or [])
    for tag, role in ROLE_PRIORITY:
        if tag in tags:
            hinted = _lane_from_slot(slot)
            # Carry on a support slot is still more likely a carry than a hard support
            # unless the hero has no Carry tag. Slot is only a hint.
            if hinted and tag == "Carry" and hinted >= 4 and "Support" in tags:
                return hinted
            return role
    return _lane_from_slot(slot) or 2


def _lane_from_slot(slot: str | None) -> int | None:
    if not slot or "_" not in slot:
        return None
    try:
        number = int(slot.rsplit("_", 1)[1])
    except ValueError:
        return None
    return LANE_HINT.get(number)


def assign_roles(
    heroes: dict[str, str],
    pack: PatchPack,
    *,
    entered_roles: dict[str, int] | None = None,
    own_slot: str | None = None,
    own_role: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Guess a unique role per team. Entered roles stay entered; the rest are assumed.

    The player's own role is never guessed. It comes only from the Role choice.
    """
    entered = dict(entered_roles or {})
    # The Role choice always wins for the player's own slot. A stored guess cannot override it.
    if own_slot and own_role in {1, 2, 3, 4, 5}:
        entered[own_slot] = int(own_role)
    result: dict[str, dict[str, Any]] = {}
    for side in ("radiant", "dire"):
        side_slots = [slot for slot in SLOTS if slot.startswith(side)]
        taken: set[int] = set()
        pending: list[str] = []
        for slot in side_slots:
            if slot == own_slot:
                if own_role in {1, 2, 3, 4, 5}:
                    result[slot] = {
                        "role": int(own_role),
                        "kind": ENTERED,
                        "source": "role_choice",
                        "guess": False,
                    }
                    taken.add(int(own_role))
                else:
                    result[slot] = {
                        "role": None,
                        "kind": ASSUMED,
                        "source": "role_choice",
                        "guess": False,
                    }
                continue
            if slot in entered and entered[slot] in {1, 2, 3, 4, 5}:
                result[slot] = {
                    "role": int(entered[slot]),
                    "kind": ENTERED,
                    "source": "confirm",
                    "guess": False,
                }
                taken.add(int(entered[slot]))
            else:
                pending.append(slot)
        remaining = [role for role in range(1, 6) if role not in taken]
        scored: list[tuple[float, str, int]] = []
        for slot in pending:
            hero_name = heroes.get(slot)
            hero = pack.hero(hero_name) if hero_name else None
            preferred = typical_role(hero if isinstance(hero, dict) else None, slot)
            for role in remaining:
                score = 3.0 if role == preferred else 0.0
                lane = _lane_from_slot(slot)
                if lane == role:
                    score += 1.0
                if isinstance(hero, dict):
                    tags = set(hero.get("roles") or [])
                    if role == 1 and "Carry" in tags:
                        score += 2.0
                    if role == 5 and "Support" in tags:
                        score += 2.0
                    if role == 2 and "Nuker" in tags:
                        score += 1.0
                    if role == 3 and ({"Durable", "Initiator"} & tags):
                        score += 1.0
                scored.append((score, slot, role))
        scored.sort(key=lambda row: (-row[0], row[1], row[2]))
        used_slots: set[str] = set()
        used_roles: set[int] = set()
        for _score, slot, role in scored:
            if slot in used_slots or role in used_roles:
                continue
            used_slots.add(slot)
            used_roles.add(role)
            result[slot] = {
                "role": role,
                "kind": ASSUMED,
                "source": "hero_and_lane",
                "guess": True,
            }
        leftover_roles = [role for role in remaining if role not in used_roles]
        for slot in pending:
            if slot in result:
                continue
            role = leftover_roles.pop(0) if leftover_roles else (_lane_from_slot(slot) or 1)
            result[slot] = {
                "role": role,
                "kind": ASSUMED,
                "source": "hero_and_lane",
                "guess": True,
            }
    return result
