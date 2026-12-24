"""Hero item baselines from OpenDota, then live adjustment."""

from __future__ import annotations

import json
from pathlib import Path

from core.dashboard import dashboard_payload
from core.items.engine import recommend
from core.stats.baseline import BaselineStore, api_path, load_bundled, normalise, opendota_phase
from core.stats.client import OpenDotaClient
from tests.phases.phase_2.standalone.test_stats import FakeResponse
from tests.scenarios.helpers import empty_items, lineup, roles, state

ROOT = Path(__file__).resolve().parents[4]
F_OD = ROOT / "tests" / "fixtures" / "f-od"
HERO7 = json.loads((F_OD / "item_popularity_hero7.json").read_text("utf-8"))


def earthshaker_stats(pack):
    record = {
        "hero_id": 7,
        "source": "https://api.opendota.com/api/heroes/7/itemPopularity",
        "page": "https://www.opendota.com/heroes/7/items",
        "patch": "7.42a",
        "fetched_at": 1.0,
        "origin": "fixture",
        "payload": HERO7,
    }
    return normalise(record, pack, hero=pack.hero(7), patch="7.42a")


def retest_heroes():
    return lineup(
        radiant=(
            "npc_dota_hero_earthshaker",
            "npc_dota_hero_lina",
            "npc_dota_hero_axe",
            "npc_dota_hero_lion",
            "npc_dota_hero_crystal_maiden",
        ),
        dire=(
            "npc_dota_hero_juggernaut",
            "npc_dota_hero_nevermore",
            "npc_dota_hero_bristleback",
            "npc_dota_hero_bane",
            "npc_dota_hero_lion",
        ),
    )


def retest_state(**overrides):
    data = state(
        hero_name="npc_dota_hero_earthshaker",
        team_slot=0,
        entered_role=2,
        gold=980,
        gpm=300,
        clock_time=12 * 60,
        items=empty_items("boots", "bottle", "soul_ring", "magic_wand"),
        entered_heroes=retest_heroes(),
        entered_roles=roles(),
    )
    data.update(overrides)
    return data


def test_opendota_fixture_has_phase_counts_and_no_earthshaker_orb():
    assert set(HERO7) >= {
        "start_game_items",
        "early_game_items",
        "mid_game_items",
        "late_game_items",
    }
    assert HERO7["mid_game_items"]["1"] >= 1
    blob = json.dumps(HERO7)
    assert "569" not in HERO7["mid_game_items"]
    assert '"569"' not in blob


def test_phase_from_clock():
    assert opendota_phase(-30) == "start"
    assert opendota_phase(366) == "early"
    assert opendota_phase(720) == "mid"
    assert opendota_phase(1600) == "late"


def test_baseline_fetch_uses_public_api_and_refreshes(tmp_path, pack):
    calls = {"n": 0}
    body = json.dumps(HERO7).encode()

    def opener(request, timeout=10):
        calls["n"] += 1
        assert request.full_url.endswith("/heroes/7/itemPopularity")
        return FakeResponse(body)

    now = {"t": 1_000.0}

    def clock():
        return now["t"]

    client = OpenDotaClient(tmp_path / "http", opener=opener, sleeper=lambda _s: None, clock=clock)
    store = BaselineStore(tmp_path / "cache", client, bundled={}, ttl=60, clock=clock, live=True)
    first = store.for_hero("npc_dota_hero_earthshaker", pack)
    second = store.for_hero(7, pack)
    assert first["hero"] == "Earthshaker"
    assert first["origin"] == "live"
    assert first["source"] == "https://api.opendota.com/api/heroes/7/itemPopularity"
    assert first["phases"]["mid"]["by_key"]["blink"] == HERO7["mid_game_items"]["1"]
    assert "orb_of_corrosion" not in first["seen_keys"]
    assert second["phases"]["mid"]["finished"][0] == "blink"
    assert calls["n"] == 1
    now["t"] += 61
    third = store.for_hero(7, pack)
    assert calls["n"] == 2
    assert third["origin"] == "live"
    assert api_path(7) == "/heroes/7/itemPopularity"


def test_stale_cache_is_used_when_refresh_fails(tmp_path, pack):
    body = json.dumps(HERO7).encode()
    calls = {"n": 0}

    def opener(request, timeout=10):
        calls["n"] += 1
        if calls["n"] > 1:
            raise TimeoutError("offline")
        return FakeResponse(body)

    now = {"t": 50.0}
    client = OpenDotaClient(
        tmp_path / "http", opener=opener, sleeper=lambda _s: None, clock=lambda: now["t"]
    )
    store = BaselineStore(
        tmp_path / "cache", client, bundled={}, ttl=10, clock=lambda: now["t"], live=True
    )
    store.for_hero(7, pack)
    now["t"] += 11
    stale = store.for_hero(7, pack)
    assert stale["stale"] is True
    assert stale["phases"]["mid"]["by_key"]["blink"]


def test_earthshaker_retest_recommends_blink_from_baseline(pack):
    stats = earthshaker_stats(pack)
    rec = recommend(retest_state(), pack, stats=stats)
    assert rec["action"]["item"] == "blink"
    assert rec["baseline"]["usual_item"] == "blink"
    assert rec["baseline"]["adjusted"] is False
    why = " ".join(row["text"] for row in rec["why"])
    assert "OpenDota hero baseline" in why
    assert "usually buys Blink Dagger" in why
    assert rec["action"]["item"] != "orb_of_corrosion"


def test_earthshaker_is_never_told_to_buy_orb_of_corrosion(pack):
    stats = earthshaker_stats(pack)
    for role in range(1, 6):
        rec = recommend(retest_state(entered_role=role), pack, stats=stats)
        assert rec["action"]["item"] != "orb_of_corrosion"
        assert "item_orb_of_corrosion" in rec["vetoed"]


def test_live_state_can_override_the_hero_baseline(pack):
    stats = earthshaker_stats(pack)
    quiet = lineup(
        radiant=(
            "npc_dota_hero_earthshaker",
            "npc_dota_hero_lina",
            "npc_dota_hero_lion",
            "npc_dota_hero_crystal_maiden",
            "npc_dota_hero_zuus",
        ),
        dire=(
            "npc_dota_hero_lina",
            "npc_dota_hero_lion",
            "npc_dota_hero_crystal_maiden",
            "npc_dota_hero_zuus",
            "npc_dota_hero_witch_doctor",
        ),
    )
    baseline_pick = recommend(
        retest_state(
            clock_time=28 * 60,
            gold=4500,
            gpm=500,
            items=empty_items("power_treads", "blink", "black_king_bar"),
            entered_heroes=quiet,
        ),
        pack,
        stats=stats,
    )
    assert baseline_pick["baseline"]["adjusted"] is False
    assert baseline_pick["action"]["item"] == baseline_pick["baseline"]["usual_item"]
    threatened = lineup(
        radiant=(
            "npc_dota_hero_earthshaker",
            "npc_dota_hero_lina",
            "npc_dota_hero_lion",
            "npc_dota_hero_crystal_maiden",
            "npc_dota_hero_zuus",
        ),
        dire=(
            "npc_dota_hero_phantom_assassin",
            "npc_dota_hero_lina",
            "npc_dota_hero_lion",
            "npc_dota_hero_crystal_maiden",
            "npc_dota_hero_zuus",
        ),
    )
    live = recommend(
        retest_state(
            clock_time=28 * 60,
            gold=4500,
            gpm=500,
            items=empty_items("power_treads", "blink", "black_king_bar"),
            entered_heroes=threatened,
            entered_items=[
                {
                    "hero": "npc_dota_hero_phantom_assassin",
                    "item": "butterfly",
                    "kind": "entered",
                }
            ],
        ),
        pack,
        stats=stats,
    )
    assert live["action"]["item"] != live["baseline"]["usual_item"]
    assert live["baseline"]["adjusted"] is True
    why = " ".join(row["text"] for row in live["why"])
    assert "Live adjustment" in why
    tags = pack.item_tags.get(f"item_{live['action']['item']}") or []
    assert "accuracy" in tags


def test_bundled_snapshot_covers_earthshaker(tmp_path, pack):
    bundled = load_bundled()
    assert bundled["source"].startswith("https://api.opendota.com/api/")
    assert bundled["patch"] == "7.42a"
    assert bundled["hero_count"] >= 120
    store = BaselineStore(tmp_path / "cache", bundled=bundled, live=False)
    stats = store.for_hero(7, pack)
    assert stats["origin"] == "bundled"
    assert stats["phases"]["mid"]["by_key"]["blink"]
    rec = recommend(retest_state(), pack, stats=stats)
    assert rec["action"]["item"] == "blink"


def test_dashboard_uses_supplied_baseline(pack):
    stats = earthshaker_stats(pack)
    payload = dashboard_payload(retest_state(), pack, stats=stats)
    rec = payload["recommendation"]
    # Live advice is the local model, not the scoring engine. Without the model
    # the dashboard says so and does not pick Blink from the old rules.
    assert rec["source"] == "missing"
    assert rec["action"]["item"] is None
    assert rec["headline"] == "Local model is not installed"
