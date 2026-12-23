"""P1-B: replay Phase 0 recordings. Real files stay out of the repository."""

import json

from capture_kit.policy import UNCLASSIFIED, load_policy
from capture_kit.recordings import clock_problems, identity_problems, load_recording

from core.ingest.replayer import replay
from tests.phases.phase_1.integration.conftest import RECORDING_NAMES

POLICY = load_policy()

# End-of-recording values noted in Phase 0. The games ended in a pause, not
# always on the post-game screen.
EXPECTED = {
    "20261223-140418-demo-1.jsonl.gz": {
        "hero_name": "npc_dota_hero_juggernaut",
        "hero_level": 4,
        "kills": 0,
        "deaths": 1,
        "assists": 0,
        "last_hits": 10,
    },
    "20261223-144146-bot-1.jsonl.gz": {
        "hero_name": "npc_dota_hero_juggernaut",
        "hero_level": 4,
        "kills": 1,
        "deaths": 0,
        "assists": 1,
        "last_hits": 29,
        "clock_time": 340,
    },
    "20261223-153654-bot-1.jsonl.gz": {
        "hero_name": "npc_dota_hero_sniper",
        "hero_level": 11,
        "kills": 6,
        "deaths": 1,
        "assists": 2,
        "last_hits": 75,
        "clock_time": 747,
    },
    "20261223-161156-bot-1.jsonl.gz": {
        "hero_name": "npc_dota_hero_ursa",
        "hero_level": 27,
        "kills": 7,
        "deaths": 1,
        "assists": 0,
        "last_hits": 37,
    },
}


def replay_twice(path):
    first = replay(path, speed=50)
    second = replay(path, speed=50)
    assert first.fingerprint() == second.fingerprint()
    return first


def test_p1_b1_every_recording_replays_to_the_same_final_state(frec):
    for name in RECORDING_NAMES:
        replay_twice(frec / name)


def test_p1_b2_one_x_and_fifty_x_are_identical(frec):
    for name in RECORDING_NAMES:
        slow = replay(frec / name, speed=1, sleep=lambda _s: None)
        fast = replay(frec / name, speed=50, sleep=lambda _s: None)
        assert slow.fingerprint() == fast.fingerprint()


def test_p1_b3_final_state_matches_phase_0_notes(frec):
    for name, expected in EXPECTED.items():
        result = replay(frec / name, speed=50)
        state = result.state
        for key, value in expected.items():
            assert getattr(state, key) == value, f"{name} {key}"
        held = []
        if state.items:
            held = [
                item.get("name")
                for item in state.items.values()
                if isinstance(item, dict) and item.get("name") not in (None, "empty")
            ]
        assert held, f"{name} has no items at the end"
        blob = json.dumps(state.to_dict())
        assert "steamid" not in blob
        assert "minimap" not in blob
        # Own hero only.
        assert state.hero_name is not None


def test_p1_b3_bot1_pause_matches_the_screenshot_notes(frec):
    result = replay(frec / "20261223-144146-bot-1.jsonl.gz", speed=50)
    state = result.state
    assert state.clock_time == 340
    assert state.paused is True
    names = {item.get("name") for item in (state.items or {}).values() if isinstance(item, dict)}
    assert "item_quelling_blade" in names
    assert "item_power_treads" in names
    assert "item_magic_stick" in names


def test_p1_b4_every_phase_0_field_is_classified(frec):
    unclassified = []
    for name in RECORDING_NAMES:
        fields_path = frec / name.replace(".jsonl.gz", ".fields.json")
        document = json.loads(fields_path.read_text("utf-8"))
        for mode in ("playing", "spectating"):
            for path, kinds in document.get(mode, {}).items():
                # Parent objects and arrays are listed with no value type.
                # The Phase 0 report skips those when classifying leaves.
                if set(kinds) <= {"object", "array", "null"} and POLICY.classify(path)[1] is None:
                    continue
                tier, _kind = POLICY.classify(path)
                if tier == UNCLASSIFIED:
                    unclassified.append(f"{name}: {path}")
    assert unclassified == []


def test_p1_b_ancient_health_stays_unknown_when_not_sent(frec):
    sniper = replay(frec / "20261223-153654-bot-1.jsonl.gz", speed=50)
    assert sniper.state.ancient_health is None
    assert sniper.state.ancient_health_known is False
    ursa = replay(frec / "20261223-161156-bot-1.jsonl.gz", speed=50)
    assert ursa.state.ancient_health_known is True
    assert isinstance(ursa.state.ancient_health, int)


def test_p1_b_pause_in_bot1_does_not_go_stale(frec):
    result = replay(frec / "20261223-144146-bot-1.jsonl.gz", speed=50)
    assert not any(event.kind == "stale" for event in result.events)
    assert result.state.paused is True


def test_phase_0_recording_checks_still_hold(frec):
    """Stage C: Phase 0 recording checks."""
    for name in RECORDING_NAMES:
        loaded = load_recording(frec / name)
        assert clock_problems(loaded) == []
        assert identity_problems(loaded) == []
        assert loaded.snapshots
