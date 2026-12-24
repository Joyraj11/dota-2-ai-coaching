import json
from pathlib import Path

import pytest

from core.knowledge.pack import load_pack
from core.review.extract import player_summary
from core.review.reference import hero_keys, load_reference
from core.review.replay import load_events

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = ROOT / "tests" / "fixtures" / "f-review"


@pytest.fixture(scope="session")
def pack():
    return load_pack("7.42a")


@pytest.fixture(scope="session")
def keys(pack):
    return hero_keys("sven", pack)


@pytest.fixture(scope="session")
def match():
    # A public pro match (9151531481), trimmed to the fields the review reads.
    return json.loads((FIXTURES / "match_9151531481.json").read_text("utf-8"))


@pytest.fixture(scope="session")
def summary(match, keys):
    return player_summary(match, keys)


@pytest.fixture(scope="session")
def reference():
    return load_reference("sven")


@pytest.fixture(scope="session")
def events():
    # The replay parser's output for that match, cut to Sven's fights and deaths.
    with (FIXTURES / "replay_9151531481.jsonl").open(encoding="utf-8") as handle:
        return load_events(handle)
