"""Hand-written GSI messages (F-SYN). Shaped after public notes, not a real client."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from capture_kit.fairplay import FairPlayFilter
from capture_kit.policy import load_policy
from capture_kit.recorder import MatchRecorder

STEAM_ID = "76561198012345678"
ACCOUNT_ID = "52079950"
PLAYER_NAME = "Joy Of Dota"
MATCH_ID = "8893000272"
SECRETS = (STEAM_ID, ACCOUNT_ID, PLAYER_NAME, MATCH_ID)


def item(name: str = "empty", **extra: Any) -> dict[str, Any]:
    return {"name": name} if name == "empty" else {"name": name, "purchaser": 0, **extra}


def buildings(team: str) -> dict[str, Any]:
    side = {"radiant": "good", "dire": "bad"}[team]
    return {
        f"dota_{side}guys_tower1_top": {"health": 1800, "max_health": 1800},
        f"{side}_rax_melee_mid": {"health": 2200, "max_health": 2200},
    }


def message(
    clock: int = 60,
    *,
    team: str = "radiant",
    hero: str = "sven",
    match_id: str = "0",
    paused: bool = False,
    gold: int = 600,
    slots: dict[str, str] | None = None,
) -> dict[str, Any]:
    items = {f"slot{i}": item() for i in range(9)}
    items |= {f"stash{i}": item() for i in range(6)}
    items |= {"teleport0": item("item_tpscroll", charges=1), "neutral0": item()}
    items |= {slot: item(f"item_{name}") for slot, name in (slots or {}).items()}
    return {
        "provider": {"name": "Dota 2", "appid": 570, "version": 47, "timestamp": 1766450000},
        "map": {
            "name": "start",
            "matchid": match_id,
            "game_time": clock + 90,
            "clock_time": clock,
            "daytime": True,
            "nightstalker_night": False,
            "game_state": "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS",
            "paused": paused,
            "win_team": "none",
            "customgamename": f"C:\\Users\\{PLAYER_NAME}\\dota_addons\\hero_demo",
            "ward_purchase_cooldown": 0,
        },
        "player": {
            "steamid": STEAM_ID,
            "accountid": ACCOUNT_ID,
            "name": PLAYER_NAME,
            "activity": "playing",
            "kills": 1,
            "deaths": 2,
            "assists": 3,
            "last_hits": 40,
            "denies": 4,
            "kill_streak": 0,
            "kill_list": {"victimid_5": 1},
            "team_name": team,
            "team_slot": 0,
            "gold": gold,
            "gold_reliable": 100,
            "gold_unreliable": gold - 100,
            "gpm": 400,
            "xpm": 450,
        },
        "hero": {
            "id": 18,
            "name": f"npc_dota_hero_{hero}",
            "xpos": -1200,
            "ypos": 300,
            "level": 5,
            "alive": True,
            "respawn_seconds": 0,
            "buyback_cost": 300,
            "buyback_cooldown": 0,
            "health": 700,
            "max_health": 900,
            "mana": 200,
            "max_mana": 300,
            **dict.fromkeys(
                ("silenced", "stunned", "disarmed", "magicimmune", "hexed", "muted", "break"),
                False,
            ),
            "talent_1": False,
        },
        "abilities": {
            "ability0": {
                "name": f"{hero}_storm_bolt",
                "level": 2,
                "can_cast": True,
                "passive": False,
                "ability_active": True,
                "cooldown": 0,
                "ultimate": False,
            }
        },
        "items": items,
        "buildings": {team: buildings(team)},
        "draft": {},
        "previously": {"player": {"name": PLAYER_NAME, "gold": gold - 1}},
        "auth": {"token": "test-token"},
    }


def marker(hero: str, team: int, image: str) -> dict[str, Any]:
    return {
        "xpos": 100,
        "ypos": -200,
        "image": image,
        "team": team,
        "yaw": 90,
        "unitname": f"npc_dota_hero_{hero}",
        "name": PLAYER_NAME,
        "visionrange": 1800,
    }


def spectator_message() -> dict[str, Any]:
    base = message()
    everyone = {
        f"team{t}": {f"player{p}": copy.deepcopy(base["player"]) for p in range(5)} for t in (2, 3)
    }
    return base | {"player": everyone}


class Clock:
    """Stands in for time.monotonic so that a whole game takes no time."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def record_game(
    folder: Path,
    clock: Clock,
    messages: list[dict[str, Any]],
    *,
    kind: str = "bot",
    role: int | None = 1,
    minimap: bool = False,
    step: float = 1.0,
) -> Path:
    """Send messages through the real filter and recorder, one per step."""
    policy = load_policy()
    session = {
        "kind": kind,
        "role": role,
        "rate": "0.5",
        "minimap": minimap,
        "policy": policy.fingerprint,
    }
    fairplay = FairPlayFilter(policy, investigate_minimap=minimap)
    recorder = MatchRecorder(folder, session, say=lambda _: None)
    for payload in messages:
        payload = json.loads(json.dumps(payload))
        payload.pop("auth", None)
        recorder.add(fairplay.apply(payload), payload.get("map", {}).get("matchid"))
        clock.now += step
    recorder.close()
    assert len(recorder.finished) == 1
    return recorder.finished[0]


def steady_game(seconds: int = 60, pause_at: int = 30, **options: Any) -> list[dict[str, Any]]:
    """One message a second, with a three-second pause in the middle."""
    running = [message(clock, **options) for clock in range(seconds)]
    pause = [message(pause_at, paused=True, **options) for _ in range(3)]
    return running[: pause_at + 1] + pause + running[pause_at + 1 :]
