"""Read one player's game out of an OpenDota parsed match.

Replay-only data. Nothing here may reach core/decide (roadmap v3.1 section 9).
The same summary feeds the hero reference pack (many pro games) and the review of
the player's own game, so both are measured the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.phases import game_phase

SUMMARY_SCHEMA = 1
DOTA_TEAM_SIZE = 5
# A fight that starts this soon after a fight where the immunity item or the ultimate was
# used may find it still on cooldown. Without the replay parser that stays unknown.
COOLDOWN_GUARD = 120
# Deaths this many seconds before OpenDota's fight start still belong to the fight.
FIGHT_LEAD = 10


class MatchNotParsed(ValueError):
    """The match exists but OpenDota has not parsed its replay."""


class PlayerNotFound(ValueError):
    pass


@dataclass
class HeroKeys:
    """What the review needs to know about a hero, from packs/heroes/<slug>.yaml."""

    hero_id: int
    slug: str
    ultimate: str | None = None
    immunity_item: str | None = None
    key_items: list[str] = field(default_factory=list)
    names: dict[str, str] = field(default_factory=dict)


def is_parsed(match: dict[str, Any]) -> bool:
    return match.get("version") is not None and isinstance(match.get("teamfights"), list)


def is_radiant(player: dict[str, Any]) -> bool:
    if "isRadiant" in player:
        return bool(player["isRadiant"])
    return int(player.get("player_slot", 0)) < 128


def find_player(match: dict[str, Any], hero_id: int) -> tuple[int, dict[str, Any]]:
    for index, player in enumerate(match.get("players") or []):
        if int(player.get("hero_id") or 0) == int(hero_id):
            return index, player
    raise PlayerNotFound(f"hero {hero_id} is not in match {match.get('match_id')}")


def _at_minute(series: list[int] | None, minute: int) -> int | None:
    if not series or minute >= len(series):
        return None
    return int(series[minute])


def first_purchases(player: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in player.get("purchase_log") or []:
        key = str(row.get("key"))
        if key not in out:
            out[key] = int(row.get("time") or 0)
    return out


def _all_deaths(match: dict[str, Any]) -> list[dict[str, Any]]:
    """Every hero death in the match, with side and time, oldest first."""
    deaths = []
    for index, player in enumerate(match.get("players") or []):
        for row in player.get("deaths_log") or []:
            deaths.append(
                {
                    "time": int(row.get("time") or 0),
                    "index": index,
                    "hero_id": int(player.get("hero_id") or 0),
                    "radiant": is_radiant(player),
                    "killer": row.get("key"),
                }
            )
    deaths.sort(key=lambda d: (d["time"], d["index"]))
    return deaths


def fights_for(
    match: dict[str, Any], index: int, player: dict[str, Any], keys: HeroKeys
) -> list[dict[str, Any]]:
    """Each team fight from the player's side, with what they used and how it went."""
    radiant = is_radiant(player)
    players = match.get("players") or []
    sides = [is_radiant(p) for p in players]
    bought = first_purchases(player)
    immunity_at = bought.get(keys.immunity_item) if keys.immunity_item else None
    deaths = _all_deaths(match)
    out: list[dict[str, Any]] = []
    first_ult: int | None = None
    last_immunity_use: int | None = None
    last_ult_use: int | None = None
    for number, fight in enumerate(match.get("teamfights") or []):
        start, end = int(fight.get("start") or 0), int(fight.get("end") or 0)
        rows = fight.get("players") or []
        if index >= len(rows):
            continue
        mine = rows[index]
        ours = sum(
            int(r.get("deaths") or 0) for r, s in zip(rows, sides, strict=False) if s == radiant
        )
        theirs = sum(
            int(r.get("deaths") or 0) for r, s in zip(rows, sides, strict=False) if s != radiant
        )
        abilities = mine.get("ability_uses") or {}
        items = mine.get("item_uses") or {}
        used_ult = bool(keys.ultimate and abilities.get(keys.ultimate))
        used_immunity = bool(keys.immunity_item and items.get(keys.immunity_item))
        present = bool(
            int(mine.get("damage") or 0) > 0
            or int(mine.get("deaths") or 0) > 0
            or abilities
            or mine.get("killed")
        )
        owned = immunity_at is not None and immunity_at < start
        maybe_cooldown = (
            last_immunity_use is not None and start - last_immunity_use < COOLDOWN_GUARD
        )
        in_fight = [d for d in deaths if start - FIGHT_LEAD <= d["time"] <= end + 1]
        my_deaths = [d for d in in_fight if d["index"] == index]
        ally_before: int | None = None
        if my_deaths:
            # The last death in the fight: was the fight already lost when it came?
            last = my_deaths[-1]["time"]
            ally_before = sum(
                1
                for d in in_fight
                if d["radiant"] == radiant and d["index"] != index and d["time"] < last
            )
        out.append(
            {
                "number": number + 1,
                "start": start,
                "end": end,
                "phase": game_phase(start),
                "present": present,
                "our_deaths": ours,
                "their_deaths": theirs,
                "result": "won" if theirs > ours else "lost" if ours > theirs else "even",
                "died": bool(my_deaths) or int(mine.get("deaths") or 0) > 0,
                "died_at": my_deaths[-1]["time"] if my_deaths else None,
                "allies_dead_before_me": ally_before,
                "damage": int(mine.get("damage") or 0),
                "killed": sorted((mine.get("killed") or {}).keys()),
                "used_ultimate": used_ult,
                "ultimate_known_learned": first_ult is not None and first_ult < start,
                "ultimate_maybe_on_cooldown": last_ult_use is not None
                and start - last_ult_use < COOLDOWN_GUARD,
                "immunity_owned": owned,
                "used_immunity": used_immunity,
                "immunity_maybe_on_cooldown": maybe_cooldown,
                "buybacks": int(mine.get("buybacks") or 0),
                "gold_delta": int(mine.get("gold_delta") or 0),
            }
        )
        if used_ult and first_ult is None:
            first_ult = start
        if used_ult:
            last_ult_use = end
        if used_immunity:
            last_immunity_use = end
    return out


def player_summary(match: dict[str, Any], keys: HeroKeys) -> dict[str, Any]:
    if not is_parsed(match):
        raise MatchNotParsed(f"match {match.get('match_id')} has no parsed replay data")
    index, player = find_player(match, keys.hero_id)
    radiant = is_radiant(player)
    radiant_win = match.get("radiant_win")
    won = None if radiant_win is None else bool(radiant_win) == radiant
    deaths = [
        {
            "time": int(row.get("time") or 0),
            "phase": game_phase(int(row.get("time") or 0)),
            "killer": row.get("key"),
        }
        for row in player.get("deaths_log") or []
    ]
    buybacks = [int(row.get("time") or 0) for row in player.get("buyback_log") or []]
    return {
        "schema": SUMMARY_SCHEMA,
        "match_id": match.get("match_id"),
        "patch": match.get("patch"),
        "duration": int(match.get("duration") or 0),
        "hero_id": keys.hero_id,
        "hero": keys.slug,
        "radiant": radiant,
        "won": won,
        "lane_role": player.get("lane_role"),
        "lane_efficiency_pct": player.get("lane_efficiency_pct"),
        "last_hits": {m: _at_minute(player.get("lh_t"), m) for m in (10, 20, 30)},
        "net_worth": {
            m: _at_minute(player.get("networth_t") or player.get("gold_t"), m) for m in (10, 20, 30)
        },
        "first_purchases": first_purchases(player),
        "deaths": deaths,
        "buybacks": buybacks,
        "fights": fights_for(match, index, player, keys),
        "teamfight_participation": player.get("teamfight_participation"),
        "damage_targets": _damage_targets(player),
    }


def _damage_targets(player: dict[str, Any]) -> dict[str, int]:
    """Whole-match hero damage by target. Per-fight targets need the replay parser."""
    totals: dict[str, int] = {}
    for per_target in (player.get("damage_targets") or {}).values():
        for target, amount in (per_target or {}).items():
            totals[target] = totals.get(target, 0) + int(amount or 0)
    return dict(sorted(totals.items(), key=lambda kv: -kv[1]))


__all__ = [
    "DOTA_TEAM_SIZE",
    "HeroKeys",
    "MatchNotParsed",
    "PlayerNotFound",
    "find_player",
    "first_purchases",
    "fights_for",
    "is_parsed",
    "player_summary",
]
