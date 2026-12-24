"""OpenDota client additions for the review: optional caching and POST."""

from __future__ import annotations

import io
import json

from core.stats.client import OpenDotaClient


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def client(tmp_path, payloads, seen):
    def opener(request, timeout=10):
        seen.append((request.get_method(), request.full_url))
        return Reply(json.dumps(payloads.pop(0)).encode())

    return OpenDotaClient(tmp_path / "cache", opener=opener, sleeper=lambda _s: None)


def test_unparsed_match_is_not_cached(tmp_path):
    seen = []
    od = client(tmp_path, [{"version": None}, {"version": 22}], seen)
    keep = lambda m: m.get("version") is not None  # noqa: E731
    assert od.get("/matches/1", keep=keep)["version"] is None
    assert od.get("/matches/1", keep=keep)["version"] == 22
    assert od.get("/matches/1", keep=keep)["version"] == 22  # now from the cache
    assert len(seen) == 2


def test_parse_request_is_a_post(tmp_path):
    seen = []
    od = client(tmp_path, [{"job": {"jobId": 1}}], seen)
    assert od.post("/request/1") == {"job": {"jobId": 1}}
    assert seen == [("POST", "https://api.opendota.com/api/request/1")]
