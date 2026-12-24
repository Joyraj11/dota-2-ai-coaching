"""Load versioned patch packs. Unknown IDs stay unknown and never crash."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

PATCH_PACK_SCHEMA = 1
ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def packs_root() -> Path:
    """The packs folder. Cached: it is looked up on every item and hero lookup."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "packs"
        if candidate.is_dir():
            return candidate
    return ROOT / "packs"


@dataclass(frozen=True)
class UnknownRecord:
    kind: str
    query: str
    display: str = "unknown"
    unknown: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "query": self.query,
            "display": self.display,
            "unknown": True,
            "localized_name": "unknown",
        }


class PatchPack:
    def __init__(self, data: dict[str, Any], path: Path | None = None) -> None:
        self.data = data
        self.path = path
        self.schema = int(data.get("schema", 0))
        self.patch = str(data.get("patch", ""))
        self.heroes: dict[str, Any] = dict(data.get("heroes") or {})
        self.items: dict[str, Any] = dict(data.get("items") or {})
        self.abilities: dict[str, Any] = dict(data.get("abilities") or {})
        self.hero_tags: dict[str, Any] = dict(data.get("hero_tags") or {})
        self.item_tags: dict[str, Any] = dict(data.get("item_tags") or {})
        self.timings: dict[str, Any] = dict(data.get("timings") or {})
        self._heroes_by_id = {int(h["id"]): h for h in self.heroes.values() if "id" in h}
        self._items_by_id = {
            int(i["id"]): i for i in self.items.values() if i.get("id") is not None
        }
        self._hero_alias = {}
        for hero in self.heroes.values():
            self._hero_alias[hero["name"]] = hero
            self._hero_alias[hero["slug"]] = hero
            self._hero_alias[str(hero["id"])] = hero
            self._hero_alias[hero["localized_name"].lower()] = hero
        self._item_alias = {}
        for item in self.items.values():
            self._item_alias[item["name"]] = item
            self._item_alias[item["key"]] = item
            if item.get("id") is not None:
                self._item_alias[str(item["id"])] = item
            self._item_alias[item["localized_name"].lower()] = item

    def hero(self, query: str | int | None) -> dict[str, Any] | UnknownRecord:
        if query is None or query == "":
            return UnknownRecord("hero", "")
        if isinstance(query, int):
            found = self._heroes_by_id.get(query)
            return found if found else UnknownRecord("hero", str(query))
        text = str(query)
        found = self._hero_alias.get(text) or self._hero_alias.get(text.lower())
        if found:
            return found
        if text.startswith("npc_dota_hero_"):
            return UnknownRecord("hero", text)
        found = self._hero_alias.get(f"npc_dota_hero_{text}")
        return found if found else UnknownRecord("hero", text)

    def item(self, query: str | int | None) -> dict[str, Any] | UnknownRecord:
        if query is None or query in {"", "empty"}:
            return UnknownRecord("item", "" if query is None else str(query))
        if isinstance(query, int):
            found = self._items_by_id.get(query)
            return found if found else UnknownRecord("item", str(query))
        text = str(query)
        found = (
            self._item_alias.get(text)
            or self._item_alias.get(text.lower())
            or self._item_alias.get(text.removeprefix("item_"))
        )
        return found if found else UnknownRecord("item", text)

    def ability(self, query: str | None) -> dict[str, Any] | UnknownRecord:
        if not query:
            return UnknownRecord("ability", "")
        found = self.abilities.get(query)
        return found if found else UnknownRecord("ability", query)

    def display_hero(self, query: str | int | None) -> str:
        found = self.hero(query)
        if isinstance(found, UnknownRecord):
            return "unknown"
        return str(found["localized_name"])

    def display_item(self, query: str | int | None) -> str:
        found = self.item(query)
        if isinstance(found, UnknownRecord):
            return "unknown"
        return str(found["localized_name"])

    def to_dict(self) -> dict[str, Any]:
        return self.data


def load_pack(patch: str = "7.42a", *, root: Path | None = None) -> PatchPack:
    folder = (root or packs_root()) / "patch" / patch
    path = folder / "pack.json"
    data = json.loads(path.read_text("utf-8"))
    if int(data.get("schema", 0)) != PATCH_PACK_SCHEMA:
        raise ValueError(f"incompatible patch pack schema in {path}")
    return PatchPack(data, path)


def load_packs(*patches: str, root: Path | None = None) -> dict[str, PatchPack]:
    names = patches or ("7.42a",)
    return {name: load_pack(name, root=root) for name in names}
