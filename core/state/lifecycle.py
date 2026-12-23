"""Match lifecycle: idle → draft → confirm → playing ⇄ paused → post-game."""

from __future__ import annotations

from core.state.models import (
    CONFIRM,
    DRAFT,
    IDLE,
    PAUSED,
    PAUSED_STALE_AFTER_SECONDS,
    PLAYING,
    POST_GAME,
    STALE,
    STALE_AFTER_SECONDS,
    UNSUPPORTED,
    MatchState,
)

DRAFT_STATES = frozenset(
    {
        "DOTA_GAMERULES_STATE_WAIT_FOR_PLAYERS_TO_LOAD",
        "DOTA_GAMERULES_STATE_HERO_SELECTION",
        "DOTA_GAMERULES_STATE_STRATEGY_TIME",
        "DOTA_GAMERULES_STATE_TEAM_SHOWCASE",
    }
)
CONFIRM_STATES = frozenset(
    {
        "DOTA_GAMERULES_STATE_WAIT_FOR_MAP_TO_LOAD",
        "DOTA_GAMERULES_STATE_PRE_GAME",
    }
)
PLAYING_STATES = frozenset({"DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"})
POST_STATES = frozenset(
    {
        "DOTA_GAMERULES_STATE_POST_GAME",
        "DOTA_GAMERULES_STATE_DISCONNECT",
    }
)


def next_phase(state: MatchState) -> str:
    if state.spectating:
        return UNSUPPORTED
    mode = state.entered_mode or "unknown"
    if mode not in {"normal", "turbo", "unknown"}:
        return UNSUPPORTED
    game_state = state.game_state
    if game_state is None:
        return state.phase if state.phase != IDLE else IDLE
    if game_state in POST_STATES:
        return POST_GAME
    if game_state in PLAYING_STATES:
        return PAUSED if state.paused else PLAYING
    if game_state in CONFIRM_STATES:
        return CONFIRM
    if game_state in DRAFT_STATES:
        # Draft GSI is empty. Confirm is where heroes will be entered.
        if state.entered_heroes:
            return CONFIRM
        return DRAFT
    if game_state.startswith("DOTA_GAMERULES_STATE_"):
        return UNSUPPORTED
    return state.phase


def coaching_allowed(state: MatchState) -> bool:
    if state.spectating or state.stale:
        return False
    if state.phase in {IDLE, POST_GAME, UNSUPPORTED, STALE}:
        return False
    return state.phase in {DRAFT, CONFIRM, PLAYING, PAUSED}


def stale_limit(state: MatchState) -> float:
    """A normal pause must not count as stale. Use the pause flag and heartbeat."""
    if state.paused:
        return PAUSED_STALE_AFTER_SECONDS
    return STALE_AFTER_SECONDS


def is_stale(state: MatchState, clock: float) -> bool:
    if state.last_clock is None:
        return False
    if state.phase in {IDLE, POST_GAME}:
        return False
    return (clock - state.last_clock) >= stale_limit(state)
