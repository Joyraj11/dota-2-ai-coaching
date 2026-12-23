"""Stage B also runs on a synthetic recording made by the Phase 0 kit."""

from synthetic import Clock, record_game, steady_game

from core.ingest.replayer import replay


def test_phase_0_kit_recording_replays_identically_at_1x_and_50x(tmp_path, monkeypatch):
    clock = Clock()
    monkeypatch.setattr("capture_kit.recorder.time.monotonic", clock)
    path = record_game(tmp_path, clock, steady_game())
    first = replay(path, speed=50)
    second = replay(path, speed=1, sleep=lambda _s: None)
    assert first.fingerprint() == second.fingerprint()
    assert first.state.hero_name == "npc_dota_hero_sven"
    assert first.state.gold == 600
    assert first.snapshots == 63
