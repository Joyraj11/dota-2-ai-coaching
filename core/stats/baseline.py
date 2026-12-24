"""Hero item baselines from OpenDota item popularity by game phase.

The public endpoint is professional-game counts, not pub rates, and it is not
split by patch or role. The coach pack patch is recorded beside the fetch.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core.knowledge.pack import PatchPack, UnknownRecord, packs_root
from core.stats.client import OpenDotaClient, OpenDotaError

SOURCE = "https://api.opendota.com/api/heroes/{hero_id}/itemPopularity"
SOURCE_PAGE = "https://www.opendota.com/heroes/{hero_id}/items"
REFRESH_SECONDS = 24 * 60 * 60
PHASE_KEYS = {
    "start": "start_game_items",
    "early": "early_game_items",
    "mid": "mid_game_items",
    "late": "late_game_items",
}
# Blink and Bottle are finished buys even though Blink later upgrades.
FINISHED_BASICS = {
    "blink",
    "bottle",
    "boots",
    "aghanims_shard",
    "gem",
    "rapier",
    "dust",
    "ward_observer",
    "ward_sentry",
    "smoke_of_deceit",
    "tpscroll",
    "tome_of_knowledge",
}
LIMITS = (
    "OpenDota item popularity is counted from professional games.",
    "The endpoint has no patch or role filter. A patch query is ignored.",
    "Counts are purchases, not win rates, and the reply has no match sample size.",
    "Finished items and components are mixed in the same phase lists.",
    "OpenDota's latest named patch may lag the coach pack, which is 7.42a.",
)


def api_path(hero_id: int) -> str:
    return f"/heroes/{int(hero_id)}/itemPopularity"


def opendota_phase(clock: int | None) -> str:
    if clock is None:
        return "mid"
    if clock < 0:
        return "start"
    if clock < 600:
        return "early"
    if clock < 1500:
        return "mid"
    return "late"


def bundled_path(*, root: Path | None = None) -> Path:
    return (root or packs_root()) / "baselines" / "opendota-item-popularity.json"


def load_bundled(*, root: Path | None = None) -> dict[str, Any]:
    path = bundled_path(root=root)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text("utf-8"))
    return data if isinstance(data, dict) else {}


class BaselineStore:
    """Fetch, cache and refresh one hero's OpenDota item popularity."""

    def __init__(
        self,
        cache_dir: Path,
        client: OpenDotaClient | None = None,
        *,
        bundled: dict[str, Any] | None = None,
        ttl: float = REFRESH_SECONDS,
        clock: Callable[[], float] | None = None,
        live: bool = True,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.client = client or OpenDotaClient(cache_dir / "http")
        self.bundled = bundled if bundled is not None else load_bundled()
        self.ttl = ttl
        self.clock = clock or self.client.clock
        self.live = live

    def for_hero(
        self,
        hero_query: str | int | None,
        pack: PatchPack,
        *,
        patch: str | None = None,
    ) -> dict[str, Any] | None:
        hero = pack.hero(hero_query)
        if not isinstance(hero, dict) or hero.get("id") is None:
            return None
        hero_id = int(hero["id"])
        patch_name = patch or pack.patch
        record = self._fresh_cache(hero_id)
        if record is None and self.live:
            record = self._fetch(hero_id, patch_name)
        if record is None:
            record = self._stale_cache(hero_id)
        if record is None:
            record = self._from_bundle(hero_id, patch_name)
        if record is None:
            return None
        return normalise(record, pack, hero=hero, patch=patch_name)

    def _cache_file(self, hero_id: int) -> Path:
        return self.cache_dir / f"hero_{int(hero_id)}_item_popularity.json"

    def _read_record(self, hero_id: int) -> dict[str, Any] | None:
        path = self._cache_file(hero_id)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) and isinstance(data.get("payload"), dict) else None

    def _fresh_cache(self, hero_id: int) -> dict[str, Any] | None:
        record = self._read_record(hero_id)
        if record is None:
            return None
        fetched = record.get("fetched_at")
        if not isinstance(fetched, (int, float)):
            return None
        if (self.clock() - float(fetched)) > self.ttl:
            return None
        return record

    def _stale_cache(self, hero_id: int) -> dict[str, Any] | None:
        record = self._read_record(hero_id)
        if record is None:
            return None
        stale = dict(record)
        stale["stale"] = True
        return stale

    def _fetch(self, hero_id: int, patch: str) -> dict[str, Any] | None:
        path = api_path(hero_id)
        stale = self._read_record(hero_id) is not None
        try:
            payload = self.client.get(path, max_age=self.ttl, force=stale)
        except (OpenDotaError, OSError, TimeoutError):
            return None
        if not _looks_like_popularity(payload):
            return None
        record = {
            "hero_id": hero_id,
            "source": SOURCE.format(hero_id=hero_id),
            "page": SOURCE_PAGE.format(hero_id=hero_id),
            "patch": patch,
            "fetched_at": self.clock(),
            "origin": "live",
            "payload": payload,
            "limits": list(LIMITS),
        }
        self._cache_file(hero_id).write_text(json.dumps(record), "utf-8")
        return record

    def _from_bundle(self, hero_id: int, patch: str) -> dict[str, Any] | None:
        heroes = self.bundled.get("heroes") if isinstance(self.bundled, dict) else None
        if not isinstance(heroes, dict):
            return None
        payload = heroes.get(str(hero_id))
        if not _looks_like_popularity(payload):
            return None
        return {
            "hero_id": hero_id,
            "source": self.bundled.get("source") or SOURCE.format(hero_id=hero_id),
            "page": SOURCE_PAGE.format(hero_id=hero_id),
            "patch": self.bundled.get("patch") or patch,
            "fetched_at": self.bundled.get("fetched_at"),
            "origin": "bundled",
            "payload": payload,
            "limits": list(self.bundled.get("limits") or LIMITS),
            "stale": True,
        }


def normalise(
    record: dict[str, Any],
    pack: PatchPack,
    *,
    hero: dict[str, Any],
    patch: str,
) -> dict[str, Any]:
    payload = record.get("payload") or {}
    phases: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    for phase, key in PHASE_KEYS.items():
        counts_raw = payload.get(key) or {}
        counts: dict[str, int] = {}
        by_key: dict[str, int] = {}
        if isinstance(counts_raw, dict):
            for item_id, count in counts_raw.items():
                try:
                    n = int(count)
                except (TypeError, ValueError):
                    continue
                if n <= 0:
                    continue
                item = pack.item(int(item_id) if str(item_id).isdigit() else item_id)
                counts[str(item_id)] = n
                if isinstance(item, UnknownRecord):
                    continue
                by_key[str(item["key"])] = by_key.get(str(item["key"]), 0) + n
                seen.add(str(item["key"]))
        total = sum(counts.values())
        phases[phase] = {
            "counts": counts,
            "by_key": by_key,
            "total": total,
            "finished": _finished_rank(by_key, pack),
        }
    return {
        "hero_id": int(hero["id"]),
        "hero": hero.get("localized_name") or hero.get("name"),
        "slug": hero.get("slug"),
        "source": record.get("source") or SOURCE.format(hero_id=hero["id"]),
        "page": record.get("page") or SOURCE_PAGE.format(hero_id=hero["id"]),
        "patch": record.get("patch") or patch,
        "fetched_at": record.get("fetched_at"),
        "origin": record.get("origin") or "live",
        "stale": bool(record.get("stale")),
        "limits": list(record.get("limits") or LIMITS),
        "phases": phases,
        "seen_keys": sorted(seen),
        "sample": sum(int((phases[name] or {}).get("total") or 0) for name in phases),
    }


def phase_count(baseline: dict[str, Any] | None, item_key: str, phase: str) -> int:
    if not baseline:
        return 0
    row = (baseline.get("phases") or {}).get(phase) or {}
    return int((row.get("by_key") or {}).get(item_key, 0) or 0)


def hero_bought(baseline: dict[str, Any] | None, item_key: str) -> bool:
    if not baseline:
        return False
    return item_key in set(baseline.get("seen_keys") or [])


def usual_finished(
    baseline: dict[str, Any] | None,
    phase: str,
    owned: set[str],
) -> str | None:
    if not baseline:
        return None
    row = (baseline.get("phases") or {}).get(phase) or {}
    for key in row.get("finished") or []:
        if key not in owned and f"item_{key}" not in owned:
            return str(key)
    return None


def baseline_fit(
    item: dict[str, Any],
    baseline: dict[str, Any] | None,
    phase: str,
    pack: PatchPack,
) -> float:
    if not baseline:
        return 0.0
    key = str(item.get("key") or "")
    count = phase_count(baseline, key, phase)
    row = (baseline.get("phases") or {}).get(phase) or {}
    finished = list(row.get("finished") or [])
    top = 0
    if finished:
        top = phase_count(baseline, str(finished[0]), phase)
    if top <= 0:
        top = max((phase_count(baseline, str(entry), phase) for entry in finished), default=0)
    if count > 0 and top > 0 and (item.get("created") or not item.get("components")):
        return max(0.0, min(1.0, count / top))
    if count > 0 and top > 0:
        # Components still show the hero is building something, but finished items lead.
        return max(0.0, min(0.55, 0.55 * count / max(top, count)))
    if _component_of_usual(item, baseline, phase, pack):
        return 0.4
    if hero_bought(baseline, key):
        return 0.18
    return 0.0


def _finished_rank(by_key: dict[str, int], pack: PatchPack) -> list[str]:
    ranked: list[tuple[int, str]] = []
    for key, count in by_key.items():
        item = pack.item(key)
        if isinstance(item, UnknownRecord):
            continue
        if item.get("neutral"):
            continue
        if not item.get("created") and str(item.get("key") or "") not in FINISHED_BASICS:
            continue
        if str(item.get("key") or "").startswith("recipe"):
            continue
        ranked.append((int(count), str(item["key"])))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    return [key for _count, key in ranked]


def _component_of_usual(
    item: dict[str, Any],
    baseline: dict[str, Any],
    phase: str,
    pack: PatchPack,
) -> bool:
    key = str(item.get("key") or "")
    row = (baseline.get("phases") or {}).get(phase) or {}
    for finished_key in (row.get("finished") or [])[:4]:
        finished = pack.item(finished_key)
        if isinstance(finished, UnknownRecord):
            continue
        parts = finished.get("components") or []
        if key in parts:
            return True
    return False


def _looks_like_popularity(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    return all(isinstance(payload.get(key), dict) for key in PHASE_KEYS.values())
