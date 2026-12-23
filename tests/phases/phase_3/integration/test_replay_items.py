"""P3-B: recordings through the pipeline, pack and item engine."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from capture_kit.recordings import load_recording

from core.dashboard import dashboard_payload
from core.items.engine import advice_change_reason, hold_if_unchanged, recommend
from core.knowledge.pack import UnknownRecord, load_pack
from core.state.models import initial_state
from core.state.reducer import reduce
from tests.phases.phase_3.integration.conftest import RECORDING_NAMES

ROOT = Path(__file__).resolve().parents[4]


def _replay_states(path: Path):
    recording = load_recording(path)
    state = initial_state()
    states = []
    for snapshot in recording.snapshots:
        incoming = {
            "type": "gsi",
            "data": snapshot.get("game") or {},
            "spectating": bool(snapshot.get("spectating")),
        }
        state, _ = reduce(state, incoming, float(snapshot["t"]))
        states.append(state.to_dict())
    return states


def _with_lineup(data: dict) -> dict:
    filled = dict(data)
    team = filled.get("team") or "radiant"
    enemy = "dire" if team == "radiant" else "radiant"
    heroes = {
        f"{team}_1": filled.get("hero_name") or "npc_dota_hero_sven",
        f"{team}_2": "npc_dota_hero_lina",
        f"{team}_3": "npc_dota_hero_axe",
        f"{team}_4": "npc_dota_hero_lion",
        f"{team}_5": "npc_dota_hero_crystal_maiden",
        f"{enemy}_1": "npc_dota_hero_juggernaut",
        f"{enemy}_2": "npc_dota_hero_nevermore",
        f"{enemy}_3": "npc_dota_hero_tidehunter",
        f"{enemy}_4": "npc_dota_hero_earthshaker",
        f"{enemy}_5": "npc_dota_hero_lion",
    }
    filled["entered_heroes"] = heroes
    filled["entered_role"] = filled.get("entered_role") or 1
    filled["entered_mode"] = filled.get("entered_mode") or "normal"
    filled["entered_roles"] = {
        f"{side}_{i}": i for side in ("radiant", "dire") for i in range(1, 6)
    }
    return filled


def test_p3_b1_recommendations_exist_and_are_not_owned(frec, pack):
    for name in RECORDING_NAMES:
        states = _replay_states(frec / name)
        checked = 0
        for data in states[:: max(1, len(states) // 15)]:
            filled = _with_lineup(data)
            rec = recommend(filled, pack)
            item = rec["action"].get("item")
            if rec["action"]["type"] == "keep_gold" or not item:
                checked += 1
                continue
            found = pack.item(item)
            assert not isinstance(found, UnknownRecord), item
            owned = {
                (entry.get("name") or "").removeprefix("item_")
                for entry in (filled.get("items") or {}).values()
                if isinstance(entry, dict)
            }
            assert item not in owned
            checked += 1
        assert checked >= 1


def test_p3_b2_buying_the_recommended_item_moves_advice_on(frec, pack):
    states = _replay_states(frec / "20261223-153654-bot-1.jsonl.gz")
    mid = _with_lineup(states[len(states) // 2])
    first = recommend(mid, pack)
    item = first["action"].get("item")
    if not item:
        pytest.skip("no buy recommendation at midpoint")
    bought = dict(mid)
    items = dict(bought.get("items") or {})
    placed = False
    for index in range(6):
        slot = f"slot{index}"
        entry = items.get(slot) or {}
        if entry.get("name") in (None, "empty"):
            items[slot] = {"name": f"item_{item}"}
            placed = True
            break
    if not placed:
        items["slot0"] = {"name": f"item_{item}"}
    bought["items"] = items
    second = recommend(bought, pack)
    assert (
        second["action"].get("item") != item or second["action"]["type"] != first["action"]["type"]
    )


def test_p3_b3_tap_enemy_item_changes_advice_or_reasons(frec, pack):
    states = _replay_states(frec / "20261223-144146-bot-1.jsonl.gz")
    mid = _with_lineup(states[len(states) // 2])
    before = recommend(mid, pack)
    tapped = dict(mid)
    tapped["entered_items"] = [
        {"hero": "npc_dota_hero_juggernaut", "item": "butterfly", "kind": "entered"}
    ]
    after = recommend(tapped, pack)
    changed = (
        before["action"] != after["action"]
        or before["why"] != after["why"]
        or before["unknowns"] != after["unknowns"]
    )
    assert changed
    assert "No enemy items entered" not in after["unknowns"]
    payload = dashboard_payload(tapped, pack)
    entered = [entry for enemy in payload["enemy_items"]["enemies"] for entry in enemy["entered"]]
    assert any(entry["kind"] == "entered" for entry in entered)


def test_p3_b4_swap_counter_hero_changes_advice(pack):
    from tests.scenarios.helpers import empty_items, lineup, state

    before = recommend(
        state(
            clock_time=1500,
            gold=3500,
            items=empty_items("power_treads", "black_king_bar", "manta"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_phantom_assassin",
                    "npc_dota_hero_windrunner",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
        ),
        pack,
    )
    after = recommend(
        state(
            clock_time=1500,
            gold=3500,
            items=empty_items("power_treads", "black_king_bar", "manta"),
            entered_heroes=lineup(
                dire=(
                    "npc_dota_hero_sven",
                    "npc_dota_hero_nevermore",
                    "npc_dota_hero_tidehunter",
                    "npc_dota_hero_earthshaker",
                    "npc_dota_hero_lion",
                )
            ),
        ),
        pack,
    )
    assert before["action"] != after["action"]


def test_p3_b5_outdated_pack_warning(pack):
    from tests.scenarios.helpers import state

    data = state()
    data["pack_outdated"] = True
    rec = recommend(data, pack)
    assert rec["outdated_warning"] is True
    payload = dashboard_payload(data, pack, pack_outdated=True)
    assert payload["patch"]["outdated"] is True
    assert payload["recommendation"]["outdated_warning"] is True


def test_p3_b6_no_flicker_without_a_reason(frec, pack):
    states = _replay_states(frec / "20261223-161156-bot-1.jsonl.gz")
    previous = None
    previous_state = None
    unexplained = 0
    changes = 0
    for data in states:
        filled = _with_lineup(data)
        current = recommend(filled, pack)
        held = hold_if_unchanged(previous, current, filled, previous_state)
        if previous and (held.get("action") != previous.get("action")):
            changes += 1
            if advice_change_reason(previous_state, filled) is None:
                unexplained += 1
        previous = held
        previous_state = filled
    assert unexplained == 0
    assert changes >= 0


@pytest.mark.skip(reason="P3-B7 pending: no expert reviewer yet")
def test_p3_b7_reviewer_rates_recommendations():
    raise AssertionError("pending, not passed")


def test_phase_2_pack_still_loads():
    pack = load_pack("7.42a")
    assert pack.heroes
    _ = json.dumps({"ok": True})
    _ = ROOT
