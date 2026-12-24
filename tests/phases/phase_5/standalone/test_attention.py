"""Attention manager: one interruption a minute, withdrawn when stale, hidden on pause."""

from __future__ import annotations

from core.attention import AttentionManager


def now(rec_id="r1", *, action="farm_to_spike", expires=None, text="x"):
    return {
        "id": rec_id,
        "action": {"type": action},
        "headline": text,
        "evidence": [{"text": text}],
        "expires_at_game_time": expires,
        "game_time": 0,
    }


def state(t, **extra):
    return {"clock_time": t, "hero_alive": True, **extra}


def test_one_interruption_per_minute():
    manager = AttentionManager()
    assert manager.offer(now("a"), state(100))["outcome"] == "shown"
    assert (
        manager.offer(now("b"), state(130), {"a", "b"})["reason"] == "one interruption per minute"
    )
    assert manager.offer(now("b"), state(161), {"a", "b"})["outcome"] == "shown"


def test_no_repeat_with_the_same_evidence():
    manager = AttentionManager()
    manager.offer(now("a"), state(100))
    outcome = manager.offer(now("a"), state(200), {"a"})
    assert outcome["reason"] == "already shown with the same evidence"


def test_message_withdrawn_once_it_no_longer_applies():
    manager = AttentionManager()
    manager.offer(now("a", expires=400), state(100))
    assert manager.current(state(110))["id"] == "a"
    manager.offer(None, state(120), live_ids=set())  # the item was bought
    assert manager.current(state(121)) is None
    assert any(row["outcome"] == "withdrawn" for row in manager.log)


def test_message_kept_while_still_proposed():
    manager = AttentionManager()
    manager.offer(now("a", expires=400), state(100))
    manager.offer(None, state(120), live_ids={"a"})
    assert manager.current(state(121))["id"] == "a"


def test_hidden_while_paused_and_back_after():
    manager = AttentionManager()
    manager.offer(now("a", expires=400), state(100))
    assert manager.current(state(100, paused=True)) is None
    assert manager.current(state(100))["id"] == "a"


def test_silent_while_paused_stale_or_spectating():
    for flag in ("paused", "stale", "spectating"):
        manager = AttentionManager()
        assert manager.offer(now(), state(100, **{flag: True}))["outcome"] == "suppressed"


def test_dead_only_gets_actions_that_make_sense_dead():
    manager = AttentionManager()
    dead = state(100, hero_alive=False)
    assert manager.offer(now(action="farm_to_spike"), dead)["outcome"] == "suppressed"
    assert manager.offer(now("b", action="buy_next"), dead)["outcome"] == "shown"


def test_expired_messages_are_dropped():
    manager = AttentionManager()
    assert manager.offer(now(expires=90), state(100))["outcome"] == "expired"
    manager.offer(now("b", expires=150), state(100))
    assert manager.current(state(151)) is None
