"""Hero reference pack: how strong players use a hero, from many parsed matches.

What pros did is not proof of what was right. The pack gives typical ranges
(quartiles) and habits with their sample sizes. The review compares against them and
labels each comparison as assumed knowledge, never as a fact about the player's game.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median
from typing import Any

import yaml

from core.knowledge.pack import PatchPack, packs_root
from core.review.extract import HeroKeys

REFERENCE_SCHEMA = 1
# An item counts as part of the usual build when this share of games bought it.
COMMON_ITEM_SHARE = 0.25
# Fewer games than this and a number is shown as "small sample".
SMALL_SAMPLE = 15
IGNORED_ITEMS = {
    "tango",
    "flask",
    "clarity",
    "branches",
    "ward_observer",
    "ward_sentry",
    "tpscroll",
    "smoke_of_deceit",
    "dust",
    "enchanted_mango",
    "faerie_fire",
    "blood_grenade",
    "ward_dispenser",
    "recipe_bracer",
    "recipe_wraith_band",
    "recipe_null_talisman",
}


def hero_keys(slug: str, pack: PatchPack, *, root: Path | None = None) -> HeroKeys:
    hero = pack.hero(slug)
    if not isinstance(hero, dict) or "id" not in hero:
        raise ValueError(f"unknown hero {slug}")
    path = (root or packs_root()) / "heroes" / f"{slug}.yaml"
    notes = yaml.safe_load(path.read_text("utf-8")) if path.is_file() else {}
    review = (notes or {}).get("review") or {}
    key_items = list(review.get("key_items") or (notes or {}).get("core_items") or [])
    names = {item: pack.display_item(item) for item in key_items}
    immunity = review.get("immunity_item")
    if immunity:
        names[immunity] = pack.display_item(immunity)
    if review.get("ultimate"):
        names[review["ultimate"]] = str(review.get("ultimate_name") or review["ultimate"])
    return HeroKeys(
        hero_id=int(hero["id"]),
        slug=slug,
        ultimate=review.get("ultimate"),
        immunity_item=immunity,
        key_items=key_items,
        names=names,
    )


def quartiles(values: list[float]) -> dict[str, Any] | None:
    data = sorted(v for v in values if v is not None)
    if not data:
        return None

    def at(q: float) -> float:
        position = q * (len(data) - 1)
        low = int(position)
        high = min(low + 1, len(data) - 1)
        return round(data[low] + (data[high] - data[low]) * (position - low), 1)

    return {"p25": at(0.25), "median": at(0.5), "p75": at(0.75), "n": len(data)}


def _share(hits: int, total: int) -> dict[str, Any] | None:
    if total == 0:
        return None
    return {"share": round(hits / total, 3), "hits": hits, "n": total}


def build_reference(
    summaries: list[dict[str, Any]], keys: HeroKeys, *, source: str, patches: list[str]
) -> dict[str, Any]:
    games = len(summaries)
    bought: dict[str, list[int]] = {}
    for summary in summaries:
        for item, time in summary["first_purchases"].items():
            if item in IGNORED_ITEMS or time < 0:
                continue
            bought.setdefault(item, []).append(time)
    items = {
        item: {"bought_in": _share(len(times), games), "time": quartiles(times)}
        for item, times in sorted(bought.items())
        if games and len(times) / games >= COMMON_ITEM_SHARE
    }
    for item in keys.key_items:
        if item not in items and item in bought:
            items[item] = {
                "bought_in": _share(len(bought[item]), games),
                "time": quartiles(bought[item]),
            }

    fights = [f for s in summaries for f in s["fights"] if f["present"]]
    with_ult = [
        f for f in fights if f["ultimate_known_learned"] and not f["ultimate_maybe_on_cooldown"]
    ]
    immunity_ready = [
        f for f in fights if f["immunity_owned"] and not f["immunity_maybe_on_cooldown"]
    ]
    lost = [f for f in fights if f["result"] == "lost"]
    deaths_by_phase = {
        phase: quartiles([sum(1 for d in s["deaths"] if d["phase"] == phase) for s in summaries])
        for phase in ("early", "mid", "late")
    }
    return {
        "schema": REFERENCE_SCHEMA,
        "hero": keys.slug,
        "hero_id": keys.hero_id,
        "source": source,
        "patches": patches,
        "games": games,
        "match_ids": sorted(int(s["match_id"]) for s in summaries),
        "keys": {
            "ultimate": keys.ultimate,
            "immunity_item": keys.immunity_item,
            "key_items": keys.key_items,
        },
        "small_sample_below": SMALL_SAMPLE,
        "last_hits": {
            str(m): quartiles([s["last_hits"].get(m) for s in summaries]) for m in (10, 20)
        },
        "net_worth": {
            str(m): quartiles([s["net_worth"].get(m) for s in summaries]) for m in (10, 20, 30)
        },
        "items": items,
        "deaths_by_phase": deaths_by_phase,
        "fights": {
            "present_per_game": quartiles(
                [sum(1 for f in s["fights"] if f["present"]) for s in summaries]
            ),
            "ultimate_used": _share(sum(f["used_ultimate"] for f in with_ult), len(with_ult)),
            "immunity_used_when_ready": _share(
                sum(f["used_immunity"] for f in immunity_ready), len(immunity_ready)
            ),
            "died_in_lost_fight": _share(sum(f["died"] for f in lost), len(lost)),
            "died_after_two_allies": _share(
                sum(1 for f in fights if f["died"] and (f["allies_dead_before_me"] or 0) >= 2),
                sum(1 for f in fights if f["died"]),
            ),
        },
        "median_duration": median([s["duration"] for s in summaries]) if summaries else None,
    }


def reference_path(slug: str, *, root: Path | None = None) -> Path:
    return (root or packs_root()) / "reference" / f"{slug}.json"


def load_reference(slug: str, *, root: Path | None = None) -> dict[str, Any] | None:
    path = reference_path(slug, root=root)
    if not path.is_file():
        return None
    data = json.loads(path.read_text("utf-8"))
    if int(data.get("schema", 0)) != REFERENCE_SCHEMA:
        raise ValueError(f"reference pack {path} has schema {data.get('schema')}")
    return data


__all__ = [
    "REFERENCE_SCHEMA",
    "build_reference",
    "hero_keys",
    "load_reference",
    "quartiles",
    "reference_path",
]
