"""Load the draft pack and the reviewed composition profiles."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from core.knowledge.pack import packs_root

DRAFT_PACK_SCHEMA = 1
COMPOSITION_TAGS = (
    "initiation",
    "catch",
    "save",
    "wave_clear",
    "push",
    "sustain",
    "teamfight",
    "pickoff",
    "split_push",
    "global",
    "frontline",
    "anti_heal",
    "break",
    "silence",
    "dispel",
    "illusions",
    "summons",
    "burst_magic",
    "burst_physical",
    "channelled",
)
SCALINGS = ("early", "mid", "late")


class DraftPack:
    def __init__(
        self,
        data: dict[str, Any],
        profiles: dict[str, Any],
        *,
        path: Path | None = None,
    ) -> None:
        self.data = data
        self.path = path
        self.schema = int(data.get("schema", 0))
        self.patch = str(data.get("patch", ""))
        self.source: dict[str, Any] = dict(data.get("source") or {})
        self.source_id = str(self.source.get("id") or f"draft_guide@{self.patch}")
        self.heroes: dict[str, Any] = dict(data.get("heroes") or {})
        self.checks: list[dict[str, Any]] = list(data.get("checks") or [])
        self.aliases: dict[str, str] = dict(data.get("aliases") or {})
        self.profiles_status = str(profiles.get("status") or "missing")
        self.profiles: dict[str, Any] = dict(profiles.get("heroes") or {})

    @property
    def profiles_reviewed(self) -> bool:
        return self.profiles_status == "reviewed"

    def entry(self, hero: str | None) -> dict[str, Any] | None:
        if not hero:
            return None
        return self.heroes.get(hero)

    def tags(self, hero: str | None) -> dict[str, int]:
        row = self.profiles.get(hero or "") or {}
        tags = row.get("tags") or {}
        return {str(k): int(v) for k, v in tags.items() if k in COMPOSITION_TAGS}

    def scaling(self, hero: str | None) -> str | None:
        row = self.profiles.get(hero or "") or {}
        value = row.get("scaling")
        return value if value in SCALINGS else None

    def _listed(self, hero: str | None, field: str) -> list[dict[str, Any]]:
        entry = self.entry(hero) or {}
        return [row for row in entry.get(field) or [] if isinstance(row, dict)]

    def good_with(self, hero: str | None) -> list[dict[str, Any]]:
        return self._listed(hero, "good_with")

    def good_against(self, hero: str | None) -> list[dict[str, Any]]:
        return self._listed(hero, "good_against")

    def bad_against(self, hero: str | None) -> list[dict[str, Any]]:
        return self._listed(hero, "bad_against")

    def matchup(self, ours: str, theirs: str) -> dict[str, Any] | None:
        """Our hero against theirs, from either side of the guide.

        If the guide says both favourable and unfavourable, the matchup is mixed. It is
        kept as mixed and carries no reason, so plans never cite it either way.
        """
        found = self._matchup_rows(ours, theirs)
        results = {row["result"] for row in found}
        if len(results) > 1:
            return {"result": "mixed", "reason": None, "from": None}
        return found[0] if found else None

    def _matchup_rows(self, ours: str, theirs: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        lookups = (
            (self.good_against(ours), theirs, "favourable", ours),
            (self.bad_against(theirs), ours, "favourable", theirs),
            (self.bad_against(ours), theirs, "unfavourable", ours),
            (self.good_against(theirs), ours, "unfavourable", theirs),
        )
        for listed, target, result, source in lookups:
            for row in listed:
                if row["hero"] == target:
                    rows.append({"result": result, "reason": row.get("reason"), "from": source})
        return rows

    def synergy(self, first: str, second: str) -> dict[str, Any] | None:
        for row in self.good_with(first):
            if row["hero"] == second:
                return {"reason": row.get("reason"), "from": first}
        for row in self.good_with(second):
            if row["hero"] == first:
                return {"reason": row.get("reason"), "from": second}
        return None

    def weaknesses_text(self, hero: str | None) -> str:
        entry = self.entry(hero) or {}
        parts = [str(entry.get("weaknesses") or "")]
        parts += [str(row.get("reason") or "") for row in self.bad_against(hero)]
        return " ".join(parts).lower()


def _read_profiles(folder: Path) -> dict[str, Any]:
    for name in ("profiles.yaml", "profiles.proposed.yaml"):
        path = folder / name
        if path.is_file():
            data = yaml.safe_load(path.read_text("utf-8"))
            if isinstance(data, dict):
                if name == "profiles.proposed.yaml":
                    data = {**data, "status": "proposed"}
                return data
    return {"status": "missing", "heroes": {}}


def load_draft_pack(patch: str = "7.42a", *, root: Path | None = None) -> DraftPack:
    folder = (root or packs_root()) / "draft" / patch
    path = folder / "draft.json"
    data = json.loads(path.read_text("utf-8"))
    if int(data.get("schema", 0)) != DRAFT_PACK_SCHEMA:
        raise ValueError(f"incompatible draft pack schema in {path}")
    return DraftPack(data, _read_profiles(folder), path=path)


@lru_cache(maxsize=4)
def cached_draft_pack(patch: str = "7.42a") -> DraftPack | None:
    """Shared copy for the live path. None if the pack is missing: plans degrade."""
    try:
        return load_draft_pack(patch)
    except (OSError, ValueError):
        return None
