"""P1-A7: every lifecycle case in plan section 5.3."""

from pipeline_helpers import apply_all, filtered
from synthetic import message, spectator_message

from core.state.reducer import reduce


def play(**kwargs):
    payload = message(**kwargs)
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"
    return payload


def draft():
    payload = message(clock=-60)
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_HERO_SELECTION"
    payload["hero"] = {"id": 0}
    return payload


def pregame():
    payload = message(clock=-30)
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_PRE_GAME"
    return payload


def postgame():
    payload = play()
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_POST_GAME"
    payload["map"]["win_team"] = "radiant"
    return payload


def test_idle_draft_confirm_playing_paused_post_game():
    state, events = apply_all([draft(), pregame(), play(), play(paused=True), play(), postgame()])
    phases = [e.data.get("to") for e in events if e.kind == "lifecycle"]
    assert "draft" in phases
    assert "confirm" in phases
    assert "playing" in phases
    assert "paused" in phases
    assert state.phase == "post-game"
    assert state.coaching_enabled is False


def test_app_started_mid_match():
    state, events = apply_all([play(clock=400)])
    assert state.started_mid_match is True
    assert state.phase == "playing"
    assert any(e.kind == "match_started" and e.data["mid_match"] for e in events)


def test_dota_crash_or_reconnect_goes_stale_then_recovers():
    state, _ = apply_all([play()])
    state, events = reduce(state, {"type": "tick"}, state.last_clock + 15)
    assert state.phase == "stale"
    assert state.coaching_enabled is False
    state, events = reduce(state, filtered(play(gold=700)), state.last_clock + 16)
    assert state.stale is False
    assert state.phase == "playing"
    assert any(e.kind == "recovered" for e in events)


def test_pause_including_long_pause_is_not_stale():
    paused = play(paused=True)
    state, _ = apply_all([play(), paused])
    assert state.phase == "paused"
    # Phase 0: a pause sent no messages for 15.03 s.
    state, events = reduce(state, {"type": "tick"}, state.last_clock + 15.03)
    assert state.stale is False
    assert state.phase == "paused"
    assert not any(e.kind == "stale" for e in events)
    # No alert timers: coaching may stay on, but the phase is paused.
    assert state.paused is True


def test_match_id_zero_in_test_games():
    state, _ = apply_all([play(match_id="0")])
    assert state.phase == "playing"
    assert state.match_key is not None
    dumped = str(state.to_dict())
    assert "matchid" not in dumped


def test_spectating_turns_coaching_off():
    state, events = apply_all([spectator_message()])
    assert state.spectating is True
    assert state.coaching_enabled is False
    assert state.phase == "unsupported"
    assert state.gold is None
    assert any(e.kind == "spectating" for e in events)


def test_item_moves_are_not_purchases():
    start = play()
    start["items"]["slot0"] = {"name": "item_branches", "purchaser": 0}
    moved = play()
    moved["items"]["slot6"] = {"name": "item_branches", "purchaser": 0}
    _, events = apply_all([start, moved])
    assert any(e.kind == "item_moved" for e in events)
    assert not any(e.kind == "item_bought" for e in events)


def test_heroes_with_changing_abilities_do_not_crash():
    first = play(hero="rubick")
    first["abilities"] = {
        "ability0": {"name": "rubick_telekinesis", "level": 1},
        "ability3": {"name": "rubick_spell_steal", "level": 1},
    }
    stolen = play(hero="rubick")
    stolen["abilities"] = {
        "ability0": {"name": "rubick_telekinesis", "level": 1},
        "ability3": {"name": "rubick_spell_steal", "level": 1},
        "ability4": {"name": "sven_storm_bolt", "level": 2},
    }
    invoker = play(hero="invoker")
    invoker["abilities"] = {
        "ability0": {"name": "invoker_quas", "level": 1},
        "ability1": {"name": "invoker_wex", "level": 1},
        "ability2": {"name": "invoker_exort", "level": 1},
        "ability3": {"name": "invoker_cold_snap", "level": 1},
    }
    meepo = play(hero="meepo")
    meepo["abilities"]["ability5"] = {"name": "meepo_divided_we_stand", "level": 1}
    state, events = apply_all([first, stolen, invoker, meepo])
    assert state.hero_name == "npc_dota_hero_meepo"
    assert any(e.kind == "abilities_changed" for e in events)
    for hero in ("morphling", "arc_warden", "lone_druid"):
        state, _ = reduce(state, filtered(play(hero=hero)), (state.last_clock or 0) + 1)
        assert state.hero_name == f"npc_dota_hero_{hero}"


def test_unknown_hero_or_item_after_a_patch():
    payload = play()
    payload["hero"]["name"] = "npc_dota_hero_newhero"
    payload["items"]["slot0"] = {"name": "item_new_toy", "purchaser": 0}
    state, _ = apply_all([payload])
    assert state.hero_name == "npc_dota_hero_newhero"
    assert state.items["slot0"]["name"] == "item_new_toy"


def test_hero_swap_and_role_swap():
    state, events = apply_all([play(hero="sven"), play(hero="juggernaut")])
    assert any(e.kind == "hero_swapped" for e in events)
    state, produced = reduce(state, {"type": "entered", "role": 1}, state.last_clock + 0.1)
    state, produced = reduce(state, {"type": "entered", "role": 5}, state.last_clock + 0.2)
    assert state.entered_role == 5
    assert any(e.kind == "role_swapped" for e in produced)


def test_turbo_is_an_entered_mode():
    state, _ = apply_all([play()])
    state, events = reduce(state, {"type": "entered", "mode": "turbo"}, 2.0)
    assert state.entered_mode == "turbo"
    assert state.phase == "playing"
    assert any(e.kind == "mode_entered" for e in events)


def test_entered_heroes_are_facts_because_draft_is_empty():
    state, _ = apply_all([draft()])
    assert "lineup" in state.unknowns
    state, events = reduce(
        state,
        {
            "type": "entered",
            "heroes": {"radiant_1": "sven", "dire_1": "axe"},
            "role": 1,
        },
        1.0,
    )
    assert state.entered_heroes["radiant_1"] == "sven"
    assert any(e.kind == "heroes_entered" for e in events)
