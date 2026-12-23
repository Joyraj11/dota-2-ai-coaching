"""P2-A8: timers against a table of expected times, including a pause."""

from core.timers import format_clock, roshan_window, timers_for

# clock, expected next bounty, power, wisdom, lotus, tormentor, day/night remaining
TABLE = [
    (0, 240, 360, 420, 180, 900, 300),
    (60, 240, 360, 420, 180, 900, 240),
    (180, 240, 360, 420, 360, 900, 120),
    (360, 480, 480, 420, 540, 900, 240),
    (900, 960, 960, 1260, 1080, 900, 300),
]


def state_at(clock, paused=False):
    return {"clock_time": clock, "paused": paused, "phase": "paused" if paused else "playing"}


def remaining(payload, timer_id):
    for row in payload["timers"]:
        if row["id"] == timer_id:
            return row
    raise AssertionError(timer_id)


def test_p2_a8_timer_table(pack):
    for clock, bounty, power, wisdom, lotus, tormentor, day_left in TABLE:
        payload = timers_for(state_at(clock), pack)
        assert payload["running"] is True
        assert remaining(payload, "bounty")["at"] == bounty
        assert remaining(payload, "power")["at"] == power
        assert remaining(payload, "wisdom")["at"] == wisdom
        assert remaining(payload, "lotus")["at"] == lotus
        if clock < 900:
            assert remaining(payload, "tormentor")["at"] == tormentor
        assert remaining(payload, "day_night")["remaining"] == day_left
        glyph = remaining(payload, "glyph")
        assert glyph["charges"] == 2


def test_p2_a8_pause_stops_timers(pack):
    running = timers_for(state_at(360, paused=False), pack)
    paused = timers_for(state_at(360, paused=True), pack)
    assert running["running"] is True
    assert paused["paused"] is True
    assert paused["running"] is False
    assert remaining(paused, "bounty")["remaining"] == remaining(running, "bounty")["remaining"]
    later_paused = timers_for(state_at(360, paused=True), pack)
    assert later_paused["clock"] == 360
    assert remaining(later_paused, "power")["at"] == remaining(paused, "power")["at"]


def test_p2_a8_roshan_window_shortens_with_each_kill(pack):
    first = roshan_window(1, pack.timings)
    second = roshan_window(2, pack.timings)
    fourth = roshan_window(4, pack.timings)
    assert first == (420, 600)
    assert second == (360, 540)
    assert fourth[0] == 300
    payload = timers_for(state_at(600), pack, roshan_dead_at=500, roshan_kills=1)
    roshan = remaining(payload, "roshan")
    assert roshan["earliest"] == 500 + 420
    assert roshan["latest"] == 500 + 600
    assert format_clock(payload["clock"]) == "10:00"
