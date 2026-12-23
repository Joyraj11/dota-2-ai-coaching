"""P2-A5 and P2-A6: OpenDota cache, rate limit, timeout, malformed, shrinkage."""

import json
from io import BytesIO
from urllib.error import HTTPError, URLError

from core.stats.client import OpenDotaClient, OpenDotaError, RateLimit
from core.stats.store import StatisticsStore, shrink
from tests.phases.phase_2.standalone.conftest import F_OD


class FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_p2_a5_success_is_cached(tmp_path):
    calls = {"n": 0}
    body = (F_OD / "benchmarks_hero1.json").read_bytes()

    def opener(request, timeout=10):
        calls["n"] += 1
        return FakeResponse(body)

    client = OpenDotaClient(tmp_path / "cache", opener=opener, sleeper=lambda _s: None)
    first = client.get("/benchmarks?hero_id=1")
    second = client.get("/benchmarks?hero_id=1")
    assert first["hero_id"] == 1
    assert second == first
    assert calls["n"] == 1


def test_p2_a5_rate_limit_waits_then_succeeds(tmp_path):
    calls = {"n": 0}
    waited = []
    body = (F_OD / "item_popularity_hero1.json").read_bytes()

    def opener(request, timeout=10):
        calls["n"] += 1
        if calls["n"] == 1:
            raise HTTPError(request.full_url, 429, "slow down", {"Retry-After": "1"}, BytesIO())
        return FakeResponse(body)

    client = OpenDotaClient(
        tmp_path / "cache", opener=opener, sleeper=waited.append, clock=lambda: 0.0
    )
    payload = client.get("/heroes/1/itemPopularity")
    assert "start_game_items" in payload
    assert waited == [1.0]
    assert calls["n"] == 2


def test_p2_a5_timeout_is_retried(tmp_path):
    calls = {"n": 0}
    body = (F_OD / "benchmarks_hero1.json").read_bytes()

    def opener(request, timeout=10):
        calls["n"] += 1
        if calls["n"] == 1:
            raise URLError("timed out")
        return FakeResponse(body)

    client = OpenDotaClient(tmp_path / "cache", opener=opener, sleeper=lambda _s: None)
    payload = client.get("/benchmarks?hero_id=1")
    assert payload["hero_id"] == 1
    assert calls["n"] == 2


def test_p2_a5_malformed_reply_is_set_aside(tmp_path):
    def opener(request, timeout=10):
        return FakeResponse((F_OD / "malformed.txt").read_bytes())

    client = OpenDotaClient(tmp_path / "cache", opener=opener, sleeper=lambda _s: None)
    try:
        client.get("/broken")
        raise AssertionError("malformed reply should fail")
    except OpenDotaError:
        pass
    assert client.set_aside
    assert client.set_aside[0]["reason"] == "malformed"
    assert not list((tmp_path / "cache").glob("*.json"))


def test_p2_a5_minute_limit_waits(tmp_path):
    body = json.dumps({"ok": True}).encode()
    now = {"t": 0.0}
    waited = []

    def opener(request, timeout=10):
        return FakeResponse(body)

    def clock():
        return now["t"]

    def sleeper(seconds):
        waited.append(seconds)
        now["t"] += seconds

    client = OpenDotaClient(
        tmp_path / "cache",
        limits=RateLimit(per_minute=1, per_day=3000),
        opener=opener,
        sleeper=sleeper,
        clock=clock,
    )
    client.get("/one")
    client.get("/two")
    assert waited
    assert waited[0] > 0


def test_p2_a6_small_sample_is_shown_and_shrunk(tmp_path):
    store = StatisticsStore(tmp_path / "stats.sqlite")
    sample = json.loads((F_OD / "hero_stats_small_sample.json").read_text("utf-8"))
    record = store.hero_win_rate(sample["id"], sample["1_win"], sample["1_pick"], "7.42a")
    assert record["sample"] == 4
    assert record["shrunk"] is True
    assert record["raw"] == 0.75
    assert 0.5 < record["value"] < 0.75
    assert shrink(0.75, 4) == record["value"]
    loaded = store.get(1, "win_rate", "7.42a")
    assert loaded["sample"] == 4
    store.close()
