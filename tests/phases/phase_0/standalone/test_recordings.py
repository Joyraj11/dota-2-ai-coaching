import gzip
import json

import pytest
from capture_kit.fairplay import FairPlayFilter, Filtered
from capture_kit.policy import load_policy
from capture_kit.recorder import MatchRecorder, Recording, UnsafeRecordError
from capture_kit.recordings import (
    RecordingError,
    clock_problems,
    identity_problems,
    load_recording,
    message_interval,
)
from synthetic import STEAM_ID, message, record_game, steady_game


def test_round_trip(tmp_path, clock):
    loaded = load_recording(record_game(tmp_path, clock, steady_game()))
    assert len(loaded.snapshots) == 63
    assert not loaded.cut_short
    assert clock_problems(loaded) == []
    assert identity_problems(loaded) == []
    assert message_interval(loaded) == 1.0
    assert "player.steamid" in loaded.playing


def feed(folder, clock, messages):
    recorder = MatchRecorder(folder, {"kind": "bot"}, say=lambda _: None)
    fairplay = FairPlayFilter(load_policy())
    for payload in messages:
        recorder.add(fairplay.apply(payload), payload.get("map", {}).get("matchid"))
        clock.now += 1
    recorder.close()
    return [len(load_recording(p).snapshots) for p in recorder.finished]


def test_new_match_id_starts_a_new_file(tmp_path, clock):
    messages = [message(5, match_id="1"), message(6, match_id="1"), message(7, match_id="2")]
    assert feed(tmp_path, clock, messages) == [2, 1]


def test_test_games_with_match_id_zero_are_split_by_the_clock(tmp_path, clock):
    assert feed(tmp_path, clock, [message(500), message(501), message(-60)]) == [2, 1]


def test_late_message_after_closing_opens_no_file(tmp_path):
    recorder = MatchRecorder(tmp_path, {"kind": "bot"}, say=lambda _: None)
    recorder.close()
    recorder.add(FairPlayFilter(load_policy()).apply(message()), "0")
    assert list(tmp_path.iterdir()) == []


def test_menu_and_reconnect_do_not_split_a_match(tmp_path, clock):
    menu = {"provider": {"name": "Dota 2"}, "player": {}}
    assert feed(tmp_path, clock, [menu, message(5), menu, message(30)]) == [2]


def test_closed_window_loses_little(tmp_path, clock):
    path = record_game(tmp_path, clock, steady_game())
    path.write_bytes(path.read_bytes()[:-60])
    loaded = load_recording(path)
    assert loaded.cut_short
    assert len(loaded.snapshots) > 40


def test_data_reaches_the_disk_during_the_game(tmp_path, clock):
    recording = Recording(tmp_path, {"kind": "bot"})
    for number in range(25):
        recording.add(Filtered({"map": {"clock_time": number}}, spectating=False))
    assert len(load_recording(recording.path).snapshots) >= 20
    recording.close("test")


def test_last_guard_refuses_a_steam_id(tmp_path):
    recording = Recording(tmp_path, {"kind": "bot"})
    with pytest.raises(UnsafeRecordError):
        recording.add(Filtered({"map": {"name": STEAM_ID}}, spectating=False))
    recording.close("test")
    assert load_recording(recording.path).snapshots == []


@pytest.mark.parametrize("content", [b"", b"not gzip", gzip.compress(b'{"type":"other"}')])
def test_damaged_files_give_a_clear_error(tmp_path, content):
    path = tmp_path / "x.jsonl.gz"
    path.write_bytes(content)
    with pytest.raises(RecordingError):
        load_recording(path)


@pytest.mark.parametrize(
    ("clocks", "words"),
    [
        ([1, 2, 1], "went back"),
        ([1, 2, 60], "moved 58 s"),
        ([1, 1, 1, 1, 1, 1, 1], None),
        ([1], "too few"),
    ],
)
def test_clock_faults(tmp_path, clock, clocks, words):
    messages = [message(c) for c in clocks]
    for number, payload in enumerate(messages):
        payload["map"]["game_time"] = 100 + number
    problems = clock_problems(load_recording(record_game(tmp_path, clock, messages)))
    assert any(words in p for p in problems) if words else problems == []


def test_silence_is_a_clock_fault(tmp_path, clock):
    path = record_game(tmp_path, clock, [message(0), message(9)], step=9)
    assert "no messages for 9 s" in clock_problems(load_recording(path))[0]


def test_long_pause_is_not_a_clock_fault(tmp_path, clock):
    messages = [message(9)] + [message(10, paused=True)] * 3 + [message(10), message(20)]
    assert clock_problems(load_recording(record_game(tmp_path, clock, messages, step=10))) == [
        "no messages for 10 s after 0:10"
    ]


def test_identity_scan_finds_planted_values(tmp_path, clock):
    path = record_game(tmp_path, clock, [message(0), message(1)])
    text = gzip.decompress(path.read_bytes()).decode()
    extra = json.dumps({"type": "snapshot", "n": 3, "t": 3, "game": {"steamid": STEAM_ID}})
    path.write_bytes(gzip.compress((text + extra + "\n").encode()))
    problems = identity_problems(load_recording(path), ["sven"])
    assert "contains a Steam ID" in problems
    assert "contains an ID or token field" in problems
