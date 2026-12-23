"""P1-A8 and P1-A9: stale after silence; load keeps every recording and newest state."""

import gc
import tracemalloc

from pipeline_helpers import apply_all, filtered
from synthetic import message

from core.pipeline import Pipeline
from core.state.reducer import reduce


def play(**kwargs):
    payload = message(**kwargs)
    payload["map"]["game_state"] = "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"
    return payload


def test_p1_a8_silence_of_15_seconds_is_stale_then_recovers():
    state, _ = apply_all([play()])
    last = state.last_clock
    state, events = reduce(state, {"type": "tick"}, last + 14.9)
    assert state.stale is False
    state, events = reduce(state, {"type": "tick"}, last + 15.0)
    assert state.stale is True
    assert state.phase == "stale"
    state, events = reduce(state, filtered(play(gold=800)), last + 16.0)
    assert state.stale is False
    assert state.gold == 800
    assert any(e.kind == "recovered" for e in events)


def test_p1_a8_pause_silence_is_not_stale():
    state, _ = apply_all([play(), play(paused=True)])
    state, _ = reduce(state, {"type": "tick"}, state.last_clock + 15.03)
    assert state.stale is False
    assert state.paused is True


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_p1_a9_fifty_messages_a_second_for_five_minutes(tmp_path):
    clock = Clock()
    pipe = Pipeline(tmp_path, clock=clock, say=lambda _: None, record=True)
    tracemalloc.start()
    gc.collect()
    # Warm up, then measure. 50 per second for 5 minutes is 15_000 messages.
    total = 50 * 60 * 5
    gold = 600
    for i in range(total):
        gold = 600 + (i % 50)
        payload = message(clock=60 + i // 50, gold=gold)
        pipe.accept_payload(payload)
        clock.now += 0.02
        if i == 1000:
            gc.collect()
            warm = tracemalloc.get_traced_memory()[0]
    pipe.tick()
    gc.collect()
    later = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert pipe.accepted == total
    assert pipe.snapshot()["gold"] == gold
    pipe.close()
    recordings = list(tmp_path.glob("*.jsonl.gz"))
    assert len(recordings) == 1
    from capture_kit.recordings import load_recording

    loaded = load_recording(recordings[0])
    assert len(loaded.snapshots) == total
    # Newest state wins: the snapshot is the last gold, not an older one.
    assert pipe.latest.gold == gold
    # Memory after warm-up stays in the same order of magnitude.
    assert later < warm * 4 + 5_000_000
