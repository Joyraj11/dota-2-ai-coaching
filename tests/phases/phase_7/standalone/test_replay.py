"""Fight analysis from the replay parser's events (real events from a pro match)."""

from __future__ import annotations

import bz2

import pytest

from core.review.findings import review
from core.review.replay import (
    ReplayError,
    Snapshots,
    analyse,
    hero_key,
    is_disable,
    unpack,
)
from core.review.report import to_markdown

SVEN = "npc_dota_hero_sven"


@pytest.fixture(scope="module")
def analysis(events, summary, keys):
    return analyse(events, summary, keys, SVEN)


def test_hero_names_from_the_combat_log_and_entities_match():
    assert hero_key("npc_dota_hero_void_spirit") == hero_key("Void_Spirit")
    assert hero_key("npc_dota_hero_doom_bringer") == hero_key("DoomBringer")


def test_disables_are_recognised():
    assert is_disable("modifier_stunned", 0.5)
    assert is_disable("modifier_lion_voodoo", 0.0)
    assert is_disable("modifier_enigma_malefice", 0.0)
    assert not is_disable("modifier_windrunner_powershot_slow", 0.0)
    assert not is_disable("modifier_tower_aura_bonus", 0.0)


def test_replay_clock_matches_opendota_deaths(events, summary):
    replay_deaths = sorted(int(e["t"]) for e in events if e["k"] == "death" and e["tg"] == SVEN)
    assert replay_deaths[:4] == [d["time"] for d in summary["deaths"]][:4]


def test_snapshots_give_positions_and_health(events):
    snaps = Snapshots.from_events(events)
    row = snaps.at(1700.0)[hero_key(SVEN)]
    team, _x, _y, hp, max_hp, _life = row
    assert team == 3 and 0 <= hp <= max_hp


def test_fight_details_name_targets_disables_and_timings(analysis):
    fights = {d["number"]: d for d in analysis["fights"]}
    eight = fights[8]
    assert next(iter(eight["damage_to"])) == "npc_dota_hero_void_spirit"
    assert eight["ultimate_at"] is not None
    assert eight["died_at"] == pytest.approx(1713.3, abs=1)
    assert any(d["by"] == "npc_dota_hero_enigma" for d in eight["disabled_by"])
    assert all(
        d["by"].startswith("npc_dota_hero_") for f in fights.values() for d in f["disabled_by"]
    )


def test_when_to_leave_needs_you_in_the_fight(analysis):
    bails = [f for f in analysis["findings"] if f["kind"] == "bail_moment"]
    assert [f["fight"] for f in bails] == [8]
    assert "two allies were down" in bails[0]["text"]


def test_pickoffs_say_whether_the_killer_was_visible(analysis):
    pickoffs = [f for f in analysis["findings"] if f["kind"].startswith("pickoff_")]
    assert pickoffs
    assert {f["could_know"] for f in pickoffs} <= {"yes", "no"}
    assert any("Enigma" in f["text"] for f in pickoffs)


def test_review_with_replay_drops_duplicate_and_generic_notes(summary, keys, reference, analysis):
    result = review(summary, keys, reference, replay=analysis)
    rows = [f for phase in result["phases"].values() for f in phase]
    assert not any(f["kind"] == "death_outside_fight" for f in rows)
    late = [f for f in rows if f["kind"] == "late_bail"]
    assert all(f["fight"] != 8 for f in late)
    assert result["replay_used"] is True and result["needs_replay_parser"] == []
    text = to_markdown(result)
    assert "You hit: Void Spirit" in text
    assert "Disabled by:" in text


def test_synthetic_immunity_after_disable(summary, keys):
    fight = dict(summary["fights"][7], immunity_owned=True, immunity_maybe_on_cooldown=False)
    start = fight["start"]
    snap = {
        "k": "snap",
        "t": start,
        "h": [["Sven", 3, 0, 0, 1000, 1000, 0], ["Lion", 2, 100, 0, 500, 500, 0]],
    }
    events = [
        snap,
        {
            "k": "mod",
            "t": start + 1,
            "a": "npc_dota_hero_lion",
            "tg": SVEN,
            "m": "modifier_lion_voodoo",
            "stun": 0.0,
            "dur": 3.0,
            "vr": True,
            "vd": True,
        },
        {
            "k": "item",
            "t": start + 4,
            "a": SVEN,
            "n": "item_black_king_bar",
            "vr": True,
            "vd": True,
        },
    ]
    result = analyse(events, {**summary, "fights": [fight]}, keys, SVEN)
    kinds = [f["kind"] for f in result["findings"]]
    assert "immunity_after_disable" in kinds


def test_synthetic_weaker_target_in_reach(summary, keys):
    fight = summary["fights"][7]
    t = fight["start"] + 1
    events = [
        {
            "k": "snap",
            "t": t - 0.5,
            "h": [
                ["Sven", 3, 0, 0, 1000, 1000, 0],
                ["Axe", 2, 150, 0, 1800, 2000, 0],
                ["Lion", 2, 300, 200, 100, 600, 0],
            ],
        },
        {
            "k": "dmg",
            "t": t,
            "a": SVEN,
            "tg": "npc_dota_hero_axe",
            "v": 120,
            "hp": 1680,
            "src": None,
            "vr": True,
            "vd": True,
        },
    ]
    result = analyse(events, {**summary, "fights": [fight]}, keys, SVEN)
    choice = [f for f in result["findings"] if f["kind"] == "target_choice"]
    assert choice and "Lion" in choice[0]["text"]


def test_unpack_handles_plain_bzip2_and_rejects_junk(tmp_path):
    plain = tmp_path / "1.dem"
    plain.write_bytes(b"PBDEMS2\x00rest")
    assert unpack(plain, tmp_path) == plain
    packed = tmp_path / "2.dem.bz2"
    packed.write_bytes(bz2.compress(b"PBDEMS2\x00rest"))
    assert unpack(packed, tmp_path).read_bytes().startswith(b"PBDEMS2")
    junk = tmp_path / "3.dem.bz2"
    junk.write_bytes(b"not a replay")
    with pytest.raises(ReplayError):
        unpack(junk, tmp_path)


def test_unpack_handles_zstd(tmp_path):
    zstandard = pytest.importorskip("zstandard")
    packed = tmp_path / "4.dem.bz2"
    packed.write_bytes(zstandard.ZstdCompressor().compress(b"PBDEMS2\x00rest"))
    assert unpack(packed, tmp_path).read_bytes().startswith(b"PBDEMS2")
