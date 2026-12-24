"""Versioned match state. Missing values stay unknown: never zero or false."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

MATCH_STATE_SCHEMA = 2
EVENT_SCHEMA = 1

# Four kinds of fact, plan section 4.1.
OBSERVED, ENTERED, DERIVED, ASSUMED = "observed", "entered", "derived", "assumed"

IDLE = "idle"
DRAFT = "draft"
CONFIRM = "confirm"
PLAYING = "playing"
PAUSED = "paused"
POST_GAME = "post-game"
STALE = "stale"
UNSUPPORTED = "unsupported"

# Heartbeat in the GSI config is 10 s. Updates arrive about every 1.1 s at 0.1.
HEARTBEAT_SECONDS = 10.0
# P1-A8: silence of 15 s while the game is running is stale.
STALE_AFTER_SECONDS = 15.0
# A pause sent no messages for 15.03 s in Phase 0, despite the 10 s heartbeat.
# While paused, wait for three missed heartbeats before calling the feed stale.
PAUSED_STALE_AFTER_SECONDS = HEARTBEAT_SECONDS * 3

GSI_INTERVAL_SECONDS = 1.1

COACHED_MODES = frozenset({"normal", "turbo", "unknown"})


def unknown() -> None:
    return None


@dataclass
class Fact:
    value: Any
    kind: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "kind": self.kind, "source": self.source}


@dataclass
class Event:
    schema: int
    seq: int
    kind: str
    clock: float
    game_time: int | None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "seq": self.seq,
            "kind": self.kind,
            "clock": self.clock,
            "game_time": self.game_time,
            "data": self.data,
        }


@dataclass
class MatchState:
    schema: int = MATCH_STATE_SCHEMA
    phase: str = IDLE
    phase_before_stale: str | None = None
    coaching_enabled: bool = False
    spectating: bool = False
    started_mid_match: bool = False
    stale: bool = False
    paused: bool = False
    match_key: str | None = None
    last_clock: float | None = None
    last_game_time: int | None = None
    last_fingerprint: str | None = None
    snapshots_applied: int = 0
    snapshots_skipped: int = 0
    event_seq: int = 0

    # Observed own-hero state. None means unknown.
    game_state: str | None = None
    clock_time: int | None = None
    game_time: int | None = None
    daytime: bool | None = None
    win_team: str | None = None
    # Kill score is public: both teams see it on the top bar.
    radiant_score: int | None = None
    dire_score: int | None = None
    team: str | None = None
    team_slot: int | None = None
    hero_id: int | None = None
    hero_name: str | None = None
    hero_level: int | None = None
    hero_alive: bool | None = None
    health: int | None = None
    max_health: int | None = None
    mana: int | None = None
    max_mana: int | None = None
    xpos: int | None = None
    ypos: int | None = None
    respawn_seconds: int | None = None
    buyback_cost: int | None = None
    buyback_cooldown: int | None = None
    gold: int | None = None
    gold_reliable: int | None = None
    gold_unreliable: int | None = None
    last_hits: int | None = None
    denies: int | None = None
    kills: int | None = None
    deaths: int | None = None
    assists: int | None = None
    gpm: int | None = None
    xpm: int | None = None
    items: dict[str, Any] | None = None
    abilities: dict[str, Any] | None = None
    buildings: dict[str, Any] | None = None
    ancient_health: int | None = None
    ancient_health_known: bool = False
    status: dict[str, bool | None] = field(default_factory=dict)

    # Entered facts. Draft GSI is empty, so heroes are typed in later.
    entered_role: int | None = None
    entered_mode: str | None = None
    entered_heroes: dict[str, str] = field(default_factory=dict)
    entered_roles: dict[str, int] = field(default_factory=dict)
    entered_items: list[dict[str, Any]] = field(default_factory=list)

    pending_purchase_gold: int | None = None
    pending_item_loss: dict[str, Any] | None = None
    seen_events: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)

    def copy(self) -> MatchState:
        return deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "phase": self.phase,
            "phase_before_stale": self.phase_before_stale,
            "coaching_enabled": self.coaching_enabled,
            "spectating": self.spectating,
            "started_mid_match": self.started_mid_match,
            "stale": self.stale,
            "paused": self.paused,
            "match_key": self.match_key,
            "last_clock": self.last_clock,
            "last_game_time": self.last_game_time,
            "snapshots_applied": self.snapshots_applied,
            "snapshots_skipped": self.snapshots_skipped,
            "game_state": self.game_state,
            "clock_time": self.clock_time,
            "game_time": self.game_time,
            "daytime": self.daytime,
            "win_team": self.win_team,
            "radiant_score": self.radiant_score,
            "dire_score": self.dire_score,
            "team": self.team,
            "team_slot": self.team_slot,
            "hero_id": self.hero_id,
            "hero_name": self.hero_name,
            "hero_level": self.hero_level,
            "hero_alive": self.hero_alive,
            "health": self.health,
            "max_health": self.max_health,
            "mana": self.mana,
            "max_mana": self.max_mana,
            "xpos": self.xpos,
            "ypos": self.ypos,
            "respawn_seconds": self.respawn_seconds,
            "buyback_cost": self.buyback_cost,
            "buyback_cooldown": self.buyback_cooldown,
            "gold": self.gold,
            "gold_reliable": self.gold_reliable,
            "gold_unreliable": self.gold_unreliable,
            "last_hits": self.last_hits,
            "denies": self.denies,
            "kills": self.kills,
            "deaths": self.deaths,
            "assists": self.assists,
            "gpm": self.gpm,
            "xpm": self.xpm,
            "items": self.items,
            "abilities": self.abilities,
            "buildings": self.buildings,
            "ancient_health": self.ancient_health,
            "ancient_health_known": self.ancient_health_known,
            "status": self.status,
            "entered_role": self.entered_role,
            "entered_mode": self.entered_mode,
            "entered_heroes": self.entered_heroes,
            "entered_roles": dict(self.entered_roles),
            "entered_items": self.entered_items,
            "pending_purchase_gold": self.pending_purchase_gold,
            "unknowns": list(self.unknowns),
        }


def initial_state() -> MatchState:
    return MatchState()
